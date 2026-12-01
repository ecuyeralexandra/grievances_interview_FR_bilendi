
"""Grievances interview app, voice only. FRENCH version (participants see French).

Single path: passcode gate -> consent -> profile questions (non-political, with
screening and quota check) -> live voice interview (ElevenLabs agent, Claude
behind it) -> political questions -> thank you. A participant who matches a
screening rule goes from the profile page to a screen-out page, and one whose
quota is full to a quota-full page, instead.

No pre-interview question page. The parent project asked eight questions up front
and injected them into the agent as CAPTURED_VARS; this study opens the interview
cold, so nothing is captured before the respondent speaks and nothing can prime
what they say. See git history at tag base-resolution for the removed step.

Run locally:  streamlit run app.py
"""
import hashlib
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

import streamlit as st
import streamlit.components.v1 as components

import config
import live_voice
import mic_check
import quota
import storage
import verify
from clients import (completion_url, debug_conversations, elevenlabs_agent_id,
                     admin_code, elevenlabs_api_key, passcode, quotafull_url,
                     screenout_url)

# Saved in every session record. v0.3 is the first French build: it asks
# French demographics and vote recall (see config.py), and saves them under
# renamed keys. Records stamped v0.2 are the US version, v0.1 the UK version.
APP_VERSION = "v0.22-grievances-fr-bilendi-scroll-robust"
# Must equal config.CONFIG_VERSION; checked at the top of main().
CONFIG_VERSION_EXPECTED = "2026-12-02-party-none-quota"
# What app.py needs from quota.py: a quota.py from an older delivery lacks some.
QUOTA_FUNCTIONS_NEEDED = ("try_reserve", "mark_completed", "counts", "summary",
                          "recent", "reset", "progress", "ceiling",
                          "counts_relative", "load_settings", "save_settings", "refusals",
                          "effective_tolerance", "LEVELS")

# --- panel (Bilendi) --------------------------------------------------------
# The panel adds the participant's id to the study link. Names it may arrive
# under, tried in order: "m" is the name Bilendi's own redirect links use; the
# others are fallbacks (PROLIFIC_PID keeps old test links working).
PARTICIPANT_ID_PARAMS = ("m", "PROLIFIC_PID", "ID", "id", "pid")
# Bilendi writes this placeholder in the redirect links it supplies; it is
# replaced with the participant's id before the participant is sent back.
PANELIST_PLACEHOLDER = "%SPM_PANELIST_ID%"


def _participant_id():
    """The participant id from the study link, or "" if none was given."""
    for name in PARTICIPANT_ID_PARAMS:
        value = st.query_params.get(name, "")
        if value:
            return value
    return ""


def _panel_link(template):
    """A panel redirect link for THIS participant: the template with the
    placeholder replaced by their id. "" if there is no template."""
    if not template:
        return ""
    pid = quote(str(st.session_state.get("prolific_pid") or ""), safe="")
    return template.replace(PANELIST_PLACEHOLDER, pid)


# --- consent --------------------------------------------------------------
# THREE ITEMS STILL NEED SIGN-OFF BEFORE FIELDING:
#   1. The retention date below is inherited from the parent study and has NOT
#      been checked against the ElevenLabs workspace retention setting. Fix the
#      setting or fix this sentence, not one without the other.
#   2. This study records political opinions and vote choice, which are special
#      category data under Article 9 of the GDPR (UK and EU) and need an
#      Article 9 condition, normally explicit consent plus a research purpose.
#      The wording below is drafted for that, but it needs Xavier's and LSE
#      ethics' approval before a real participant sees it. The parent study's
#      approval does not cover it, and neither does the US version's.
#   3. This is a French translation of the English consent text, not a legal
#      review. Participants in France may be owed information the English text
#      does not give (their data rights, who the controller is, transfers to
#      ElevenLabs and Anthropic outside the EU). Have the ethics office check
#      the French wording.
# The agent also states the recording and confidentiality points aloud in its
# first message, so the two must be kept in step.
CONSENT = """
Merci de participer. Il s'agit d'une courte conversation orale avec un
intervieweur IA sur la façon dont vous voyez la politique en France : ce qui,
selon vous, ne va pas, qui vous tenez pour responsable et ce qui, selon vous,
permettrait d'améliorer les choses. Il n'y a ni bonnes ni mauvaises réponses, et
nous ne testons pas vos connaissances. Avant de commencer :

- Votre participation est volontaire, et vous êtes libre de vous retirer à tout
  moment en quittant la plateforme, sans avoir à vous justifier. Si vous n'êtes
  pas à l'aise pour aborder des sujets liés à votre opinion sur votre pays,
  merci de ne pas participer.
- **L'étude porte sur vos opinions politiques**, notamment sur le parti dont vous
  vous sentez le plus proche, sur la façon dont vous avez voté à l'élection
  présidentielle de 2022 et aux élections législatives de 2024, et sur votre
  intention de voter à l'élection présidentielle de 2027. Lorsque vous
  répondez, dites ce que vous pensez réellement, avec vos propres mots. 
- La conversation est menée à l'aide de services d'IA d'ElevenLabs, qui gère la
  voix, et d'Anthropic, dont le modèle Claude conduit l'entretien. Comme la
  conversation passe par leurs services, ElevenLabs et Anthropic peuvent y avoir
  accès.
- En dehors de cela, seule notre équipe de recherche peut accéder à vos réponses.
  Nous supprimerons l'enregistrement audio dès que nous l'aurons comparé à la
  transcription, et au plus tard en avril 2027.
- Rien n'est communiqué à votre employeur, à un parti politique ni à aucune
  instance gouvernementale. Nous pouvons citer des extraits dans la recherche
  publiée, mais rien ne permettra de vous identifier.
"""


# The boxes a participant must tick before starting. None is pre-ticked, and the
# button stays disabled until all are ticked. The fourth is the EXPLICIT consent to
# the processing of political opinions, which are special category data (GDPR,
# Article 9): it names what is collected, so the consent is specific.
# Each item is saved with the "consented" record, with the version and a hash of the
# CONSENT text, so that what was accepted can be shown afterwards. Changing a label
# or the text is a new consent: change CONSENT_VERSION too.
CONSENT_VERSION = "2026-12-01"
CONSENT_ITEMS = [
    ("read",
     "Je confirme avoir lu et compris les informations ci-dessus et j’accepte "
     "librement de participer à cette étude."),
    ("ai_recording",
     "J'ai compris que l'entretien est mené par une intelligence artificielle, "
     "qu'il est enregistré et transcrit, et que mes échanges sont traités avec les "
     "services d'ElevenLabs et d'Anthropic."),
    ("political",
     "J’accepte explicitement que mes données révélant mes opinions politiques "
     "soient collectées et analysées dans le cadre exclusif de cette recherche académique."),
]



# --- helpers --------------------------------------------------------------
def _init():
    ss = st.session_state
    if "step" not in ss:
        ss.step = "gate"
        ss.session_id = uuid.uuid4().hex[:12]
        # NOTE: the session key is still called prolific_pid so that live_voice.py
        # and verify.py, which look the participant up by that name, need no
        # change. It now holds the panel's participant id (Bilendi).
        pid = _participant_id()
        ss.participant_id_source = "url" if pid else "generated"
        # With no id in the link (a test, or a mis-built link) a made-up id keeps
        # the interview verifiable. It cannot credit anyone at the panel.
        ss.prolific_pid = pid or f"NOPID-{ss.session_id}"
        # Passcode passed in the URL by the panel so participants type nothing.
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
            "participant_id": ss.get("prolific_pid", ""),
            # "url" = the panel supplied it; "generated" = none in the link.
            "participant_id_source": ss.get("participant_id_source", ""),
            "screened_out_reason": ss.get("screened_out_reason", ""),
            "quota_note": ss.get("quota_note", ""),
            "consent": ss.get("consent", {}),
            # Interview verification. verified is True/False/None (not checked).
            # Approve at the panel from this rather than eyeballing the dashboard.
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
        # Arrived from the panel with ?pc=... in the URL: skip the gate.
        ss.authed = True
        goto("landing"); st.rerun()
    st.title("💬 " + config.WAVE["page_title"])
    st.write("Veuillez saisir le code d'accès indiqué sur la page de l'étude.")
    with st.form("passcode_form"):
        entered = st.text_input("Code d'accès", type="password")
        submitted = st.form_submit_button("Valider", type="primary")
    if submitted:
        if entered == pc:
            ss.authed = True
            goto("landing"); st.rerun()
        else:
            st.error("Code d'accès incorrect.")


def step_landing():
    st.title("💬 " + config.WAVE["page_title"])
    st.info(config.WAVE["banner"])
    st.markdown(CONSENT)
    st.write("**Pour participer, veuillez cocher chacune des cases ci-dessous :**")
    ticked = {key: st.checkbox(label, key="consent_" + key)
              for key, label in CONSENT_ITEMS}
    all_ticked = all(ticked.values())
    if not all_ticked:
        st.caption("Le bouton s'activera lorsque toutes les cases seront cochées.")
    if st.button("Commencer", type="primary", disabled=not all_ticked):
        # Evidence of what was accepted, saved with the record: which boxes, which
        # version of the text, and a fingerprint of the text itself.
        st.session_state.consent = {
            "version": CONSENT_VERSION,
            "text_hash": hashlib.sha256(CONSENT.encode("utf-8")).hexdigest()[:16],
            "ticked": [key for key, v in ticked.items() if v],
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        # Write a record here, not just at the end. In the parent project the
        # pre-interview page produced the first save; without it, a participant
        # who consents and then drops out mid-interview would leave no trace at
        # all, and their participant ids would be unrecoverable.
        _save("consented")
        goto("profile"); st.rerun()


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
        st.error("Désolé, nous ne pouvons pas confirmer votre entretien pour "
                 "le moment. Il s'agit d'un problème de notre côté. Merci de "
                 "contacter le support de votre panel, en indiquant ce "
                 "problème.")
        return

    st.warning("Une fois que l'intervieweur a dit au revoir et que l'appel est "
               "terminé, appuyez ci-dessous pour continuer.")
    if st.button("✅ J'ai terminé la conversation", type="primary"):
        ss.verify_attempts += 1
        # A tap during the agent's last line, or while ElevenLabs is still
        # processing the call, finds no End yet. Keep checking instead of
        # answering "unfinished": on 19 Oct that answer sent finished
        # participants back to the call button (see verify.py).
        with st.spinner("Confirmation de votre entretien en cours, cela peut "
                        "prendre jusqu'à une minute..."):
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
            if config.QUOTA_TARGETS:
                try:
                    quota.mark_completed(ss.prolific_pid)
                except Exception as exc:
                    print(f"QUOTA ERROR (mark_completed) "
                          f"session={ss.get('session_id')}: {exc}", flush=True)
            goto("demographics"); st.rerun()
        elif result == "pending":
            ss.verify_detail = f"pending ({evidence})"
            st.info("Votre entretien est encore en cours de traitement. "
                    "Patientez un instant, puis appuyez à nouveau. Il n'est "
                    "pas nécessaire de rappeler l'intervieweur.")
        elif result == "unfinished":
            ss.verify_detail = f"unfinished ({evidence})"
            st.error("Il semble que l'entretien se soit arrêté avant la fin. Si "
                     "l'intervieweur a déjà dit au revoir, patientez une minute "
                     "puis appuyez à nouveau. Si votre appel s'est interrompu en "
                     "cours de route, appuyez sur le bouton d'appel pour "
                     "reprendre l'entretien.")
        elif result == "not_found":
            ss.verify_detail = "not_found"
            st.info("Nous ne voyons pas encore votre entretien. Patientez un "
                    "instant, puis appuyez à nouveau.")
        else:
            ss.verify_detail = f"error:{evidence}"
            print(f"VERIFY ERROR {ss.get('session_id')}: {evidence}", flush=True)
            st.info("Nous n'avons pas pu vérifier à l'instant. Veuillez "
                    "appuyer à nouveau dans un moment.")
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
    participant whose microphone fails has to leave the study (see the
    screen-out button below).

    The microphone check sits above the widget rather than on a page of its own,
    so it is the last thing seen before Start. It is not a gate: its result stays
    in the browser (see mic_check), so gating on it would mean gating on
    self-report. It also stays tappable once the conversation is running, and
    Python cannot tell that it has started, so only the copy discourages that."""
    ss = st.session_state
    agent_id = elevenlabs_agent_id()
    if not agent_id:
        st.error("Désolé, l'entretien n'est pas disponible pour le moment. Il "
                 "s'agit d'un problème de notre côté, et non de quelque chose "
                 "que vous auriez fait. Merci de fermer cette page et de "
                 "contacter le support de votre panel en indiquant ce "
                 "problème.")
        print("FATAL: ELEVENLABS_AGENT_ID is not set", flush=True)
        return

    st.caption(config.WAVE["banner"])
    st.write("**Vérifiez d'abord votre microphone.** Appuyez sur le bouton "
             "ci-dessous, autorisez l'accès au microphone lorsque votre "
             "navigateur vous le demande, puis dites quelques mots et "
             "observez la barre bouger.")
    mic_check.render()
    st.caption("Un casque ou des écouteurs sont préférables : la voix de "
               "l'intervieweur n'est alors pas captée par votre propre "
               "microphone.")
    # A participant whose microphone does not work cannot take part (there is no
    # typing fallback): give them a way out rather than leaving them stuck. The
    # panel's "screen out" link is used for this; confirm with the panel that it
    # is the right one for a technical failure. The click cannot be recorded
    # from here (a link button leaves the app).
    so_link = _panel_link(screenout_url())
    if so_link:
        st.caption("Si vous n'arrivez pas à faire fonctionner votre microphone, "
                   "vous ne pouvez pas participer à cette étude (il n'est pas "
                   "possible de répondre par écrit). Dans ce cas, utilisez le "
                   "bouton ci-dessous pour quitter l'étude.")
        st.link_button("Je n'arrive pas à utiliser mon microphone", so_link)
    else:
        st.caption("Si vous n'arrivez pas à faire fonctionner votre microphone, "
                   "vous ne pouvez pas participer à cette étude (il n'est pas "
                   "possible de répondre par écrit). Dans ce cas, merci de "
                   "fermer cette page et de contacter le support de votre "
                   "panel.")
    st.divider()
    st.write("**Appuyez ensuite sur le bouton de démarrage ci-dessous** pour "
             "commencer. Parlez naturellement, et vous pouvez interrompre "
             "l'intervieweur comme lors d'un appel téléphonique. **Lorsque "
             "l'intervieweur dit au revoir, appuyez sur « J'ai terminé la "
             "conversation »** en dessous. L'appel se termine tout seul à la "
             "fin : il n'est pas nécessaire d'appuyer à nouveau sur le bouton "
             "d'appel.")
    live_voice.render_widget(agent_id, config.WAVE, ss.mcq,
                             ss.get("prolific_pid", ""))
    _finish_gate()


def step_profile():
    """Pre-interview profile questions: the non-political background questions,
    asked FIRST so that the participant can be screened out (config.
    SCREEN_OUT_RULES) before spending 20 minutes on the interview. Nothing asked
    here is sent to the agent (CAPTURED_VARS stays empty, see live_voice), so the
    interview still opens cold, and nothing political or economic is asked, so
    nothing here can prime what the respondent says. Household income and the party the
    participant feels closest to are asked here too (the latter with an
    explanatory note; "Un autre parti", "Aucun parti" and "Je préfère ne pas
    répondre" screen the participant out), although money and politics just before
    an interview on what is going wrong risk priming it: they are quota variables,
    and quotas must be decided before the interview starts. Everything on this
    page is required (it is what screening and the quotas rest on)."""
    ss = st.session_state
    PH = "Choisissez une option"
    st.title("Quelques questions pour commencer")
    st.caption("Quelques questions générales, puis l'entretien.")

    d = {}
    d["year_of_birth"] = st.selectbox("Année de naissance", config.DEMOG_YEARS,
                                      index=None, placeholder=PH, key="p_yob")
    d["gender"] = st.radio("Genre", config.DEMOG_GENDER, index=None,
                           key="p_gender")

    in_france = st.radio("Vivez-vous en France (outre-mer compris) ?",
                         ["Oui", "Non"], index=None, key="p_in_france")
    d["in_france"] = in_france
    d["departement"] = ""
    d["country_of_residence"] = config.FRANCE if in_france == "Oui" else ""
    if in_france == "Oui":
        d["departement"] = st.selectbox("Dans quel département vivez-vous ?",
                                        config.DEPARTEMENTS, index=None,
                                        placeholder=PH,
                                        key="p_departement") or ""
    elif in_france == "Non":
        d["country_of_residence"] = st.selectbox(
            "Pays de résidence", config.COUNTRIES, index=None, placeholder=PH,
            key="p_country_res") or ""
    d["departement_code"] = config.departement_code(d["departement"])
    d["country_of_residence_iso"] = config.country_code(d["country_of_residence"])

    d["education"] = st.radio("Diplôme le plus élevé que vous avez obtenu",
                              config.DEMOG_EDUCATION, index=None, key="p_edu")

    d["marital_status"] = st.radio("Situation familiale", config.DEMOG_MARITAL,
                                   index=None, key="p_marital")
    d["children"] = st.radio("Enfants de moins de 18 ans vivant dans votre foyer",
                             config.DEMOG_CHILDREN, index=None,
                             key="p_children")

    d["country_of_birth"] = st.selectbox(
        "Pays de naissance", config.COUNTRIES, index=None, placeholder=PH,
        key="p_country_birth") or ""
    st.caption("Si vous êtes né(e) en outre-mer, choisissez France.")
    d["country_of_birth_iso"] = config.country_code(d["country_of_birth"])
    # Derived rather than asked, so it stays consistent with the selection above.
    d["born_france"] = ("Oui" if d["country_of_birth"] == config.FRANCE
                        else ("Non" if d["country_of_birth"] else None))

    d["household_income"] = st.radio(
        "Revenu mensuel net total de votre foyer, l'an dernier",
        config.DEMOG_INCOME, index=None, format_func=_esc, key="p_income")
    st.caption("Tous les revenus des personnes de votre foyer additionnés, après "
               "impôts et cotisations.")

    # The party the participant feels closest to, or least distant from: a quota
    # variable, so asked here, before the interview. REQUIRED. The six answers
    # (five families and "Aucun de ces partis") are all quota categories and screen
    # nobody out. The question is shown as text with a small grey help line just
    # under it, then the options; the radio keeps the question as its (hidden)
    # label so screen readers still read it. Political opinion, therefore
    # Article 9 data.
    st.markdown("**" + config.CLOSENESS_Q + "**")
    st.caption(config.CLOSENESS_HELP)
    d["party_closeness"] = st.radio(config.CLOSENESS_Q, config.DEMOG_CLOSENESS,
                                    index=None, key="p_closeness",
                                    label_visibility="collapsed")

    if st.button("Continuer", type="primary"):
        missing = [lbl for lbl, val in [
            ("votre année de naissance", d["year_of_birth"]),
            ("votre genre", d["gender"]),
            ("si vous vivez en France", in_france),
            ("votre diplôme le plus élevé", d["education"]),
            ("votre situation familiale", d["marital_status"]),
            ("les enfants vivant dans votre foyer", d["children"]),
            ("votre pays de naissance", d["country_of_birth"]),
            ("le revenu de votre foyer", d["household_income"]),
            ("le parti dont vous vous sentez le plus proche",
             d["party_closeness"]),
        ] if not val]
        if in_france == "Oui" and not d["departement"]:
            missing.append("votre département")
        if in_france == "Non" and not d["country_of_residence"]:
            missing.append("votre pays de résidence")
        if missing:
            st.error("Merci de répondre à : " + ", ".join(missing) + ".")
            return
        ss.demographics = d
        reason = config.screen_out_reason(d)
        if reason:
            ss.screened_out_reason = reason
            _save("screened_out")
            goto("screenout"); st.rerun()
        # Quota check, after screening. The place is reserved here, before the
        # interview, so that many people arriving together cannot overshoot a
        # quota (see quota.py). If the check itself fails the participant is let
        # through, loudly: blocking everyone would be worse.
        if config.QUOTA_TARGETS:
            try:
                verdict, note = quota.try_reserve(
                    ss.prolific_pid, config.quota_categories(d),
                    config.QUOTA_TARGETS, total=config.SAMPLE_SIZE,
                    phases=config.QUOTA_PHASES, relative=config.QUOTA_RELATIVE,
                    min_stated=config.RELATIVE_MIN_STATED)
            except Exception as exc:
                verdict, note = "ok", f"quota check FAILED, let through: {exc}"
                print(f"QUOTA ERROR session={ss.get('session_id')}: {exc}",
                      flush=True)
            ss.quota_note = note
            if verdict == "full":
                _save("quota_full")
                goto("quotafull"); st.rerun()
        _save("profile_submitted")
        goto("live"); st.rerun()


def step_screenout():
    """Shown to a participant whose profile matched a screening rule. Neutral: it
    does not say which rule. The button leads to the panel's "screen out" link,
    which is how the panel learns the participant is not eligible. If no link is
    configured the participant is told to close the page."""
    st.title("Merci pour votre intérêt")
    st.write("D'après vos réponses, vous ne correspondez pas au profil recherché "
             "pour cette étude. Nous vous remercions du temps que vous avez "
             "consacré à ces quelques questions.")
    url = _panel_link(screenout_url())
    if not url:
        print("WARNING: SCREENOUT_URL is not set", flush=True)
        st.write("Vous pouvez fermer cette page.")
        return
    st.write("Appuyez ci-dessous pour terminer.")
    st.link_button("Quitter l'étude", url, type="primary")


def step_quotafull():
    """Shown to a participant whose quota is already full. Same shape as the
    screen-out page, with the panel's "quota full" link."""
    st.title("Merci pour votre intérêt")
    st.write("Le nombre de participants recherchés pour votre profil est déjà "
             "atteint, et nous ne pouvons donc pas vous proposer de participer à "
             "l'entretien. Nous vous remercions du temps que vous avez consacré "
             "à ces quelques questions.")
    url = _panel_link(quotafull_url())
    if not url:
        print("WARNING: QUOTAFULL_URL is not set", flush=True)
        st.write("Vous pouvez fermer cette page.")
        return
    st.write("Appuyez ci-dessous pour terminer.")
    st.link_button("Quitter l'étude", url, type="primary")


def step_demographics():
    """Post-interview questions: the political attitude and vote questions. The
    profile (including household income and party closeness, both quota
    variables) was asked BEFORE the interview (step_profile), and these answers are merged into the same record.
    They stay here so nothing political can prime the interview. All optional:
    the vote ballots also carry an explicit "Je préfère ne pas répondre", because
    they are Article 9 data."""
    ss = st.session_state
    st.title("Quelques dernières questions")
    st.caption("Quelques questions pour la recherche, puis c'est terminé. Vous "
               "pouvez laisser vides celles que vous préférez ne pas "
               "renseigner.")

    d = {}
    # Asked in the same spirit in the UK and US apps, before any vote question.
    d["economy"] = st.radio(config.ATT_ECONOMY_Q, config.ATT_ECONOMY,
                            index=None, key="d_economy")
    d["political_interest"] = st.radio(config.ATT_INTEREST_Q,
                                       config.ATT_INTEREST, index=None,
                                       key="d_interest")
    st.caption("Vous pouvez laisser ces questions vides, ou choisir « Je "
               "préfère ne pas répondre ».")

    # Vote recall, last so that a refusal here does not colour the rest of the
    # page. Political opinion, therefore Article 9 special category data: it is
    # optional, and each ballot carries an explicit opt-out. Options appear in a
    # per-respondent random order, stable across reruns because it is seeded by
    # the session id, and the order shown is saved alongside the answer.
    # Vote recall, 2022 presidential election, first round. Asked after the
    # interview as a CHECK only: it is not a quota variable and limits nobody.
    # Optional, with an explicit opt-out (political opinion, Article 9 data).
    # Candidates in a per-respondent random order, saved with the answer.
    d["vote_2022_order"] = config.vote_order(ss.session_id)
    d["vote_2022"] = st.radio(
        "Au premier tour de l'élection présidentielle d'avril 2022, pour quel "
        "candidat avez-vous voté ?", d["vote_2022_order"], index=None,
        key="d_vote_2022")
    st.caption("Vous pouvez laisser cette question vide, ou choisir « Je "
               "préfère ne pas répondre ».")

    # Asked after the interview, as a CHECK on the quota questions: it is not a
    # quota variable and limits nobody.
    d["vote_legislative_2024_order"] = config.legislative_order(ss.session_id)
    d["vote_legislative_2024"] = st.radio(
        "Au premier tour des élections législatives du 30 juin 2024, pour quelle "
        "liste ou quel candidat avez-vous voté ?",
        d["vote_legislative_2024_order"], index=None, key="d_vote_leg_2024")
    st.caption("Vous pouvez laisser cette question vide, ou choisir « Je "
               "préfère ne pas répondre ».")

    # 2027 presidential election: turnout intention only. No candidate or party
    # is asked about, so nothing here can be tied to a named candidate.
    d["turnout_2027"] = st.radio(
        "Comptez-vous voter à l'élection présidentielle de 2027 ? Le premier "
        "tour aura lieu le 18 avril 2027.",
        config.TURNOUT_2027, index=None, key="d_turnout_2027")

    d["election_difference"] = st.radio(config.ATT_DIFFERENCE_Q,
                                        config.ATT_DIFFERENCE, index=None,
                                        key="d_difference")
    st.caption("Vous pouvez laisser ces questions vides, ou choisir « Je "
               "préfère ne pas répondre ».")

    if st.button("Envoyer", type="primary"):
        # Merged into the profile saved before the interview, one record.
        ss.demographics = {**ss.get("demographics", {}), **d}
        _save("demographics_submitted")
        goto("done"); st.rerun()


def step_done():
    st.title("Merci 🙏")
    st.write("C'est tout, et merci d'avoir participé.")
    url = _panel_link(completion_url())
    if not url:
        # Participant is stuck: nothing registers their participation.
        print("WARNING: COMPLETION_URL is not set", flush=True)
        return
    st.write("**Une dernière étape :** appuyez ci-dessous pour enregistrer "
             "votre participation. Sans cela, elle ne sera pas prise en "
             "compte.")
    st.link_button("Terminer l'étude", url, type="primary")


# --- sidebar (dev only) ---------------------------------------------------
def sidebar():
    with st.sidebar:
        st.subheader("Debug")
        st.caption(f"Build: {APP_VERSION}")
        st.caption(f"Instrument: {config.WAVE['prompt_version']}")
        st.caption(f"Session: {st.session_state.get('session_id')}")
        st.caption(f"Participant ID: {st.session_state.get('prolific_pid') or '(none)'}")
        st.caption(f"ID source: {st.session_state.get('participant_id_source')}")
        _quota_panel()


def _level_name(tolerance):
    """The panel's name for a tolerance (see quota.LEVELS)."""
    for name, value in quota.LEVELS:
        if value == tolerance:
            return name
    return f"+{round(tolerance * 100)} %"


def _apply_softness():
    """Called as soon as one of the softness menus is changed (no button): saves
    the level of EVERY quota variable, as shown in the menus, and remembers what
    was saved so the panel can say so."""
    values = dict(quota.LEVELS)
    chosen = {var: st.session_state.get(f"lvl_{var}", "Strict")
              for var in config.QUOTA_TARGETS}
    quota.save_settings({var: values[name] for var, name in chosen.items()})
    st.session_state["_softness_saved"] = ", ".join(
        f"{config.QUOTA_LABELS.get(v, v)} {n}" for v, n in chosen.items())


def _quota_panel():
    """Quota counts, manual softness and reset, in the debug sidebar. Locked behind
    ADMIN_CODE: the study link is visible to every participant and ?debug=1 is easy
    to guess, so nothing here may be open without a code."""
    st.divider()
    st.subheader("Quotas")
    code = admin_code()
    if not code:
        st.caption("Pour afficher et gérer les quotas, ajoutez le réglage "
                   "ADMIN_CODE dans Azure.")
        return
    if st.text_input("Code administrateur", type="password",
                     key="adm_code") != code:
        return
    try:
        if config.QUOTA_TARGETS:
            manual = quota.load_settings()
            st.caption(f"Échantillon visé : {config.SAMPLE_SIZE}. Cette session : "
                       f"{st.session_state.get('quota_note') or '(pas de contrôle)'}")
            sm = quota.summary()
            held, number, _ = quota.progress(config.SAMPLE_SIZE,
                                             config.QUOTA_PHASES)
            st.write(f"**{sm['completed']}** terminés, **{sm['in_progress']}** en "
                     f"cours, {sm['expired']} abandonnés (places libérées).")
            st.write(f"Places prises : **{held} / {config.SAMPLE_SIZE}**.")
            for var, table in quota.counts(config.QUOTA_TARGETS).items():
                tol = quota.effective_tolerance(var, held, config.SAMPLE_SIZE,
                                                config.QUOTA_PHASES, manual)
                st.caption(f"**{config.QUOTA_LABELS.get(var, var)}** : "
                           f"{_level_name(tol)}")
                st.table([{"Catégorie": k, "Pris": n, "Objectif": t,
                           "Plafond actuel": ("—" if tol is None
                                              else quota.ceiling(t, tol)),
                           "Reste": (max(quota.ceiling(t, tol) - n, 0)
                                     if tol is not None else "—")}
                          for k, (n, t) in table.items()])
            # Which quota is turning people away: what to look at before relaxing.
            ref = quota.refusals(48)
            st.caption("Participants refusés (« quota plein ») sur les 48 dernières "
                       "heures, par catégorie")
            st.table([{"Variable": config.QUOTA_LABELS.get(var, var if var != "total"
                                                           else "Plafond total"),
                       "Catégorie": value or "—", "Refusés": n}
                      for (var, value), n in sorted(ref.items(),
                                                    key=lambda kv: -kv[1])]
                     or [{"Variable": "—", "Catégorie": "aucun refus", "Refusés": 0}])
            # Variables that limit nobody but are followed (none at the moment).
            for var, (answered, taken) in quota.counts_relative(
                    config.MONITOR_PERCENT).items():
                st.caption(f"{var} : suivi seulement, aucune limite ({answered} "
                           f"participants comptés)")
                st.table([{"Catégorie": k, "Pris": n,
                           "Part actuelle": (f"{n / answered * 100:.1f} %"
                                             if answered else "—"),
                           "Part de référence":
                               f"{config.MONITOR_PERCENT[var][k]:.2f} %"}
                          for k, n in taken.items()])
            # MANUAL SOFTNESS: the quotas never relax by themselves.
            st.markdown("**Souplesse des quotas (réglage manuel)**")
            st.caption("Les quotas sont stricts. Si le recrutement est bloqué (par "
                       "exemple au bout de 48 h), vous pouvez relâcher une variable "
                       "à la fois : « +10 % » autorise 10 % de participants en plus "
                       "dans chaque catégorie, « Libre » supprime la limite de la "
                       "variable. Le réglage s'applique dès que vous changez un "
                       "menu, à tous les nouveaux participants, et vous pouvez "
                       "revenir à « Strict » quand vous voulez.")
            names = [n for n, _ in quota.LEVELS]
            for var in config.QUOTA_TARGETS:
                current = manual.get(var, 0.0)
                index = next((i for i, (_, v) in enumerate(quota.LEVELS)
                              if v == current), 0)
                st.selectbox(config.QUOTA_LABELS.get(var, var), names, index=index,
                             key=f"lvl_{var}", on_change=_apply_softness)
            if st.session_state.get("_softness_saved"):
                st.success("Souplesse enregistrée : "
                           + st.session_state["_softness_saved"])
            st.caption("Derniers participants")
            st.table(quota.recent(15))
        else:
            st.caption("Quotas éteints (aucune taille d'échantillon définie : "
                       "réglage QUOTA_SAMPLE_SIZE).")
    except Exception as exc:
        st.error(f"Lecture impossible : {exc}")
        return
    st.caption("Remise à zéro : le fichier de comptage est archivé (pas "
               "supprimé), et tous les compteurs repartent de zéro. Le réglage "
               "de souplesse est conservé.")
    if st.checkbox("Je confirme vouloir tout remettre à zéro",
                   key="adm_confirm") and st.button("Remettre à zéro"):
        archive = quota.reset()
        st.success(f"Remis à zéro. Archive : {archive}" if archive
                   else "Rien à remettre à zéro.")


# --- router ---------------------------------------------------------------
STEPS = {
    "gate": step_gate, "landing": step_landing, "profile": step_profile,
    "screenout": step_screenout, "quotafull": step_quotafull,
    "live": step_live,
    "demographics": step_demographics, "done": step_done,
}


_SCROLL_JS = """
(function () {
  var root, doc;
  try { root = window.parent; doc = root.document; }
  catch (e) { console.log('[scroll_to_top] parent page not reachable: ' + e); return; }
  var stopped = false, n = 0, resets = 0;
  /* If the participant scrolls or types, stop: never fight them. */
  function stop() { stopped = true; }
  ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(function (ev) {
    try { doc.addEventListener(ev, stop, {once: true, passive: true}); } catch (e) {}
  });
  function top() {
    if (stopped) { return; }
    try {
      var anchor = doc.getElementById('page-top');
      if (anchor && anchor.scrollIntoView) { anchor.scrollIntoView({block: 'start'}); }
      /* Whatever the scrolling container is called in this Streamlit version, put
         back to the top every element that has been scrolled down. */
      doc.querySelectorAll('*').forEach(function (el) {
        if (el.scrollTop > 0 && el.scrollHeight > el.clientHeight) {
          el.scrollTop = 0; resets++;
        }
      });
      root.scrollTo(0, 0);
    } catch (e) {}
  }
  top();
  var timer = setInterval(function () {
    n++; top();
    if (stopped || n >= 30) {
      clearInterval(timer);
      console.log('[scroll_to_top] step __STEP__: ' + resets + ' reset(s), stopped by the participant: ' + stopped);
    }
  }, 100);
})();
"""


def _scroll_to_top_once():
    """Streamlit keeps the scroll position when one step replaces another, so a
    page could open halfway down or at the bottom, where the previous page had
    been. This scrolls the page back to the top ONCE per step (the flag stops it
    firing again on every widget interaction inside the step).

    It is deliberately thorough, because it cannot be checked on every device: it
    scrolls to a marker placed at the top of the page, puts back to the top every
    element that has been scrolled (so it does not depend on Streamlit's internal
    container names, which change between versions), and repeats every 100 ms for
    3 seconds in case the new page is still being laid out. It stops at once if the
    participant scrolls, touches or types. What it did is written to the browser
    console ("[scroll_to_top] ..."), to diagnose it where it fails.

    Same one-way components.html mechanism as the widget; the script reaches the
    parent page through window.parent, which works because the component iframe is
    same-origin."""
    ss = st.session_state
    if ss.get("_scrolled_for") == ss.step:
        return
    ss._scrolled_for = ss.step
    components.html("<script>" + _SCROLL_JS.replace("__STEP__", ss.step)
                    + "</script>", height=0)


def main():
    st.set_page_config(page_title=config.WAVE["page_title"], page_icon="💬")
    found = getattr(config, "CONFIG_VERSION", None)
    missing = [f for f in QUOTA_FUNCTIONS_NEEDED if not hasattr(quota, f)]
    if found != CONFIG_VERSION_EXPECTED or missing:
        st.error(
            "Les fichiers de l'application ne proviennent pas de la même "
            "version, l'étude ne peut donc pas s'exécuter. app.py attend la "
            f"version de configuration {CONFIG_VERSION_EXPECTED!r} ; config.py "
            f"indique {found!r} (None signifie un fichier plus ancien)."
            + (f" quota.py ne contient pas : {', '.join(missing)}." if missing
               else "")
            + " Remplacez app.py, config.py et quota.py par ceux de la même "
            "livraison, puis attendez le redéploiement.")
        st.stop()
    _init()
    # Marker the scroll script scrolls to (see _scroll_to_top_once).
    st.markdown('<div id="page-top"></div>', unsafe_allow_html=True)
    # Internal panel: dev only, never shown to participants. Add ?debug=1.
    if st.session_state.authed and st.query_params.get("debug") == "1":
        sidebar()
    STEPS[st.session_state.step]()
    # After the step, so the new content exists when the script runs.
    _scroll_to_top_once()


main()