"""Check whether a participant actually completed a voice interview.

The app cannot see inside the ElevenLabs widget: it runs in a sandboxed
components.html iframe, which is one-way, so nothing the agent does can set
Streamlit state directly. Instead we ask ElevenLabs from the server side, where
the API key stays in secrets and never reaches the browser.

Matching is on PROLIFIC_PID, which live_voice.py sends both as the widget's
user-id attribute and as a dynamic variable. The list endpoint is filtered by
agent and by call start time so we only look at conversations from this session.

NOTE: this treats duration as the completeness test. Once `update_state` is
enabled on the agent and we know which field the flag lands in, that becomes the
better criterion, because twenty minutes of silence also passes a duration test.
Dump one conversation detail after enabling it and tighten _is_complete.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://api.elevenlabs.io/v1/convai"

# Below this, the interview cannot plausibly have run its course. The instrument
# is ~18 turns; a real interview lands nearer 900s. Lower it while testing.
MIN_SECONDS = 240

# Conversations can sit in a processing state briefly after the call ends.
DONE_STATUSES = {"done", "processing"}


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


def is_complete(conv):
    """Whether this conversation counts as a completed interview."""
    status = (conv.get("status") or "").lower()
    return status in DONE_STATUSES and _duration(conv) >= MIN_SECONDS


def find_interview(api_key, agent_id, pid, since_unix):
    """Look for this participant's interview.

    Returns (result, detail) where result is one of:
      "complete"    a matching conversation of plausible length
      "too_short"   a matching conversation, but under MIN_SECONDS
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
    matched = [c for c in candidates if matches_pid(c, pid)]

    # The list response may omit dynamic variables, so fall back to fetching
    # details for this window's conversations and matching on those.
    if not matched:
        for conv in candidates:
            cid = conv.get("conversation_id")
            if not cid:
                continue
            try:
                full = _get(f"/conversations/{cid}", api_key)
            except Exception:
                continue
            if matches_pid(full, pid):
                matched.append(full)
                break

    if not matched:
        return "not_found", None
    best = max(matched, key=_duration)
    return ("complete" if is_complete(best) else "too_short"), best
