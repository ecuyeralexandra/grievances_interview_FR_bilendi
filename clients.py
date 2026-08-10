"""Secret resolution: Streamlit secrets first, then environment variables.

Three secrets are read, and nothing else:
  PASSCODE                 gates the link
  ELEVENLABS_AGENT_ID      the agent that runs the interview (required)
  PROLIFIC_COMPLETION_URL  the redirect that registers the submission

Two more are optional:
  ELEVENLABS_API_KEY  server-side interview verification. REQUIRED in the field:
                      without it the app cannot confirm an interview happened.
  ELEVENLABS_DEBUG    set to "1" to log the full conversation JSON on each
                      verification check, for pinning down field names.

No model API keys: there are no direct Anthropic or OpenAI calls. Claude runs as
the LLM *inside* the ElevenLabs agent, billed through that account. The widget
itself needs no key, since it requires a public agent with authentication
disabled; ELEVENLABS_API_KEY is used only for server-side verification.

The parent project's _WORKER suffix has been dropped: this repo serves one study,
so the qualifier said nothing. Identical names across the two deployments do mean
nothing stops the wrong value being pasted in, and pointing this app at the
parent's agent id would file grievances calls in the AI-at-work conversation log.
Check the agent id in the secrets panel against the dashboard before fielding.
"""
import os


def _secret(name: str):
    # st.secrets raises if there is no secrets file; guard it.
    try:
        import streamlit as st
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.environ.get(name)


def passcode():
    """Passcode gating the link. There is deliberately NO in-repo default: a
    default would be both a committed credential and a silent fallback. If this
    is unset the gate is skipped, which is fine locally and NOT fine in the
    field."""
    return _secret("PASSCODE")


def elevenlabs_agent_id():
    """The ElevenLabs agent that runs the grievances interview. Required: without
    it there is no interview, so app.py surfaces an error rather than
    degrading."""
    return _secret("ELEVENLABS_AGENT_ID")


def completion_url():
    """Prolific completion redirect, e.g.
    https://app.prolific.com/submissions/complete?cc=XXXXXXXX
    Not in the repo: it is study-specific and changes every wave."""
    return _secret("PROLIFIC_COMPLETION_URL")


def elevenlabs_api_key():
    """Server-side only, for verifying interviews via the Conversations API.
    Never reaches the browser: the widget uses a public agent and needs no key."""
    return _secret("ELEVENLABS_API_KEY")


def debug_conversations():
    """When "1", every verification check logs the raw conversation JSON. Use it
    to find which field records that the workflow reached its End node, then
    turn it off: the logs will contain what participants said."""
    return _secret("ELEVENLABS_DEBUG") == "1"
