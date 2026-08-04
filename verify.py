"""Check whether a participant actually completed a voice interview.

The app cannot see inside the ElevenLabs widget: it runs in a sandboxed
components.html iframe, which is one-way, so nothing the agent does can set
Streamlit state directly. Instead we ask ElevenLabs from the server side, where
the API key stays in secrets and never reaches the browser.

Matching is on PROLIFIC_PID, which live_voice.py sends both as the widget's
user-id attribute and as a dynamic variable. The list endpoint is filtered by
agent and by call start time so we only look at conversations from this session.

WHAT COUNTS AS FINISHED
The workflow's only exit is the End node, and ElevenLabs records reaching it at
  metadata.features_usage.workflow.end_node.used
That boolean is the whole test. Confirmed against a real conversation dump.

Deliberately NO duration fallback. A duration threshold would pass a participant
who left the tab open in silence, which is the gaming this gate exists to stop.
If the flag is missing from a response, reached_end returns None and the gate
blocks, logging loudly, rather than guessing in the participant's favour.

Note termination_reason is free text ("Failed to evaluate expression"), not an
enum, so it is used only as evidence in the log, never as the test.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://api.elevenlabs.io/v1/convai"

# Conversations can sit in a processing state briefly after the call ends.
LIVE_STATUSES = {"done", "processing"}


def _get(path, api_key, timeout=10):
    req = urllib.request.Request(f"{API_ROOT}{path}",
                                 headers={"xi-api-key": api_key})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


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

    Returns (True, evidence) / (False, evidence) / (None, reason). None means the
    response carried no flag, so the caller must block rather than assume.
    Pure function.
    """
    meta = conv.get("metadata") or {}

    err = meta.get("error")
    if err:
        return False, f"conversation errored: {err.get('reason') or err}"

    workflow = (meta.get("features_usage") or {}).get("workflow") or {}
    end_node = workflow.get("end_node")
    if isinstance(end_node, dict) and "used" in end_node:
        used = bool(end_node["used"])
        return used, f"end_node.used={used}"

    # No flag. Report the last node reached, which is useful in the log even
    # though it cannot substitute for the flag: an abandoned final stage looks
    # the same as a completed one.
    nodes = [t.get("agent_metadata", {}).get("workflow_node_id")
             for t in (conv.get("transcript") or [])
             if isinstance(t.get("agent_metadata"), dict)]
    nodes = [n for n in nodes if n]
    if nodes:
        return None, f"no end_node flag; last node {nodes[-1]}"
    return None, "no end_node flag and no node history"


def find_interview(api_key, agent_id, pid, since_unix, debug=False):
    """Look for this participant's completed interview.

    Returns (result, detail) where result is one of:
      "complete"    reached the End node, or (fallback) ran long enough
      "unfinished"  a matching conversation that did not reach the End node
      "not_found"   nothing matching yet
      "error"       could not reach the API; detail carries the reason
    detail is the conversation dict, or an error string.
    """
    if not (api_key and agent_id and pid):
        return "error", "missing api key, agent id or participant id"
    query = urllib.parse.urlencode({
        "agent_id": agent_id,
        "call_start_after_unix": int(since_unix),
        "page_size": 30,
    })
    try:
        listing = _get(f"/conversations?{query}", api_key)
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError,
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

    best = max(matched, key=_duration)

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
