"""Check whether a participant actually completed a voice interview.

The app cannot see inside the ElevenLabs widget: it runs in a sandboxed
components.html iframe, which is one-way, so nothing the agent does can set
Streamlit state directly. Instead we ask ElevenLabs from the server side, where
the API key stays in secrets and never reaches the browser.

Matching is on PROLIFIC_PID, which live_voice.py sends both as the widget's
user-id attribute and as a dynamic variable. The listing is filtered by agent id
only: an earlier version also passed call_start_after_unix, which appears to be
rejected by the API and made every check fail before it looked at anything. Recency
is handled here instead, by taking the most recently started match.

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
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://api.elevenlabs.io/v1/convai"

# Conversations can sit in a processing state briefly after the call ends.
LIVE_STATUSES = {"done", "processing"}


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


def find_interview(api_key, agent_id, pid, debug=False):
    """Look for this participant's completed interview.

    Returns (result, detail) where result is one of:
      "complete"    the workflow reached its End node
      "unfinished"  a matching conversation that did not
      "not_found"   nothing matching yet
      "error"       could not reach the API; detail carries the reason
    detail is the conversation dict, or an error string.
    """
    if not (api_key and agent_id and pid):
        return "error", "missing api key, agent id or participant id"
    query = urllib.parse.urlencode({"agent_id": agent_id})
    try:
        listing = _get(f"/conversations?{query}", api_key)
    except (urllib.error.URLError, RuntimeError, ValueError,
            TimeoutError) as exc:
        return "error", str(exc)

    candidates = listing.get("conversations") or []

    # Always fetch details for candidates: the list response is a summary and
    # will not carry dynamic variables or termination reasons.
    matched = []
    for conv in candidates:
        cid = conv.get("conversation_id")
        if not cid:
            continue
        if matches_pid(conv, pid):
            matched.append(conv)
            continue
        try:
            full = _get(f"/conversations/{cid}", api_key)
        except Exception:
            continue
        if matches_pid(full, pid):
            matched.append(full)

    if not matched:
        return "not_found", None

    # Most recently started match, so a retry after an abandoned attempt is
    # judged on the latest conversation rather than the longest.
    best = max(matched, key=_started)

    # Re-fetch the winner in full, so reached_end sees everything available.
    cid = best.get("conversation_id")
    if cid:
        try:
            best = _get(f"/conversations/{cid}", api_key)
        except Exception:
            pass

    if debug:
        print("CONVERSATION DEBUG " + json.dumps(best)[:8000], flush=True)

    ended, evidence = reached_end(best)
    best["_verify_evidence"] = evidence
    return ("complete" if ended is True else "unfinished"), best
