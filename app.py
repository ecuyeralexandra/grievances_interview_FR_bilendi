"""Grievances interview app, voice only.

Single path: passcode gate -> consent -> live voice interview (ElevenLabs agent,
Claude behind it) -> demographics -> thank you.

No pre-interview question page. The parent project asked eight questions up front
and injected them into the agent as CAPTURED_VARS; this study opens the interview
cold, so nothing is captured before the respondent speaks and nothing can prime
what they say. See git history at tag base-resolution for the removed step.

Run locally:  streamlit run app.py
"""
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import streamlit as st

import config
import live_voice
import mic_check
import storage
import verify
from clients import (completion_url, debug_conversations, elevenlabs_agent_id,
                     elevenlabs_api_key, passcode)

# Saved in every session record. v0.2 is the first build with US demographics:
# records stamped v0.1 carry the UK version, even from the September US pilot.
APP_VERSION = "v0.2-grievances-us"


# --- consent --------------------------------------------------------------
# TWO ITEMS STILL NEED SIGN-OFF BEFORE FIELDING:
#   1. The retention date below is inherited from the parent study and has NOT
#      been checked against the ElevenLabs workspace retention setting. Fix the
#      setting or fix this sentence, not one without the other.
#   2. This study records political opinions and vote choice, which are special
#      category data under UK GDPR Article 9 and need an Article 9 condition,
#      normally explicit consent plus a research purpose. The wording below is
#      drafted for that, but it needs Xavier's and LSE ethics' approval before a
#      real participant sees it. The parent study's approval does not cover it.
# The agent also states the recording and confidentiality points aloud in its
# first message, so the two must be kept in step.
CONSENT = """
Thanks for taking part. This is a short spoken conversation with an AI interviewer
about how you see politics in this country: what you think has gone wrong, who you
hold responsible, and what you think would make it better. There are no right or
wrong answers, and we are not testing your knowledge. Before you start:

- **This asks about your political views**, including how you voted in 2024
  and how you have voted or intend to vote in the 2026 midterm elections.
  You can decline any individual question, and you can stop at any point without
  giving a reason. Where you do answer, please say what you actually think, in
  your own words.
- Your participation is voluntary, and you have the freedom to withdraw at any
  time by exiting the platform. If you do not feel comfortable discussing topics
  related to your views of your country, please decline participating in the study.
- The conversation is run using AI services from ElevenLabs, which handles the
  speech, and Anthropic, whose Claude model conducts the interview.
- Your answers are fully anonymous and may be accessed by our research team,
  Anthropic and ElevenLabs.
- We'll delete the audio recording as soon as we've checked it against the
  transcript, at the latest by April 2027.
- Your responses are confidential to the research team. Nothing is shared with
  your employer, with any political party or with any part of government. We may
  quote in the published research, but nothing will identify you.
"""


# --- helpers --------------------------------------------------------------
def _init():
    ss = st.session_state
    if "step" not in ss:
        ss.step = "gate"
        ss.session_id = uuid.uuid4().hex[:12]
        ss.prolific_pid = st.query_params.get("PROLIFIC_PID", "")
        ss.prolific_study_id = st.query_params.get("STUDY_ID", "")
        ss.prolific_session_id = st.query_params.get("SESSION_ID", "")
        # Passcode passed in the URL by Prolific so participants type nothing.
        # NOT a secret: it is visible on the study page and in browser history.
        ss.url_passcode = st.query_params.get("pc", "")
        # Unix time the session began: bounds the conversation search so we
        # cannot match someone else's earlier interview.
        ss.started_unix = int(time.time())
        ss.verified = None
        ss.verify_detail = ""
        ss.verify_attempts = 0
        ss.authed = False
        # Always empty in this study: there is no pre-interview page. Kept so
        # live_voice.render_widget and config.render_captured_vars need no
        # special-casing, and CAPTURED_VARS renders as "(none captured)".
        ss.mcq = {}
        ss.demographics = {}


def goto(step):
    st.session_state.step = step


def _esc(s):
    """Streamlit renders question labels and option labels as Markdown, and
    treats text between two "$" signs as LaTeX: "$15,000 to $24,999" comes out
    as garbled italic maths. A backslash makes the dollar sign literal. Pass
    this as format_func for options, and wrap labels with it, wherever a "$"
    appears. The value returned by the widget is still the original option, so
    stored answers keep their plain "$"."""
    return str(s).replace("$", "\\$")


def _save(event):
    """Write a JSON record of this session. NOTE: storage.save_session still
    writes to ./transcripts, which is EPHEMERAL on Streamlit Community Cloud —
    swap for durable storage before fielding."""
    ss = st.session_state
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        storage.save_session({
            "id": ss.get("session_id"),
            "event": event,
            "prolific_pid": ss.get("prolific_pid", ""),
            "prolific_study_id": ss.get("prolific_study_id", ""),
            "prolific_session_id": ss.get("prolific_session_id", ""),
            # Interview verification. verified is True/False/None (not checked).
            # Approve on Prolific from this rather than eyeballing the dashboard.
            "verified": ss.get("verified"),
            "verify_detail": ss.get("verify_detail", ""),
            "conversation_id": ss.get("conversation_id", ""),
            "interview_seconds": ss.get("interview_seconds"),
            "instrument": config.WAVE["prompt_version"],
            "app_version": APP_VERSION,
            "demographics": ss.get("demographics", {}),
        }, ts)
    except Exception as exc:
        print(f"SAVE FAILED {ss.get('session_id')} {event}: {exc}", flush=True)


# --- steps ----------------------------------------------------------------
def step_gate():
    ss = st.session_state
    pc = passcode()
    if not pc:
        # No passcode configured: fine locally, wrong in the field.
        ss.authed = True
        goto("landing"); st.rerun()
    if ss.get("url_passcode") == pc:
        # Arrived from Prolific with ?pc=... in the URL: skip the gate.
        ss.authed = True
        goto("landing"); st.rerun()
    st.title("💬 " + config.WAVE["page_title"])
    st.write("Please enter the passcode from the study page.")
    with st.form("passcode_form"):
        entered = st.text_input("Passcode", type="password")
        submitted = st.form_submit_button("Enter", type="primary")
    if submitted:
        if entered == pc:
            ss.authed = True
            goto("landing"); st.rerun()
        else:
            st.error("Incorrect passcode.")


def step_landing():
    st.title("💬 " + config.WAVE["page_title"])
    st.info(config.WAVE["banner"])
    st.markdown(CONSENT)
    st.caption("By clicking Start, you confirm you're happy to take part on this basis.")
    if st.button("Start", type="primary"):
        # Write a record here, not just at the end. In the parent project the
        # pre-interview page produced the first save; without it, a participant
        # who consents and then drops out mid-interview would leave no trace at
        # all, and their Prolific IDs would be unrecoverable.
        _save("consented")
        goto("live"); st.rerun()


# The finish gate re-checks a "pending" interview every VERIFY_POLL_SECS for up
# to VERIFY_WAIT_SECS before answering.
VERIFY_POLL_SECS = 5
VERIFY_WAIT_SECS = 60


def _finish_gate():
    """HARD gate: the participant cannot reach the demographics, and therefore the
    completion code, until ElevenLabs confirms the workflow reached its End node.

    There is deliberately no self-serve bypass. A bypass button is the thing
    someone gaming for payment would find first. Genuine failures are logged
    loudly instead, so we can find them and approve manually. NOTE: the
    on-screen prompt telling the participant to message us on Prolific was
    removed, so a stuck participant now gets no route out from this screen."""
    ss = st.session_state
    api_key = elevenlabs_api_key()

    if not api_key:
        # Cannot verify. Failing open would let anyone through; failing closed
        # would strand everyone. Fail closed and shout, because this is a
        # deployment error, not a participant error.
        print("FATAL: ELEVENLABS_API_KEY unset, cannot verify interviews",
              flush=True)
        st.error("Sorry, we can't confirm your interview right now. This is a "
                 "fault at our end. Please message us on Prolific and we'll "
                 "sort it out.")
        return

    st.warning("Once the interviewer has said goodbye and the call has hung up, "
               "tap below to continue.")
    if st.button("✅ I've finished the conversation", type="primary"):
        ss.verify_attempts += 1
        # A tap during the agent's last line, or while ElevenLabs is still
        # processing the call, finds no End yet. Keep checking instead of
        # answering "unfinished": on 19 Oct that answer sent finished
        # participants back to the call button (see verify.py).
        with st.spinner("Confirming your interview, this can take up to a "
                        "minute..."):
            deadline = time.time() + VERIFY_WAIT_SECS
            while True:
                try:
                    result, detail = verify.find_interview(
                        api_key, elevenlabs_agent_id(), ss.get("prolific_pid", ""),
                        debug=debug_conversations())
                except Exception as exc:
                    # find_interview is supposed to return ("error", reason)
                    # rather than raise, but an unhandled exception here took the
                    # whole app down and stranded the participant with no
                    # completion code and no way back. Degrade to the error
                    # branch instead, and keep the exception type so it is
                    # diagnosable from verify_detail.
                    result = "error"
                    detail = f"{type(exc).__name__}: {exc}"
                if (result not in ("pending", "not_found")
                        or time.time() + VERIFY_POLL_SECS > deadline):
                    break
                time.sleep(VERIFY_POLL_SECS)
        if isinstance(detail, dict):
            ss.conversation_id = detail.get("conversation_id", "")
            ss.interview_seconds = verify._duration(detail)
            evidence = detail.get("_verify_evidence", "")
        else:
            evidence = str(detail or "")

        if result == "complete":
            ss.verified = True
            ss.verify_detail = f"complete ({evidence})"
            _save("interview_finished")
            goto("demographics"); st.rerun()
        elif result == "pending":
            ss.verify_detail = f"pending ({evidence})"
            st.info("Your interview is still being processed. Please wait a "
                    "moment and tap again. There is no need to call the "
                    "interviewer again.")
        elif result == "unfinished":
            ss.verify_detail = f"unfinished ({evidence})"
            st.error("It looks like the interview stopped before the end. If the "
                     "interviewer has already said goodbye, please wait a minute "
                     "and tap again. If your call dropped part-way through, tap "
                     "the call button to carry on with the interviewer.")
        elif result == "not_found":
            ss.verify_detail = "not_found"
            st.info("We can't see your interview yet. Please wait a moment and "
                    "tap again.")
        else:
            ss.verify_detail = f"error:{evidence}"
            print(f"VERIFY ERROR {ss.get('session_id')}: {evidence}", flush=True)
            st.info("We couldn't check just now. Please tap again in a moment.")
        if result != "complete":
            # Record every refused tap, with the reason: on 19 Oct only
            # successes were saved, so why finished participants were refused
            # could not be shown from the data.
            print(f"VERIFY REFUSED session={ss.get('session_id')} "
                  f"pid={ss.get('prolific_pid')} attempt={ss.verify_attempts} "
                  f"detail={ss.verify_detail}", flush=True)
            _save("verify_refused")

    # Surface the reason on screen with ?debug=1, so diagnosing a failing check
    # doesn't mean digging through deployment logs.
    if st.query_params.get("debug") == "1" and ss.get("verify_detail"):
        st.code(ss.verify_detail, language=None)

    if ss.get("verify_attempts", 0) >= 3 and not ss.get("verified"):
        print(f"VERIFY STUCK session={ss.get('session_id')} "
              f"pid={ss.get('prolific_pid')} detail={ss.get('verify_detail')}",
              flush=True)


def step_live():
    """Real-time interruptible voice conversation via ElevenLabs, Claude as the
    interviewer. The only interview modality: there is no typing fallback, so a
    participant whose microphone fails has to return the study on Prolific.

    The microphone check sits above the widget rather than on a page of its own,
    so it is the last thing seen before Start. It is not a gate: its result stays
    in the browser (see mic_check), so gating on it would mean gating on
    self-report. It also stays tappable once the conversation is running, and
    Python cannot tell that it has started, so only the copy discourages that."""
    ss = st.session_state
    agent_id = elevenlabs_agent_id()
    if not agent_id:
        st.error("Sorry, the interview isn't available right now. This is a fault "
                 "at our end, not anything you did. Please return the study on "
                 "Prolific rather than leaving it open, and do message us there "
                 "if you'd like.")
        print("FATAL: ELEVENLABS_AGENT_ID is not set", flush=True)
        return

    st.caption(config.WAVE["banner"])
    st.write("**First, check your microphone.** Tap the button below, allow "
             "microphone access when your browser asks, then say a few words "
             "and watch the bar move.")
    mic_check.render()
    st.caption("Headphones or earphones work best: they stop the interviewer's "
               "voice being picked up by your own microphone. If you can't get "
               "your microphone working, please return the study on Prolific "
               "rather than starting the interview, as there is no way to take "
               "part by typing.")
    st.divider()
    st.write("**Then tap Start below** to begin. Talk naturally, and you can "
             "interrupt just like a phone call. **When the interviewer says "
             "goodbye, tap Finish** underneath. The call hangs up by itself "
             "at the end, so there is no need to press the call button again.")
    live_voice.render_widget(agent_id, config.WAVE, ss.mcq,
                             ss.get("prolific_pid", ""))
    _finish_gate()


def step_demographics():
    """Post-interview background questions. Plain widgets rather than st.form so
    conditional follow-ups appear as soon as an option is picked. Household income
    and the vote questions can all be left blank; the vote ballots also carry an
    explicit "Prefer not to say", because they are Article 9 data. Nothing else
    on this page has an opt-out label."""
    ss = st.session_state
    st.title("Last few questions")
    st.caption("Some background questions for the research, then you're done.")

    d = {}
    d["year_of_birth"] = st.selectbox("Year of birth", config.DEMOG_YEARS,
                                      index=None, key="d_yob")
    d["gender"] = st.radio("Gender", config.DEMOG_GENDER, index=None,
                           key="d_gender")

    in_us = st.radio("Do you live in the US?", ["Yes", "No"], index=None,
                     key="d_in_us")
    d["in_us"] = in_us
    d["zip_code"] = ""
    d["state"] = ""
    d["country_of_residence"] = "United States" if in_us == "Yes" else ""
    if in_us == "Yes":
        d["zip_code"] = st.text_input(
            "Your 5-digit ZIP code, for example 10001",
            max_chars=5, key="d_zip").strip()
        d["state"] = st.selectbox("Which state do you live in?",
                                  config.US_STATES, index=None,
                                  key="d_state") or ""
    elif in_us == "No":
        d["country_of_residence"] = st.selectbox(
            "Country of residence", config.COUNTRIES, index=None,
            key="d_country_res") or ""
    d["state_code"] = config.us_state_code(d["state"])
    d["country_of_residence_iso"] = config.country_code(d["country_of_residence"])

    d["education"] = st.radio("Highest level of education you have completed",
                              config.DEMOG_EDUCATION, index=None, key="d_edu")

    d["marital_status"] = st.radio("Marital status", config.DEMOG_MARITAL,
                                   index=None, key="d_marital")
    d["children"] = st.radio("Children under 18 living in your household",
                             config.DEMOG_CHILDREN, index=None,
                             key="d_children")

    d["country_of_birth"] = st.selectbox(
        "Country of birth", config.COUNTRIES, index=None,
        key="d_country_birth") or ""
    d["country_of_birth_iso"] = config.country_code(d["country_of_birth"])
    # Derived rather than asked, so it stays consistent with the selection above.
    d["born_us"] = ("Yes" if d["country_of_birth"] == "United States"
                    else ("No" if d["country_of_birth"] else None))

    d["household_income"] = st.radio(
        "Total household income last year, before taxes",
        config.DEMOG_INCOME, index=None, format_func=_esc, key="d_income")
    st.caption("Everyone in your household added together. Leave blank if "
               "you'd rather not answer.")

    # Asked in the same words in the UK app, before any vote question.
    d["economy"] = st.radio(config.ATT_ECONOMY_Q, config.ATT_ECONOMY,
                            index=None, key="d_economy")
    d["political_interest"] = st.radio(config.ATT_INTEREST_Q,
                                       config.ATT_INTEREST, index=None,
                                       key="d_interest")
    st.caption("You can leave these blank, or choose Prefer not to say.")

    # Vote recall, last so that a refusal here does not colour the rest of the
    # page. Political opinion, therefore Article 9 special category data: it is
    # deliberately absent from the required list below, and the ballot carries
    # an explicit opt-out. Candidates appear in a per-respondent random order,
    # stable across reruns because it is seeded by the session id, and the
    # order shown is saved alongside the answer.
    d["vote_2024_order"] = config.vote_order(ss.session_id)
    d["vote_2024"] = st.radio(
        "In the presidential election on November 5, 2024, who did you vote "
        "for?", d["vote_2024_order"], index=None, key="d_vote")
    st.caption("You can leave this blank, or choose Prefer not to say.")

    # 2026 midterms, after the 2024 recall and also optional (Article 9). The
    # phase is fixed the first time the page renders, so a respondent who is
    # on the page when the last polls close keeps the options they started
    # with. The House follow-up opens on the turnout answer: a vote for those
    # who have voted, an intention for those who still plan to.
    ss.setdefault("midterm_phase", config.midterm_phase())
    d["midterm_phase"] = ss.midterm_phase
    d["midterm_turnout"] = st.radio(
        "Have you voted in the 2026 midterm elections? Election Day is "
        "November 3, 2026, and voting early or by mail counts.",
        config.midterm_turnout_options(ss.midterm_phase), index=None,
        key="d_midterm_turnout")
    d["midterm_house_kind"] = config.midterm_house_kind(d["midterm_turnout"])
    d["midterm_house_order"] = []
    d["midterm_house"] = None
    if d["midterm_house_kind"]:
        d["midterm_house_order"] = config.midterm_house_order(
            ss.session_id, d["midterm_house_kind"])
        d["midterm_house"] = st.radio(
            "In the election for the US House of Representatives in your "
            "district, who did you vote for?"
            if d["midterm_house_kind"] == "vote" else
            "In the election for the US House of Representatives in your "
            "district, who do you intend to vote for?",
            d["midterm_house_order"], index=None,
            key=f"d_midterm_house_{d['midterm_house_kind']}")

    d["party_id"] = st.radio(config.ATT_PARTY_ID_Q, config.ATT_PARTY_ID,
                             index=None, key="d_party_id")
    d["count_confidence"] = st.radio(config.ATT_COUNT_Q, config.ATT_COUNT,
                                     index=None, key="d_count")
    d["election_difference"] = st.radio(config.ATT_DIFFERENCE_Q,
                                        config.ATT_DIFFERENCE, index=None,
                                        key="d_difference")
    st.caption("You can leave these blank, or choose Prefer not to say.")

    if st.button("Submit", type="primary"):
        missing = [lbl for lbl, val in [
            ("year of birth", d["year_of_birth"]),
            ("gender", d["gender"]),
            ("whether you live in the US", in_us),
            ("your highest level of education", d["education"]),
            ("marital status", d["marital_status"]),
            ("children", d["children"]),
            ("country of birth", d["country_of_birth"]),
        ] if not val]
        if in_us == "Yes" and not config.ZIP_CODE.match(d["zip_code"]):
            missing.append("your 5-digit ZIP code")
        if in_us == "Yes" and not d["state"]:
            missing.append("which state you live in")
        if in_us == "No" and not d["country_of_residence"]:
            missing.append("country of residence")
        if missing:
            st.error("Please answer: " + ", ".join(missing))
            return
        ss.demographics = d
        _save("demographics_submitted")
        goto("done"); st.rerun()


def _completion_code(url):
    """Pull the cc= code out of the completion URL, so the code shown as a manual
    fallback cannot drift out of sync with the redirect."""
    try:
        return parse_qs(urlparse(url).query).get("cc", [""])[0]
    except Exception:
        return ""


def step_done():
    st.title("Thank you 🙏")
    st.write("That's everything, and thank you for taking part.")
    url = completion_url()
    if not url:
        # Participant is stuck: their submission will register as NOCODE.
        print("WARNING: PROLIFIC_COMPLETION_URL is not set", flush=True)
        return
    st.write("**One last step:** tap below to register your submission on "
             "Prolific. Without this it won't be recorded.")
    st.link_button("Return to Prolific", url, type="primary")
    code = _completion_code(url)
    if code:
        st.caption(f"If the button doesn't work, enter this completion code on "
                   f"Prolific: **{code}**")


# --- sidebar (dev only) ---------------------------------------------------
def sidebar():
    with st.sidebar:
        st.subheader("Debug")
        st.caption(f"Build: {APP_VERSION}")
        st.caption(f"Instrument: {config.WAVE['prompt_version']}")
        st.caption(f"Session: {st.session_state.get('session_id')}")
        st.caption(f"PROLIFIC_PID: {st.session_state.get('prolific_pid') or '(none)'}")


# --- router ---------------------------------------------------------------
STEPS = {
    "gate": step_gate, "landing": step_landing, "live": step_live,
    "demographics": step_demographics, "done": step_done,
}


def main():
    st.set_page_config(page_title="Politics and the country", page_icon="💬")
    _init()
    # Internal panel: dev only, never shown to participants. Add ?debug=1.
    if st.session_state.authed and st.query_params.get("debug") == "1":
        sidebar()
    STEPS[st.session_state.step]()


main()
