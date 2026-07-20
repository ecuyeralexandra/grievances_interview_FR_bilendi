"""CAS prototype — wave-aware Streamlit front-end.

One deployment serves three interview waves via a ?wave= query parameter:
  (default / ?wave=firms)  cross-section of firms (business-membership partners)
  ?wave=worker             cross-section of workers (Prolific / RF testing)
  ?wave=corporate          corporate partner all-levels, Track A/B

Interviewer: Claude Sonnet 5. Voice arms: (1) record→OpenAI transcribe→Claude→
ElevenLabs TTS (slow, cheap, always on); (2) live-voice beta — ElevenLabs Agents
streaming with Claude, shown only when ELEVENLABS_AGENT_ID is set.
Run locally:  streamlit run app.py   (add ?wave=worker etc. to the URL)
"""
import hashlib
import random
from datetime import datetime, timezone

import streamlit as st

import config
import interview
import snapshot as snap
import storage
from clients import elevenlabs_agent_id, wave_passcode


# --- wave-specific consent text -------------------------------------------
def build_consent(wave):
    p = wave.get("partner")
    if wave["snapshot_kind"] == "firm":
        return f"""
Thanks for taking part — and thanks to {p} for the introduction. We're trying
something new here — a short (about ten-minute) spoken conversation with an AI
interviewer, to help us understand how AI is, or isn't, changing how your business
works. There are no right answers. **Complete the conversation and we'll show you a
short personalised snapshot of how your firm's AI use compares with similar firms.**
Before you start:

- It's a spoken conversation. The audio is kept securely for up to **[N] weeks** so
  we can check the transcript, then deleted; after that only the **anonymised**
  transcript is kept, with your name, firm and any identifying details removed.
- It feeds a published research report. We may quote, but everything is anonymised —
  **your firm is not identified in any public output**.
- The anonymised transcript may also be shared with {p} for their own research.
- It's processed by a third-party AI provider purely to run this interview.
- No pressure to answer anything; you can stop any time.
- At the very end we'll ask — optionally — for a company number, only so the research
  team can link what you tell us to anonymised published business data.
"""
    if wave["snapshot_kind"] == "worker":
        return """
Thanks for taking part. We're trying something new here — a short spoken conversation
with an AI interviewer, to help us understand how AI is, or isn't, showing up in your
work. There are no right answers — we're interested in your actual experience.
**Complete the conversation and we'll show you a short snapshot of how your AI use
compares with workers in similar roles.** Before you start:

- It's a spoken conversation. The audio is kept securely for up to **[N] weeks** so
  we can check the transcript, then deleted; after that only the **anonymised**
  transcript is kept, seen by the research team alone.
- It feeds a published research report. We may quote, but everything is anonymised —
  **nothing identifies you or your employer**.
- **Your responses are confidential to the research team and are not shared with your
  employer.**
- It's processed by a third-party AI provider purely to run this interview.
- No pressure to answer anything; you can stop any time.
"""
    # corporate
    return f"""
Thanks for taking part — and thanks to {p} for inviting you. We're trying something
new here — a short spoken conversation with an AI interviewer, to help us understand
how AI is, or isn't, changing your work. There are no right answers. Before you
start, a few things about how your answers are protected:

- **Your answers are confidential to the research team and are never attributed to
  you.** {p} does **not** see your individual answers or transcript — only an
  **aggregated, anonymised summary** of what people across the workforce say, with
  nothing that could identify you.
- **Nothing you say goes to your manager, or to anyone in {p} on an individual basis.**
- It's a spoken conversation. The audio is kept securely for up to **[N] weeks** so we
  can check the transcript, then deleted; after that only the **anonymised** transcript
  is kept, seen by the research team alone.
- The interview is run by an AI interviewer, and what you say is sent to a third-party
  AI provider purely to run it.
- No pressure to answer anything; you can stop any time.
"""


# --- helpers --------------------------------------------------------------
def _wave():
    return config.WAVES[st.session_state.wave_key]


def _init():
    ss = st.session_state
    if "step" not in ss:
        qp = config.get_wave_param(st.query_params)   # valid wave or None
        ss.wave_key = qp
        ss.step = "gate" if qp else "menu"
        ss.authed = False
        ss.mcq = {}
        ss.history = []
        ss.status = "continue"
        ss.module = None
        ss.track = None


def goto(step):
    st.session_state.step = step


def restart():
    """Back to the version menu (re-enters a passcode for the next choice)."""
    st.session_state.clear()
    st.session_state.step = "menu"
    st.session_state.wave_key = None
    st.session_state.authed = False


def module_name(wave, key):
    if not key:
        return None
    if key in wave.get("modules", {}):
        return wave["modules"][key]
    for _track, mods in wave.get("track_modules", {}).items():
        if key in mods:
            return mods[key]
    return key


def next_after_interview(wave):
    if wave["company_capture"]:
        return "company"
    return "snapshot" if wave["has_snapshot"] else "done"


def live_available(wave, wave_key):
    """True when this wave both intends to use live voice (wave['has_live']) AND has
    its own agent configured. Per-wave agent id, so no wave runs another's interview."""
    return bool(wave.get("has_live")) and bool(elevenlabs_agent_id(wave_key))


# --- steps ----------------------------------------------------------------
def step_menu():
    st.title("💬 AI interview — prototype")
    st.write("A working demo of the AI interview technology for the Resolution "
             "Foundation–LSE study. **Choose the version you have a passcode for:**")
    for key, wave in config.WAVES.items():
        if st.button(wave["label"], use_container_width=True, key=f"menu_{key}"):
            st.session_state.wave_key = key
            goto("gate"); st.rerun()


def step_gate():
    wave = _wave()
    st.title("💬 " + wave["page_title"].split(" — ")[0])
    st.caption(f"Version: {wave['label']}")
    pc = wave_passcode(st.session_state.wave_key)
    if not pc:
        st.session_state.authed = True
        goto("landing"); st.rerun()
    st.write("Please enter the passcode for this version.")
    with st.form("passcode_form"):
        entered = st.text_input("Passcode", type="password")
        submitted = st.form_submit_button("Enter", type="primary")
    if submitted:
        if entered == pc:
            st.session_state.authed = True
            goto("landing"); st.rerun()
        else:
            st.error("Incorrect passcode for this version.")
    if st.button("← Back to menu"):
        restart(); st.rerun()


def step_landing():
    wave = _wave()
    st.title("💬 " + wave["page_title"])
    st.info(wave["banner"])
    st.markdown(build_consent(wave))
    st.caption("By clicking Start, you confirm you're happy to take part on this basis.")
    if st.button("Start", type="primary"):
        goto("mcq"); st.rerun()


def step_mcq():
    wave = _wave()
    st.title("A few quick questions before we start")
    st.caption("These take a few taps and mean the conversation can go straight to the "
               "interesting part.")
    answers = {}
    with st.form("mcq_form"):
        for key, label, options, kind in wave["mcq"]:
            if kind == "radio":
                answers[key] = st.radio(label, options, index=None)
            elif kind == "multiselect":
                answers[key] = st.multiselect(label, options)
            else:  # text
                answers[key] = st.text_input(label)
        submitted = st.form_submit_button("Continue", type="primary")
    if submitted:
        missing = [lbl for (k, lbl, o, kind) in wave["mcq"]
                   if kind in ("radio", "text") and not answers.get(k)]
        if missing:
            st.error("Please answer: " + ", ".join(missing)); return
        st.session_state.mcq = answers
        # route/track + module assignment
        track = None
        if wave.get("route_flag"):
            track = wave["route_flag"].get(answers.get("route_flag"))
        st.session_state.track = track
        st.session_state.module = _assign_module(wave, track)
        # Default to the fast spoken (live) arm where a live agent exists; the live
        # screen offers a way to switch to text.
        if live_available(wave, st.session_state.wave_key):
            _start_interview("live_voice")
        else:
            goto("modality"); st.rerun()


def _assign_module(wave, track):
    if wave.get("modules"):
        return random.choice(list(wave["modules"]))
    if wave.get("track_modules"):
        if track == "Both":
            pool = list(wave["track_modules"]["A"]) + list(wave["track_modules"]["B"])
        else:
            pool = list(wave["track_modules"].get(track, {}))
        return random.choice(pool) if pool else None
    return None


def step_modality():
    st.title("How would you like to talk to the interviewer?")
    st.write("The study is a **spoken** conversation. You can also do it in **text** if "
             "you'd rather type or you're somewhere noisy.")
    # Live voice is the default (see step_mcq); this screen is the "switch how you
    # talk" fallback. The slow record-transcribe-play voice arm is retired — we only
    # offer the fast live arm (where a matching agent exists) and text.
    wave = _wave()
    if live_available(wave, st.session_state.wave_key):
        c1, c2 = st.columns(2)
        if c1.button("⚡ Live voice", use_container_width=True):
            _start_interview("live_voice")
        if c2.button("⌨️ Text conversation", use_container_width=True):
            _start_interview("text")
    elif st.button("⌨️ Text conversation", use_container_width=True):
        _start_interview("text")


def _start_interview(modality):
    ss = st.session_state
    ss.modality = modality
    ss.history = []
    ss.status = "continue"
    ss.last_audio = None
    if modality == "live_voice":
        # The ElevenLabs agent carries its own system prompt; we only pass context
        # (already in session_state) as dynamic variables in step_live.
        goto("live"); st.rerun(); return
    ss.system_prompt = interview.build_prompt(_wave(), ss.mcq, ss.module, ss.track)
    goto("interview"); st.rerun()


def _generate_opening():
    ss = st.session_state
    with st.spinner("Connecting you to the interviewer…"):
        if ss.modality == "text":
            text, status = interview.next_interviewer_turn(ss.system_prompt, ss.history)
        else:
            import voice
            text, status, audio = voice.opening_turn(ss.system_prompt, ss.history)
            ss.last_audio = audio
        ss.history.append({"role": "interviewer", "text": text})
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
        user_text, reply, status, audio = voice.respond_turn(ss.system_prompt, ss.history, wav)
    ss.history.append({"role": "respondent", "text": user_text})
    ss.history.append({"role": "interviewer", "text": reply})
    ss.last_audio = audio
    ss.status = status
    st.rerun()


def step_interview():
    ss = st.session_state
    st.info(_wave()["banner"])
    if not ss.history:
        _generate_opening(); return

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
            goto(next_after_interview(_wave())); st.rerun()
        return

    if ss.modality == "text":
        prompt = st.chat_input("Your answer")
        if prompt:
            _respondent_text(prompt)
        if st.button("Finish interview"):
            goto(next_after_interview(_wave())); st.rerun()
    else:
        rec_key = f"rec_{len(ss.history)}"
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


def step_live():
    """Live-voice arm — real-time interruptible conversation via ElevenLabs, with
    Claude as the interviewer. This is the DEFAULT modality where a live agent
    exists; the other arms remain reachable via 'switch how you talk'."""
    ss = st.session_state
    wave = _wave()
    st.caption(wave["banner"])
    st.write("**Tap Start the interview below** for a real-time spoken conversation — "
             "you can talk over it and interrupt, just like a phone call. Allow "
             "microphone access when your browser asks. **When you're done, come back "
             "to this page and tap the finish button underneath the call.**")
    import live_voice
    live_voice.render_widget(elevenlabs_agent_id(ss.wave_key), wave, ss.mcq, ss.module, ss.track)
    st.warning("⬆ When the interviewer says you're done, tap the button below to continue.")
    if st.button("I've finished the conversation", type="primary"):
        # Live arm has no locally-captured transcript, so skip the snapshot for every
        # wave: go to the promised on-screen end question (company number) if this
        # wave has one, else straight to the thank-you.
        goto("company" if wave["company_capture"] else "done"); st.rerun()
    c1, c2 = st.columns(2)
    if c1.button("💬 Switch to typing (this restarts the interview)"):
        goto("modality"); st.rerun()
    if c2.button("↺ Back to start"):
        restart(); st.rerun()


def step_company():
    st.title("One optional last question")
    st.write("To help us link what you've told us to anonymised, published business data "
             "— never to identify you publicly — would you share your company's Companies "
             "House registration number? Entirely optional.")
    num = st.text_input("Company number (optional)")
    st.caption("Don't have it to hand? The registered name and postcode work just as well. "
               "(This is a prototype — no need to enter anything real.)")
    # The live arm has no locally-captured transcript yet, so the snapshot (which is
    # built from it) is skipped for now — go straight to the thank-you.
    ss = st.session_state
    dest = "snapshot" if (_wave()["has_snapshot"] and ss.modality != "live_voice") else "done"
    c1, c2 = st.columns(2)
    if c1.button("Submit", type="primary"):
        ss.company_number = num
        goto(dest); st.rerun()
    if c2.button("Skip"):
        ss.company_number = ""
        goto(dest); st.rerun()


def step_snapshot():
    ss = st.session_state
    wave = _wave()
    if "snapshot_md" not in ss:
        with st.spinner("Preparing your personalised snapshot…"):
            extracted = snap.extract(wave, ss.history)
            ss.extracted = extracted
            ss.snapshot_md = snap.build_snapshot(wave, ss.mcq, extracted)
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            try:
                storage.save_session({
                    "wave": ss.wave_key, "modality": ss.modality,
                    "module": ss.module, "track": ss.track, "mcq": ss.mcq,
                    "company_number": ss.get("company_number", ""),
                    "history": ss.history, "extracted": extracted,
                    "snapshot": ss.snapshot_md}, ts)
            except Exception:
                pass
    st.markdown(ss.snapshot_md)
    st.divider()
    if st.button("Finish"):
        goto("done"); st.rerun()


def step_done():
    ss = st.session_state
    st.title("Thank you 🙏")
    st.write("That's everything — thanks for trying the prototype.")
    if ss.get("modality") == "live_voice":
        st.caption("In the fast spoken version, the personalised snapshot isn't shown "
                   "yet — it's coming. Try the typing or classic-voice version to see it.")
    st.button("Start again", on_click=restart)


# --- sidebar --------------------------------------------------------------
def sidebar():
    with st.sidebar:
        wave = _wave()
        st.subheader("Prototype info")
        st.caption(f"Wave: {wave['label']}")
        st.caption(f"Instrument: {wave['prompt_version']}")
        ss = st.session_state
        if ss.get("modality"):
            st.caption(f"Modality: {ss.modality}")
        if ss.get("track"):
            st.caption(f"Track: {ss.track}")
        if ss.get("module"):
            st.caption(f"Module: {ss.module} — {module_name(wave, ss.module)}")
        st.divider()
        st.button("↺ Restart", on_click=restart)


# --- router ---------------------------------------------------------------
STEPS = {
    "menu": step_menu, "gate": step_gate, "landing": step_landing, "mcq": step_mcq,
    "modality": step_modality, "interview": step_interview, "live": step_live,
    "company": step_company, "snapshot": step_snapshot, "done": step_done,
}


def main():
    st.set_page_config(page_title="AI interview — prototype", page_icon="💬")
    _init()
    if st.session_state.authed:
        sidebar()
    STEPS[st.session_state.step]()


main()
