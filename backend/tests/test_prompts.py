import pytest

from app.services.prompts import parse_json_object, parse_standup_items, strip_example_leaks
from app.services.team import canonical_name, developer_handoff_names, roster_prompt_block
from app.services.week_actions import heuristic_prioritize_actions

pytestmark = pytest.mark.usefixtures("acme_workspace")


def test_alias_normalizes_to_canonical_name():
    assert canonical_name("Jon") == "Jonathan"
    assert canonical_name("jon") == "Jonathan"


def test_handoff_includes_developers():
    names = developer_handoff_names()
    assert "Maya" in names
    assert "Jonathan" in names
    assert "Jon" not in names


def test_roster_block_has_one_spelling():
    block = roster_prompt_block()
    assert "Jonathan" in block
    assert '"Jonathon" → "Jonathan"' in block


def test_parse_json_object_tolerates_wrapper():
    raw = "Here you go\n{\"ok\": true, \"needs_attention\": []}\nthanks"
    assert parse_json_object(raw)["ok"] is True


def test_standup_item_repairs_bad_action_type():
    items = parse_standup_items(
        [
            {"title": "Follow Sam", "action_type": "poke", "sources": [{"type": "jira", "ref": "AC-1"}], "issue_key": "AC-1"},
            {"title": "", "body": ""},
            "not an object",
            {"title": "Ok", "action_type": "escalate", "confidence": "high", "sources": [{"type": "cliq", "ref": "#product-internal"}]},
        ]
    )
    assert len(items) == 2
    assert items[0]["action_type"] == "follow_up"
    assert items[1]["action_type"] == "escalate"
    assert items[1]["confidence"] == "HIGH"


def test_strip_example_leaks_unless_in_payload():
    # The built-in style examples use placeholders; one copied into the output is removed (no product names in code).
    text = "We shipped [FEATURE A] and the Billing Dashboard."
    cleaned = strip_example_leaks(text, {"angle": "nothing relevant"})
    assert "[FEATURE A]" not in cleaned and "Billing Dashboard" in cleaned
    assert "[FEATURE A]" in strip_example_leaks(text, {"angle": "a literal [FEATURE A] in the evidence"})


def test_heuristic_prioritize_keeps_all_and_orders():
    this_week = [{"kind": "week_plan", "issue_key": "AC-1", "title": "plan"}]
    other = [
        {"kind": "blocker", "issue_key": "AC-2", "title": "b", "urgency": 5},
        {"kind": "assign_dev", "issue_key": "AC-3", "title": "a", "urgency": 9},
        {"kind": "uat", "issue_key": "AC-4", "title": "u", "urgency": 8},
        {"kind": "qa_remind", "issue_key": "AC-5", "title": "q", "urgency": 7},
    ]
    week, rest = heuristic_prioritize_actions(this_week, other)
    assert week == this_week
    assert [item["kind"] for item in rest] == ["assign_dev", "uat", "qa_remind", "blocker"]
    assert {item["issue_key"] for item in rest} == {"AC-2", "AC-3", "AC-4", "AC-5"}
