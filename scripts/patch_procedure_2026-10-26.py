"""Procedure edit of 26 Oct 2026: make the examples in "Handling Misogynistic,
Racist and Other Prejudiced Remarks" match its trigger.

    python3 scripts/patch_procedure_2026-10-26.py            # preview, changes nothing
    python3 scripts/patch_procedure_2026-10-26.py --apply    # backs up, then patches UK and US

The trigger gives "women should stay at home or do not deserve power; a
religious or ethnic group should not hold power", but the content's examples
were "women should stay at home", "women don't deserve power", "Muslims should
not be given power". Review comment (26 Oct): make them consistent, and use the
broader "religious or ethnic group". The content now uses the trigger's
examples; the trigger is unchanged.

Procedures are edited as a per-user draft, then published as a new agent
version. Both agents also hold an old agent-level draft (22 Oct), so instead of
the documented empty-body publish, the publish call pins the live prompt and
workflow, and the whole config is compared before and after.
"""
import argparse
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SECRETS = Path.home() / "Library/CloudStorage/Dropbox/September Pilots/_secrets/credentials.env"
AGENTS = {"UK": ("agent_4401m4x2z2q1ek69618tbd8k5fwh", "agtbrch_5501m4x2z3rrfzkv1amgmxjj51pm"),
          "US": ("agent_3401m4x2yxjge2savwz605bn6hah", "agtbrch_7901m4x2yyjtfambxpspaxkakaxb")}
API = "https://api.elevenlabs.io/v1/convai/agents/"
NAME = "Handling Misogynistic, Racist and Other Prejudiced Remarks"
SWAP = ('(for example "women should stay at home", "women don\'t deserve power", "Muslims should not be given power")',
        '(for example "women should stay at home", "women don\'t deserve power", "a religious or ethnic group should '
        'not hold power")')


def api_key():
    # Parsed in Python, never sourced: the FTPS user names in this file contain "$".
    for line in SECRETS.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("ELEVENLABS_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"ELEVENLABS_API_KEY not found in {SECRETS}")


def call(key, path, body=None):
    req = urllib.request.Request(API + path, headers={"xi-api-key": key, "Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None,
                                 method="PATCH" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def comparable(cfg):
    """The config minus fields every new version changes on its own."""
    cfg = json.loads(json.dumps(cfg))
    for k in ("version_id", "metadata", "access_info"):
        cfg.pop(k, None)
    for p in (cfg.get("procedures") or {}).values():
        p.pop("version_id", None)
    return json.dumps(cfg, sort_keys=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--countries", nargs="+", default=["UK", "US"])
    args = ap.parse_args()
    key = api_key()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for country in args.countries:
        agent, branch = AGENTS[country]
        cfg = call(key, agent)
        pid = [k for k, p in cfg["procedures"].items() if p["name"] == NAME]
        if len(pid) != 1:
            raise SystemExit(f"{country}: procedure {NAME!r} not found exactly once")
        pid = pid[0]
        procs = f"{agent}/branches/{branch}/procedures/{pid}"
        live, draft = call(key, procs), call(key, procs + "/draft")
        if (draft.get("content"), draft.get("trigger")) != (live.get("content"), live.get("trigger")):
            raise SystemExit(f"{country}: the procedure draft holds unpublished edits; publish or discard them first")
        if live["content"].count(SWAP[0]) != 1:
            raise SystemExit(f"{country}: example line not found exactly once (procedure edited since 26 Oct?)")
        content = live["content"].replace(*SWAP)
        print(f"== {country} {cfg['version_id']}: content example line reworded, trigger unchanged")
        if not args.apply:
            continue
        backups = Path(__file__).resolve().parent.parent / "agent_backups"
        backups.mkdir(exist_ok=True)
        (backups / f"{country}_{cfg['version_id']}_{stamp}_procedure.json").write_text(
            json.dumps({"agent": cfg, "procedure": live}, indent=1), encoding="utf-8")
        call(key, procs + "/draft", {"name": live["name"], "type": live["type"], "trigger": live["trigger"],
                                     "content": content})
        call(key, f"{agent}?branch_id={branch}",
             {"conversation_config": {"agent": {"prompt": {"prompt": cfg["conversation_config"]["agent"]["prompt"]["prompt"]}}},
              "workflow": cfg["workflow"]})
        after, proc_after = call(key, agent), call(key, procs)
        ok = {
            "new version": after["version_id"] != cfg["version_id"],
            "content reworded": proc_after["content"] == content,
            "trigger unchanged": proc_after["trigger"] == live["trigger"],
            "rest of agent unchanged": comparable(after) == comparable(cfg),
        }
        print(f"   now {after['version_id']}: " + ", ".join(f"{k} {'OK' if v else 'FAILED'}" for k, v in ok.items()))
        if not all(ok.values()):
            print(f"   CHECK the agent; the backup is in {backups}")


if __name__ == "__main__":
    main()
