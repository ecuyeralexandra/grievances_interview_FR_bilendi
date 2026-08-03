"""Secret resolution: Streamlit secrets first, then environment variables.

Three secrets are read, and nothing else:
  PASSCODE_WORKER             gates the link
  ELEVENLABS_AGENT_ID_WORKER  the agent that runs the interview (required)
  PROLIFIC_COMPLETION_URL     the redirect that registers the submission

No model API keys: the text and record-transcribe-play arms are gone, so there
are no direct Anthropic or OpenAI calls left. Claude runs as the LLM *inside*
the ElevenLabs agent, billed through that account. ELEVENLABS_API_KEY is not
read either, because the widget requires a public agent with authentication
disabled.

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
