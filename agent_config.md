# ElevenLabs agent configuration — worker wave pilot

The record of what is configured in the ElevenLabs dashboard. Nothing here is
read at runtime: the dashboard is the live copy. **If you change the dashboard,
change this file in the same commit.** Without that, open issue 5 stands and the
pilot cannot be reproduced from this repo.

Agent id is held as the Streamlit secret `ELEVENLABS_AGENT_ID_WORKER`, not
recorded here.

| Setting | Value |
|---|---|
| System prompt | `prompt_worker_live_v0.2.md`, pasted verbatim from `# Personality` onward |
| LLM | Claude Sonnet 4.6 |
| Voice | Eric (Smooth, Trustworthy), primary, no additional voices |
| Language | English, no additional languages |
| Expressive mode | Off. Emotionally coloured delivery could shape how people answer. |
| Interruptible | On |
| Agent behavior | Default |
| Text normalisation | `elevenlabs` (NOT the `system_prompt` default) |
| Widget input mode | Voice only. Text input off. |
| Authentication | Disabled (the widget requires a public agent) |
| End call tool | Enabled (required, or the agent cannot hang up) |
| Max conversation duration | TO CONFIRM |
| Audio retention | TO CONFIRM |
| Transcript retention | TO CONFIRM |

## Dynamic variables

Sent by `live_voice.py` at conversation start:

| Variable | Purpose |
|---|---|
| `CAPTURED_VARS` | The pre-interview answers. The only one the v0.2 prompt references. |
| `PROLIFIC_PID` | The join key. Read it back from `conversation_initiation_client_data` on `GET /v1/convai/conversations/{id}`. |
| `PARTNER` | Resolves to "the research team"; no partner is named to respondents. |
| `INSTRUMENT` | The prompt version string, for provenance. |

PARTNER and INSTRUMENT are sent although v0.2 does not reference them, because
ElevenLabs fails a conversation outright if the agent references a variable that
was not supplied, and the dashboard prompt is not something the repo can see.
`MODULE_LETTER`, `MODULE` and `TRACK` were removed with the module machinery: if
the dashboard prompt still mentions any of them, the call will fail loudly rather
than silently substituting blanks. That is deliberate.

The widget also sets `user-id` to the PID. That attribute is not in ElevenLabs'
documented widget list, so it may be ignored; if honoured it populates the
top-level `user_id` field on the conversation record, which is easier to filter
on. Do not rely on it.

## First message

Delivered verbatim before the participant speaks. It carries the spoken consent,
so the system prompt deliberately does not repeat it. Any change here must be
matched in the on-screen consent text in `app.py` (`CONSENT`), because a
participant hears this immediately after reading that.

```
Hello, and thanks very much for taking part. I'm an AI interviewer, and over the
next twenty minutes or so I'd like to hear about your work, and how AI is or
isn't showing up in it.

A few quick things first. There are no right or wrong answers here, I'm
interested in your actual experience. What you say is confidential to the
research team and won't be shared with your employer, and nothing published will
identify you or your employer. The conversation is recorded and turned into a
written transcript, using ElevenLabs for the voice and Anthropic's Claude as the
interviewer. RETENTION SENTENCE GOES HERE. There's no pressure at all, and you
can stop at any point by closing the page.

I'll ask about your work day to day, how AI came into it, what's changed for you
as a result, and then a wider view at the end. Do take your time thinking about
your answers, and just ask if you'd like me to repeat or explain anything.

Ready to start?
```

### The retention sentence is UNRESOLVED

Check the ElevenLabs workspace audio and transcript retention settings, then use
whichever of these is true. Do not field with a placeholder, and do not assert
deletion that is not configured.

- If audio deletion is configured: "The audio is deleted once we've checked it
  against the transcript, and after that only an anonymised transcript is kept."
- If audio is retained: "The recording and the transcript are held securely, and
  only the research team can access them."

The same sentence has to appear in `CONSENT` in `app.py`. Right now that text
promises deletion "at the latest by April 2027", which has not been checked
against anything.

## Open questions before fielding

1. Retention, as above.
2. The twenty-minute figure in the First message versus per-topic ceilings that
   sum to roughly 32 minutes. Either the ceilings come down or the stated
   duration and the Prolific reward go up. Xavier's call.
3. Max conversation duration: set a hard cap so a runaway call cannot burn
   credit. Greg's v0.2 of the app used 25 minutes with a graceful wrap-up.
