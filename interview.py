"""The modality-agnostic, wave-aware interview engine.

- assemble the CAS system prompt for the active wave (prompt file + injected
  MCQ vars + assigned module/track);
- run one interviewer turn on the text arm (Claude);
- detect the control codes and report interview status.

The voice arm (voice.py) reuses build_prompt() and the same history shape.
"""
import config
from clients import get_anthropic

BOOTSTRAP = (
    "[System note: the respondent has arrived and the interview is starting now. "
    "Give your brief spoken opening, then ask your first question. Remember: one "
    "question per message.]"
)


# --- Prompt assembly ------------------------------------------------------
def _load_prompt_text(wave: dict) -> str:
    path = config.prompt_path(wave)
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")


def build_prompt(wave: dict, mcq: dict, module_key=None, track=None) -> str:
    """Return the runtime system prompt string for this respondent + wave."""
    text = _load_prompt_text(wave)
    marker = "## 1. ROLE"
    idx = text.find(marker)
    if idx != -1:
        text = text[idx:]
    partner = wave.get("partner") or wave.get("partner_short") or "the research team"
    text = text.replace("{{PARTNER}}", partner)
    text = text.replace("{{CAPTURED_VARS}}", config.render_captured_vars(wave, mcq))
    text = text.replace("{{MODULE_LETTER}}", module_key or "")
    text = text.replace("{{MODULE}}", module_key or "")
    text = text.replace("{{TRACK}}", track or "")
    return text


# --- History <-> Anthropic messages --------------------------------------
def _to_anthropic_messages(history: list) -> list:
    messages = [{"role": "user", "content": BOOTSTRAP}]
    for turn in history:
        role = "assistant" if turn["role"] == "interviewer" else "user"
        messages.append({"role": role, "content": turn["text"]})
    return messages


# --- Code detection -------------------------------------------------------
def classify(text: str):
    """Return (clean_text, status) where status is 'continue'|'complete'|'harm'.

    Everything from the first control code onward is cut, not just the token:
    after x7y8 the model appends a self-evaluation grade that must never be
    shown or spoken to the respondent.
    """
    status = "continue"
    if config.CODE_HARM in text:
        status = "harm"
    elif config.CODE_COMPLETE in text:
        status = "complete"
    cut = len(text)
    for code in (config.CODE_COMPLETE, config.CODE_HARM):
        i = text.find(code)
        if i != -1:
            cut = min(cut, i)
    return text[:cut].strip(), status


# --- Text-arm turn --------------------------------------------------------
def next_interviewer_turn(system_prompt: str, history: list):
    """Call Claude for the next interviewer message. Returns (clean_text, status)."""
    client = get_anthropic()
    resp = client.messages.create(
        model=config.TEXT_MODEL,
        max_tokens=config.MAX_TOKENS,
        system=system_prompt,
        messages=_to_anthropic_messages(history),
    )
    text = "".join(
        block.text for block in resp.content if getattr(block, "type", None) == "text"
    )
    return classify(text)
