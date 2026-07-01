"""Post-interview analysis + the (mocked) personalised snapshot.

Two parts:
1. extract() — an LLM pass over the transcript that pulls the showcase
   variables (the analysis pipeline BCC would get post-interview).
2. build_snapshot() — the member-facing "how your firm compares" panel. The
   comparison figures are SYNTHETIC (labelled illustrative) — there is no real
   baseline yet. Deterministic per (sector, size) so a session is stable.
"""
import hashlib
import json
import re

import config

EXTRACT_INSTRUCTION = """You are analysing a transcript of an AI-led interview with a UK business decision-maker about AI adoption. Read the transcript and return a JSON object with exactly these keys:
- "adoption_process": one sentence naming the concrete process AI changed (or "none — non-adopter").
- "main_outcome": one short phrase for the outcome they pointed to (time / cost / sales / quality / capacity / headcount), or "not stated".
- "headcount_direction": one of "up", "down", "held", or "not stated".
- "ai_hours_share": the share-of-working-hours-involving-AI figure they gave, as a short string (e.g. "10–30%", "about 20%", or "not stated").
- "notable_quote": one short verbatim quote (<= 25 words) worth showing, or "".
Return ONLY the JSON object, no prose."""


def extract(history: list) -> dict:
    """LLM extraction of showcase variables. Returns {} on any failure."""
    transcript = "\n".join(
        f"{'Interviewer' if t['role'] == 'interviewer' else 'Respondent'}: {t['text']}"
        for t in history
    )
    try:
        from clients import get_anthropic
        client = get_anthropic()
        resp = client.messages.create(
            model=config.EXTRACT_MODEL,
            max_tokens=config.EXTRACT_MAX_TOKENS,
            system=EXTRACT_INSTRUCTION,
            messages=[{"role": "user", "content": transcript}],
        )
        text = "".join(
            b.text for b in resp.content if getattr(b, "type", None) == "text"
        )
        match = re.search(r"\{.*\}", text, re.DOTALL)
        return json.loads(match.group(0)) if match else {}
    except Exception:
        return {}


# --- Synthetic benchmark (deterministic per sector+size) ------------------
def _seed(mcq: dict) -> int:
    key = f"{mcq.get('sector', '')}|{mcq.get('employees', '')}".encode()
    return int(hashlib.sha256(key).hexdigest(), 16)


def _peer_figures(mcq: dict) -> dict:
    s = _seed(mcq)
    # Plausible synthetic ranges, stable per sector+size.
    core_share = 25 + (s % 30)          # % of peers with AI in core processes
    any_share = core_share + 30 + (s // 7 % 15)
    any_share = min(any_share, 92)
    median_hours = 10 + (s // 13 % 25)  # peer median % of working hours w/ AI
    return {"core_share": core_share, "any_share": any_share,
            "median_hours": median_hours}


_HOURS_MID = {"none": 0, "under 10%": 5, "10–30%": 20, "30–60%": 45, "over 60%": 75}


def _hours_to_number(s: str):
    if not s:
        return None
    low = s.lower()
    for k, v in _HOURS_MID.items():
        if k in low:
            return v
    m = re.search(r"(\d+)", low)
    return int(m.group(1)) if m else None


def build_snapshot(mcq: dict, extracted: dict) -> str:
    peers = _peer_figures(mcq)
    sector = mcq.get("sector", "your sector")
    size = mcq.get("employees", "your size")
    ai_use = mcq.get("ai_use", "")
    where = mcq.get("ai_where", [])
    where_txt = ", ".join(where) if isinstance(where, list) and where else "—"

    lines = [
        f"### Your firm's AI snapshot",
        f"*Illustrative — based on synthetic comparison data for this prototype, "
        f"not real benchmarks.*",
        "",
        f"**You:** a {size.lower()}-employee firm in **{sector}**, main market "
        f"{mcq.get('main_market', '—').lower()}.",
        f"**AI status you reported:** {ai_use or '—'}. **Used in:** {where_txt}.",
        "",
        f"**How that compares** (among {sector} firms of a similar size):",
        f"- ~{peers['core_share']}% have AI in **core processes**; "
        f"~{peers['any_share']}% use it **somewhere** in the business.",
        f"- The typical such firm has AI touching about **{peers['median_hours']}%** "
        f"of weekly working hours.",
    ]

    hours = _hours_to_number(extracted.get("ai_hours_share", ""))
    if hours is not None:
        rel = "above" if hours > peers["median_hours"] else (
            "below" if hours < peers["median_hours"] else "in line with")
        lines.append(
            f"- You said roughly **{extracted.get('ai_hours_share')}** of your firm's "
            f"hours involve AI — **{rel}** the typical firm like yours."
        )

    if extracted.get("adoption_process") and extracted["adoption_process"] != "none — non-adopter":
        lines += ["", f"**What we heard from you:** {extracted['adoption_process']}"]
        if extracted.get("main_outcome") and extracted["main_outcome"] != "not stated":
            lines[-1] += f" The outcome you pointed to: {extracted['main_outcome']}."

    lines += ["", "*Thank you for taking part. In the live study this snapshot would "
              "compare you against real firms recruited through "
              f"{config.PARTNER_SHORT}.*"]
    return "\n".join(lines)
