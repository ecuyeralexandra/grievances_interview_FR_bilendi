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

It also inserts the dedicated non-user node (t2b_non_user) between t2 and t5.
See ensure_non_user_node for why.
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
SHORTCUT_EDGE_ID = "edge_test_shortcut_banana"

# --- non-user branch ------------------------------------------------------
# t2's No_AI_use edge jumped straight to t5. That edge carries no turn floor,
# so a respondent who made their non-use clear on turn one skipped the branch
# content sitting at the END of t2's prompt: the "what share, if any" number
# and the Topic 3 reframe. With no backward edges, both were then unreachable,
# and it hit the non-user subsample specifically. Giving the branch its own
# node guarantees the content executes.
NON_USER_LABEL = "t2b_non_user"
NON_USER_NODE_ID = "node_t2b_non_user"
NON_USER_EDGE_IN = "edge_t2_to_t2b_non_user"
NON_USER_EDGE_OUT = "edge_t2b_non_user_to_t5"
NON_USER_CAP = 4
NON_USER_POSITION = {"x": -30.0, "y": -20.0}
NON_USER_CONDITION = ("The respondent has made clear that AI has not really "
                      "entered their work.")

# Wording follows prompt_worker_live_v0.2.md's non-user branch. The exact
# phrasing of the number question for non-users is a research-design choice:
# the main instrument anchors on pre-AI time, which does not apply here.
NON_USER_PROMPT = """## This stage: the non-user path. Aim for about four exchanges.
The respondent has made clear that AI has not really entered their work. Do NOT ask for an instance of AI use, and do NOT repeat the previous stage's opening question.
GOAL: a genuine account of why AI has not entered their work, plus the time-share number asked as "what share, if any". Say once, plainly, that their experience is just as useful to the research as someone for whom AI has changed everything, then move on; don't reassure repeatedly.
ESTABLISH (pursue what their answer opens):
1. What's behind it \u2014 tried it and stopped, not for them, not allowed, or it just hasn't come up.
2. Where they could picture it fitting, if anywhere.
3. If they're not confident with AI, don't presume they are \u2014 what's made it hard, and what would help.
THEN ask for the number, framed as a share if any:
"And roughly what share of your work, if any, does an AI tool play some part in now?"
- Ask the question and actually wait for their answer.
- If they can't put a number on it, offer the scale in plain words, not percentages: none at all, a tiny bit, about ten per cent, or more than that.
- "None" is a complete and useful answer. Rough is fine \u2014 don't labour it.
THEN ask why they think it hasn't come in, rather than negating the original question ("how did AI end up NOT being part of your work" reads awkwardly):
"What's behind that, do you think \u2014 never really needed it, tried it and decided against it, or just hasn't come up?"
"""

# The full branch text now lives in the node above. What stays in t2 is a
# holding instruction covering the single turn between the respondent making
# their non-use clear and the edge firing.
T2_BRANCH_PREFIX = "BRANCH \u2014 non-user"
T2_BRANCH_HOLDING = (
    "BRANCH \u2014 non-user (their answer shows AI hasn't really entered their "
    "work): Don't push for an instance. Acknowledge warmly, say their "
    "experience is just as useful to the research, and ask nothing further on "
    "it \u2014 the next stage handles it.")


def ensure_shortcut(workflow, labels):
    """Guarantee a banana edge from the first stage straight to the End node.

    A PATCH replaces the workflow wholesale, so an edge added in the dashboard
    vanishes the moment we patch from a dump that predates it. Creating it here
    means it survives every patch.
    """
    first = next((nid for nid, n in workflow["nodes"].items()
                  if (n.get("label") or "") == "t1_work"), None)
    end = next((nid for nid, n in workflow["nodes"].items()
                if n.get("type") == "end"), None)
    if not (first and end):
        print("  ! could not find t1_work or an end node, shortcut not added")
        return
    workflow["edges"][SHORTCUT_EDGE_ID] = {
        "source": first,
        "target": end,
        "forward_condition": {
            "label": "TEST SHORTCUT - DELETE BEFORE FIELDING",
            "type": "llm",
            "condition": SHORTCUT_CONDITION,
        },
        "backward_condition": None,
    }
    order = workflow["nodes"][first].get("edge_order") or []
    order = [e for e in order if e != SHORTCUT_EDGE_ID]
    workflow["nodes"][first]["edge_order"] = [SHORTCUT_EDGE_ID] + order
    print("  - shortcut edge t1_work -> End created, first in edge_order")


def ensure_non_user_node(workflow):
    """Give the non-user branch its own node between t2 and t5.

    Idempotent, and locates nodes by label rather than id, so it is safe to
    run repeatedly and safe against a freshly re-dumped agent.
    """
    def by_label(label):
        return next((nid for nid, n in workflow["nodes"].items()
                     if (n.get("label") or "") == label), None)

    t2 = by_label("t2_ai_today")
    t5 = by_label("t5_bigger_picture")
    if not (t2 and t5):
        print("  ! could not find t2_ai_today or t5_bigger_picture, "
              "non-user node not added")
        return

    workflow["nodes"][NON_USER_NODE_ID] = {
        "type": "override_agent",
        "position": dict(NON_USER_POSITION),
        "edge_order": [NON_USER_EDGE_OUT],
        "conversation_config": {
            "turn": {"turn_eagerness": None, "spelling_patience": None,
                     "speculative_turn": None,
                     "retranscribe_on_turn_timeout": None},
            "tts": {"voice_id": None},
            "conversation": {"client_events": None},
            "agent": {"prompt": {"prompt": None, "llm": None,
                                 "built_in_tools": {}}},
        },
        "additional_prompt": NON_USER_PROMPT,
        "additional_knowledge_base": [],
        "additional_tool_ids": [],
        "label": NON_USER_LABEL,
        "entry_behavior": "auto",
        "forced_tool_name": None,
    }

    # Retarget t2's existing LLM edge rather than replacing it, so the
    # dashboard's per-edge analytics history survives.
    existing = [eid for eid, e in workflow["edges"].items()
                if e.get("source") == t2
                and ((e.get("forward_condition") or {}).get("type") == "llm")
                and eid != NON_USER_EDGE_OUT]
    if existing:
        for eid in existing:
            workflow["edges"][eid]["target"] = NON_USER_NODE_ID
            print(f"  - {eid} retargeted: t2_ai_today -> {NON_USER_LABEL}")
        in_edges = existing
    else:
        workflow["edges"][NON_USER_EDGE_IN] = {
            "source": t2,
            "target": NON_USER_NODE_ID,
            "forward_condition": {"label": "No_AI_use", "type": "llm",
                                  "condition": NON_USER_CONDITION},
            "backward_condition": None,
        }
        in_edges = [NON_USER_EDGE_IN]
        print(f"  - LLM edge t2_ai_today -> {NON_USER_LABEL} created")

    workflow["edges"][NON_USER_EDGE_OUT] = {
        "source": NON_USER_NODE_ID,
        "target": t5,
        "forward_condition": {
            "label": f"{NON_USER_CAP}+ turns",
            "type": "expression",
            "expression": {
                "type": "gte_operator",
                "left": {"type": "dynamic_variable",
                         "name": "system__current_subagent_turns"},
                "right": {"type": "number_literal", "value": NON_USER_CAP},
            },
        },
        "backward_condition": None,
    }
    print(f"  - {NON_USER_LABEL} -> t5_bigger_picture at "
          f"{NON_USER_CAP}+ turns")

    order = [e for e in (workflow["nodes"][t2].get("edge_order") or [])]
    for eid in in_edges:
        if eid not in order:
            order.append(eid)
    workflow["nodes"][t2]["edge_order"] = order

    # Trim the branch text out of t2, now that the new node carries it.
    node = workflow["nodes"][t2]
    prompt = node.get("additional_prompt") or ""
    start = prompt.find(T2_BRANCH_PREFIX)
    if start == -1:
        print("  ! t2's BRANCH paragraph not found, left as is")
    else:
        end = prompt.find("\nFALLBACK", start)
        if end == -1:
            end = len(prompt)
        node["additional_prompt"] = (prompt[:start] + T2_BRANCH_HOLDING
                                     + prompt[end:])
        print("  - t2_ai_today BRANCH paragraph trimmed to a holding line")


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

    ensure_shortcut(workflow, labels)
    ensure_non_user_node(workflow)

    # Refresh: the non-user node did not exist when labels was built.
    labels = {nid: node.get("label") or nid
              for nid, node in workflow["nodes"].items()}

    changed = 0
    for eid, edge in workflow["edges"].items():
        cond = edge.get("forward_condition") or {}

        if cond.get("type") == "llm":
            continue
        right = (cond.get("expression") or {}).get("right") or {}
        # float() first: the API returns these as 4.0 on some dumps and "4" on
        # others, and int("4.0") raises, which silently skipped every real cap.
        # Round-tripping via float handles both, and a fractional cap is a
        # genuine error worth stopping on rather than rounding away.
        try:
            cap_f = float(str(right.get("value")))
        except (TypeError, ValueError):
            print(f"  ! {eid}: no number in {right.get('value')!r}, skipped")
            continue
        if cap_f != int(cap_f):
            raise SystemExit(f"{eid}: turn cap {cap_f} is not a whole number")
        cap = int(cap_f)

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
