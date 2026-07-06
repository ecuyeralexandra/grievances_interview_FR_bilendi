"""Post-interview analysis + the (mocked) personalised snapshot.

Wave-aware: firms get a "firms like yours" panel, workers get a "workers like
you" panel. The corporate wave has no personal snapshot (the employer receives
only an aggregated read-out) — the app doesn't call this for it. Comparison
figures are SYNTHETIC (labelled illustrative); deterministic per key so a
session is stable.
"""
import hashlib
import json
import re

import config

FIRM_EXTRACT = """You are analysing a transcript of an AI-led interview with a UK business decision-maker about AI adoption. Return ONLY a JSON object with keys:
- "adoption_process": one sentence naming the concrete process AI changed (or "none — non-adopter").
- "main_outcome": short phrase for the outcome (time / cost / sales / quality / capacity / headcount), or "not stated".
- "ai_hours_share": the share-of-working-hours-involving-AI figure, short string (e.g. "10–30%", "about 20%", "not stated").
No prose."""

WORKER_EXTRACT = """You are analysing a transcript of an AI-led interview with a UK worker about AI in their job. Return ONLY a JSON object with keys:
- "main_use": one sentence naming the concrete task AI is used for (or "none — non-user").
- "main_change": short phrase for what changed (faster / higher output / different mix / job feels different / not stated).
- "ai_hours_share": the share-of-weekly-work-involving-AI figure, short string (e.g. "10–30%", "about 20%", "not stated").
No prose."""


def extract(wave: dict, history: list) -> dict:
    """LLM extraction of showcase variables. Returns {} on any failure."""
    instruction = WORKER_EXTRACT if wave.get("snapshot_kind") == "worker" else FIRM_EXTRACT
    transcript = "\n".join(
        f"{'Interviewer' if t['role'] == 'interviewer' else 'Respondent'}: {t['text']}"
        for t in history
    )
    try:
        from clients import get_anthropic
        client = get_anthropic()
        resp = client.messages.create(
            model=config.EXTRACT_MODEL, max_tokens=config.EXTRACT_MAX_TOKENS,
            system=instruction, messages=[{"role": "user", "content": transcript}],
        )
        text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        m = re.search(r"\{.*\}", text, re.DOTALL)
        return json.loads(m.group(0)) if m else {}
    except Exception:
        return {}


def _seed(*parts) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest(), 16)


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


def _firm_snapshot(mcq, extracted):
    s = _seed(mcq.get("sector", ""), mcq.get("employees", ""))
    core = 25 + (s % 30)
    any_use = min(core + 30 + (s // 7 % 15), 92)
    median_hours = 10 + (s // 13 % 25)
    sector = mcq.get("sector", "your sector")
    lines = [
        "### Your firm's AI snapshot",
        "*Illustrative — based on synthetic comparison data for this prototype, "
        "not real benchmarks.*", "",
        f"**You:** a {mcq.get('employees','').lower()}-employee firm in **{sector}**.",
        f"**AI status you reported:** {mcq.get('ai_use','—')}.", "",
        f"**How that compares** (among {sector} firms of a similar size):",
        f"- ~{core}% have AI in **core processes**; ~{any_use}% use it **somewhere**.",
        f"- The typical such firm has AI touching about **{median_hours}%** of weekly "
        f"working hours.",
    ]
    hrs = _hours_to_number(extracted.get("ai_hours_share", ""))
    if hrs is not None:
        rel = "above" if hrs > median_hours else ("below" if hrs < median_hours else "in line with")
        lines.append(f"- You said roughly **{extracted.get('ai_hours_share')}** of your "
                     f"firm's hours involve AI — **{rel}** the typical firm like yours.")
    if extracted.get("adoption_process") and extracted["adoption_process"] != "none — non-adopter":
        lines += ["", f"**What we heard from you:** {extracted['adoption_process']}"]
    lines += ["", f"*Thank you. In the live study this would compare you against real "
              f"firms recruited through {config.WAVES['firms']['partner_short']}.*"]
    return "\n".join(lines)


def _worker_snapshot(mcq, extracted):
    s = _seed(mcq.get("job_title", ""), mcq.get("sector", ""))
    any_use = 45 + (s % 35)
    median_hours = 8 + (s // 11 % 22)
    role = mcq.get("job_title", "your role")
    lines = [
        "### Your AI-at-work snapshot",
        "*Illustrative — based on synthetic comparison data for this prototype, "
        "not real benchmarks.*", "",
        f"**You:** {role} in **{mcq.get('sector','your sector')}**.",
        f"**AI status you reported:** {mcq.get('ai_use','—')}.", "",
        "**How that compares** (among workers in roles like yours):",
        f"- ~{any_use}% use AI in their work in some way.",
        f"- The typical such worker has AI involved in about **{median_hours}%** of "
        f"their working week.",
    ]
    hrs = _hours_to_number(extracted.get("ai_hours_share", ""))
    if hrs is not None:
        rel = "above" if hrs > median_hours else ("below" if hrs < median_hours else "in line with")
        lines.append(f"- You said roughly **{extracted.get('ai_hours_share')}** of your "
                     f"week involves AI — **{rel}** workers in similar roles.")
    if extracted.get("main_use") and extracted["main_use"] != "none — non-user":
        lines += ["", f"**What we heard from you:** {extracted['main_use']}"]
    lines += ["", "*Thank you for taking part.*"]
    return "\n".join(lines)


def build_snapshot(wave: dict, mcq: dict, extracted: dict) -> str:
    if wave.get("snapshot_kind") == "worker":
        return _worker_snapshot(mcq, extracted)
    return _firm_snapshot(mcq, extracted)
