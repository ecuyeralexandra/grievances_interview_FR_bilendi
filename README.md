# Worker-wave interview app — Prolific pilot

Voice-only AI interview for the Resolution Foundation / LSE study on AI at work,
running the **Cross-section of workers** instrument. Streamlit front end; the
interview itself runs on an ElevenLabs agent with Claude as the LLM.

Participant journey: passcode gate → consent → 8 pre-interview questions → live
voice interview → demographics → thank you.

## Files

| File | Role |
|---|---|
| `app.py` | Streamlit state machine (gate → landing → mcq → live → demographics → done) |
| `config.py` | The single wave, question lists, postcode rule |
| `clients.py` | Secret resolution (passcode, ElevenLabs agent id) |
| `live_voice.py` | Embeds the ElevenLabs Convai widget, injects per-respondent context |
| `storage.py` | Per-session JSON record |
| `smoke_test.py` | Offline check of config / live_voice / clients (no API calls) |

`prompt_worker_live_v0.1.md` is the repo's record of the instrument. **It is not
read at runtime.**

## Removed for the pilot

The firms and corporate waves, the wave-selection menu, the text arm
(`interview.py`), the record-transcribe-play voice arm (`voice.py`) and the
personalised snapshot (`snapshot.py`). All recoverable from git history. There
are no direct Anthropic or OpenAI calls left, so no model API keys are needed:
Claude is billed through the ElevenLabs account.

## Secrets

| Secret | Purpose |
|---|---|
| `PASSCODE_WORKER` | Gates the link. If unset the gate is skipped (dev only). |
| `ELEVENLABS_AGENT_ID_WORKER` | Required. Without it the app shows an error instead of an interview. |

## Run locally

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then fill in
python smoke_test.py
streamlit run app.py
```

Add `?debug=1` to show build and session info in the sidebar. Add
`?PROLIFIC_PID=TESTPID123` to simulate arriving from Prolific.

## Prolific study URL

```
https://<app>.streamlit.app/?pc=<PASSCODE_WORKER>&PROLIFIC_PID={{%PROLIFIC_PID%}}&STUDY_ID={{%STUDY_ID%}}&SESSION_ID={{%SESSION_ID%}}
```

`pc` matching `PASSCODE_WORKER` skips the gate so participants type nothing. It is
not a secret: it appears on the Prolific study page and in browser history. Its
only job is to stop the link being casually shared. All three Prolific IDs are
recorded in the session row; `PROLIFIC_PID` is the join key.

## Not ready for fielding

These are blocking, not cosmetic:

1. **No durable storage.** `storage.save_session` writes to `./transcripts`,
   which is ephemeral on Streamlit Community Cloud. Every restart loses the
   pre-interview answers and demographics collected so far. The Prolific IDs and
   both question blocks are captured correctly; only the backend is missing.
2. **Consent has unresolved claims:** the third-party AI provider is not named,
   and the audio-retention promise has not been checked against the ElevenLabs
   workspace retention setting. The agent restates both aloud, so the written and
   spoken versions must be fixed together.
3. **LSE ethics clearance** for interviewing real Prolific participants.
4. **Agent config lives in the dashboard.** `agent_config.md` is the record, and
   keeping the two in step is manual.
