"""CAS prototype — BCC firms wave. Streamlit front-end.

Full member journey: passcode gate -> landing/consent -> pre-interview MCQs ->
choose modality -> AI interview (text or voice) -> optional company number ->
personalised snapshot. One shared engine (interview.py); text uses Claude Opus
4.8, voice uses OpenAI gpt-4o-audio-preview.

Run locally:  streamlit run app.py
"""
import hashlib
import random
from datetime import datetime, timezone

import streamlit as st

import config
import interview
import snapshot as snap
import storage
from clients import app_passcode

st.set_page_config(page_title="AI & your business — a short conversation",
                   page_icon="💬")

BANNER = ("🔧 **Prototype / illustrative only.** This is a working demo of the AI "
          "interview technology for the Resolution Foundation–LSE study, shared "
          "with the British Chambers of Commerce. Please don't enter real "
          "confidential information — treat it as a role-play.")

CONSENT = f"""
Thanks for taking part — and thanks to {config.PARTNER} for the introduction.
This is a short (about ten-minute) spoken conversation with an AI interviewer
about how AI is, or isn't, changing how your business works. There are no right
answers. **Complete the conversation and we'll show you a short personalised
snapshot of how your firm's AI use compares with similar firms** — our thank-you
for taking part. Before you start:

- It's a spoken conversation. The audio is kept securely for up to **[N] weeks**
  so we can check the transcript is accurate, and is then deleted; after that only
  the **anonymised** transcript is kept, with your name, your firm and any
  identifying details removed.
- It feeds into a published research report. We may quote, but everything is
  anonymised — **your firm is not identified in any public output**.
- The research team analyses your responses, and the **anonymised** transcript may
  also be shared with {config.PARTNER} for their own research. Nothing that
  identifies you or your firm is shared with them.
- It's processed by a third-party AI provider purely to run this interview.
- No pressure to answer anything; you can stop any time.
- At the very end we'll ask — optionally — for a company number, only so the
  research team can link what you tell us to anonymised published business data.
"""


# --- helpers --------------------------------------------------------------
def _init():
    ss = st.session_state
    ss.setdefault("step", "gate")
    ss.setdefault("authed", False)
    ss.setdefault("mcq", {})
    ss.setdefault("history", [])
    ss.setdefault("status", "continue")
    ss.setdefault("session_id", None)


def goto(step):
    st.session_state.step = step


def restart():
    keep = st.session_state.authed
    st.session_state.clear()
    st.session_state.authed = keep
    st.session_state.step = "landing" if keep else "gate"


# --- steps ----------------------------------------------------------------
def step_gate():
    st.title("💬 AI & your business")
    pc = app_passcode()
    if not pc:
        st.session_state.authed = True
        goto("landing")
        st.rerun()
    st.write("Please enter the access passcode you were given.")
    entered = st.text_input("Passcode", type="password")
    if st.button("Enter"):
        if entered == pc:
            st.session_state.authed = True
            goto("landing")
            st.rerun()
        else:
            st.error("Incorrect passcode.")


def step_landing():
    st.title("💬 AI & your business — a short conversation")
    st.info(BANNER)
    st.markdown(CONSENT)
    st.caption("By clicking Start, you confirm you're happy to take part on this basis.")
    if st.button("Start", type="primary"):
        goto("mcq")
        st.rerun()


def step_mcq():
    st.title("A few quick questions before we start")
    st.caption("These take a few taps and mean the conversation can go straight to "
               "the interesting part.")
    answers = {}
    with st.form("mcq_form"):
        for key, label, options, kind in config.MCQ_FIELDS:
            if kind == "radio":
                answers[key] = st.radio(label, options, index=None)
            else:
                answers[key] = st.multiselect(label, options)
        submitted = st.form_submit_button("Continue", type="primary")
    if submitted:
        missing = [lbl for (k, lbl, o, kind) in config.MCQ_FIELDS
                   if kind == "radio" and not answers.get(k)]
        if missing:
            st.error("Please answer: " + ", ".join(missing))
            return
        st.session_state.mcq = answers
        st.session_state.module = random.choice(config.MODULE_LETTERS)
        goto("modality")
        st.rerun()


def step_modality():
    st.title("How would you like to talk to the interviewer?")
    st.write("The real study uses **voice** — a spoken conversation. You can also "
             "try it in **text** if you'd rather type or you're somewhere noisy.")
    c1, c2 = st.columns(2)
    if c1.button("🎙️ Voice conversation", use_container_width=True):
        _start_interview("voice")
    if c2.button("⌨️ Text conversation", use_container_width=True):
        _start_interview("text")


def _start_interview(modality):
    ss = st.session_state
    ss.modality = modality
    ss.system_prompt = interview.build_prompt(ss.mcq, ss.module)
    ss.history = []
    ss.status = "continue"
    ss.last_audio = None
    goto("interview")
    st.rerun()


def _generate_opening():
    ss = st.session_state
    with st.spinner("Connecting you to the interviewer…"):
        if ss.modality == "text":
            text, status = interview.next_interviewer_turn(ss.system_prompt, ss.history)
            ss.history.append({"role": "interviewer", "text": text})
            ss.status = status
        else:
            import voice
            text, status, audio = voice.opening_turn(ss.system_prompt, ss.history)
            ss.history.append({"role": "interviewer", "text": text})
            ss.last_audio = audio
            ss.status = status
    st.rerun()


def _respondent_text(text):
    ss = st.session_state
    ss.history.append({"role": "respondent", "text": text})
    with st.spinner("…"):
        reply, status = interview.next_interviewer_turn(ss.system_prompt, ss.history)
    ss.history.append({"role": "interviewer", "text": reply})
    ss.status = status
    st.rerun()


def _respondent_audio(wav):
    ss = st.session_state
    import voice
    with st.spinner("Listening…"):
        user_text, reply, status, audio = voice.respond_turn(
            ss.system_prompt, ss.history, wav)
    ss.history.append({"role": "respondent", "text": user_text})
    ss.history.append({"role": "interviewer", "text": reply})
    ss.last_audio = audio
    ss.status = status
    st.rerun()


def step_interview():
    ss = st.session_state
    st.info(BANNER)
    if not ss.history:
        _generate_opening()
        return

    for turn in ss.history:
        role = "assistant" if turn["role"] == "interviewer" else "user"
        with st.chat_message(role):
            st.write(turn["text"])

    if ss.modality == "voice" and ss.get("last_audio"):
        st.audio(ss.last_audio, format="audio/mp3", autoplay=True)

    if ss.status == "harm":
        st.error("Thank you — we'll stop here. If anything raised is affecting you, "
                 "support is available (e.g. Samaritans, 116 123).")
        st.button("Close", on_click=lambda: goto("done"))
        return

    if ss.status == "complete":
        st.success("That's the end of the interview — thank you.")
        if st.button("Continue", type="primary"):
            goto("company")
            st.rerun()
        return

    if ss.modality == "text":
        prompt = st.chat_input("Your answer")
        if prompt:
            _respondent_text(prompt)
    else:
        rec_key = f"rec_{len(ss.history)}"  # fresh recorder each turn
        audio_val = st.audio_input(
            "Tap the microphone to record your answer, then tap it again to stop",
            key=rec_key)
        if audio_val is not None:
            wav = audio_val.getvalue()
            h = hashlib.sha256(wav).hexdigest()
            if h != ss.get("processed_audio_hash"):
                ss.processed_audio_hash = h
                _respondent_audio(wav)
        fb = st.text_input("…or type your answer instead", key="voice_fallback")
        if fb and fb != ss.get("last_fallback"):
            ss.last_fallback = fb
            _respondent_text(fb)


def step_company():
    st.title("One optional last question")
    st.write("To help us link what you've told us to anonymised, published business "
             "data — never to identify you publicly — would you share your company's "
             "Companies House registration number (the eight-character company "
             "number)? Entirely optional.")
    num = st.text_input("Company number (optional)")
    st.caption("Don't have it to hand? The registered company name and postcode work "
               "just as well. (This is a prototype — no need to enter anything real.)")
    c1, c2 = st.columns(2)
    if c1.button("Submit", type="primary"):
        st.session_state.company_number = num
        goto("snapshot")
        st.rerun()
    if c2.button("Skip"):
        st.session_state.company_number = ""
        goto("snapshot")
        st.rerun()


def step_snapshot():
    ss = st.session_state
    if "snapshot_md" not in ss:
        with st.spinner("Preparing your personalised snapshot…"):
            extracted = snap.extract(ss.history)
            ss.extracted = extracted
            ss.snapshot_md = snap.build_snapshot(ss.mcq, extracted)
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            try:
                storage.save_session({
                    "id": ss.get("session_id"),
                    "modality": ss.modality,
                    "module": ss.module,
                    "mcq": ss.mcq,
                    "company_number": ss.get("company_number", ""),
                    "history": ss.history,
                    "extracted": extracted,
                    "snapshot": ss.snapshot_md,
                }, ts)
            except Exception:
                pass  # persistence is best-effort in the prototype
    st.markdown(ss.snapshot_md)
    st.divider()
    if st.button("Finish"):
        goto("done")
        st.rerun()


def step_done():
    st.title("Thank you 🙏")
    st.write("That's everything — thanks for trying the prototype.")
    st.button("Start again", on_click=restart)


# --- sidebar --------------------------------------------------------------
def sidebar():
    with st.sidebar:
        st.subheader("Prototype info")
        st.caption(f"Instrument: {config.PROMPT_VERSION}")
        ss = st.session_state
        if ss.get("modality"):
            st.caption(f"Modality: {ss.modality}")
        if ss.get("module"):
            st.caption(f"Assigned module: {ss.module} — "
                       f"{config.MODULE_NAMES[ss.module]}")
        st.divider()
        st.button("↺ Restart", on_click=restart)


# --- router ---------------------------------------------------------------
STEPS = {
    "gate": step_gate, "landing": step_landing, "mcq": step_mcq,
    "modality": step_modality, "interview": step_interview,
    "company": step_company, "snapshot": step_snapshot, "done": step_done,
}


def main():
    _init()
    if st.session_state.authed:
        sidebar()
    STEPS[st.session_state.step]()


main()
