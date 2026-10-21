"""Check whether a participant actually completed a voice interview.

The app cannot see inside the ElevenLabs widget: it runs in a sandboxed
components.html iframe, which is one-way, so nothing the agent does can set
Streamlit state directly. Instead we ask ElevenLabs from the server side, where
the API key stays in secrets and never reaches the browser.

Matching is on PROLIFIC_PID, which live_voice.py sends both as the widget's
user-id attribute and as a dynamic variable. The listing is filtered by agent id
and user_id (the widget's user-id attribute, so the PID), which returns only this
participant's conversations. An earlier version also passed call_start_after_unix,
which appears to be rejected by the API and made every check fail before it looked
at anything.

ANY COMPLETED CONVERSATION COUNTS, NOT ONLY THE LATEST
The 19 Oct 2026 pilot stranded 7 of 12 participants who had finished. After the
End node hangs up, the widget offers its call button again; participants pressed
it, and each press opened a new 3-48 second conversation. The gate then judged
only that most recent stub and answered "unfinished" for ever. A conversation
that reached the workflow End node is proof of a finished interview whatever
came after it, so the gate now passes if any of the participant's conversations
on this agent reached End.

A TAP THAT COMES TOO EARLY IS "PENDING", NOT "UNFINISHED"
Restart calls on 19 Oct show participants tapping Finish before calling again,
and being told the interview had not reached the end, although the same
conversations pass this check today. At the moment of the tap the End had not
been recorded yet: the agent was still saying its last line, or ElevenLabs was
still processing the call. So when nothing has reached End and the newest
conversation is not yet "done", or ended under PENDING_GRACE_SECS ago, the
answer is "pending" and app.py checks again by itself instead of sending the
participant back to the call.

The old agent-wide listing also read only its first page (30 conversations) and
fetched every one of them in full on each tap: slow, and once the agent has more
than 30 calls an earlier participant's interview falls off the page entirely.

WHAT COUNTS AS FINISHED
When a workflow End node terminates a call, it invokes the end_call system tool
with a distinctive reason, recorded in the transcript's tool results:

    steps[].type == "nested_tools"
    results[].tool_name == "end_call"
    result.reason == "Ending call as part of a workflow route."

That is the test. Verified against a real conversation dump.

NOTE metadata.features_usage.workflow.end_node.used reads FALSE even on a
conversation the End node demonstrably terminated, so it cannot be used. Neither
can termination_reason alone ("end_call tool was called."), because the agent also
calls end_call itself on a harm or illegality disclosure, which is emphatically
not a completed interview.

Deliberately NO duration fallback. A duration threshold would pass a participant
who left the tab open in silence, which is the gaming this gate exists to stop.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://api.elevenlabs.io/v1/convai"

# Conversations can sit in a processing state briefly after the call ends.
LIVE_STATUSES = {"done", "processing"}


# How long after a call ends a conversation with no End yet still counts as
# "pending" rather than "unfinished".
PENDING_GRACE_SECS = 120


# The reason string an End node supplies when it terminates the call. An agent
# ending the call itself (guardrail path) produces a different reason.
WORKFLOW_END_REASON = "workflow route"


def _get(path, api_key, timeout=10):
    req = urllib.request.Request(f"{API_ROOT}{path}",
                                 headers={"xi-api-key": api_key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Read the body: ElevenLabs puts the actual reason there, and without it
        # every failure looks like an opaque "HTTP Error 422".
        body = ""
        try:
            body = exc.read().decode("utf-8")[:400]
        except Exception:
            pass
        raise RuntimeError(f"HTTP {exc.code} on {path}: {body}") from None


def _duration(conv):
    """Duration in seconds, tolerant of field-name differences."""
    for key in ("call_duration_secs", "call_duration_seconds", "duration_secs"):
        if isinstance(conv.get(key), (int, float)):
            return conv[key]
    meta = conv.get("metadata") or {}
    for key in ("call_duration_secs", "call_duration_seconds"):
        if isinstance(meta.get(key), (int, float)):
            return meta[key]
    return 0


def _started(conv):
    """Unix start time, for picking the most recent match."""
    meta = conv.get("metadata") or {}
    for key in ("start_time_unix_secs", "accepted_time_unix_secs"):
        if isinstance(meta.get(key), (int, float)):
            return meta[key]
    return 0


def _ended_ago(conv, now):
    """Seconds since the call ended, from start time plus duration."""
    start = _started(conv)
    if not start:
        return None
    return now - (start + _duration(conv))


def is_pending(conv, now):
    """Could this conversation still turn out to have reached End?

    True while the call is live or being processed, and for PENDING_GRACE_SECS
    after it ends. Pure function.
    """
    if conv.get("status") not in ("done", "failed"):
        return True
    ago = _ended_ago(conv, now)
    return ago is not None and ago < PENDING_GRACE_SECS


def matches_pid(conv, pid):
    """True if this conversation belongs to the given participant.

    Pure function so the smoke test can exercise it without network access.
    The join key is the PROLIFIC_PID dynamic variable. Note the top-level user_id
    is an ElevenLabs account id (user_1501...), NOT the Prolific id, so it is
    checked only as a belt-and-braces fallback in case the widget's user-id
    attribute is honoured.
    """
    if not pid:
        return False
    init = conv.get("conversation_initiation_client_data") or {}
    dyn = init.get("dynamic_variables") or {}
    if dyn.get("PROLIFIC_PID") == pid:
        return True
    return conv.get("user_id") == pid


def reached_end(conv):
    """Did the workflow reach its End node?

    Returns (True, evidence) or (False, evidence). Pure function.

    Looks for the end_call invocation an End node makes, identified by its reason
    string. Walks the transcript's tool results structurally, then falls back to a
    substring scan in case the nesting shape differs.
    """
    meta = conv.get("metadata") or {}
    if meta.get("error"):
        err = meta["error"]
        return False, f"errored: {err.get('reason') or err}"

    for turn in conv.get("transcript") or []:
        for res in turn.get("tool_results") or []:
            result = res.get("result")
            if not isinstance(result, dict):
                continue
            for step in result.get("steps") or []:
                node_id = step.get("node_id")
                for inner in step.get("results") or []:
                    if inner.get("tool_name") != "end_call":
                        continue
                    reason = ((inner.get("result") or {}).get("reason") or "")
                    if WORKFLOW_END_REASON in reason.lower():
                        return True, f"end node {node_id} called end_call"

    # Structural walk found nothing: scan the serialised transcript, in case the
    # nesting differs from the shape observed so far.
    blob = json.dumps(conv.get("transcript") or []).lower()
    if WORKFLOW_END_REASON in blob and "end_call" in blob:
        return True, "workflow-route end_call found in transcript"

    reason = meta.get("termination_reason") or ""
    return False, f"no workflow-route end_call; termination_reason={reason!r}"


def find_interview(api_key, agent_id, pid, debug=False, now=None):
    """Look for this participant's completed interview.

    Returns (result, detail) where result is one of:
      "complete"    the workflow reached its End node
      "pending"     nothing reached End yet, but the newest conversation is
                    still live, processing or only just ended: check again
      "unfinished"  a matching conversation that did not
      "not_found"   nothing matching yet
      "error"       could not reach the API; detail carries the reason
    detail is the conversation dict, or an error string.
    """
    if not (api_key and agent_id and pid):
        return "error", "missing api key, agent id or participant id"
    try:
        summaries = _list(api_key, {"agent_id": agent_id, "user_id": pid})
        if not summaries:
            # user_id not honoured for this conversation: fall back to the
            # agent-wide listing and match on the dynamic variable. One page
            # only: every candidate costs a full fetch while the participant waits.
            summaries = _list(api_key, {"agent_id": agent_id}, max_pages=1)
    except (urllib.error.URLError, RuntimeError, ValueError,
            TimeoutError) as exc:
        return "error", str(exc)

    # The list response is a summary without dynamic variables or tool results,
    # so each candidate is fetched in full. Newest first, stopping at the first
    # that reached End.
    matched = []
    for summary in sorted(summaries, key=lambda c: c.get("start_time_unix_secs") or 0,
                          reverse=True):
        cid = summary.get("conversation_id")
        if not cid:
            continue
        try:
            full = _get(f"/conversations/{cid}", api_key)
        except Exception:
            continue
        if not matches_pid(full, pid):
            continue
        matched.append(full)
        ended, evidence = reached_end(full)
        if ended:
            if debug:
                print("CONVERSATION DEBUG " + json.dumps(full)[:8000], flush=True)
            full["_verify_evidence"] = f"{evidence}; {len(matched)} checked"
            return "complete", full

    if not matched:
        return "not_found", None

    # Nothing reached End: report on the most recent attempt.
    best = max(matched, key=_started)
    if debug:
        print("CONVERSATION DEBUG " + json.dumps(best)[:8000], flush=True)
    now = time.time() if now is None else now
    ago = _ended_ago(best, now)
    best["_verify_evidence"] = (
        f"{reached_end(best)[1]}; newest status={best.get('status')!r}, "
        f"ended {ago:.0f}s ago" if ago is not None else
        f"{reached_end(best)[1]}; newest status={best.get('status')!r}")
    return ("pending" if is_pending(best, now) else "unfinished"), best


def _list(api_key, params, max_pages=3):
    """Conversation summaries for a listing query, following the cursor."""
    out, cursor = [], None
    for _ in range(max_pages):
        q = dict(params, page_size=100)
        if cursor:
            q["cursor"] = cursor
        page = _get(f"/conversations?{urllib.parse.urlencode(q)}", api_key)
        out += page.get("conversations") or []
        cursor = page.get("next_cursor")
        if not page.get("has_more") or not cursor:
            break
    return out
