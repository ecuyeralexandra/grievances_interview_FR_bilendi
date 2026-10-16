# Grievances interview app

Voice-only AI interview for the LSE study on political grievances: what people
think has gone wrong in the country, who they hold responsible, and what they
think would change it. Streamlit front end; the interview itself runs on an
ElevenLabs agent with Claude as the LLM.

Participant journey: passcode gate -> consent -> live voice interview ->
demographics -> thank you.

Derived from the Resolution Foundation / LSE AI-at-work platform. Tag
`base-resolution` marks the fork point; `git diff base-resolution` shows
everything the two projects no longer share. `upstream-resolution` is the parent
repo, fetch only: its push URL is set to `DISABLED` so a grievances commit cannot
land there.

## Files

| File | Role |
|---|---|
| `app.py` | Streamlit state machine (gate -> landing -> live -> demographics -> done) |
| `config.py` | Wave dict, demographics option lists, vote ballot and its order, ZIP rule |
| `clients.py` | Secret resolution (passcode, ElevenLabs agent id, completion URL) |
| `live_voice.py` | Embeds the ElevenLabs Convai widget, injects dynamic variables |
| `verify.py` | Server-side check that the interview actually finished. Load-bearing: `app.py` gates the completion code on it |
| `storage.py` | Per-session JSON record |
| `smoke_test.py` | Offline check of config / live_voice / clients / verify (no API calls) |

`prompt_grievances_live_v0.1.md` is the repo's record of the instrument. **It is
not read at runtime.** The version that runs is pasted into the ElevenLabs
dashboard, so the two can drift.

## How this differs from the parent project

- **No pre-interview question page.** The parent asked eight questions up front
  and fed them to the agent as `CAPTURED_VARS`. This study opens the interview
  cold so nothing can prime what the respondent says, `WAVE["mcq"]` is empty and
  `CAPTURED_VARS` renders as `(none captured)`. The variable is still sent:
  ElevenLabs fails a conversation outright if the prompt references a variable
  that was not supplied.
- **One workflow node instead of five.** The parent ran a subagent node per
  interview stage. Here the workflow is Start -> Interview -> End, with the
  Interview node left blank so it inherits the base agent's prompt, and the whole
  outline living in that one prompt. The End node is kept deliberately:
  `verify.reached_end` accepts only the `end_call` reason a workflow End node
  supplies, so removing it would mean no participant could ever be verified.
  The dashboard prompt therefore tells the agent never to call `end_call` on a
  normal close.
- **US participants only.** The demographics are a US version: state and 5-digit
  ZIP code for location, US education and income bands, born in the US derived
  from country of birth.
- **Vote recall added**, for the presidential election of 5 November 2024.
  Candidates are shown in a random order per respondent, and the order shown is
  saved as `vote_2024_order`.

## Secrets

The parent project's `_WORKER` suffix has been dropped: this repo serves one
study, so the qualifier said nothing. The names now match the parent's on two
keys, so nothing stops the wrong value being pasted in. Check the agent id
against the dashboard before fielding: pointing this app at the parent's agent
would file grievances calls in the AI-at-work conversation log.

| Secret | Purpose |
|---|---|
| `PASSCODE` | Gates the link. If unset the gate is skipped (dev only). |
| `ELEVENLABS_AGENT_ID` | Required. Must be the **grievances** agent, not the parent study's. |
| `PROLIFIC_COMPLETION_URL` | Study-specific redirect that registers the submission. |
| `ELEVENLABS_API_KEY` | Required in the field: without it the app cannot confirm an interview happened. |
| `ELEVENLABS_DEBUG` | `"1"` logs the full conversation JSON on each check. Leave off in the field: the logs would contain what participants said. |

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
https://grievancesinterviewplatform.streamlit.app/?pc=<PASSCODE>&PROLIFIC_PID={{%PROLIFIC_PID%}}&STUDY_ID={{%STUDY_ID%}}&SESSION_ID={{%SESSION_ID%}}
```

`pc` matching `PASSCODE` skips the gate so participants type nothing. It is not a
secret: it appears on the Prolific study page and in browser history. Its only
job is to stop the link being casually shared. All three Prolific IDs are
recorded in the session row; `PROLIFIC_PID` is the join key.

## Not ready for fielding

These are blocking, not cosmetic:

1. **The exit condition is uncalibrated and untested end to end.** The single
   edge out of the Interview node is
   `(turns >= 10 AND llm("...delivered its closing thanks")) OR (turns >= 40)`.
   Both numbers are placeholders: it is not established whether
   `system__current_subagent_turns` counts exchanges or individual messages. Read
   exchange counts off three real transcripts, then set the floor near two thirds
   of the median and the ceiling near one and a half times it. Before calibrating,
   drop the floor to 2 for a single call, reach End, tap Finish, and confirm
   `verify.find_interview` returns `complete` rather than `unfinished`. That is
   the one check that proves the workflow and the app agree.
2. **No durable storage.** `storage.save_session` writes to `./transcripts`,
   which is ephemeral on Streamlit Community Cloud. Every restart loses the
   demographics collected so far.
3. **Consent needs two things settled.** The audio-retention date is inherited
   from the parent study and has not been checked against the ElevenLabs
   workspace retention setting. And this study records political opinions and
   vote choice, which are special category data under UK GDPR Article 9: that
   needs an Article 9 condition and its own ethics approval. The parent study's
   approval does not cover it.
4. **LSE ethics clearance** for interviewing real Prolific participants about
   their political views.
5. **Agent config lives in the dashboard.** `prompt_grievances_live_v0.1.md` is
   the record, and keeping the two in step is manual. The model, temperature and
   first message are not version controlled here at all.
6. **ElevenLabs tooling lives outside the repo**, in
   `Interviews Grievances/Platform/elevenlabs`, mirroring the parent project.
   Dropbox gives that folder no history, so anything applied to the live agent
   should be recorded in a README there.
