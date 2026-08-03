"""Secret resolution: Streamlit secrets first, then environment variables.

Only two secrets are used now that the text and record-transcribe-play arms are
gone: the passcode gating the link, and the ElevenLabs agent id. There are no
direct Anthropic or OpenAI calls left in the app, so no model API keys are read
here. Claude runs as the LLM *inside* the ElevenLabs agent, billed through that
account, not through an ANTHROPIC_API_KEY held by this app.

Secret names keep their _WORKER suffix so existing deployments need no change.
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
    return _secret("PASSCODE_WORKER")


def elevenlabs_agent_id():
    """The ElevenLabs agent that runs the worker interview. Required: without it
    there is no interview, so app.py surfaces an error rather than degrading."""
    return _secret("ELEVENLABS_AGENT_ID_WORKER")


def completion_url():
    """Prolific completion redirect, e.g.
    https://app.prolific.com/submissions/complete?cc=XXXXXXXX
    Not in the repo: it is study-specific and changes every wave."""
    return _secret("PROLIFIC_COMPLETION_URL")
