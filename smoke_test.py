"""Offline smoke test — no API calls, no Streamlit. Run:  python smoke_test.py

Covers config, live_voice and clients. It cannot import app.py, because app.py
calls main() at module load and needs a Streamlit runtime; the step functions are
therefore untested here and have to be checked by clicking through the app.
"""
import json

import config
import live_voice

# This study has no pre-interview page, so the agent is always sent an empty
# capture set. The fixture is empty deliberately, not as a placeholder.
NO_MCQ = {}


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
                 "TTS_MODEL", "VOICE_DELIVERY_SUFFIX", "CODE_COMPLETE",
                 # the AI-at-work pre-interview battery, removed with the step
                 "WORKER_MCQ", "SECTORS", "TENURE", "AI_USE_WORKER", "AI_TOOLS",
                 "REGIONS"):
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

    # --- no pre-interview page -------------------------------------------
    # The interview opens cold. Anything captured before the respondent speaks
    # could prime what they say, which for a grievance instrument would be a
    # validity problem, so the battery was removed rather than shortened.
    check("no pre-interview questions", config.WAVE["mcq"] == [])
    cv = config.render_captured_vars(config.WAVE, NO_MCQ)
    check("captured vars render as none", cv == "- (none captured)")
    check("captured vars survive a stray answer dict",
          config.render_captured_vars(config.WAVE, {"job_title": "x"})
          == "- (none captured)")

    # --- microphone check -------------------------------------------------
    import mic_check
    mk = mic_check._markup()
    check("mic check thresholds substituted",
          "__SPEECH_RMS__" not in mk and "__TIMEOUT_MS__" not in mk)
    check("threshold sits between room noise and speech",
          0.005 < mic_check._SPEECH_RMS < 0.2)
    check("check gives up rather than holding the mic open",
          5000 <= mic_check._TIMEOUT_MS <= 60000)
    check("mic released on every exit path",
          "t.stop()" in mk and "pagehide" in mk)
    # The participant is told nothing is recorded, so nothing may be recorded.
    check("audio never leaves the browser",
          not any(s in mk for s in ("fetch(", "XMLHttpRequest", "WebSocket",
                                    "MediaRecorder", "sendBeacon")))

    # --- demographics ------------------------------------------------------
    demog = (config.DEMOG_GENDER + config.DEMOG_EDUCATION + config.DEMOG_MARITAL
             + config.DEMOG_CHILDREN + config.DEMOG_INCOME)
    check("no prefer-not-to-say options",
          not any("prefer not" in o.lower() for o in demog))
    check("demographics options all non-empty", all(o.strip() for o in demog))
    check("year of birth range plausible",
          config.DEMOG_YEARS[0] == "2008" and config.DEMOG_YEARS[-1] == "1930")

    # --- region: drives the ballot, so it has to be exact -----------------
    check("twelve UK regions and nations", len(config.DEMOG_REGIONS) == 12)
    check("Northern Ireland present, it selects the NI ballot",
          "Northern Ireland" in config.DEMOG_REGIONS)
    check("no duplicate regions",
          len(config.DEMOG_REGIONS) == len(set(config.DEMOG_REGIONS)))

    # --- vote recall, 2024 general election -------------------------------
    gb, nirl = config.DEMOG_VOTE_GB, config.DEMOG_VOTE_NI
    check("GB ballot has the seven parties that stood across GB",
          {"Labour", "Conservative", "Reform UK", "Liberal Democrat",
           "Green Party", "Scottish National Party (SNP)",
           "Plaid Cymru"} <= set(gb))
    check("NI ballot carries the NI party system",
          {"Sinn Féin", "Democratic Unionist Party (DUP)",
           "Social Democratic and Labour Party (SDLP)", "Alliance Party",
           "Ulster Unionist Party (UUP)",
           "Traditional Unionist Voice (TUV)"} <= set(nirl))
    # Neither stood in NI in 2024, so offering them would force a false answer.
    check("NI ballot excludes Labour and the Conservatives",
          not {"Labour", "Conservative"} & set(nirl))
    # Article 9 data: the opt-out is the reason this question can be asked.
    for ballot, name in ((gb, "GB"), (nirl, "NI")):
        check(f"{name} ballot offers an explicit opt-out",
              "Prefer not to say" in ballot)
        check(f"{name} ballot separates abstention from refusal",
              {"I did not vote", "I was not eligible to vote",
               "I cannot remember"} <= set(ballot))
        check(f"{name} ballot has a catch-all", "Another party" in ballot)
        check(f"{name} ballot has no duplicates",
              len(ballot) == len(set(ballot)))
        check(f"{name} ballot options all non-empty",
              all(o.strip() for o in ballot))
        # a non-answer sitting above the parties would invite satisficing
        check(f"{name} ballot puts non-answers last",
              all(o in config.DEMOG_VOTE_NON_ANSWERS
                  for o in ballot[-len(config.DEMOG_VOTE_NON_ANSWERS):]))
    check("non-answers are a subset of both ballots",
          config.DEMOG_VOTE_NON_ANSWERS <= set(gb)
          and config.DEMOG_VOTE_NON_ANSWERS <= set(nirl))
    # occupational battery is gone with the pre-interview page
    check("occupation not asked", not hasattr(config, "DEMOG_OCCUPATION"))

    # --- countries ---------------------------------------------------------
    check("country list is long enough to be real", len(config.COUNTRIES) > 190)
    check("no duplicate countries",
          len(config.COUNTRIES) == len(set(config.COUNTRIES)))
    check("United Kingdom present (drives the born_uk derivation)",
          "United Kingdom" in config.COUNTRIES)
    check("Other last, as the safety valve", config.COUNTRIES[-1] == "Other")
    check("no blank country entries", all(c.strip() for c in config.COUNTRIES))

    # --- ISO codes: stored for merging, never displayed --------------------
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
        check(f"{name} is {code}", config.country_code(name) == code)
    # Kosovo has no ISO code; Other is not a country
    check("Kosovo has no code", config.country_code("Kosovo") == "")
    check("Other has no code", config.country_code("Other") == "")
    check("unknown name yields no code", config.country_code("Atlantis") == "")
    # flag emoji were dropped: Windows renders regional indicators as letters
    check("no flag helper left", not hasattr(config, "flag"))
    check("no label helper left", not hasattr(config, "country_label"))
    check("no emoji in country names",
          not any(ord(ch) >= 0x1F1E6 for name in config.COUNTRIES for ch in name))

    # --- postcode: outward code only, never a full postcode ---------------
    for good in ("M1", "B33", "CR2", "W1A", "SW1A", "EC1V", "DN55"):
        check(f"outward code accepted: {good}",
              bool(config.POSTCODE_OUTWARD.match(good)))
    for bad in ("SW1A1AA", "M11AE", "", "123", "LONDON", "sw1a"):
        check(f"rejected: {bad or '(empty)'}",
              not config.POSTCODE_OUTWARD.match(bad))

    # --- live-voice dynamic variables ------------------------------------
    dv = live_voice._dynamic_variables(config.WAVE, NO_MCQ, "TESTPID123")
    # Still sent even though it is empty: ElevenLabs fails a conversation
    # outright if the dashboard prompt references a variable that was not
    # supplied, and this repo cannot see the dashboard copy.
    check("dyn vars carry the prompt placeholder", "CAPTURED_VARS" in dv)
    check("partner de-identified", dv["PARTNER"] == "the research team")
    check("captured vars sent empty, not omitted",
          dv["CAPTURED_VARS"] == "- (none captured)")
    # the join key: without it, transcripts cannot be matched to submissions
    check("prolific pid carried", dv["PROLIFIC_PID"] == "TESTPID123")
    check("pid defaults to empty, never None",
          live_voice._dynamic_variables(config.WAVE, NO_MCQ)["PROLIFIC_PID"] == "")
    check("dead module vars gone",
          not {"MODULE_LETTER", "MODULE", "TRACK"} & set(dv))
    json.dumps(dv)  # must survive the HTML attribute
    check("dyn vars JSON-serialisable", True)

    # --- secrets: nothing committed, nothing silently defaulted ----------
    import clients
    check("no passcode default in repo", clients.passcode() is None)
    check("no agent id default in repo", clients.elevenlabs_agent_id() is None)
    check("no api key default in repo", clients.elevenlabs_api_key() is None)
    check("conversation debug logging off by default",
          clients.debug_conversations() is False)

    # --- interview verification -------------------------------------------
    import verify
    pid = "TESTPID123"
    check("matches on the PROLIFIC_PID dynamic variable", verify.matches_pid(
        {"conversation_initiation_client_data":
         {"dynamic_variables": {"PROLIFIC_PID": pid}}}, pid))
    check("matches on user_id as a fallback",
          verify.matches_pid({"user_id": pid}, pid))
    # ElevenLabs puts its own account id in user_id (user_1501...), which must
    # never be mistaken for a Prolific id
    check("elevenlabs account id is not a match",
          not verify.matches_pid({"user_id": "user_1501kywdnprpfw4bjc"}, pid))
    check("does not match another participant",
          not verify.matches_pid({"user_id": "SOMEONEELSE"}, pid))
    # an empty pid must never match, or an unmatchable session would verify
    # against the first conversation in the window
    check("empty pid matches nothing", not verify.matches_pid({"user_id": ""}, ""))
    check("missing pid fields match nothing", not verify.matches_pid({}, pid))

    # An End node terminating the call invokes end_call with a distinctive
    # reason. Verified against a real dump; this is the whole test.
    def _ended(reason):
        return {"transcript": [{"tool_results": [{"result": {"steps": [
            {"node_id": "node_end", "results": [
                {"tool_name": "end_call", "result": {"reason": reason}}]}]}}]}]}
    check("workflow-route end counts as complete", verify.reached_end(
        _ended("Ending call as part of a workflow route."))[0] is True)
    # the agent ending the call itself on a harm disclosure is NOT a completed
    # interview, and must not open the gate
    check("agent-initiated end does not count", verify.reached_end(
        _ended("Respondent disclosed risk of harm."))[0] is False)
    check("errored conversation never counts", verify.reached_end(
        {"metadata": {"error": {"reason": "Failed to evaluate expression"}}}
    )[0] is False)
    check("no tool calls at all does not count",
          verify.reached_end({"status": "done"})[0] is False)
    # features_usage.workflow.end_node.used reads False even on a conversation
    # the End node demonstrably ended, so it must not be trusted
    check("end_node.used is ignored", verify.reached_end(
        {"metadata": {"features_usage": {"workflow": {
            "end_node": {"used": True}}}}})[0] is False)
    # a long silent call must still fail: no duration fallback by design
    check("long silent call does not pass on duration",
          verify.reached_end({"status": "done",
                             "call_duration_secs": 1200})[0] is False)

    check("duration read from metadata too", verify._duration(
        {"metadata": {"call_duration_secs": 600}}) == 600)
    check("missing duration reads as zero", verify._duration({}) == 0)
    check("no api key returns an error, not a pass",
          verify.find_interview("", "agent", pid)[0] == "error")
    check("most recent match wins", verify._started(
        {"metadata": {"start_time_unix_secs": 1785870853}}) == 1785870853)

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    run()
