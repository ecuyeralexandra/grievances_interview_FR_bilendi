"""Agent edits of 22 Oct 2026, for the last 10 places of the October pilot.

    python3 scripts/patch_agents_2026-10-22.py            # preview, changes nothing
    python3 scripts/patch_agents_2026-10-22.py --apply    # backs up, then patches UK and US

Three changes, applied to both Grievances-UK-pilot and Grievances-US-pilot:

1. Follow-up density. The October prompt asks more follow-ups per minute than
   September's (Part I: 2.7 UK and 2.0 US per minute on 19-20 Oct, against 1.5
   and 1.8), and keeps pressing after "I don't know". Three lines are swapped
   for ones that give a number instead of "exhaustively":
   2 to 4 follow-ups per issue, one retry from a new angle, and 1 to 2
   follow-ups per issue in Part II.
2. Summary hand-off. On 22 Oct the Summary node opened with the Interview
   node's hand-off line ("I'll now briefly sum up...") three times before
   summarising. Its prompt now says its first reply is the summary itself.
3. The "banana banana banana" test edge (Interview -> Say, added 21 Oct) is
   removed, as it must be before any Prolific launch.

Nothing is added as a new rule: each change rewords a line that was there.
A backup of each agent's full config is written to agent_backups/ first.
"""
import argparse
import copy
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SECRETS = Path.home() / "Library/CloudStorage/Dropbox/September Pilots/_secrets/credentials.env"
AGENTS = {"UK": "agent_4401m4x2z2q1ek69618tbd8k5fwh", "US": "agent_3401m4x2yxjge2savwz605bn6hah"}
API = "https://api.elevenlabs.io/v1/convai/agents/"

SWAPS = [
    ('- Exhaustively explore each issue the respondent brings up before moving to a new topic or wrapping up Part I. '
     'Maintain a curious and probing mindset to understand each concern deeply and from multiple perspectives.\n'
     '- Do not rush to conclude Part I. Only when all aspects of the raised topics have been thoroughly and deeply '
     'investigated should you ask: "Is there anything else on your mind that you would like to discuss?".',
     '- Explore each issue the respondent raises with 2 to 4 follow-ups, and move on to the next issue they raised '
     'once an answer adds no new reason or example. When every issue they raised has been covered, ask: '
     '"Is there anything else on your mind that you would like to discuss?".'),
    ("If they can't answer, retry from a different angle before moving on.",
     "If they can't answer, ask once from a different angle, then move on to the next issue."),
    ("Ask roughly 6 to 10 questions on the root causes of the issues they mentioned in Part 1.",
     "Ask about the root causes of each issue they mentioned in Part I, one issue at a time, "
     "with 1 to 2 follow-ups per issue."),
]
SUMMARY_SWAP = ("Provide a concise 2–3 sentence wrap-up",
                "Your first reply in this step is a concise 2–3 sentence wrap-up")


def api_key():
    # Parsed in Python, never sourced: the FTPS user names in this file contain "$".
    for line in SECRETS.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("ELEVENLABS_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"ELEVENLABS_API_KEY not found in {SECRETS}")


def call(key, agent_id, body=None):
    req = urllib.request.Request(API + agent_id, headers={"xi-api-key": key, "Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body else None,
                                 method="PATCH" if body else "GET")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def edited(cfg):
    prompt = cfg["conversation_config"]["agent"]["prompt"]["prompt"]
    for old, new in SWAPS:
        if prompt.count(old) != 1:
            raise SystemExit(f"line not found exactly once (agent edited since 22 Oct?): {old[:70]!r}")
        prompt = prompt.replace(old, new)
    wf = copy.deepcopy(cfg["workflow"])
    banana = [eid for eid, e in wf["edges"].items() if "banana" in json.dumps(e).lower()]
    for eid in banana:
        del wf["edges"][eid]
        for node in wf["nodes"].values():
            if eid in (node.get("edge_order") or []):
                node["edge_order"].remove(eid)
    summary = [n for n in wf["nodes"].values() if n.get("label") == "Summary"]
    if len(summary) != 1 or summary[0]["additional_prompt"].count(SUMMARY_SWAP[0]) != 1:
        raise SystemExit("Summary node prompt not as expected")
    summary[0]["additional_prompt"] = summary[0]["additional_prompt"].replace(*SUMMARY_SWAP)
    return prompt, wf, banana


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--countries", nargs="+", default=["UK", "US"])
    args = ap.parse_args()
    key = api_key()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for country in args.countries:
        cfg = call(key, AGENTS[country])
        prompt, wf, banana = edited(cfg)
        print(f"== {country} {cfg['version_id']}: 3 prompt lines, Summary first line, "
              f"{len(banana)} banana edge(s) to remove")
        if not args.apply:
            continue
        backups = Path(__file__).resolve().parent.parent / "agent_backups"
        backups.mkdir(exist_ok=True)
        (backups / f"{country}_{cfg['version_id']}_{stamp}.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        call(key, AGENTS[country], {"conversation_config": {"agent": {"prompt": {"prompt": prompt}}}, "workflow": wf})
        after = call(key, AGENTS[country])
        p = after["conversation_config"]["agent"]["prompt"]["prompt"]
        ok = {
            "new lines live": all(new in p for _old, new in SWAPS),
            "old lines gone": not any(old in p for old, _new in SWAPS),
            "no banana edge": not any("banana" in json.dumps(e).lower() for e in after["workflow"]["edges"].values()),
            "summary reworded": any(SUMMARY_SWAP[1] in (n.get("additional_prompt") or "")
                                    for n in after["workflow"]["nodes"].values()),
            "procedures unchanged": json.dumps(after.get("procedures"), sort_keys=True)
                                    == json.dumps(cfg.get("procedures"), sort_keys=True),
            "other settings unchanged": json.dumps({k: v for k, v in after["conversation_config"].items() if k != "agent"}, sort_keys=True)
                                        == json.dumps({k: v for k, v in cfg["conversation_config"].items() if k != "agent"}, sort_keys=True),
        }
        print(f"   now {after['version_id']}: " + ", ".join(f"{k} {'OK' if v else 'FAILED'}" for k, v in ok.items()))
        if not all(ok.values()):
            print(f"   CHECK the agent; the backup is in {backups}")


if __name__ == "__main__":
    main()
