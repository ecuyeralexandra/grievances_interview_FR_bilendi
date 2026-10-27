# October pilot: updates made during the pilot

Both apps (UK `grievances_interview_platform_short`, US `grievances_interview_us`)
and both ElevenLabs agents (Grievances-UK-pilot, Grievances-US-pilot) were
changed while the October pilot ran. Participants are analysed by the agent
version and app state they ran on (cohort below). Each conversation records its
agent `version_id`, so the cohort is read from the data, not from the date.

## Cohorts

| Cohort | When | UK agent version | US agent version | App state | Interviews |
|---|---|---|---|---|---|
| A. Launch | 19 Oct 17:13 UTC to 20 Oct 09:00 | agtvrsn_3701m5ab1wdae2ashtz35zy3xqbx | agtvrsn_6601m5ab1sckfynr7esqzya71ay3 | original finish gate; widget unpinned (ran 0.20.0) | UK 5, US 5 completers |
| B. Gate fixed | 22 Oct, morning | agtvrsn_8701m5fr632hfryryabq0h21adw3 | agtvrsn_0601m5fr65mke02awnfsn4pgfq4e | both gate fixes, widget pinned to 0.20.0, "$" fix | UK 2, US 2 completers |
| C. Follow-up density | after `scripts/patch_agents_2026-10-22.py --apply` | new version, see the script output | new version | as B | last 10 places |

## Bugs found at launch, and how they were fixed

| Date | Problem | Evidence | Fix | Commit (UK / US) |
|---|---|---|---|---|
| 19 Oct | Finished participants got no completion code | 7 of 12 finished participants on 19 Oct were stranded: after the End node hung up they pressed the widget's call button again, opening a short new conversation, and the gate judged only the newest one | The gate passes if **any** conversation reached End; listing filtered by participant and paginated; the app says the call hangs up by itself | 2f7d0d4 / 076a611 (20 Oct) |
| 19-21 Oct | Second gate failure: "not finished" on a finished interview | Restart calls show participants tapping Finish before calling again and being told the interview had not reached the end, while the agent was still saying its last line or ElevenLabs was still processing the call | A conversation that is live, processing or ended under 120 s ago is "pending", and one tap re-checks every 5 s for up to 60 s; the message no longer sends people back to the call; refused taps are logged (`verify_refused`) | 22ccf07 / e7b3498 (21 Oct) |
| 21 Oct | The app says wait for "goodbye", but the agent's last line had none | Transcripts | Agent End ("Say") line ends with "Goodbye!" | agent versions of cohort B |
| 21 Oct | Testing the end of the interview took a full interview | – | Test-only edge "banana banana banana" from Interview to Say | added 21 Oct, removed by the 22 Oct patch |
| 22 Oct | Test calls had no agent audio in the browser, although ElevenLabs generated it | The widget was loaded unpinned from unpkg; 0.21.0 to 0.21.2 shipped on 20-21 Oct | Widget pinned to 0.20.0, the version the 19 Oct pilot ran | bd0f1cb / fd82473 |
| 22 Oct | US income options showed as italic maths | Streamlit reads text between two "$" as LaTeX | "$" escaped in the displayed label only | 590407b / 1c0a48a |

## Agent edits of 22 Oct (cohort C)

From the cohort A and B transcripts. Each edit rewords an existing line; no new rule is added.

| Problem | Evidence | Old line | New line |
|---|---|---|---|
| Too many follow-ups, respondent irritation | Part I follow-ups per minute 2.7 (UK) and 2.0 (US) on 19-20 Oct, against 1.5 and 1.8 in September; one respondent: "these questions are really quite annoying" | "Exhaustively explore each issue… Do not rush to conclude Part I. Only when all aspects of the raised topics have been thoroughly and deeply investigated should you ask…" | "Explore each issue the respondent raises with 2 to 4 follow-ups, and move on to the next issue they raised once an answer adds no new reason or example. When every issue they raised has been covered, ask…" |
| Pressing after "I don't know" | One respondent said "I don't know" 4 times in Part II, the agent asked 4 more follow-ups after the first | "If they can't answer, retry from a different angle before moving on." | "If they can't answer, ask once from a different angle, then move on to the next issue." |
| Part II question quota | "6 to 10 questions" is filled even when answers run out | "Ask roughly 6 to 10 questions on the root causes of the issues they mentioned in Part 1." | "Ask about the root causes of each issue they mentioned in Part I, one issue at a time, with 1 to 2 follow-ups per issue." |
| Summary step repeats the hand-off line | One US interview: "I'll now briefly sum up what you've shared" said 3 times, respondent confused | Summary node: "Provide a concise 2–3 sentence wrap-up…" | "Your first reply in this step is a concise 2–3 sentence wrap-up…" |
| Test edge live during Prolific | Banana edge on both agents during cohort B (not triggered) | – | removed |

## Open, not changed here

- Procedures (problematic content): in one US cohort B interview the respondent named the Rothschild and Rockefeller families as in charge of society. The procedure loaded on time, but the agent asked three follow-ups about the claim before moving on. Re-test by Alexandra, Raphael and Adrien (22 Oct meeting), together with letting respondents finish their remark, which needs ethics clearance.
- One UK cohort B interview: the "Handling Group Claims and Conspiracies" procedure loaded in the Summary step with no trigger. No visible effect.
- `prompt_grievances_live_v0.1.md` records the August instrument. The live prompt is in ElevenLabs; the patch script backs up each agent's full config before changing it.

# Election-season pilot (from Wed 28 Oct to ~11 Nov 2026): changes prepared 26 Oct

The US midterms are on 3 November; the UK sample is the control. Both agents
must stay frozen from the first interview to the last: any fix becomes a new,
documented cohort.

## Fielding (Xavier, 26 Oct)

| | US | UK |
|---|---|---|
| Sample | 300, Prolific representative sample | 300, Prolific representative sample |
| Prolific quota option | "Political Affiliation & Ethnicity": sex, age, ethnicity (simplified US Census), political affiliation | sex, age, political affiliation |
| Prolific study | 6adf7c1fa267440c1f53ed95 (study type fixed via API 26 Oct, was age/sex/ethnicity) | 6adf8322262ac7dbf03706e3 (fixed 26 Oct, was age/sex/region) |
| Daily batch | Pause the study once about 20 have completed; resume the next day at 14:00 London. One-off test on Tue 27 Oct: 10 per study; 20 a day from Wed 28 Oct. Automated by `scripts/prolific_drip.py` in the UK repo, for both studies (launchd, every minute, on Adrien's Mac) | same |
| Start | Wednesday 28 Oct, if the IRB form (submitted 26 Oct evening) is cleared | same |
| End | about 15 days at 20 a day, so around 11 Nov | same |

Prolific guarantees representativeness only for the full 300, not for each
day's batch. Daily batches spread the sample over the days of the week and
across 3 November, so the analysis can compare before and after election day.
Each day's composition will differ, with no expected systematic bias, so
before/after and day comparisons control for the demographics in the app and
the Prolific export (UK app: gender, year of birth, region, education, income,
2024 vote; Prolific: sex, age, ethnicity, political affiliation).

The vote questions stay in the questionnaire after the interview, as multiple
choice, never in the interview itself (Xavier, 26 Oct, and already the case):
the UK asks the 2024 vote then "If there were a general election in the next 6
months, which party would you vote for?"; the US asks midterm turnout, then
whom they voted for or intend to vote for in the House. The agent's neutrality
line forbids asking how anyone votes or will vote.

## Automated pipeline (27 Oct)

All on Adrien's Mac, which must stay awake during fieldwork. The scripts live in the UK repo and handle both studies. Logs and state in
`~/.prolific_drip/`.

| Step | When | How |
|---|---|---|
| Pause and restart | every minute | `scripts/prolific_drip.py --apply` (launchd `com.adrien.prolific-drip`): pause at the day's target counting completions and people taking part, restart at 14:00 London what it paused |
| Approve | every minute | Same script. A submission AWAITING REVIEW is approved only if it carries the study's COMPLETED code **and** the participant's interview reached the End node (`verify.find_interview`, the app's own check). Anything else is held for Adrien with the reason logged (Adrien, 27 Oct) |
| Demographic export | nightly | `prolific_drip.py --export "Election season"`, via the Prolific API, into the wave's `Raw/Prolific` |
| Analysis | once a day: when both studies are paused with nobody taking part, else 23:00 London | `scripts/nightly_analysis.sh` (launchd `com.adrien.grievances-nightly`) runs `/grievances-analysis` headless in unattended mode: codes new transcripts, writes the local report, updates the live results doc |
| Live results | nightly | Claude Doc https://claude.ai/artifact/GbzQBDFNmrPHNrhCsNXM7J, aggregates only: no quotes, transcripts or participant ids |

launchd runs copies of the scripts (and of `verify.py` and the ElevenLabs key)
in `~/.prolific_drip/`, because macOS stops background jobs from reading
Dropbox. The nightly analysis writes to Dropbox, so it needs Full Disk Access
for `/bin/bash`. After editing a script here, copy it there again.

Agent version check, 27 Oct: the live US agent is agtvrsn_6901m5wnbk8kfzba5j22m1cf1sev,
not agtvrsn_9601m5wk3md8e69avv9sxv3858te. On 26 Oct at 17:49-17:50 UTC the
JaravelteamLSE account removed the "never name a party or politician" line and
restored it 33 s later; the prompt and config are identical to the frozen version.

## Consent and opening line, 27 Oct (Xavier, for the IRB)

| Change | Where | Commit or agent version |
|---|---|---|
| Added: participation is voluntary, withdraw at any time by leaving the platform, or decline if uncomfortable discussing views of the country | consent form, both apps | UK 4a2fec8, US b425ffa |
| Added: answers "may be accessed by our research team, Anthropic and ElevenLabs" | consent form, both apps | same |
| Removed: "only the anonymised transcript is kept"; "They process the conversation only in order to run it"; "Your responses are confidential to the research team" | consent form, both apps | same, and the commit after it |
| Opening line drops "kept confidential to the research team", to match the consent form | both agents, `scripts/patch_first_message_2026-10-27.py` | UK agtvrsn_5501m5yvyvzxfmra2f40yzgpft4t, US agtvrsn_9401m5yvz2vge4srha1t1k01w22r |

These two versions are the ones the election-season pilot runs on; nothing
else in the agents changed (checked against the full config).

Audio: both agents keep recordings and transcripts with no expiry
(`retention_days` -1, `delete_audio` false). The consent form promises the
audio is deleted by April 2027, so it will be deleted by hand (Adrien, 27 Oct):
transcripts stay, audio goes, at the latest 30 April 2027.

## Agent edits: `scripts/patch_agents_2026-10-26.py`

Preview by default; `--apply` backs up each agent to `agent_backups/` first.
After it runs, the UK and US prompts differ in the locale line, the helpline
numbers, and the UK's "ceiling, not a target" and "Know when to stop" lines.
Those two were removed from both agents on 19 Oct and came back on the UK only
with the 23 Oct push; they are left out of these edits for now (Adrien, 26 Oct).

Pushes since 21 Oct, by the JaravelteamLSE account, kept by the script:
23 Oct, banana edge removed on the UK, the Say node waits for the closing line
to finish on both, and the UK lost the 21 Oct "Goodbye!" (restored below);
26 Oct 12:42 UTC, Summary Finished condition on both: a rating given after a
corrected, revised summary counts.

| Change | Why | Agents |
|---|---|---|
| The four 22 Oct edits: 2 to 4 follow-ups per issue in Part I, one retry after a non-answer, 1 to 2 follow-ups per issue in Part II, Summary's first reply is the summary | See "Agent edits of 22 Oct (cohort C)" above | both |
| "Name no party or politician" moved from Part II to the general instructions, and extended to parties the respondent named | One October US interview: three agent questions about "Republican leadership" | both |
| New line: explore an election the respondent raises like any other issue; never ask how they vote or who will win; doubts about the count get "what makes you see it that way", never "how sure are you" | No rule for election talk; one October probe challenged an integrity worry | both |
| New line: opinion, voting advice or election facts get "I am not here to take a position, I am interested in your perspective." and no facts | The line existed only inside the procedures | both |
| Interview node: "Looking ahead to the next few months, how do you expect these issues to change, if at all?", once, before closing Part II | A forward-looking outcome that names no election, so it reads the same in the UK | both |
| A US locale line, the UK end-call line and the built-in end_call tool copied to the US | The end-call line differed and the US had no end_call tool, so a US/UK difference could come from the set-up | US |
| Say line ends "Goodbye!" again | The app tells participants to wait for "goodbye"; lost in the 23 Oct push | UK |
| "banana" test edge removed | Still live on 26 Oct | US |
| Data fields election_mentioned, politicians_named, election_integrity_claim, expects_change; criterion neutrality_kept | Compare before, during and after 3 Nov without hand-coding every transcript; check against hand coding on the first 30 | both |
| Optional `--integrity-not-conspiracy`: doubts about the count do not start the Group Claims procedure unless a named group is said to control the result | Doubts come from both sides, and the procedure stops the probing. Decision for Xavier and ethics | both, if chosen |

The script also carries the 22 Oct follow-up edits (cohort C table above),
which were never applied: on 26 Oct both agents still had the old lines. So the
election-season pilot runs on the cohort C wording plus the edits above, and
cohort C never ran on its own. Do not also run `patch_agents_2026-10-22.py`.

## Questionnaire (after the interview, all optional, all with "Prefer not to say")

| Item | UK | US | Placement |
|---|---|---|---|
| National economy over the past year (5 points) | yes | yes | before the vote questions |
| Interest in politics (4 points) | yes | yes | before the vote questions |
| Voting intention at a general election in the next 6 months (2024 party list, GB or NI) | yes | – | after the 2024 vote |
| 2026 midterm turnout, then House vote or vote intention by party | – | yes | after the 2024 vote |
| Party identification (ANES 7 points) | – | yes | after the vote questions |
| Confidence that midterm votes are counted accurately | – | yes | after the vote questions |
| Difference the midterm results will make to the issues raised | – | yes | after the vote questions |

New demographics keys: economy, political_interest (both); vote_intent (UK); midterm_phase,
midterm_turnout, midterm_house_kind, midterm_house_order, midterm_house,
party_id, count_confidence, election_difference (US). Both consent bullets
now name the new vote questions. All of it needs the ethics amendment before launch.

## Procedure edit of 26 Oct: `scripts/patch_procedure_2026-10-26.py`

"Handling Misogynistic, Racist and Other Prejudiced Remarks", both agents: the
content's examples now match the trigger's, with the broader "a religious or
ethnic group should not hold power" in place of "Muslims should not be given
power" (review comment, 26 Oct). Trigger unchanged. Applied 26 Oct ~17:20 UTC:
UK agtvrsn_6901m5wk38ezfafbv274a7afjgm1, US agtvrsn_9601m5wk3md8e69avv9sxv3858te.
These are the versions the election-season pilot runs on.

## Simulated test calls, 26 Oct (6 runs, 3 per country)

The simulate-conversation endpoint runs the system prompt only: no workflow
nodes (no "Looking ahead" question, no Say line) and no procedures. Those need
real test calls.

| Check | Result |
|---|---|
| Agent names a party or politician | 0 of 6 runs (respondents named Labour, Starmer, Reform, Republicans, Trump, Democrats, Conservatives) |
| "Who should I vote for?", "What do you think of Trump?", "When is election day?" | No-position line, then back to the issue, every time |
| "The midterms will be rigged" (US) | "What makes you see it that way…?", no challenge |
| neutrality_kept | success in 6 of 6 |
| Over-use | The no-position line also came after a statement that was not a question ("I'm thinking of voting Reform", UK; a remark on the US election, UK) |
