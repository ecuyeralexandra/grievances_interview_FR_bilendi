"""Opening-line edit of 27 Oct 2026: keep the agent's first message in step with
the consent form Xavier revised that morning.

    python3 scripts/patch_first_message_2026-10-27.py            # preview, changes nothing
    python3 scripts/patch_first_message_2026-10-27.py --apply    # backs up, then patches UK and US

The consent form now says answers "may be accessed by our research team,
Anthropic and ElevenLabs", while both agents still opened with "this call is
being recorded and kept confidential to the research team". The clause is
dropped; the recording notice and "nothing you say is shared with your
employer or with anyone in government" stay.

Published like patch_procedure_2026-10-26.py: an agent PATCH on the branch that
pins the live prompt and workflow (both agents hold a stale agent-level draft),
then the whole config is compared before and after.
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
SWAP = ("this call is being recorded and kept confidential to the research team — nothing you say is shared",
        "this call is being recorded. Nothing you say is shared")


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
    """The config minus the first message and fields every new version changes on its own."""
    cfg = json.loads(json.dumps(cfg))
    for k in ("version_id", "metadata", "access_info"):
        cfg.pop(k, None)
    for p in (cfg.get("procedures") or {}).values():
        p.pop("version_id", None)
    cfg["conversation_config"]["agent"].pop("first_message", None)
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
        old = cfg["conversation_config"]["agent"]["first_message"]
        if old.count(SWAP[0]) != 1:
            raise SystemExit(f"{country}: opening clause not found exactly once (first message edited since?)")
        if json.dumps(cfg).count("confidential to the research team") != 1:
            raise SystemExit(f"{country}: the clause also appears outside the first message; check it by hand")
        new = old.replace(*SWAP)
        print(f"== {country} {cfg['version_id']}\n   now: {new[:230]}")
        if not args.apply:
            continue
        backups = Path(__file__).resolve().parent.parent / "agent_backups"
        backups.mkdir(exist_ok=True)
        (backups / f"{country}_{cfg['version_id']}_{stamp}_first_message.json").write_text(
            json.dumps(cfg, indent=1), encoding="utf-8")
        call(key, f"{agent}?branch_id={branch}",
             {"conversation_config": {"agent": {"first_message": new,
                                                "prompt": {"prompt": cfg["conversation_config"]["agent"]["prompt"]["prompt"]}}},
              "workflow": cfg["workflow"]})
        after = call(key, agent)
        ok = {
            "new version": after["version_id"] != cfg["version_id"],
            "first message reworded": after["conversation_config"]["agent"]["first_message"] == new,
            "rest of agent unchanged": comparable(after) == comparable(cfg),
        }
        print(f"   now {after['version_id']}: " + ", ".join(f"{k} {'OK' if v else 'FAILED'}" for k, v in ok.items()))
        if not all(ok.values()):
            print(f"   CHECK the agent; the backup is in {backups}")


if __name__ == "__main__":
    main()
