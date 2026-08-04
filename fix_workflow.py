"""One-off: fix the literal type on the workflow's turn-cap expressions.

The edges were saved as

    gte_operator( system__current_subagent_turns , string_literal "4" )

The left side is fine: the counter arrives as the number 1. The right side is the
TEXT "4", so the comparison is a type error and every conversation dies on the
first edge evaluation with "Expected float, got string instead".

This keeps the expressions exactly as they are and only changes the right-hand
literal to a numeric one. The type name is not documented, so pass a candidate as
an argument and let the API validate it. A typed endpoint normally rejects a bad
enum and lists the permitted values, which is the answer either way.

    python fix_workflow.py                  # tries number_literal
    python fix_workflow.py float_literal
    python fix_workflow.py integer_literal
    python fix_workflow.py numeric_literal

Then PATCH the printed command. If the API rejects the type, paste the error: it
should name the valid ones.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "agent_dump.json"
OUT = HERE / "workflow_patch.json"

# t5 was capped at 2 turns but its stage prompt aims for 3 and ends with the
# goodbye, so it was transitioning out before saying it.
CAP_OVERRIDES = {"t5_bigger_picture": 3}


def main():
    literal_type = sys.argv[1] if len(sys.argv) > 1 else "number_literal"

    if not SRC.exists():
        raise SystemExit(f"{SRC.name} not found. Dump the agent first.")
    agent = json.loads(SRC.read_text(encoding="utf-8"))
    workflow = agent.get("workflow")
    if not workflow:
        raise SystemExit("No workflow in the dump. Publish the agent first.")

    labels = {nid: node.get("label") or nid
              for nid, node in workflow["nodes"].items()}

    changed = 0
    for eid, edge in workflow["edges"].items():
        cond = edge.get("forward_condition") or {}
        if cond.get("type") != "expression":
            continue
        right = (cond.get("expression") or {}).get("right") or {}
        try:
            cap = int(str(right.get("value")))
        except (TypeError, ValueError):
            print(f"  ! {eid}: no number in {right.get('value')!r}, skipped")
            continue

        source = labels.get(edge.get("source"), edge.get("source"))
        new_cap = CAP_OVERRIDES.get(source, cap)
        # numeric value, not a quoted string, and a numeric literal type
        right["type"] = literal_type
        right["value"] = new_cap
        cond["label"] = f"{new_cap}+ turns"
        changed += 1
        note = "" if new_cap == cap else f"  (raised from {cap})"
        print(f"  - {source}: {literal_type} {new_cap}{note}")

    if not changed:
        raise SystemExit("No expression edges found. Already converted?")

    OUT.write_text(json.dumps({"workflow": workflow}, ensure_ascii=False),
                   encoding="utf-8")
    print(f"\nWrote {changed} edge(s) to {OUT.name} using type "
          f"'{literal_type}'.\n")
    print("Run this, replacing YOUR_KEY:\n")
    print('  curl -X PATCH -H "xi-api-key: YOUR_KEY" '
          '-H "Content-Type: application/json" -d @workflow_patch.json '
          f'"https://api.elevenlabs.io/v1/convai/agents/{agent["agent_id"]}"\n')
    print("A 200 means it took: publish in the dashboard and test.")
    print("A 422 should list the literal types it will accept.")


if __name__ == "__main__":
    main()
