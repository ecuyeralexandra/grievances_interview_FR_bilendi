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

Delivered verbatim before the participant speaks. Deliberately short, about 60
words: consent is given in writing on the previous screen, so this is a spoken
reaffirmation rather than the consent instrument. Retention, the provider names
and the non-identification promise live in `CONSENT` in `app.py`, not here.

What is here earns its place: the AI disclosure (required, and people should
know), that it is recorded (this is a voice call), confidentiality (candour on
unsanctioned AI use and job security depends on it), and permission to stop.

```
Hi, and thanks for taking part. I'm an AI interviewer, and I'd like to hear about
your work, and whether AI plays any part in it.

There are no right or wrong answers, I'm just interested in your experience. This
is recorded, and it remains fully confidential: nothing will be shared with your
employer. Take your time, and stop whenever you like.

Ready to start?
```

### Retention is UNRESOLVED, in `app.py` not here

Check the ElevenLabs workspace audio and transcript retention settings, then make
`CONSENT` in `app.py` match. It currently promises deletion "at the latest by
April 2027", which has not been checked against anything. Do not assert deletion
that is not configured.

- If audio deletion is configured: "The audio is deleted once we've checked it
  against the transcript, and after that only an anonymised transcript is kept."
- If audio is retained: "The recording and the transcript are held securely, and
  only the research team can access them."

The system prompt no longer instructs the agent to speak any retention claim, so
fixing the written text is sufficient.

## Open questions before fielding

1. Retention, as above.
2. The twenty-minute figure in the First message versus per-topic ceilings that
   sum to roughly 32 minutes. Either the ceilings come down or the stated
   duration and the Prolific reward go up. Xavier's call.
3. Max conversation duration: set a hard cap so a runaway call cannot burn
   credit. Greg's v0.2 of the app used 25 minutes with a graceful wrap-up.
