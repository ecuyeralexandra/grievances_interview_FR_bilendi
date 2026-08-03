"""Offline smoke test — no API calls, no Streamlit. Run:  python smoke_test.py

Covers config, live_voice and clients. It cannot import app.py, because app.py
calls main() at module load and needs a Streamlit runtime; the step functions are
therefore untested here and have to be checked by clicking through the app.
"""
import json

import config
import live_voice

MCQ = {"job_title": "Data analyst", "sector": "Finance / insurance",
       "employer_size": "250–999", "region": "London", "tenure": "3–5 years",
       "employment_status": "Employee, full-time", "ai_use": "Yes, regularly",
       "ai_tools": ["ChatGPT", "Copilot"]}


def check(name, cond):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name


def run():
    # --- one wave, no leftovers from firms / corporate ---------------------
    check("single wave dict", isinstance(config.WAVE, dict))
    check("no WAVES dict left", not hasattr(config, "WAVES"))
    for gone in ("FIRM_MCQ", "CORP_MCQ", "AI_USE_FIRM", "AI_WHERE",
                 "DEFAULT_WAVE", "DEFAULT_PASSCODES", "get_wave_param",
                 "prompt_path", "is_non_adopter", "TEXT_MODEL", "EXTRACT_MODEL",
                 "TTS_MODEL", "VOICE_DELIVERY_SUFFIX", "CODE_COMPLETE"):
        check(f"config.{gone} removed", not hasattr(config, gone))
    for mod in ("interview", "voice", "snapshot"):
        try:
            __import__(mod)
            check(f"{mod}.py deleted", False)
        except ImportError:
            check(f"{mod}.py deleted", True)

    check("wave keys present",
          {"partner_short", "prompt_version", "mcq", "page_title", "banner"}
          <= set(config.WAVE))
    check("banner carries no prototype framing",
          not any(w in config.WAVE["banner"].lower()
                  for w in ("prototype", "role-play", "illustrative")))

    # --- pre-interview questions -----------------------------------------
    keys = {k for k, _l, _o, _t in config.WORKER_MCQ}
    check("MCQ captures job title and status",
          {"job_title", "employment_status"} <= keys)
    cv = config.render_captured_vars(config.WAVE, MCQ)
    check("captured vars render job title", "Data analyst" in cv)
    check("captured vars render multiselect", "ChatGPT, Copilot" in cv)
    check("captured vars skip nothing silently", cv.count("\n") == len(MCQ) - 1)

    # --- demographics ------------------------------------------------------
    demog = (config.DEMOG_GENDER + config.DEMOG_EDUCATION + config.DEMOG_MARITAL
             + config.DEMOG_CHILDREN + config.DEMOG_INCOME)
    check("no prefer-not-to-say options",
          not any("prefer not" in o.lower() for o in demog))
    check("demographics options all non-empty", all(o.strip() for o in demog))
    check("year of birth range plausible",
          config.DEMOG_YEARS[0] == "2008" and config.DEMOG_YEARS[-1] == "1930")
    # occupational situation is captured pre-interview; a DEMOG_ equivalent
    # would duplicate job_title / employment_status
    check("occupation not duplicated", not hasattr(config, "DEMOG_OCCUPATION"))

    # --- countries ---------------------------------------------------------
    check("country list is long enough to be real", len(config.COUNTRIES) > 190)
    check("no duplicate countries",
          len(config.COUNTRIES) == len(set(config.COUNTRIES)))
    check("United Kingdom present (drives the born_uk derivation)",
          "United Kingdom" in config.COUNTRIES)
    check("Other last, as the safety valve", config.COUNTRIES[-1] == "Other")
    check("no blank country entries", all(c.strip() for c in config.COUNTRIES))

    # --- flags: derived from ISO codes, never typed out --------------------
    bad_codes = {n: c for n, c in config.COUNTRY_CODES.items()
                 if c and not (len(c) == 2 and c.isalpha() and c.isupper())}
    check(f"all codes are two uppercase letters or blank: {bad_codes or 'ok'}",
          not bad_codes)
    used = [c for c in config.COUNTRY_CODES.values() if c]
    check("no country code reused", len(used) == len(set(used)))
    check("UK is GB, not UK", config.COUNTRY_CODES["United Kingdom"] == "GB")
    # spot-check the codes people most often get wrong
    for name, code in (("Germany", "DE"), ("Spain", "ES"), ("Switzerland", "CH"),
                       ("Sweden", "SE"), ("Algeria", "DZ"), ("South Africa", "ZA"),
                       ("Greece", "GR"), ("Cambodia", "KH"), ("Slovenia", "SI"),
                       ("Slovakia", "SK"), ("South Korea", "KR"),
                       ("Ireland", "IE")):
        check(f"{name} is {code}", config.COUNTRY_CODES[name] == code)
    check("GB renders the union flag", config.flag("GB") == "\U0001F1EC\U0001F1E7")
    check("FR renders the tricolour", config.flag("FR") == "\U0001F1EB\U0001F1F7")
    check("blank code renders nothing", config.flag("") == "")
    check("label prefixes the flag",
          config.country_label("United Kingdom") == "\U0001F1EC\U0001F1E7 United Kingdom")
    # Kosovo has no ISO code, so no flag emoji exists for it
    check("Kosovo label has no flag", config.country_label("Kosovo") == "Kosovo")
    check("Other label has no flag", config.country_label("Other") == "Other")
    # the stored value must never carry an emoji
    check("no emoji in stored country names",
          not any(ord(ch) >= 0x1F1E6 for name in config.COUNTRIES for ch in name))

    # --- postcode: outward code only, never a full postcode ---------------
    for good in ("M1", "B33", "CR2", "W1A", "SW1A", "EC1V", "DN55"):
        check(f"outward code accepted: {good}",
              bool(config.POSTCODE_OUTWARD.match(good)))
    for bad in ("SW1A1AA", "M11AE", "", "123", "LONDON", "sw1a"):
        check(f"rejected: {bad or '(empty)'}",
              not config.POSTCODE_OUTWARD.match(bad))

    # --- live-voice dynamic variables ------------------------------------
    dv = live_voice._dynamic_variables(config.WAVE, MCQ, None, None)
    check("dyn vars keys match prompt placeholders",
          {"PARTNER", "CAPTURED_VARS", "MODULE_LETTER", "MODULE", "TRACK"} <= set(dv))
    check("partner de-identified", dv["PARTNER"] == "the research team")
    check("captured vars carried", "Data analyst" in dv["CAPTURED_VARS"])
    json.dumps(dv)  # must survive the HTML attribute
    check("dyn vars JSON-serialisable", True)

    # --- secrets: nothing committed, nothing silently defaulted ----------
    import clients
    check("no passcode default in repo", clients.passcode() is None)
    check("no agent id default in repo", clients.elevenlabs_agent_id() is None)

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    run()
