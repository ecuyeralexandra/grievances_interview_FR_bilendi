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
import re
import uuid
from datetime import datetime, timezone

import streamlit as st

import config
import interview
import snapshot as snap
import storage
from clients import elevenlabs_agent_id, wave_passcode

APP_VERSION = "v0.2"


# --- wave-specific consent text -------------------------------------------
def build_consent(wave):
    p = wave.get("partner")
    if wave["snapshot_kind"] == "firm":
        return f"""
Thanks for taking part — and thanks to {p} for the introduction. This is a short
(about ten-minute) spoken conversation with an AI interviewer, to help us understand
how AI is, or isn't, changing how your business works. There are no right answers.
**Complete the conversation for a chance to see a short personalised snapshot of how
your firm's AI use compares with similar firms.** Before you start:

- We'll delete the audio recording as soon as we've checked it against the
  transcript — at the latest by April 2027. After that, only the **anonymised**
  transcript is kept.
- Your responses are confidential to the research team, and this conversation is
  powered by third-party AI technology — used only to run the interview itself.
- We may quote in the published report, and the anonymised transcript may also be
  shared with {p} for their own research — but nothing will identify you or your firm.
- No pressure to answer anything; you can stop any time.
"""
    if wave["snapshot_kind"] == "worker":
        return """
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
    # corporate
    return f"""
Thanks for taking part — and thanks to {p} for inviting you. This is a short spoken
conversation with an AI interviewer, to help us understand how AI is, or isn't,
changing your work. There are no right answers. Before you start:

- We'll delete the audio recording as soon as we've checked it against the
  transcript — at the latest by April 2027. After that, only the **anonymised**
  transcript is kept, seen by the research team alone.
- Your responses are confidential to the research team and never attributed to
  you — nothing goes to your manager or anyone at {p} individually, only an
  aggregated, anonymised summary. This conversation is powered by third-party AI
  technology — used only to run the interview itself.
- We may quote in the published report, but nothing will identify you or your
  employer.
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
        ss.session_id = uuid.uuid4().hex[:12]
        ss.prolific_pid = st.query_params.get("PROLIFIC_PID", "")
        ss.authed = False
        ss.mcq = {}
        ss.history = []
        ss.status = "continue"
        ss.module = None
        ss.track = None


def goto(step):
    st.session_state.step = step


# UK outward code only (e.g. SW1A, M1) — never the full postcode.
POSTCODE_OUTWARD = re.compile(r"^[A-Z]{1,2}[0-9][A-Z0-9]?$")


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
            "wave": ss.get("wave_key"),
            "modality": ss.get("modality"),
            "mcq": ss.get("mcq", {}),
            "demographics": ss.get("demographics", {}),
            "history": ss.get("history", []),
        }, ts)
    except Exception as exc:
        print(f"SAVE FAILED {ss.get('session_id')} {event}: {exc}", flush=True)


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
    if wave.get("has_demographics"):
        return "demographics"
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
    st.caption(f"Version: {wave['label']} · {APP_VERSION}")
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

    def _finish_button(key):
        if st.button("✅ I've finished the conversation", type="primary", key=key):
            # Live arm has no locally-captured transcript, so skip the snapshot.
            # Saved here as well as on demographics submit, so a participant who
            # finishes the interview then abandons still leaves a record.
            _save("interview_finished")
            goto(next_after_interview(wave)); st.rerun()

    st.caption(wave["banner"])
    st.write("**Tap Start below** to begin — talk naturally, you can interrupt just "
             "like a phone call. Allow microphone access when asked. **When the "
             "interviewer says you're done, tap Finish** (it's here and below the call).")
    _finish_button("finish_top")
    import live_voice
    live_voice.render_widget(elevenlabs_agent_id(ss.wave_key), wave, ss.mcq, ss.module, ss.track)
    st.warning("⬇ Said goodbye? Tap Finish below to submit your answers.")
    _finish_button("finish_bottom")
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
    if _wave().get("has_demographics"):
        dest = "demographics"
    else:
        dest = "snapshot" if (_wave()["has_snapshot"]
                              and ss.modality != "live_voice") else "done"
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


def step_demographics():
    """Post-interview background questions (worker wave). Plain widgets rather
    than st.form so conditional follow-ups appear as soon as an option is
    picked. No 'prefer not to say' options; household income is the one item
    left unvalidated, so it can be skipped without an explicit opt-out label."""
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
        st.caption("Just the first half. It lets us link to published area "
                   "statistics and cannot identify you.")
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
        if in_uk == "Yes" and not POSTCODE_OUTWARD.match(d["postcode_outward"]):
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
        st.caption(f"Build: {APP_VERSION}")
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
    "company": step_company, "demographics": step_demographics,
    "snapshot": step_snapshot, "done": step_done,
}


def main():
    st.set_page_config(page_title="AI interview — prototype", page_icon="💬")
    _init()
    if st.session_state.authed:
        sidebar()
    STEPS[st.session_state.step]()


main()
