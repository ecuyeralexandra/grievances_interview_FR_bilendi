"""Offline smoke test — no API calls. Validates imports, prompt assembly,
code detection, captured-var rendering, non-adopter routing, and the snapshot
builder. Run:  python smoke_test.py
"""
import config
import interview
import snapshot as snap

SAMPLE_MCQ = {
    "role": "Director", "employees": "10–49", "sector": "Professional / business services",
    "main_market": "Mainly other businesses", "region": "South East",
    "business_age": "5–20 years", "ai_use": "Yes, at the edges",
    "ai_where": ["Admin", "Marketing", "Accounts / finance"],
}
NON_ADOPTER_MCQ = {**SAMPLE_MCQ, "ai_use": "No", "ai_where": ["None"]}


def check(name, cond):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name


def run():
    # 1. captured-vars rendering
    cv = config.render_captured_vars(SAMPLE_MCQ)
    check("captured vars include role", "Director" in cv)
    check("captured vars render list", "Admin, Marketing" in cv)

    # 2. prompt assembly — all placeholders substituted, module present
    prompt = interview.build_prompt(SAMPLE_MCQ, "B")
    check("prompt starts at ROLE", prompt.startswith("## 1. ROLE"))
    check("no unresolved placeholders", "{{" not in prompt)
    check("partner substituted", config.PARTNER in prompt)
    check("module letter substituted", "Module B only" in prompt)
    check("captured vars injected", "Professional / business services" in prompt)

    # 3. code detection
    clean, status = interview.classify("Thanks, that's all. x7y8")
    check("complete code detected", status == "complete")
    check("complete code stripped", "x7y8" not in clean)
    _, harm = interview.classify("5j3k")
    check("harm code detected", harm == "harm")
    _, cont = interview.classify("So what happened next?")
    check("normal turn continues", cont == "continue")

    # 4. non-adopter routing
    check("adopter not flagged", not config.is_non_adopter(SAMPLE_MCQ))
    check("non-adopter flagged", config.is_non_adopter(NON_ADOPTER_MCQ))

    # 5. snapshot with a mocked extraction (no LLM)
    extracted = {"adoption_process": "Automated first-draft client proposals with an LLM.",
                 "main_outcome": "time saved", "headcount_direction": "held",
                 "ai_hours_share": "10–30%", "notable_quote": "It saves us a day a week."}
    md = snap.build_snapshot(SAMPLE_MCQ, extracted)
    check("snapshot labelled illustrative", "Illustrative" in md)
    check("snapshot uses sector", "Professional / business services" in md)
    check("snapshot compares hours", "typical firm" in md)
    check("snapshot deterministic", snap.build_snapshot(SAMPLE_MCQ, extracted) == md)

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    run()
