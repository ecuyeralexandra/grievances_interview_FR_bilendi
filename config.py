"""Configuration for the CAS prototype (BCC firms wave).

All tunables in one place. Model IDs, the partner name, the pre-interview
MCQ definitions, and the rotating-module metadata.
"""
from pathlib import Path

# --- Partner / instrument -------------------------------------------------
PARTNER = "the British Chambers of Commerce"
PARTNER_SHORT = "BCC"

PROMPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "04_meetings_and_collateral"
    / "topic guides"
    / "prompts"
    / "prompt_firms_crosssection_SHORT_v0.5.md"
)
# A copy is bundled alongside the app so the deployed repo is self-contained
# (the OneDrive path above only works on Greg's machine). build_prompt() tries
# the bundled copy first, then the source-of-truth path.
BUNDLED_PROMPT_PATH = Path(__file__).resolve().parent / "prompt_firms_crosssection_SHORT_v0.5.md"

PROMPT_VERSION = "firms_crosssection_SHORT v0.5"

# --- Models ---------------------------------------------------------------
# Interviewer (both arms). Sonnet 5, switched from Opus 4.8 on 1 Jul 2026 to cut
# voice latency (Opus is the heaviest Claude; each voice turn already stacks
# STT + LLM + TTS). Sonnet is also the best-rated model for CAS interviews in
# Geiecke-Jaravel (3.43), so this is faster AND at least as good.
# For max speed at some quality cost, use "claude-haiku-4-5-20251001".
TEXT_MODEL = "claude-sonnet-5"
# Voice arm: Claude does the interviewing (same brain as text, for
# comparability); OpenAI only provides speech-to-text and text-to-speech.
# (Native speech-to-speech via gpt-4o-audio-preview was the first choice but
# that model is gated and not on Greg's project key, 1 Jul 2026.)
STT_MODEL = "gpt-4o-mini-transcribe"   # ~3x faster than whisper-1 (0.8s vs 2.3s), on Greg's key

# Appended to the system prompt for the VOICE arm only (keeps the shared
# instrument prompt clean). Shorter spoken turns = less TTS to synthesise and
# a shorter clip to sit through — the main latency lever left inside this design.
VOICE_DELIVERY_SUFFIX = (
    "\n\n---\nVOICE DELIVERY (this session is spoken aloud): keep every turn "
    "very short — ideally one sentence, at most two. Ask your single question "
    "with little or no preamble. Brevity keeps the conversation fast and "
    "natural; save depth for follow-ups, not long turns."
)
# Text-to-speech. gpt-4o-mini-tts accepts a plain-language `instructions` field
# so we can ask for a British woman; tts-1 does not (and is American-leaning),
# so it's only the fallback if mini-tts isn't on the key.
TTS_MODEL = "gpt-4o-mini-tts"
TTS_VOICE = "coral"              # a warm female voice
TTS_INSTRUCTIONS = (
    "Speak as a warm, articulate British woman conducting a research interview. "
    "Accent: standard Southern British English (Received Pronunciation). "
    "Tone: friendly, professional, curious and encouraging, never robotic. "
    "Pace: brisk and efficient — speak noticeably faster than a typical narrator, "
    "keeping good momentum while staying clear and natural."
)
TTS_FALLBACK_MODEL = "tts-1"     # if gpt-4o-mini-tts isn't available on the key
TTS_FALLBACK_VOICE = "nova"      # female, but American-leaning

# TTS provider. "elevenlabs" gives a genuine British female voice + fast Flash
# synthesis (needs ELEVENLABS_API_KEY in secrets); falls back to OpenAI above if
# the key is missing or a call fails. Set to "openai" to force OpenAI TTS.
TTS_PROVIDER = "elevenlabs"
ELEVENLABS_MODEL = "eleven_flash_v2_5"              # low-latency model
ELEVENLABS_VOICE_ID = "Nk0iUG137ZABNEQYgAMl"       # Greg's chosen Voice Library voice (1 Jul 2026)
# Model used for the post-interview extraction pass that feeds the snapshot.
EXTRACT_MODEL = "claude-opus-4-8"

MAX_TOKENS = 1024
EXTRACT_MAX_TOKENS = 1024

# --- Control codes (must match the prompt's CODES block) ------------------
CODE_COMPLETE = "x7y8"
CODE_HARM = "5j3k"

# --- Rotating modules -----------------------------------------------------
MODULE_LETTERS = ["A", "B", "C", "D"]
MODULE_NAMES = {
    "A": "Why & why now (the decision)",
    "B": "What happens next (expectations)",
    "C": "Bigger picture & policy",
    "D": "Deeper outcomes (jobs, workers, productivity)",
}

# --- Pre-interview MCQs (on-screen tick-boxes, before the voice part) ------
# Each: (key, label, options, kind)  where kind is "radio" or "multiselect".
MCQ_FIELDS = [
    ("role", "Your role", ["Owner", "Director", "Senior manager", "Other"], "radio"),
    ("employees", "Number of employees",
     ["Just me", "1–9", "10–49", "50–249", "250+"], "radio"),
    ("sector", "Sector",
     ["Agriculture", "Manufacturing", "Construction", "Retail / wholesale",
      "Hospitality", "Transport / logistics", "Information / communication / tech",
      "Finance / insurance", "Professional / business services", "Health / care",
      "Education", "Other services"], "radio"),
    ("main_market", "Main market",
     ["Mainly consumers", "Mainly other businesses", "A mix", "We export"], "radio"),
    ("region", "UK region / nation",
     ["North East", "North West", "Yorkshire & the Humber", "East Midlands",
      "West Midlands", "East of England", "London", "South East", "South West",
      "Scotland", "Wales", "Northern Ireland"], "radio"),
    ("business_age", "How long the business has been going",
     ["Under 2 years", "2–5 years", "5–20 years", "20+ years"], "radio"),
    ("ai_use", "Does your business use AI in any part of how it runs?",
     ["Yes, in core processes", "Yes, at the edges", "Tried it", "No", "Not sure"],
     "radio"),
    ("ai_where", "Where AI is used (tick all that apply)",
     ["Admin", "Customer service", "Marketing", "Accounts / finance", "Sales",
      "Operations", "HR", "Other", "None"], "multiselect"),
]

# ai_use answers that route the non-adopter branch
NON_ADOPTER_VALUES = {"Tried it", "No"}


def is_non_adopter(mcq: dict) -> bool:
    return mcq.get("ai_use") in NON_ADOPTER_VALUES


def render_captured_vars(mcq: dict) -> str:
    """Turn the MCQ answers into the bullet list injected as {{CAPTURED_VARS}}."""
    lines = []
    label_by_key = {k: lbl for (k, lbl, *_rest) in MCQ_FIELDS}
    for key, label in label_by_key.items():
        val = mcq.get(key)
        if isinstance(val, list):
            val = ", ".join(val) if val else "none"
        if val:
            lines.append(f"- {label}: {val}")
    return "\n".join(lines) if lines else "- (none captured)"
