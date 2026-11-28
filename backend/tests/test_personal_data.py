"""Each member's Jira, Cliq and SMTP keys, and the data synced with them, are theirs alone."""

import uuid

import pytest

from app import context
from app.config import settings
from app.connections import store
from app.database import SessionLocal
from app.models import Connection, JiraIssue, Membership, Run, User
from app.tenancy import TenancyError
from app.workspaces import create_workspace, drop_personal_connections, ensure_membership, in_workspace


@pytest.fixture
def team():
    """A workspace with an owner and a member, each acting in their own context."""
    db = SessionLocal()
    with context.system():
        ws = create_workspace(db, f"Team {uuid.uuid4().hex[:6]}")
        owner = User(email=f"o-{uuid.uuid4().hex[:6]}@x.test", name="Owner")
        member = User(email=f"m-{uuid.uuid4().hex[:6]}@x.test", name="Member")
        db.add_all([owner, member])
        db.flush()
        ensure_membership(db, owner, ws, "owner")
        ensure_membership(db, member, ws, "member")
        db.commit()
    as_ = lambda user: context.use(context.WorkspaceContext(id=ws.id, slug=ws.slug, name=ws.name, user_id=user.id if user else None))  # noqa: E731
    try:
        yield db, ws, owner, member, as_
    finally:
        db.close()


def _issue(key: str, summary: str) -> JiraIssue:
    return JiraIssue(issue_key=key, summary=summary)


def test_members_see_only_their_own_board_and_may_hold_the_same_ticket(team):
    db, ws, owner, member, as_ = team
    with as_(owner):
        db.add(_issue("AC-1", "owner copy"))
        db.commit()
    with as_(member):
        db.add(_issue("AC-1", "member copy"))  # same key, another member: allowed
        db.commit()
        assert [i.summary for i in db.query(JiraIssue).all()] == ["member copy"]
        assert db.query(JiraIssue).count() == 1
    with as_(owner):
        assert [i.summary for i in db.query(JiraIssue).filter(JiraIssue.issue_key == "AC-1").all()] == ["owner copy"]


def test_without_a_user_personal_tables_are_empty_and_cannot_be_written(team):
    db, ws, owner, member, as_ = team
    with as_(owner):
        db.add(_issue("AC-2", "x"))
        db.commit()
    with as_(None):
        assert db.query(JiraIssue).count() == 0  # a scheduled workspace job never reads a member's board
        db.add(_issue("AC-3", "y"))
        with pytest.raises(Exception, match="personal row") as refused:
            db.flush()
        assert isinstance(refused.value, TenancyError) or isinstance(getattr(refused.value, "orig", None), TenancyError)
        db.rollback()
        with context.all_users():
            assert db.query(JiraIssue).count() == 1


def test_personal_keys_reach_only_their_owner(team):
    db, ws, owner, member, as_ = team
    with as_(member):
        store.save_connection(db, "jira", {"base_url": "https://m.atlassian.net", "email": "m@x.test", "api_token": "member-token-1"})
        store.save_connection(db, "cartesia", {"api_key": "shared-key-1"})  # shared providers stay shared
    with in_workspace(db, ws.id, user_id=member.id):
        assert settings.jira_api_token == "member-token-1" and settings.cartesia_api_key == "shared-key-1"
    with in_workspace(db, ws.id, user_id=owner.id):
        assert not settings.jira_api_token and settings.cartesia_api_key == "shared-key-1"
    with in_workspace(db, ws.id):
        assert not settings.jira_api_token  # no member, no personal keys
    with as_(owner):
        assert store.get_connection(db, "jira") is None
        assert [row.provider for row in store.list_connections(db)] == ["cartesia"]


def test_fireflies_is_personal_and_hubspot_is_organization_wide(team):
    db, ws, owner, member, as_ = team
    with as_(member):
        store.save_connection(db, "fireflies", {"api_key": "member-fireflies-1"})
    with as_(owner):
        store.save_connection(db, "hubspot", {"access_token": "org-hubspot-1"})
    with in_workspace(db, ws.id, user_id=member.id):
        assert settings.fireflies_api_key == "member-fireflies-1" and settings.hubspot_access_token == "org-hubspot-1"
    with in_workspace(db, ws.id, user_id=owner.id):
        # An admin sees the organization's HubSpot key but can never use a member's Fireflies key.
        assert not settings.fireflies_api_key and settings.hubspot_access_token == "org-hubspot-1"
    assert store.is_personal("fireflies") and not store.is_personal("hubspot")


def test_a_personal_schedule_starts_one_run_per_connected_member(team, monkeypatch):
    from app.pipelines import scheduler

    db, ws, owner, member, as_ = team
    for user in (owner, member):
        with as_(user):
            store.save_connection(db, "jira", {"base_url": "https://a.atlassian.net", "email": "a@x.test", "api_token": f"t-{user.id}-xyz"},
                                  status="connected")
    third = User(email=f"t-{uuid.uuid4().hex[:6]}@x.test", name="No Jira")
    with context.system():
        db.add(third)
        db.flush()
        ensure_membership(db, third, ws, "member")
        db.commit()
    with as_(None):  # the scheduler fires inside the workspace, acting for nobody
        assert scheduler.members_with(db, ws.id, ("jira",)) == sorted([owner.id, member.id])
        started = scheduler.fire_for_members(db, ws.id, "jira-sync")
        runs = db.query(Run).filter(Run.id.in_(started)).all()
    assert sorted((r.kind, r.created_by_user_id) for r in runs) == sorted(
        [(f"refresh-jira:u{owner.id}", owner.id), (f"refresh-jira:u{member.id}", member.id)])


def test_briefing_delivery_follows_each_members_own_preferences(team, monkeypatch):
    from app.pipelines import tasks
    from app.services import pipeline, preferences

    db, ws, owner, member, as_ = team
    with as_(member):
        assert preferences.save_preferences(db, {"briefing_email": True, "unknown": 1})["briefing_email"] is True
    with as_(owner):
        assert preferences.get_preferences(db)["briefing_email"] is False
    sent = []
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a, **k: pipeline.BriefingRun(1, "completed", "", None, None))
    monkeypatch.setattr(pipeline, "email_standup", lambda db: sent.append(context.current().user_id) or {"ok": True})
    monkeypatch.setattr(pipeline, "deliver_standup", lambda db, email=True: sent.append(("cliq", context.current().user_id)) or {"ok": True})
    for user in (owner, member):
        with as_(user):
            tasks.TASKS["briefing"](db, lambda *a: None, {"trigger": "schedule"})
    assert sent == [member.id]


def test_leaving_drops_the_members_keys_but_not_the_workspaces(team):
    db, ws, owner, member, as_ = team
    with as_(member):
        store.save_connection(db, "cliq", {"client_id": "c", "client_secret": "member-secret-1"})
        store.save_connection(db, "cartesia", {"api_key": "shared-key-2"})
    with as_(owner):
        db.query(Membership).filter(Membership.user_id == member.id, Membership.workspace_id == ws.id).delete()
        drop_personal_connections(db, member.id, workspace_id=ws.id)
        db.commit()
        left = {(row.provider, row.user_id) for row in db.query(Connection)}
    assert left == {("cartesia", 0)}


def test_parity_suggestions_never_read_a_members_jira(team, monkeypatch):
    from app.services import competitive

    db, ws, owner, member, as_ = team
    seen = []
    original = db.query

    def spy(*entities, **kw):
        seen.extend(getattr(e, "__name__", "") for e in entities)
        return original(*entities, **kw)

    monkeypatch.setattr(competitive, "ensure_seeded", lambda db: None)
    monkeypatch.setattr(db, "query", spy)
    with as_(None):
        competitive.rebuild_parity_suggestions(db)
    assert "JiraIssue" not in seen and "Roadmap" not in seen


def test_personal_files_live_in_the_members_folder(team):
    from app.services import release_asks

    db, ws, owner, member, as_ = team
    with as_(member):
        assert f"users/u-{member.id}" in str(release_asks.state_file())
    with as_(None):
        with pytest.raises(context.NoWorkspaceError):
            release_asks.state_file()
