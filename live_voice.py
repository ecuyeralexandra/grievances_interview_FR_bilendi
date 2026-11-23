"""Live-voice arm: ElevenLabs Agents, streaming and interruptible.

Embeds the ElevenLabs Convai widget, which runs the whole real-time pipeline
(continuous mic, voice-activity detection, streaming STT, streaming LLM,
streaming TTS with barge-in) on ElevenLabs' infrastructure, with Claude as the
selected LLM behind the agent. It is the only interview modality.

Unlike the parent project, this study captures nothing before the interview, so
CAPTURED_VARS always renders as "(none captured)". All four variables are still
sent: ElevenLabs fails a conversation outright if the agent's prompt references a
variable that was not supplied, and this repo cannot see the dashboard copy of
the prompt. Sending a variable the prompt never references is harmless; the
reverse is not. Keys are UPPERCASE to match the placeholders in
`prompt_grievances_live_v0.1.md` verbatim, so the dashboard prompt can be a
near-verbatim paste.

NOTE: this study runs a minimal workflow, Start -> Interview -> End, with one
blank subagent node that inherits the base agent's prompt. The End node exists
specifically so verify.reached_end keeps working: it accepts only the "workflow
route" reason an End node supplies, and treats an agent-initiated end_call as a
failure, since that is the harm-disclosure path. The dashboard prompt must
therefore tell the agent never to call end_call on a normal close.

Requires an agent created in the ElevenLabs dashboard, public with authentication
disabled, and its id in the secret ELEVENLABS_AGENT_ID.

PROLIFIC_PID is the load-bearing addition: without it the ElevenLabs conversation
record has no participant identifier, and transcripts cannot be matched to
Prolific submissions or to the demographics rows this app writes. Retrieve it
afterwards from `conversation_initiation_client_data` on
GET /v1/convai/conversations/{conversation_id}.
"""
import html
import json

import streamlit.components.v1 as components

import config

# Pinned. Unpinned, unpkg serves whatever ElevenLabs released last: 0.21.x
# (20-21 Oct 2026) arrived between the pilot and the next test, which had no
# agent audio. 0.20.0 is the version the 19 Oct pilot ran on.
WIDGET_SRC = "https://unpkg.com/@elevenlabs/convai-widget-embed@0.20.0"


def _dynamic_variables(wave, mcq, prolific_pid=""):
    """Context injected into the agent at conversation start. Partner stays
    generic (de-identified), matching config: no partner is named to
    respondents. mcq is always empty in this study, so CAPTURED_VARS is sent as
    "(none captured)" rather than omitted."""
    partner = wave.get("partner") or wave.get("partner_short") or "the research team"
    return {
        "PARTNER": partner,
        "CAPTURED_VARS": config.render_captured_vars(wave, mcq),
        "INSTRUMENT": wave.get("prompt_version", ""),
        # The join key. Empty only if someone reached the app without a Prolific
        # link, which for the pilot means the session is unmatchable.
        "PROLIFIC_PID": prolific_pid or "",
    }


def render_widget(agent_id, wave, mcq, prolific_pid="", height=420):
    """Embed the ElevenLabs Convai widget for a live, interruptible conversation.

    height is the iframe, and the widget is a floating card anchored to its
    bottom-right, so any surplus shows as blank page above it. Was 620, then 420,
    now 220. That last number is measured, not guessed: in-call the card plus the
    ElevenAgents attribution comes to roughly 155px, and the in-call state (orb,
    "Talk to interrupt", End) is taller than the idle state. 220 leaves about
    65px of headroom.
    The headroom is the point, so do not trim it. A state neither of us has seen
    could be taller, a post-call feedback prompt being the obvious candidate, and
    the thing that would get clipped is the End control. A participant who cannot
    reach End cannot satisfy _finish_gate and cannot be paid. Raise this number
    on any doubt.
    """
    dyn = html.escape(json.dumps(_dynamic_variables(wave, mcq, prolific_pid)),
                      quote=True)
    agent = html.escape(str(agent_id), quote=True)
    uid = html.escape(str(prolific_pid or ""), quote=True)
    markup = f"""
    <div style="display:flex;justify-content:center;padding-top:8px;">
      <elevenlabs-convai
        agent-id="{agent}"
        user-id="{uid}"
        dynamic-variables="{dyn}"></elevenlabs-convai>
    </div>
    <script src="{WIDGET_SRC}" async type="text/javascript"></script>
    """
    components.html(markup, height=height)
