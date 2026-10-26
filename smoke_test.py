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

    # --- US only: no UK demographics left ---------------------------------
    for gone in ("DEMOG_REGIONS", "DEMOG_VOTE_GB", "DEMOG_VOTE_NI",
                 "POSTCODE_OUTWARD"):
        check(f"config.{gone} removed", not hasattr(config, gone))
    check("no pound amounts left", not any("£" in o for o in demog))

    # --- states: stored with USPS codes for merging -----------------------
    check("50 states, DC and one territories option",
          len(config.US_STATES) == 52)
    check("no duplicate states",
          len(config.US_STATES) == len(set(config.US_STATES)))
    state_codes = [c for c in config.US_STATE_CODES.values() if c]
    check("51 distinct two-letter state codes",
          len(state_codes) == 51 == len(set(state_codes))
          and all(len(c) == 2 and c.isalpha() and c.isupper()
                  for c in state_codes))
    for name, code in (("District of Columbia", "DC"), ("California", "CA"),
                       ("Texas", "TX"), ("Maine", "ME"), ("Missouri", "MO"),
                       ("Montana", "MT"), ("Alaska", "AK"), ("Arizona", "AZ")):
        check(f"{name} is {code}", config.us_state_code(name) == code)
    check("territories option has no code",
          config.us_state_code("Puerto Rico or another US territory") == "")

    # --- vote recall, 2024 presidential election --------------------------
    ballot = config.DEMOG_VOTE
    check("ballot names both major-party candidates",
          {"Donald Trump (Republican)", "Kamala Harris (Democrat)"}
          <= set(ballot))
    # Article 9 data: the opt-out is the reason this question can be asked.
    check("ballot offers an explicit opt-out", "Prefer not to say" in ballot)
    check("ballot separates abstention from refusal",
          {"I did not vote", "I was not eligible to vote",
           "I cannot remember"} <= set(ballot))
    check("ballot has a catch-all", "Another candidate" in ballot)
    check("ballot has no duplicates", len(ballot) == len(set(ballot)))
    check("ballot options all non-empty", all(o.strip() for o in ballot))
    # a non-answer sitting above the candidates would invite satisficing
    check("ballot puts non-answers last",
          all(o in config.DEMOG_VOTE_NON_ANSWERS
              for o in ballot[-len(config.DEMOG_VOTE_NON_ANSWERS):]))
    check("non-answers are a subset of the ballot",
          config.DEMOG_VOTE_NON_ANSWERS <= set(ballot))

    # --- candidate order: random per respondent, recorded, tail fixed -----
    tail = [o for o in ballot if o in config.DEMOG_VOTE_FIXED_TAIL]
    orders = [config.vote_order(f"session{i}") for i in range(200)]
    check("every order shows exactly the ballot's options",
          all(sorted(o) == sorted(ballot) for o in orders))
    check("catch-all and non-answers always last, in listed order",
          all(o[-len(tail):] == tail for o in orders))
    check("same seed gives the same order (stable across reruns)",
          config.vote_order("abc") == config.vote_order("abc"))
    # with five candidates, 200 sessions all starting with the same one would
    # mean the shuffle is not happening
    firsts = {o[0] for o in orders}
    check("candidates actually shuffled across sessions",
          firsts >= {"Donald Trump (Republican)", "Kamala Harris (Democrat)"})

    # --- 2026 midterms: turnout, then House vote or intention -------------
    from datetime import datetime, timezone
    utc = timezone.utc
    check("pre before Election Day",
          config.midterm_phase(datetime(2026, 10, 27, 12, tzinfo=utc)) == "pre")
    check("still pre on Election Day evening, polls open in the west",
          config.midterm_phase(datetime(2026, 11, 4, 5, 59, tzinfo=utc)) == "pre")
    check("post once the last polls have closed",
          config.midterm_phase(datetime(2026, 11, 4, 6, 0, tzinfo=utc)) == "post")
    pre = config.midterm_turnout_options("pre")
    post = config.midterm_turnout_options("post")
    check("plan-to-vote offered before the polls close",
          config.MIDTERM_PLANS in pre)
    check("plan-to-vote gone after the polls close",
          config.MIDTERM_PLANS not in post)
    for name, opts in (("pre", pre), ("post", post)):
        check(f"{name} turnout offers voted, not eligible and an opt-out",
              {config.MIDTERM_VOTED, "I am not eligible to vote",
               "Prefer not to say"} <= set(opts))
        check(f"{name} turnout has no duplicates", len(opts) == len(set(opts)))
        check(f"{name} turnout puts the opt-out last",
              opts[-1] == "Prefer not to say")
    check("voted opens the House vote",
          config.midterm_house_kind(config.MIDTERM_VOTED) == "vote")
    check("plans to vote opens the House intention",
          config.midterm_house_kind(config.MIDTERM_PLANS) == "intention")
    for t in ("No, and I do not plan to vote", "No, I did not vote",
              "I am not eligible to vote", "Prefer not to say", None):
        check(f"{t!r} opens no House question",
              config.midterm_house_kind(t) == "")
    for kind, tail in (("vote", config.MIDTERM_HOUSE_VOTE_TAIL),
                       ("intention", config.MIDTERM_HOUSE_INTENT_TAIL)):
        hs = [config.midterm_house_order(f"s{i}", kind) for i in range(200)]
        check(f"House {kind}: both major parties, then the fixed tail",
              all(sorted(h[:2]) == sorted(config.MIDTERM_HOUSE_PARTIES)
                  and h[2:] == tail for h in hs))
        check(f"House {kind}: party order actually shuffled",
              {h[0] for h in hs} == set(config.MIDTERM_HOUSE_PARTIES))
        check(f"House {kind}: opt-out last", hs[0][-1] == "Prefer not to say")
        check(f"House {kind}: catch-all for third parties and independents",
              config.MIDTERM_HOUSE_OTHER in hs[0])
        check(f"House {kind}: same seed gives the same order",
              config.midterm_house_order("abc", kind)
              == config.midterm_house_order("abc", kind))
    check("House vote lets a voter skip the House race",
          "I did not vote in the House race" in config.MIDTERM_HOUSE_VOTE_TAIL)
    check("House intention allows undecided",
          "I have not decided yet" in config.MIDTERM_HOUSE_INTENT_TAIL)
    # --- election-season attitudes ----------------------------------------
    for name in ("ECONOMY", "INTEREST", "PARTY_ID", "COUNT", "DIFFERENCE"):
        opts = getattr(config, f"ATT_{name}")
        check(f"{name.lower()}: question text set",
              getattr(config, f"ATT_{name}_Q").endswith("?"))
        check(f"{name.lower()}: opt-out last", opts[-1] == "Prefer not to say")
        check(f"{name.lower()}: no duplicates", len(opts) == len(set(opts)))
    check("party ID is the 7-point scale plus something else and opt-out",
          len(config.ATT_PARTY_ID) == 9
          and config.ATT_PARTY_ID[0] == "Strong Democrat"
          and config.ATT_PARTY_ID[6] == "Strong Republican")
    check("economy scale is symmetric around 'about the same'",
          config.ATT_ECONOMY[2] == "Stayed about the same")

    check("House non-answers cover both tails",
          (set(config.MIDTERM_HOUSE_VOTE_TAIL + config.MIDTERM_HOUSE_INTENT_TAIL)
           - {config.MIDTERM_HOUSE_OTHER}) == config.MIDTERM_HOUSE_NON_ANSWERS)
    check("candidate listed first shows up first roughly 1 time in 5",
          20 <= sum(o[0] == ballot[0] for o in orders) <= 70)
    # occupational battery is gone with the pre-interview page
    check("occupation not asked", not hasattr(config, "DEMOG_OCCUPATION"))

    # --- countries ---------------------------------------------------------
    check("country list is long enough to be real", len(config.COUNTRIES) > 190)
    check("no duplicate countries",
          len(config.COUNTRIES) == len(set(config.COUNTRIES)))
    check("United States present (drives the born_us derivation)",
          "United States" in config.COUNTRIES)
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

    # --- ZIP: 5 digits only, never ZIP+4 -----------------------------------
    for good in ("10001", "02139", "99501", "00501"):
        check(f"ZIP accepted: {good}", bool(config.ZIP_CODE.match(good)))
    for bad in ("1000", "100011", "10001-1234", "100011234", "", "ABCDE",
                "1000A"):
        check(f"rejected: {bad or '(empty)'}", not config.ZIP_CODE.match(bad))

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
    check("start time read from metadata", verify._started(
        {"metadata": {"start_time_unix_secs": 1785870853}}) == 1785870853)

    # The 19 Oct 2026 failure: a finished interview, then a newer 3-second stub
    # from pressing the widget's call button again. Must still pass the gate.
    done = {"conversation_id": "c_done", "metadata": {"start_time_unix_secs": 100},
            "conversation_initiation_client_data": {"dynamic_variables": {"PROLIFIC_PID": pid}},
            "transcript": [{"tool_results": [{"result_value":
                '{"steps":[{"results":[{"tool_name":"end_call","result_value":'
                '"Ending call as part of a workflow route."}]}]}'}]}]}
    stub = {"conversation_id": "c_stub", "status": "done",
            "metadata": {"start_time_unix_secs": 200, "call_duration_secs": 3,
            "termination_reason": "Client disconnected: 1000"},
            "conversation_initiation_client_data": {"dynamic_variables": {"PROLIFIC_PID": pid}},
            "transcript": [{"role": "agent", "message": "Hi, and thanks for taking part."}]}
    fake = {"c_done": done, "c_stub": stub}
    real_get = verify._get

    def fake_get(path, api_key, timeout=10):
        if path.startswith("/conversations?"):
            return {"conversations": [{"conversation_id": c, "start_time_unix_secs":
                                       fake[c]["metadata"]["start_time_unix_secs"]} for c in fake],
                    "has_more": False}
        return json.loads(json.dumps(fake[path.rsplit("/", 1)[-1]]))

    verify._get = fake_get
    try:
        result, detail = verify.find_interview("k", "agent", pid)
        check("finished interview passes despite a newer stub",
              result == "complete" and detail["conversation_id"] == "c_done")
        del fake["c_done"]
        check("stub alone is still unfinished",
              verify.find_interview("k", "agent", pid, now=1000)[0] == "unfinished")
        # A tap before the End is recorded (last line still playing, or the call
        # still processing) is "pending", so the app re-checks instead of
        # sending the participant back to the call button.
        check("stub that ended a minute ago is pending",
              verify.find_interview("k", "agent", pid, now=263)[0] == "pending")
        stub["status"] = "processing"
        check("processing conversation is pending however old",
              verify.find_interview("k", "agent", pid, now=10000)[0] == "pending")
        stub["status"] = "in-progress"
        check("live call is pending",
              verify.find_interview("k", "agent", pid, now=10000)[0] == "pending")
    finally:
        verify._get = real_get

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    run()
