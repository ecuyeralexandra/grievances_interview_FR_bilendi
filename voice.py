"""Voice arm — OpenAI ears + mouth, Claude brain.

Pipeline per turn: Whisper speech-to-text → the SAME Claude interview engine
used by the text arm → OpenAI TTS. The interviewer is therefore identical
across text and voice; OpenAI only transcribes the respondent and speaks the
reply. (Native speech-to-speech via gpt-4o-audio-preview was the original plan
but that model is gated and not on the current key.)
"""
import io

import requests

import config
import interview
from clients import get_openai, elevenlabs_key

ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"


def transcribe(wav_bytes: bytes) -> str:
    client = get_openai()
    buf = io.BytesIO(wav_bytes)
    buf.name = "answer.wav"
    result = client.audio.transcriptions.create(
        model=config.STT_MODEL, file=buf
    )
    return result.text.strip()


def _elevenlabs_tts(text: str) -> bytes:
    key = elevenlabs_key()
    if not key:
        raise RuntimeError("no ELEVENLABS_API_KEY")
    r = requests.post(
        ELEVENLABS_URL.format(voice_id=config.ELEVENLABS_VOICE_ID),
        headers={"xi-api-key": key, "accept": "audio/mpeg",
                 "content-type": "application/json"},
        params={"output_format": "mp3_44100_128"},
        json={"text": text, "model_id": config.ELEVENLABS_MODEL,
              "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
        timeout=30,
    )
    r.raise_for_status()
    return r.content


def _openai_tts(text: str) -> bytes:
    client = get_openai()
    try:
        resp = client.audio.speech.create(
            model=config.TTS_MODEL, voice=config.TTS_VOICE,
            input=text[:4000], instructions=config.TTS_INSTRUCTIONS,
            response_format="mp3",
        )
        return resp.read()
    except Exception:
        resp = client.audio.speech.create(
            model=config.TTS_FALLBACK_MODEL, voice=config.TTS_FALLBACK_VOICE,
            input=text[:4000], response_format="mp3",
        )
        return resp.read()


def synthesize(text: str) -> bytes:
    """Text -> spoken MP3 bytes. Empty text (e.g. a bare control code) -> b''.

    Prefers ElevenLabs (genuine British/regional voice + fast Flash synthesis);
    falls back to OpenAI TTS if ElevenLabs isn't configured or a call fails.
    """
    if not text.strip():
        return b""
    if config.TTS_PROVIDER == "elevenlabs" and elevenlabs_key():
        try:
            return _elevenlabs_tts(text)
        except Exception:
            pass  # fall through to OpenAI
    return _openai_tts(text)


def _voice_prompt(system_prompt: str) -> str:
    return system_prompt + config.VOICE_DELIVERY_SUFFIX


def opening_turn(system_prompt: str, history: list):
    """Interviewer speaks first. Returns (clean_text, status, audio_bytes)."""
    clean, status = interview.next_interviewer_turn(_voice_prompt(system_prompt), history)
    return clean, status, synthesize(clean)


def respond_turn(system_prompt: str, history: list, user_wav: bytes):
    """Returns (user_transcript, clean_text, status, audio_bytes)."""
    user_text = transcribe(user_wav)
    new_history = history + [{"role": "respondent", "text": user_text}]
    clean, status = interview.next_interviewer_turn(_voice_prompt(system_prompt), new_history)
    return user_text, clean, status, synthesize(clean)
