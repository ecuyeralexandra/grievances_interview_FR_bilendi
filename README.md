# CAS prototype — BCC firms wave

A working demo of the Conversations-at-Scale AI interviewer, running the BCC
cross-section-of-firms short guide (v0.5). Full member journey: consent → quick
tick-box questions → ~10-min AI interview (voice **or** text) → one randomly
assigned follow-up module → optional company number → a personalised (mocked)
snapshot.

- **Text arm:** Claude Opus 4.8 (`claude-opus-4-8`) via Anthropic.
- **Voice arm:** Claude Opus 4.8 does the interviewing (same brain as text);
  OpenAI provides ears + mouth only — `whisper-1` speech-to-text + `tts-1`
  text-to-speech. (Native speech-to-speech via `gpt-4o-audio-preview` was the
  first choice but that model is gated and not on the current key.)
- **Instrument (source of truth):**
  `../../04_meetings_and_collateral/topic guides/prompts/prompt_firms_crosssection_SHORT_v0.5.md`
  (a copy is bundled here so the deployed repo is self-contained). Built from the
  guide `topic_guide_firms_crosssection_SHORT_DRAFT.md` v0.5.

## Files

| File | Role |
|---|---|
| `app.py` | Streamlit state machine (gate → landing → MCQ → modality → interview → company → snapshot → done) |
| `interview.py` | Prompt assembly, Claude text turn, control-code detection |
| `voice.py` | OpenAI voice turn (record → transcribe → respond → speak) |
| `snapshot.py` | Post-interview LLM extraction + mocked comparison snapshot |
| `config.py` | Models, partner, MCQ definitions, module metadata |
| `clients.py` | API-key resolution (Streamlit secrets → env) |
| `storage.py` | Best-effort per-session JSON transcript |
| `smoke_test.py` | Offline check of engine/flow logic (no API calls) |

## Run locally

```bash
# from this folder, using the project venv:
#   C:\Users\ASUS\.venvs\cas_prototype
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then fill in keys
streamlit run app.py
```

Or point keys at environment variables (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`,
`APP_PASSCODE`) instead of the secrets file. If `APP_PASSCODE` is unset the
passcode gate is skipped (dev mode).

## Deploy (Streamlit Community Cloud)

1. Push this `cas_prototype/` folder to a **private** GitHub repo (secrets are
   gitignored — they never leave your machine).
2. On share.streamlit.io, create an app pointing at `app.py`.
3. Add `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `APP_PASSCODE` under the app's
   **Secrets**.
4. Share the URL + passcode with Caterina.

Note: voice may be heavier than Community Cloud comfortably handles; if it's
laggy, host the voice arm on a small VM / Render instead.

## Before real fielding (not just a demo)

- Resolve consent placeholders: third-party **AI provider name + data-handling**,
  and the **[N]-week audio-retention** window.
- **Ethics clearance** for interviewing real BCC members.
- Swap ephemeral local `transcripts/` for durable, access-controlled storage.
- The snapshot comparison figures are **synthetic** — replace with a real baseline.
