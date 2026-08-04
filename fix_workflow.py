"""One-off: fix the workflow's turn-cap expressions, and optionally speed up testing.

WHY THIS EXISTS
The edges were saved as

    gte_operator( system__current_subagent_turns , string_literal "4" )

The left side is fine: the counter arrives as the number 1. The right side is the
TEXT "4", so the comparison is a type error and every conversation dies on the
first edge evaluation with "Expected float, got string instead". This rewrites the
right-hand side as a numeric literal.

IMPORTANT: this PATCHes the live main branch. Do NOT press Publish afterwards, or
the dashboard's stale draft overwrites the fix. Hard-refresh the editor first if
you need to work in it.

Usage:
    python fix_workflow.py                    # real caps: 4,5,3,3,3
    python fix_workflow.py number_literal 1   # every cap 1: walks to End in 5 turns
    python fix_workflow.py float_literal      # if the API rejects number_literal

The second form is the fast way to reach the End node and test the app's Finish
gate. Re-run without the cap argument to restore the real caps before fielding.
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

# The banana shortcut's LLM condition never fires while an expression edge sits
# ahead of it in edge_order. Shortening it and moving it to the front tests
# whether order is what decides.
SHORTCUT_CONDITION = "The respondent said the word banana."


def main():
    literal_type = sys.argv[1] if len(sys.argv) > 1 else "number_literal"
    force_cap = int(sys.argv[2]) if len(sys.argv) > 2 else None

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

        # Shorten the test shortcut's condition: a single plain sentence gives
        # the routing model less room to disagree with itself.
        if cond.get("type") == "llm" and "banana" in (
                cond.get("condition") or "").lower():
            cond["condition"] = SHORTCUT_CONDITION
            print(f"  - shortcut: condition simplified")
            continue

        if cond.get("type") != "expression":
            continue
        right = (cond.get("expression") or {}).get("right") or {}
        try:
            cap = int(str(right.get("value")))
        except (TypeError, ValueError):
            print(f"  ! {eid}: no number in {right.get('value')!r}, skipped")
            continue

        source = labels.get(edge.get("source"), edge.get("source"))
        new_cap = force_cap if force_cap else CAP_OVERRIDES.get(source, cap)
        right["type"] = literal_type
        right["value"] = new_cap
        cond["label"] = f"{new_cap}+ turns"
        changed += 1
        note = "" if new_cap == cap else f"  (was {cap})"
        print(f"  - {source}: {literal_type} {new_cap}{note}")

    # Put LLM-condition edges first in each node's edge_order, so an expression
    # cannot shadow them.
    for nid, node in workflow["nodes"].items():
        order = node.get("edge_order") or []
        if len(order) < 2:
            continue
        def is_llm(eid):
            c = (workflow["edges"].get(eid) or {}).get("forward_condition") or {}
            return c.get("type") == "llm"
        reordered = [e for e in order if is_llm(e)] + \
                    [e for e in order if not is_llm(e)]
        if reordered != order:
            node["edge_order"] = reordered
            print(f"  - {labels.get(nid, nid)}: LLM edges moved ahead of "
                  f"expression edges")

    if not changed:
        raise SystemExit("No expression edges found. Already converted?")

    OUT.write_text(json.dumps({"workflow": workflow}, ensure_ascii=False),
                   encoding="utf-8")
    print(f"\nWrote {changed} edge(s) to {OUT.name} using '{literal_type}'"
          + (f", every cap forced to {force_cap}" if force_cap else "") + ".\n")
    print("Run this, replacing YOUR_KEY:\n")
    print('  curl -X PATCH -H "xi-api-key: YOUR_KEY" '
          '-H "Content-Type: application/json" -d @workflow_patch.json '
          f'"https://api.elevenlabs.io/v1/convai/agents/{agent["agent_id"]}"\n')
    print("Then DO NOT press Publish. Test straight away.")


if __name__ == "__main__":
    main()
