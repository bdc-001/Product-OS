"""What is worth marketing: Loop's built-in PMM rules plus the workspace's own policy (Settings → Product profile)."""

import uuid

from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def test_admins_save_the_policy_and_anyone_reads_the_built_in_prompt(native, client):
    slug = f"policy-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    policy = {"marketing_bar": "broad", "marketing_always": "Integrations\nPublic API", "marketing_never": "Pricing pages",
              "launch_rules": "Free trials are never offered.", "company_name": "Acme"}
    assert client.patch("/api/workspace", headers=_headers(member), json={"profile": policy}).status_code == 403
    saved = client.patch("/api/workspace", headers=_headers(owner), json={"profile": policy}).json()["profile"]
    assert {key: saved[key] for key in policy} == policy

    body = client.get("/api/workspace/marketing-policy/built-in", headers=_headers(member)).json()
    assert [section["id"] for section in body["sections"]] == ["decide", "discover"]
    assert [bar["id"] for bar in body["bars"]] == ["strict", "balanced", "broad"] and body["default_bar"] == "balanced"
    decide = body["sections"][0]["text"]
    assert "Acme's" in decide and "Your marketing policy" in decide and "evidence_quotes" in decide
    assert "[[" not in decide and "Pricing pages" not in decide   # the policy is on the card, not in the built-in text
