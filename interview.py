"""The modality-agnostic interview engine.

Responsibilities:
- assemble the CAS system prompt from the guide-derived prompt file + the
  respondent's captured MCQ vars + the randomly-assigned module letter;
- run one interviewer turn on the text arm (Claude Opus 4.8);
- detect the control codes and report interview status.

The voice arm (voice.py) reuses build_prompt() and the same history shape; it
only swaps how a turn is produced.
"""

import config
from clients import get_anthropic

BOOTSTRAP = (
    "[System note: the respondent has arrived and the interview is starting now. "
    "Give your brief spoken opening, then ask your first question. Remember: one "
    "question per message.]"
)


# --- Prompt assembly ------------------------------------------------------
def _load_prompt_text() -> str:
    for path in (config.BUNDLED_PROMPT_PATH, config.PROMPT_PATH):
        if path.exists():
            return path.read_text(encoding="utf-8")
    raise FileNotFoundError(
        f"Prompt file not found at {config.BUNDLED_PROMPT_PATH} or {config.PROMPT_PATH}"
    )


def build_prompt(mcq: dict, module_letter: str) -> str:
    """Return the runtime system prompt string for this respondent."""
    text = _load_prompt_text()
    # Strip the human-facing header notes; the model gets everything from ROLE on.
    marker = "## 1. ROLE"
    idx = text.find(marker)
    if idx != -1:
        text = text[idx:]
    text = text.replace("{{PARTNER}}", config.PARTNER)
    text = text.replace("{{CAPTURED_VARS}}", config.render_captured_vars(mcq))
    text = text.replace("{{MODULE_LETTER}}", module_letter)
    return text


# --- History <-> Anthropic messages --------------------------------------
def _to_anthropic_messages(history: list) -> list:
    """history items: {"role": "interviewer"|"respondent", "text": str}."""
    messages = [{"role": "user", "content": BOOTSTRAP}]
    for turn in history:
        role = "assistant" if turn["role"] == "interviewer" else "user"
        messages.append({"role": role, "content": turn["text"]})
    return messages


# --- Code detection -------------------------------------------------------
def classify(text: str):
    """Return (clean_text, status) where status is 'continue'|'complete'|'harm'.

    Everything from the first control code onward is cut, not just the token:
    after x7y8 the model appends its self-evaluation grade, which must never be
    shown or spoken to the respondent (it belongs in the transcript only).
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
