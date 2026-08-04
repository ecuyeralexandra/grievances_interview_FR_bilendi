"""Secret resolution: Streamlit secrets first, then environment variables.

Three secrets are read, and nothing else:
  PASSCODE_WORKER             gates the link
  ELEVENLABS_AGENT_ID_WORKER  the agent that runs the interview (required)
  PROLIFIC_COMPLETION_URL     the redirect that registers the submission

Two more are optional:
  ELEVENLABS_API_KEY  server-side interview verification. Without it the app
                      cannot check that an interview happened and lets everyone
                      through unverified.
  TEST_TOKEN          enables the ?test=<token> shortcuts. Leave UNSET in the
                      field: with it set, anyone who guesses the token can skip
                      the interview and still reach the completion code.

No model API keys: the text and record-transcribe-play arms are gone, so there
are no direct Anthropic or OpenAI calls left. Claude runs as the LLM *inside*
the ElevenLabs agent, billed through that account. The widget itself needs no
key, since it requires a public agent with authentication disabled;
ELEVENLABS_API_KEY is used only for server-side verification.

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


def elevenlabs_api_key():
    """Server-side only, for verifying interviews via the Conversations API.
    Never reaches the browser: the widget uses a public agent and needs no key."""
    return _secret("ELEVENLABS_API_KEY")


def test_token():
    """Enables ?test=<token> shortcuts past the interview and the forms. MUST be
    unset when fielding."""
    return _secret("TEST_TOKEN")
