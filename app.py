"""Worker-wave interview app — voice only.

Single path: passcode gate -> consent -> pre-interview questions -> live voice
interview (ElevenLabs agent, Claude behind it) -> demographics -> thank you.

The firms and corporate waves, the wave menu, the text arm, the
record-transcribe-play voice arm and the personalised snapshot were removed for
the Prolific pilot; see git history to recover any of them.

Run locally:  streamlit run app.py
"""
import uuid
from datetime import datetime, timezone

import streamlit as st

import config
import live_voice
import storage
from clients import elevenlabs_agent_id, passcode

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
            "instrument": config.WAVE["prompt_version"],
            "app_version": APP_VERSION,
            "mcq": ss.get("mcq", {}),
            "demographics": ss.get("demographics", {}),
        }, ts)
    except Exception as exc:
        print(f"SAVE FAILED {ss.get('session_id')} {event}: {exc}", flush=True)


# --- steps ----------------------------------------------------------------
def step_gate():
    st.title("💬 " + config.WAVE["page_title"].split(" — ")[0])
    pc = passcode()
    if not pc:
        # No passcode configured: fine locally, wrong in the field.
        st.session_state.authed = True
        goto("landing"); st.rerun()
    st.write("Please enter the passcode from the study page.")
    with st.form("passcode_form"):
        entered = st.text_input("Passcode", type="password")
        submitted = st.form_submit_button("Enter", type="primary")
    if submitted:
        if entered == pc:
            st.session_state.authed = True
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


def step_live():
    """Real-time interruptible voice conversation via ElevenLabs, Claude as the
    interviewer. The only interview modality: there is no typing fallback, so a
    participant whose microphone fails has to return the study on Prolific."""
    agent_id = elevenlabs_agent_id()
    if not agent_id:
        st.error("The interview isn't available right now. Please return the study "
                 "on Prolific so you aren't charged for the time, and accept our "
                 "apologies.")
        print("FATAL: ELEVENLABS_AGENT_ID_WORKER is not set", flush=True)
        return

    def _finish_button(key):
        if st.button("✅ I've finished the conversation", type="primary", key=key):
            # Saved here as well as on demographics submit, so a participant who
            # finishes the interview then abandons still leaves a record.
            _save("interview_finished")
            goto("demographics"); st.rerun()

    st.caption(config.WAVE["banner"])
    st.write("**Tap Start below** to begin — talk naturally, you can interrupt just "
             "like a phone call. Allow microphone access when asked. **When the "
             "interviewer says you're done, tap Finish** (it's here and below the call).")
    _finish_button("finish_top")
    live_voice.render_widget(agent_id, config.WAVE, st.session_state.mcq, None, None)
    st.warning("⬇ Said goodbye? Tap Finish below to submit your answers.")
    _finish_button("finish_bottom")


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
        d["country_of_residence"] = st.text_input(
            "Country of residence", key="d_country_res").strip()

    d["education"] = st.radio("Highest qualification you have completed",
                              config.DEMOG_EDUCATION, index=None, key="d_edu")

    d["marital_status"] = st.radio("Marital status", config.DEMOG_MARITAL,
                                   index=None, key="d_marital")
    d["children"] = st.radio("Children under 18 living in your household",
                             config.DEMOG_CHILDREN, index=None,
                             key="d_children")

    born_uk = st.radio("Were you born in the UK?", ["Yes", "No"], index=None,
                       key="d_born_uk")
    d["born_uk"] = born_uk
    d["country_of_birth"] = "United Kingdom" if born_uk == "Yes" else ""
    if born_uk == "No":
        d["country_of_birth"] = st.text_input("Country of birth",
                                              key="d_country_birth").strip()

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
            ("whether you were born in the UK", born_uk),
        ] if not val]
        if in_uk == "Yes" and not config.POSTCODE_OUTWARD.match(d["postcode_outward"]):
            missing.append("the first part of your postcode")
        if in_uk == "No" and not d["country_of_residence"]:
            missing.append("country of residence")
        if born_uk == "No" and not d["country_of_birth"]:
            missing.append("country of birth")
        if missing:
            st.error("Please answer: " + ", ".join(missing))
            return
        ss.demographics = d
        _save("demographics_submitted")
        goto("done"); st.rerun()


def step_done():
    st.title("Thank you 🙏")
    st.write("That's everything — thank you for taking part.")
    # TODO: return-to-Prolific button. Without it, submissions record as NOCODE.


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
