"""What is worth marketing: Loop's built-in rules plus each workspace's own marketing policy.

The PMM prompt (`marketing_manager.MANAGER_PROMPT`, and discovery's instruction after it) has two layers:

1. Built-in rules (in code, the same for every workspace): evidence and quotes, the Decision schema, never market
   work only the company's own staff use. Code checks these, so no workspace edits them.
2. The workspace's marketing policy (Settings → Product profile → What is worth marketing; profile keys below):
   how strict to be, kinds of changes always or never worth marketing, and other rules in plain words. It reaches
   the prompt as `[[marketing_policy]]` and the code check `blocked_by` (a short "never" line that a feature's name
   contains drops the feature, like a name filter).
"""

from __future__ import annotations

import re

MAX_LINES = 30
MAX_LINE = 200
MAX_NOTES = 3000

# How strict the PMM is when it decides whether a released change is worth marketing (profile `marketing_bar`).
BARS: dict[str, dict[str, str]] = {
    "strict": {
        "label": "Strict",
        "rule": "Market only new capabilities a buyer would choose the product for. Skip improvements to existing "
                "features, small tools, bug fixes and polish.",
    },
    "balanced": {
        "label": "Balanced",
        "rule": "Market new capabilities, including small tools buyers use every day. Skip bug fixes and small "
                "polish to what already exists.",
    },
    "broad": {
        "label": "Broad",
        "rule": "Market any change a buyer would notice: new capabilities, improvements to existing features and "
                "fixes buyers asked for. Skip only work buyers never see.",
    },
}
DEFAULT_BAR = "balanced"


def _lines(value) -> list[str]:
    if isinstance(value, list):
        raw = [str(item) for item in value]
    else:
        raw = str(value or "").splitlines()
    out: list[str] = []
    for line in raw:
        text = " ".join(line.strip().lstrip("-•*").split())[:MAX_LINE]
        if text and text.casefold() not in {item.casefold() for item in out}:
            out.append(text)
    return out[:MAX_LINES]


def clean(profile: dict) -> dict:
    """The policy from a profile: {bar, always, never, notes}."""
    bar = str(profile.get("marketing_bar") or "").strip().lower()
    return {
        "bar": bar if bar in BARS else DEFAULT_BAR,
        "always": _lines(profile.get("marketing_always")),
        "never": _lines(profile.get("marketing_never")),
        "notes": str(profile.get("launch_rules") or "").strip()[:MAX_NOTES],
    }


def current() -> dict:
    from app.services.profile import load_profile

    try:
        return clean(load_profile())
    except Exception:
        return clean({})


def prompt_block(policy: dict | None = None) -> str:
    """The workspace's policy as prompt text (`[[marketing_policy]]`)."""
    policy = policy or current()
    lines = ["WORKSPACE MARKETING POLICY (this workspace's own definition of what is worth marketing; follow it "
             "within the rules above, and never let it replace the evidence rules):",
             f"How strict: {BARS[policy['bar']]['label']}. {BARS[policy['bar']]['rule']}"]
    if policy["always"]:
        lines.append("Always worth marketing when the evidence shows it:")
        lines += [f"- {item}" for item in policy["always"]]
    if policy["never"]:
        lines.append("Never worth marketing (skip these, even when buyers might use them):")
        lines += [f"- {item}" for item in policy["never"]]
    if policy["notes"]:
        lines.append("Other rules from the workspace:")
        lines.append(policy["notes"])
    return "\n".join(lines)


def _and(text: str) -> str:
    return re.sub(r"\s*&\s*", " and ", text or "")


def _name_regex(items: list[str]):
    from app.services.news_relevance import words_regex

    return words_regex([_and(item) for item in items])


def blocked_by(name: str, policy: dict | None = None) -> str:
    """The "never" line a feature's name contains ("" when none). Only short plain lines ("SSO", "Roles and
    permissions") work as name filters; longer descriptions only guide the PMM."""
    policy = policy or current()
    for item in policy["never"]:
        pattern = _name_regex([item])
        if pattern is not None and pattern.search(_and(name)):
            return item
    return ""


def always_named(name: str, policy: dict | None = None) -> bool:
    """True when a feature's name contains a short "always" line: then the built-in developer-work check passes it."""
    policy = policy or current()
    pattern = _name_regex(policy["always"])
    return bool(pattern and pattern.search(_and(name)))


def built_in_prompts() -> list[dict]:
    """Loop's built-in PMM prompt as this workspace's PMM reads it, for Settings (read only). The workspace's own
    policy is shown as a marker where it is inserted."""
    from app.services import marketing_manager, prompts

    marker = "\n>>> Your marketing policy (the fields on this card) is inserted here. <<<\n"

    def show(text: str) -> str:
        return prompts.render_prompt(text.replace("[[marketing_policy]]", marker)).strip()

    return [
        {"id": "decide", "title": "Deciding whether a feature is worth marketing",
         "text": show(marketing_manager.MANAGER_PROMPT)},
        {"id": "discover", "title": "Finding features in released code (added after the text above)",
         "text": show(marketing_manager.DISCOVERY_INSTRUCTION)},
    ]
