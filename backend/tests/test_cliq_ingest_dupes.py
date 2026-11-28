"""A chat listed twice (under different key names) is stored once, not inserted twice."""

from app.services import ingest


class _Client:
    configured = True

    def __init__(self):
        self.seen = []

    def list_chats(self, **kwargs):
        return [{"chat_id": "CT_1", "name": "Ops"}, {"chid": "CT_1", "name": "Ops"}, {"id": "CT_1", "name": "Ops"}]

    def list_channels(self, **kwargs):
        return [{"chat_id": "CT_1", "name": "Ops"}]

    def normalize_chat(self, raw):
        return {"chat_id": str(raw.get("chat_id") or raw.get("id") or raw.get("chid") or ""), "name": raw.get("name", ""),
                "chat_type": "", "last_modified": None, "raw": {}}

    def get_messages(self, *args, **kwargs):
        self.seen.append(args[0])
        return []


def test_duplicate_chat_is_handled_once(monkeypatch):
    import datetime

    from app.database import SessionLocal
    from app.models import CliqChat

    db = SessionLocal()
    db.query(CliqChat).filter(CliqChat.chat_id == "CT_1").delete()
    db.commit()
    client = _Client()
    monkeypatch.setattr(ingest, "CliqClient", lambda: client)
    monkeypatch.setattr(ingest, "sleep", lambda s: None)
    try:
        ingest.ingest_cliq(db, datetime.datetime(2026, 10, 1), datetime.datetime(2026, 10, 2))
        assert db.query(CliqChat).filter(CliqChat.chat_id == "CT_1").count() == 1
        assert client.seen.count("CT_1") == 1
    finally:
        db.close()
