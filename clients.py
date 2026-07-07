"""API key resolution + lazy client construction.

Keys are read from Streamlit secrets when running in the app, falling back to
environment variables so the engine can be smoke-tested outside Streamlit.
Nothing here is imported at module load that would fail without keys.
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


def anthropic_key():
    return _secret("ANTHROPIC_API_KEY")


def openai_key():
    return _secret("OPENAI_API_KEY")


def app_passcode():
    return _secret("APP_PASSCODE")


def wave_passcode(wave_key):
    """Per-wave passcode: secret PASSCODE_<WAVE> if set, else the config default."""
    import config
    return _secret(f"PASSCODE_{wave_key.upper()}") or config.DEFAULT_PASSCODES.get(wave_key)


def elevenlabs_key():
    return _secret("ELEVENLABS_API_KEY")


def elevenlabs_agent_id():
    """Agent id for the live-voice (beta) arm. Unset => the arm is hidden and the
    existing record-transcribe-play voice arm is the only spoken option."""
    return _secret("ELEVENLABS_AGENT_ID")


def get_anthropic():
    from anthropic import Anthropic
    key = anthropic_key()
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not set (Streamlit secrets or env).")
    return Anthropic(api_key=key)


def get_openai():
    from openai import OpenAI
    key = openai_key()
    if not key:
        raise RuntimeError("OPENAI_API_KEY not set (Streamlit secrets or env).")
    return OpenAI(api_key=key)
