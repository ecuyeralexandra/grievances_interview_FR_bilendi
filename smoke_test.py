"""Offline smoke test — no API calls. Validates the wave-aware engine.
Run:  python smoke_test.py
"""
import config
import interview
import snapshot as snap

MCQ = {
    "firms": {"role": "Director", "employees": "10–49",
              "sector": "Professional / business services",
              "main_market": "Mainly other businesses", "region": "South East",
              "business_age": "5–20 years", "ai_use": "Yes, at the edges",
              "ai_where": ["Admin", "Marketing"]},
    "worker": {"job_title": "Data analyst", "sector": "Finance / insurance",
               "employer_size": "250–999", "region": "London", "tenure": "3–5 years",
               "employment_status": "Employee, full-time", "ai_use": "Yes, regularly",
               "ai_tools": ["ChatGPT", "Copilot"]},
    "corporate": {"division": "Retail Banking", "job_level": "Manager",
                  "role_title": "Operations Manager", "tenure": "6–10 years",
                  "route_flag": "For a team, function or wider",
                  "ai_use": "Yes, occasionally", "ai_tools": ["Copilot"]},
}


def check(name, cond):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name


def run():
    check("three waves defined", set(config.WAVES) == {"firms", "worker", "corporate"})

    # prompt assembly per wave
    firms = config.WAVES["firms"]
    p = interview.build_prompt(firms, MCQ["firms"], "B", None)
    check("firms prompt starts at ROLE", p.startswith("## 1. ROLE"))
    check("firms no unresolved placeholders", "{{" not in p)
    check("firms partner substituted (de-identified)", "the organisation that invited you" in p)
    check("firms module injected", "Module B only" in p)
    check("firms captured vars", "Professional / business services" in p)

    worker = config.WAVES["worker"]
    pw = interview.build_prompt(worker, MCQ["worker"], None, None)
    check("worker prompt starts at ROLE", pw.startswith("## 1. ROLE"))
    check("worker no unresolved placeholders", "{{" not in pw)
    check("worker captured vars (job title)", "Data analyst" in pw)
    check("worker no modules", worker["modules"] == {})

    corp = config.WAVES["corporate"]
    pc = interview.build_prompt(corp, MCQ["corporate"], "B1", "B")
    check("corp prompt starts at ROLE", pc.startswith("## 1. ROLE"))
    check("corp no unresolved placeholders", "{{" not in pc)
    check("corp partner substituted (de-identified)", "your organisation" in pc)
    check("corp track injected", "Track B" in pc)
    check("corp module injected", "Module B1" in pc)
    check("corp route_flag maps", corp["route_flag"]["For a team, function or wider"] == "B")

    # code detection
    clean, status = interview.classify("Thanks, that's all. x7y8 Self-evaluation: 4/5.")
    check("complete detected", status == "complete")
    check("code + self-eval stripped", "x7y8" not in clean and "Self-evaluation" not in clean)
    check("normal continues", interview.classify("What happened next?")[1] == "continue")

    # non-adopter routing
    check("firm adopter not flagged", not config.is_non_adopter(firms, MCQ["firms"]))
    check("worker non-adopter flagged",
          config.is_non_adopter(worker, {**MCQ["worker"], "ai_use": "No"}))

    # snapshots
    fex = {"adoption_process": "Automated first-draft proposals.", "ai_hours_share": "10–30%"}
    fs = snap.build_snapshot(firms, MCQ["firms"], fex)
    check("firm snapshot illustrative", "Illustrative" in fs and "firm" in fs.lower())
    wex = {"main_use": "Drafting emails with an LLM.", "ai_hours_share": "30–60%"}
    wsnap = snap.build_snapshot(worker, MCQ["worker"], wex)
    check("worker snapshot roles-like-yours", "roles like yours" in wsnap)
    check("corporate has no snapshot", config.WAVES["corporate"]["has_snapshot"] is False)

    # live-voice (beta) dynamic variables — well-formed and carry per-respondent context
    import json as _json
    import live_voice
    dv = live_voice._dynamic_variables(firms, MCQ["firms"], "B", None)
    check("live_voice dyn vars keys (uppercase, match prompt placeholders)",
          {"PARTNER", "CAPTURED_VARS", "MODULE_LETTER", "MODULE", "TRACK"} <= set(dv))
    check("live_voice partner de-identified", dv["PARTNER"] == "the organisation that invited you")
    check("live_voice module carried", dv["MODULE_LETTER"] == "B")
    _json.dumps(dv)  # must be JSON-serialisable for the widget attribute
    check("live_voice dyn vars JSON-serialisable", True)

    # all three waves default to fast (live) speech when their agent id is configured
    check("all waves intend live",
          all(config.WAVES[w].get("has_live") for w in ("firms", "worker", "corporate")))
    # per-wave agent-id resolution never cross-falls-back (worker/corporate -> None
    # unless their own secret is set); firms accepts the legacy global id
    import clients
    check("worker agent id isolated (no env)", clients.elevenlabs_agent_id("worker") is None)
    check("corporate agent id isolated (no env)", clients.elevenlabs_agent_id("corporate") is None)

    # post-interview demographics (worker wave only)
    check("worker wave has demographics", worker.get("has_demographics") is True)
    check("firms/corporate have no demographics",
          not firms.get("has_demographics") and not corp.get("has_demographics"))
    _demog = (config.DEMOG_GENDER + config.DEMOG_EDUCATION + config.DEMOG_MARITAL
              + config.DEMOG_CHILDREN + config.DEMOG_INCOME)
    check("no prefer-not-to-say options",
          not any("prefer not" in o.lower() for o in _demog))
    check("demographics options all non-empty", all(o.strip() for o in _demog))
    check("year of birth range plausible",
          config.DEMOG_YEARS[0] == "2008" and config.DEMOG_YEARS[-1] == "1930")
    # occupational situation is captured pre-interview in WORKER_MCQ; a DEMOG_
    # equivalent here would duplicate job_title / employment_status
    check("occupation not duplicated in demographics",
          not hasattr(config, "DEMOG_OCCUPATION"))
    check("worker MCQ still captures job title and status",
          {"job_title", "employment_status"} <= {k for k, _l, _o, _t in config.WORKER_MCQ})

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    run()
