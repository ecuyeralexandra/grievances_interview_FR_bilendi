"""Worker-wave interview app — voice only.

Single path: passcode gate -> consent -> pre-interview questions -> live voice
interview (ElevenLabs agent, Claude behind it) -> demographics -> thank you.

The firms and corporate waves, the wave menu, the text arm, the
record-transcribe-play voice arm and the personalised snapshot were removed for
the Prolific pilot; see git history to recover any of them.

Run locally:  streamlit run app.py
"""
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import streamlit as st

import config
import live_voice
import storage
import verify
from clients import (completion_url, elevenlabs_agent_id, elevenlabs_api_key,
                     passcode, test_token)

APP_VERSION = "v0.3-pilot"


# --- consent --------------------------------------------------------------
# UNRESOLVED: the third-party AI provider is not named, and the audio-retention
# claim below has not been checked against the ElevenLabs workspace retention
# setting. The agent also restates all of this aloud, so the two must be fixed
# together. Do not field until both are settled (open issue 3).
CONSENT = """
Thanks for taking part. This is a short spoken conversation with an AI interviewer,
to help us understand how AI is, or isn't, showing up in your work. There are no
right answers — we're interested in your actual experience. Before you start:

- We'll delete the audio recording as soon as we've checked it against the
  transcript — at the latest by April 2027. After that, only the **anonymised**
  transcript is kept, seen by the research team alone.
- Your responses are confidential to the research team, not shared with your
  employer, and this conversation is powered by third-party AI technology — used
  only to run the interview itself. We may quote in the published report, but
  nothing will identify you or your employer.
- No pressure to answer anything; you can stop any time.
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
        # ?test=<TEST_TOKEN> unlocks shortcuts past the interview and the forms.
        # Token-gated rather than a bare ?test=1 so a guessed URL cannot be used
        # to skip the interview and still collect the completion code.
        tok = test_token()
        ss.test_mode = bool(tok) and st.query_params.get("test", "") == tok
        # Unix time the session began: bounds the conversation search so we
        # cannot match someone else's earlier interview.
        ss.started_unix = int(time.time())
        ss.verified = None
        ss.verify_detail = ""
        ss.verify_attempts = 0
        ss.authed = False
        ss.mcq = {}
        ss.demographics = {}


def goto(step):
    st.session_state.step = step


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
            # Test sessions MUST be excludable from analysis.
            "test_mode": ss.get("test_mode", False),
            "instrument": config.WAVE["prompt_version"],
            "app_version": APP_VERSION,
            "mcq": ss.get("mcq", {}),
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
    st.title("💬 " + config.WAVE["page_title"].split(" — ")[0])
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
        goto("mcq"); st.rerun()


def step_mcq():
    st.title("A few quick questions before we start")
    st.caption("These take a few taps and mean the conversation can go straight to the "
               "interesting part.")
    answers = {}
    with st.form("mcq_form"):
        for key, label, options, kind in config.WAVE["mcq"]:
            if kind == "radio":
                answers[key] = st.radio(label, options, index=None)
            elif kind == "multiselect":
                answers[key] = st.multiselect(label, options)
            else:  # text
                answers[key] = st.text_input(label)
        submitted = st.form_submit_button("Continue", type="primary")
    if submitted:
        missing = [lbl for (k, lbl, o, kind) in config.WAVE["mcq"]
                   if kind in ("radio", "text") and not answers.get(k)]
        if missing:
            st.error("Please answer: " + ", ".join(missing)); return
        st.session_state.mcq = answers
        _save("mcq_submitted")
        goto("live"); st.rerun()

    def _fill():
        st.session_state.mcq = dict(config.TEST_MCQ)
        _save("mcq_submitted_test")
        goto("live"); st.rerun()

    _test_panel("Fill with test answers", _fill)


def _finish_gate():
    """Let the participant move on only once ElevenLabs confirms an interview of
    plausible length. Deliberately NOT a hard gate: after three failed checks they
    can continue anyway with verified=False recorded. A mic failure or a
    slow-finalising conversation must not leave someone unable to submit."""
    ss = st.session_state
    api_key = elevenlabs_api_key()

    def _advance():
        _save("interview_finished")
        goto("demographics")
        st.rerun()

    if not api_key:
        # No key configured: cannot verify, so do not pretend to.
        print("WARNING: ELEVENLABS_API_KEY unset, interviews unverified",
              flush=True)
        st.warning("Said goodbye? Tap Finish to submit your answers.")
        if st.button("✅ I've finished the conversation", type="primary"):
            _advance()
        return

    st.warning("Once the interviewer has said goodbye, tap below.")
    if st.button("✅ I've finished the conversation", type="primary"):
        ss.verify_attempts += 1
        with st.spinner("Checking your interview..."):
            result, detail = verify.find_interview(
                api_key, elevenlabs_agent_id(), ss.get("prolific_pid", ""),
                ss.get("started_unix", 0))
        if result == "complete":
            ss.verified = True
            ss.verify_detail = "complete"
            ss.conversation_id = detail.get("conversation_id", "")
            ss.interview_seconds = verify._duration(detail)
            _advance()
        elif result == "too_short":
            ss.conversation_id = detail.get("conversation_id", "")
            ss.interview_seconds = verify._duration(detail)
            ss.verify_detail = f"too_short:{ss.interview_seconds}s"
            st.error("It looks like the conversation ended early. If the "
                     "interviewer hasn't finished with you yet, carry on above "
                     "and tap Finish once they've said goodbye.")
        elif result == "not_found":
            ss.verify_detail = "not_found"
            st.info("We can't see a completed interview yet. If you've just said "
                    "goodbye, give it a few seconds and tap again.")
        else:
            ss.verify_detail = f"error:{detail}"
            print(f"VERIFY ERROR {ss.get('session_id')}: {detail}", flush=True)
            st.info("We couldn't check just now. Tap again in a moment.")

    if ss.get("verify_attempts", 0) >= 3 and not ss.get("verified"):
        st.divider()
        st.caption("Still stuck? Carry on and we'll sort it out at our end. "
                   "You won't be penalised.")
        if st.button("Continue anyway"):
            ss.verified = False
            _advance()


def _test_panel(label, action):
    """Shortcut past a step, shown only with ?test=<TEST_TOKEN>. Every session
    that uses one is flagged test_mode so it can be excluded from analysis."""
    if not st.session_state.get("test_mode"):
        return
    st.divider()
    st.caption("TEST MODE")
    if st.button(label):
        action()


def step_live():
    """Real-time interruptible voice conversation via ElevenLabs, Claude as the
    interviewer. The only interview modality: there is no typing fallback, so a
    participant whose microphone fails has to return the study on Prolific."""
    ss = st.session_state
    agent_id = elevenlabs_agent_id()
    if not agent_id:
        st.error("Sorry, the interview isn't available right now. This is a fault "
                 "at our end, not anything you did. Please return the study on "
                 "Prolific rather than leaving it open, and do message us there "
                 "if you'd like.")
        print("FATAL: ELEVENLABS_AGENT_ID_WORKER is not set", flush=True)
        return

    st.caption(config.WAVE["banner"])
    st.write("**Tap Start below** to begin. Talk naturally, and you can interrupt "
             "just like a phone call. Allow microphone access when asked. "
             "**When the interviewer says you're done, tap Finish** underneath.")
    live_voice.render_widget(agent_id, config.WAVE, ss.mcq,
                             ss.get("prolific_pid", ""))
    _finish_gate()

    def _skip():
        ss.verified = False
        ss.verify_detail = "skipped_test_mode"
        _save("interview_skipped_test")
        goto("demographics"); st.rerun()

    _test_panel("Skip the interview", _skip)


def step_demographics():
    """Post-interview background questions. Plain widgets rather than st.form so
    conditional follow-ups appear as soon as an option is picked. No 'prefer not
    to say' options; household income is the one item left unvalidated, so it can
    be skipped without an explicit opt-out label."""
    ss = st.session_state
    st.title("Last few questions")
    st.caption("Some background questions for the research, then you're done.")

    d = {}
    d["year_of_birth"] = st.selectbox("Year of birth", config.DEMOG_YEARS,
                                      index=None, key="d_yob")
    d["gender"] = st.radio("Gender", config.DEMOG_GENDER, index=None,
                           key="d_gender")

    in_uk = st.radio("Do you live in the UK?", ["Yes", "No"], index=None,
                     key="d_in_uk")
    d["in_uk"] = in_uk
    d["postcode_outward"] = ""
    d["country_of_residence"] = "United Kingdom" if in_uk == "Yes" else ""
    if in_uk == "Yes":
        d["postcode_outward"] = st.text_input(
            "The first part of your postcode only, for example SW1A or M1",
            max_chars=4, key="d_pc").strip().upper()
    elif in_uk == "No":
        d["country_of_residence"] = st.selectbox(
            "Country of residence", config.COUNTRIES, index=None,
            key="d_country_res") or ""
    d["country_of_residence_iso"] = config.country_code(d["country_of_residence"])

    d["education"] = st.radio("Highest qualification you have completed",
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
    d["born_uk"] = ("Yes" if d["country_of_birth"] == "United Kingdom"
                    else ("No" if d["country_of_birth"] else None))

    d["household_income"] = st.radio(
        "Total household income last year, before tax",
        config.DEMOG_INCOME, index=None, key="d_income")
    st.caption("Everyone in your household added together. Leave blank if "
               "you'd rather not answer.")

    if st.button("Submit", type="primary"):
        missing = [lbl for lbl, val in [
            ("year of birth", d["year_of_birth"]),
            ("gender", d["gender"]),
            ("whether you live in the UK", in_uk),
            ("your highest qualification", d["education"]),
            ("marital status", d["marital_status"]),
            ("children", d["children"]),
            ("country of birth", d["country_of_birth"]),
        ] if not val]
        if in_uk == "Yes" and not config.POSTCODE_OUTWARD.match(d["postcode_outward"]):
            missing.append("the first part of your postcode")
        if in_uk == "No" and not d["country_of_residence"]:
            missing.append("country of residence")
        if missing:
            st.error("Please answer: " + ", ".join(missing))
            return
        ss.demographics = d
        _save("demographics_submitted")
        goto("done"); st.rerun()

    def _fill():
        ss.demographics = dict(config.TEST_DEMOGRAPHICS)
        _save("demographics_submitted_test")
        goto("done"); st.rerun()

    _test_panel("Fill with test answers", _fill)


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
    "gate": step_gate, "landing": step_landing, "mcq": step_mcq, "live": step_live,
    "demographics": step_demographics, "done": step_done,
}


def main():
    st.set_page_config(page_title="AI & your work", page_icon="💬")
    _init()
    # Internal panel: dev only, never shown to participants. Add ?debug=1.
    if st.session_state.authed and st.query_params.get("debug") == "1":
        sidebar()
    STEPS[st.session_state.step]()


main()
