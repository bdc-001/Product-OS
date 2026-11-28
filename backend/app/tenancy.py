"""Row-level workspace isolation for the ORM.

Every domain model mixes in `WorkspaceScoped`. A session hook adds `workspace_id = <current>` to
every ORM SELECT, UPDATE and DELETE that touches a scoped model, and new rows take the current
workspace by default. Queries without an active workspace fail unless the caller is explicitly in
`context.system()` (scheduler, worker claims, migrations).

Personal data (a member's Jira, Cliq, briefings, roadmap, PRDs) also mixes in `UserScoped`: the same
hook adds `owner_user_id = <current user>`, so a member only ever reads and writes their own rows.
Without a user (scheduled workspace jobs) those tables read as empty; `context.all_users()` lifts the
user filter for retention and member removal.
"""

from __future__ import annotations

from sqlalchemy import JSON, ForeignKey, Integer, String, Table, Text, event
from sqlalchemy.sql import visitors
from sqlalchemy.orm import Mapped, Mapper, Session, declared_attr, mapped_column, with_loader_criteria

from app import context


class TenancyError(RuntimeError):
    pass


def _default_workspace_id() -> int:
    wid = context.current_workspace_id()
    if wid is None:
        raise TenancyError("Cannot create a workspace row without an active workspace.")
    return wid


class WorkspaceScoped:
    @declared_attr
    def workspace_id(cls) -> Mapped[int]:
        return mapped_column(
            Integer,
            ForeignKey("workspaces.id", ondelete="CASCADE"),
            index=True,
            nullable=False,
            default=_default_workspace_id,
        )


def _default_owner_user_id() -> int:
    ctx = context.current()
    if ctx is None or not ctx.user_id:
        raise TenancyError("Cannot create a personal row without a signed-in user (or a run's starter).")
    return ctx.user_id


class UserScoped(WorkspaceScoped):
    @declared_attr
    def owner_user_id(cls) -> Mapped[int]:
        return mapped_column(Integer, index=True, nullable=False, default=_default_owner_user_id)


NO_USER = -1  # matches no row: personal tables read as empty without a user


def is_scoped(model: type) -> bool:
    return isinstance(model, type) and issubclass(model, WorkspaceScoped)


def scoped(db: Session, model: type):
    """Explicit workspace filter; the session hook applies the same criteria automatically."""
    wid = context.current_workspace_id()
    if wid is None:
        raise TenancyError(f"{model.__name__} query needs an active workspace.")
    return db.query(model).filter(model.workspace_id == wid)


def _scoped_tables(base: type = WorkspaceScoped) -> dict:
    """Table -> model name for every scoped model (models are all imported before the first query)."""
    found: dict = {}
    pending = list(base.__subclasses__())
    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())
        table = getattr(cls, "__table__", None)
        if table is not None:
            found[table] = cls.__name__
    return found


def _scoped_names(state) -> set[str]:
    """Scoped models a statement reads or writes. `state.all_mappers` only lists top-level entities, so
    `Query.count()`, `exists()` and `select(func.count()).select_from(Model)` (the model sits in a
    subquery or FROM only) are found by walking the statement's tables."""
    names = {m.class_.__name__ for m in state.all_mappers if is_scoped(m.class_)}
    if names:
        return names
    tables = _scoped_tables()
    return {tables[el] for el in visitors.iterate(state.statement) if isinstance(el, Table) and el in tables}


@event.listens_for(Session, "do_orm_execute")
def _workspace_criteria(state) -> None:
    if state.is_column_load or state.is_relationship_load:
        return
    names = _scoped_names(state)
    if not names:
        return
    wid = context.current_workspace_id()
    if wid is None:
        if context.is_system():
            return
        raise TenancyError(f"Query on {', '.join(sorted(names))} has no active workspace.")
    options = [with_loader_criteria(WorkspaceScoped, lambda cls: cls.workspace_id == wid, include_aliases=True)]
    if not context.sees_all_users():  # a no-op for statements without personal tables
        uid = getattr(context.current(), "user_id", None) or NO_USER
        options.append(with_loader_criteria(UserScoped, lambda cls: cls.owner_user_id == uid, include_aliases=True))
    state.statement = state.statement.options(*options)


def _strip_nul(value):
    """`value` with NUL characters removed from every string inside it (JSONB rejects \\u0000)."""
    if isinstance(value, str):
        return value.replace("\x00", "") if "\x00" in value else value
    if isinstance(value, list):
        cleaned = [_strip_nul(item) for item in value]
        return value if all(a is b for a, b in zip(cleaned, value)) else cleaned
    if isinstance(value, dict):
        cleaned = {_strip_nul(k): _strip_nul(v) for k, v in value.items()}
        return value if all(cleaned.get(k) is v for k, v in value.items()) else cleaned
    return value


def _clean_strings(mapper: Mapper, target) -> None:
    # Postgres enforces VARCHAR lengths and rejects NUL bytes (also inside JSONB); SQLite accepted both.
    for column in mapper.columns:
        if isinstance(column.type, JSON):
            key = mapper.get_property_by_column(column).key
            value = target.__dict__.get(key)
            if isinstance(value, (dict, list, str)):
                cleaned = _strip_nul(value)
                if cleaned is not value:
                    setattr(target, key, cleaned)
            continue
        if not isinstance(column.type, (String, Text)):
            continue
        key = mapper.get_property_by_column(column).key
        value = target.__dict__.get(key)
        if not isinstance(value, str):
            continue
        cleaned = value.replace("\x00", "")
        length = getattr(column.type, "length", None)
        if length and len(cleaned) > length:
            cleaned = cleaned[:length]
        if cleaned is not value and cleaned != value:
            setattr(target, key, cleaned)


@event.listens_for(Mapper, "before_insert")
def _before_insert(mapper, _connection, target) -> None:
    _clean_strings(mapper, target)


@event.listens_for(Mapper, "before_update")
def _before_update(mapper, _connection, target) -> None:
    _clean_strings(mapper, target)
