"""AC-4640: Settings → Product profile → Product areas (workspace_launch_areas)."""

import uuid

from tests.test_auth import _headers, client, native, signed_in  # noqa: F401  (fixtures)


def test_admins_edit_and_reorder_areas_members_only_read(native, client):
    slug = f"areas-{uuid.uuid4().hex[:6]}"
    owner, member = signed_in(slug, "owner"), signed_in(slug, "member")
    view = client.get("/api/workspace/launch-areas", headers=_headers(member)).json()
    assert view["areas"] == [] and view["can_edit"] is False and view["fallback"] == "Miscellaneous"
    body = {"areas": [{"name": "Payroll", "covers": "Running pay, payslips and tax filings."},
                      {"name": "Time off", "covers": "Leave requests, balances and approvals."}]}
    assert client.put("/api/workspace/launch-areas", headers=_headers(member), json=body).status_code == 403
    saved = client.put("/api/workspace/launch-areas", headers=_headers(owner), json=body).json()
    assert [a["name"] for a in saved["areas"]] == ["Payroll", "Time off"] and saved["source"] == "person"
    first, second = saved["areas"]
    reordered = client.put("/api/workspace/launch-areas", headers=_headers(owner), json={"areas": [dict(second, name="Leave"), first]}).json()
    assert [(a["id"], a["name"]) for a in reordered["areas"]] == [(second["id"], "Leave"), (first["id"], "Payroll")]
    for bad in ({"areas": []}, {"areas": [{"name": "Payroll", "covers": "Pay."}]},
                {"areas": [{"name": "Other", "covers": "Everything else in the product."}]},
                {"areas": [first, dict(first, id=None)]}):
        assert client.put("/api/workspace/launch-areas", headers=_headers(owner), json=bad).status_code == 422, bad
    # Launches managers (the marketing role) edit areas too; it is not an admin-only setting.
    marketer = signed_in(slug, "marketing")
    assert client.get("/api/workspace/launch-areas", headers=_headers(marketer)).json()["can_edit"] is True
    assert client.put("/api/workspace/launch-areas", headers=_headers(marketer), json={"areas": [first]}).status_code == 200
    # Regenerating needs AI models; without them the page gets the setup answer.
    refused = client.post("/api/workspace/launch-areas/regenerate", headers=_headers(owner))
    assert refused.status_code == 409 and refused.json()["code"] == "ai_not_configured"
