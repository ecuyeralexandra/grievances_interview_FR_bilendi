"""Live-voice arm (beta): ElevenLabs Agents — streaming, interruptible voice.

This is an ADDITIONAL modality that sits alongside the existing record-transcribe-
play voice arm (voice.py); it does not replace it. It embeds the ElevenLabs Convai
widget, which runs the whole real-time pipeline (continuous mic, voice-activity
detection, streaming STT, streaming LLM, streaming TTS with barge-in) on
ElevenLabs' infrastructure, with **Claude as the selected LLM** behind the agent.
That gets perceived latency well under a second and makes the conversation
interruptible — the thing Streamlit's play-a-finished-clip loop structurally can't do.

The interview instrument and the respondent's pre-interview context are carried into
the agent as *dynamic variables* set at conversation start, so the same guide drives
this arm as the text / slow-voice arms. Keys are UPPERCASE to match the placeholders
in the prompt files verbatim ({{PARTNER}}, {{CAPTURED_VARS}}, {{MODULE_LETTER}}, …),
so the agent's dashboard prompt can be a near-verbatim paste of the bundled guide:
    {{PARTNER}} {{CAPTURED_VARS}} {{MODULE_LETTER}} {{MODULE}} {{TRACK}}

Requires an agent created in the ElevenLabs dashboard (LLM = Claude Sonnet, voice =
the British "Alice") and its id in secret ELEVENLABS_AGENT_ID. When that secret is
unset, app.py hides the live-voice option and this module is never imported.

TODO (post-demo): retrieve the finished conversation transcript via the ElevenLabs
conversation API (by conversation_id / webhook) and feed it into the same Opus
snapshot extraction used by the other arms. Until then the beta arm is
experience-only and finishes without a personalised snapshot.
"""
import html
import json

import streamlit.components.v1 as components

import config

WIDGET_SRC = "https://unpkg.com/@elevenlabs/convai-widget-embed"


def _dynamic_variables(wave, mcq, module_key, track):
    """Context injected into the agent at conversation start. Mirrors the prompt
    placeholders ({{PARTNER}}, {{CAPTURED_VARS}}, {{MODULE}}, {{TRACK}}) so the
    dashboard agent is filled per respondent, exactly as build_prompt() fills the
    text/voice arms. Partner stays generic (de-identified), matching config."""
    partner = wave.get("partner") or wave.get("partner_short") or "the research team"
    return {
        "PARTNER": partner,
        "CAPTURED_VARS": config.render_captured_vars(wave, mcq),
        "MODULE_LETTER": module_key or "",
        "MODULE": module_key or "",
        "TRACK": track or "",
        "INSTRUMENT": wave.get("prompt_version", ""),
    }


def render_widget(agent_id, wave, mcq, module_key, track, height=620):
    """Embed the ElevenLabs Convai widget for a live, interruptible conversation.

    dynamic-variables is passed as an HTML-escaped JSON string so free-text MCQ
    answers containing quotes/ampersands can't break the attribute."""
    dyn = html.escape(json.dumps(_dynamic_variables(wave, mcq, module_key, track)),
                      quote=True)
    agent = html.escape(str(agent_id), quote=True)
    # `transcript` requests the widget's built-in running transcript (dialogue text
    # as it's spoken, and the last message stays visible). This is undocumented on
    # ElevenLabs' current public docs page but present in the widget's own source
    # (convai-widget-core/src/types/attributes.ts) — needs a live check after
    # deploy; if it's a no-op, drop it rather than leaving dead config.
    markup = f"""
    <div style="display:flex;justify-content:center;padding-top:8px;">
      <elevenlabs-convai agent-id="{agent}" dynamic-variables="{dyn}"
                          transcript="true"></elevenlabs-convai>
    </div>
    <script src="{WIDGET_SRC}" async type="text/javascript"></script>
    """
    components.html(markup, height=height)
