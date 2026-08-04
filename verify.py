"""Check whether a participant actually completed a voice interview.

The app cannot see inside the ElevenLabs widget: it runs in a sandboxed
components.html iframe, which is one-way, so nothing the agent does can set
Streamlit state directly. Instead we ask ElevenLabs from the server side, where
the API key stays in secrets and never reaches the browser.

Matching is on PROLIFIC_PID, which live_voice.py sends both as the widget's
user-id attribute and as a dynamic variable. The list endpoint is filtered by
agent and by call start time so we only look at conversations from this session.

WHAT COUNTS AS FINISHED
The workflow's only exit is the End node, so reaching it is the signal. We do not
yet know which API field records that, so reached_end() probes several plausible
locations and returns None when it cannot tell, rather than guessing. Run one
interview with ELEVENLABS_DEBUG=1, read the logged JSON, then replace the probing
with the one field that actually carries it.

Until then MIN_SECONDS is the fallback. It is weak on purpose: a participant who
leaves the tab open in silence would pass it, which is exactly the gaming this
gate exists to stop. Treat the fallback as temporary.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://api.elevenlabs.io/v1/convai"

# Fallback threshold, used only when reached_end() cannot tell. The instrument is
# ~18 turns and a real interview lands nearer 900s. Lower it while testing.
MIN_SECONDS = 240

# Conversations can sit in a processing state briefly after the call ends.
LIVE_STATUSES = {"done", "processing"}

# Termination reasons that mean the agent ended the call, as the End node does,
# rather than the participant closing the tab or the connection dropping.
AGENT_ENDED_HINTS = ("end_call", "agent_ended", "agent_end", "workflow_end",
                     "end_node", "completed")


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
    Checks user-id first, then the dynamic variables, since we do not yet know
    which of the two ElevenLabs actually populates.
    """
    if not pid:
        return False
    if conv.get("user_id") == pid:
        return True
    init = conv.get("conversation_initiation_client_data") or {}
    dyn = init.get("dynamic_variables") or {}
    return dyn.get("PROLIFIC_PID") == pid


def reached_end(conv):
    """Did the workflow reach its End node?

    Returns (True, evidence) / (False, evidence) / (None, reason) where None
    means the response carries nothing we recognise. Pure function.
    """
    meta = conv.get("metadata") or {}

    # 1. A termination reason naming an agent-side end.
    reason = meta.get("termination_reason") or conv.get("termination_reason")
    if isinstance(reason, str) and reason:
        low = reason.lower()
        if any(h in low for h in AGENT_ENDED_HINTS):
            return True, f"termination_reason={reason}"
        return False, f"termination_reason={reason}"

    # 2. Explicit node traversal, if the API exposes it.
    for key in ("workflow", "node_history", "nodes_visited", "workflow_history"):
        blob = conv.get(key) or meta.get(key)
        if blob:
            text = json.dumps(blob).lower()
            if '"end"' in text or "end_node" in text:
                return True, f"{key} shows an end node"
            return False, f"{key} shows no end node"

    # 3. A state flag, if update_state is enabled on the agent.
    for container in (conv.get("state"), conv.get("client_data"),
                      meta.get("state")):
        if isinstance(container, dict):
            for k, v in container.items():
                if "complete" in k.lower() or "finish" in k.lower():
                    return bool(v), f"state {k}={v}"

    return None, "no end-of-workflow field found in the response"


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
    if ended is True:
        return "complete", best
    if ended is False:
        return "unfinished", best
    # Cannot tell: fall back to duration, and say so in the evidence.
    if _duration(best) >= MIN_SECONDS and (
            (best.get("status") or "").lower() in LIVE_STATUSES):
        best["_verify_evidence"] = f"{evidence}; passed on duration fallback"
        return "complete", best
    best["_verify_evidence"] = f"{evidence}; failed duration fallback"
    return "unfinished", best
