"""Saved state: SQLite on a laptop, Postgres when DATABASE_URL is set.

The audit log is append-only. Each entry includes a fingerprint of the one before it, so changing
or deleting an old entry breaks the chain and shows up in verify_audit().
"""
import hashlib
import json
import threading
from datetime import datetime, timezone

import sqlalchemy as sa

GENESIS = "0" * 64
meta = sa.MetaData()
tickets = sa.Table(
    "tickets", meta,
    sa.Column("id", sa.String(20), primary_key=True),
    sa.Column("position", sa.Integer, nullable=False),
    sa.Column("status", sa.String(20), nullable=False),
    sa.Column("data", sa.Text, nullable=False),
)
audit = sa.Table(
    "audit", meta,
    sa.Column("seq", sa.Integer, primary_key=True, autoincrement=False),
    sa.Column("body", sa.Text, nullable=False),
    sa.Column("hash", sa.String(64), nullable=False),
)
kv = sa.Table("kv", meta, sa.Column("key", sa.String(80), primary_key=True), sa.Column("value", sa.Text, nullable=False))


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash(previous: str, body: str) -> str:
    return hashlib.sha256(f"{previous}\n{body}".encode()).hexdigest()


class Store:
    def __init__(self, url: str):
        for short in ("postgres://", "postgresql://"):
            if url.startswith(short):
                url = "postgresql+psycopg://" + url[len(short):]
        options = {"pool_pre_ping": True}
        if url in ("sqlite://", "sqlite:///:memory:"):
            options = {"poolclass": sa.StaticPool, "connect_args": {"check_same_thread": False}}
        self.engine = sa.create_engine(url, **options)
        self._lock = threading.RLock()
        meta.create_all(self.engine)

    # --- tickets ---
    def add_ticket(self, data: dict, status: str = "new") -> None:
        with self._lock, self.engine.begin() as c:
            last = c.execute(sa.select(sa.func.max(tickets.c.position))).scalar() or 0
            c.execute(tickets.insert().values(id=data["ticket"]["id"], position=last + 1, status=status,
                                              data=json.dumps(data)))

    def get(self, ticket_id: str) -> dict | None:
        with self._lock, self.engine.connect() as c:
            row = c.execute(sa.select(tickets).where(tickets.c.id == ticket_id)).first()
        return {**json.loads(row.data), "status": row.status} if row else None

    def all_tickets(self):
        with self._lock, self.engine.connect() as c:
            rows = c.execute(sa.select(tickets).order_by(tickets.c.position.desc())).all()
        return [{**json.loads(r.data), "status": r.status} for r in rows]

    def move(self, ticket_id: str, from_status: tuple[str, ...], to_status: str, data: dict | None = None) -> bool:
        """Changes status only if nobody else got there first. This is what stops a double approval."""
        values = {"status": to_status}
        if data is not None:
            values["data"] = json.dumps({k: v for k, v in data.items() if k != "status"})
        with self._lock, self.engine.begin() as c:
            done = c.execute(tickets.update().where(
                tickets.c.id == ticket_id, tickets.c.status.in_(from_status)).values(**values))
        return done.rowcount == 1

    # --- audit log ---
    def record(self, event: str, actor: str, ticket_id: str = "", **detail) -> dict:
        with self._lock, self.engine.begin() as c:
            last = c.execute(sa.select(audit.c.seq, audit.c.hash).order_by(audit.c.seq.desc()).limit(1)).first()
            seq, previous = (last.seq + 1, last.hash) if last else (1, GENESIS)
            entry = {"seq": seq, "at": now(), "event": event, "actor": actor, "ticket": ticket_id, "detail": detail}
            body = json.dumps(entry, sort_keys=True, ensure_ascii=False)
            digest = _hash(previous, body)
            c.execute(audit.insert().values(seq=seq, body=body, hash=digest))
        return {**entry, "hash": digest}

    def audit_entries(self, ticket_id: str = "", limit: int = 500) -> list[dict]:
        with self._lock, self.engine.connect() as c:
            rows = c.execute(sa.select(audit).order_by(audit.c.seq.desc())).all()
        entries = [{**json.loads(r.body), "hash": r.hash} for r in rows]
        return [e for e in entries if not ticket_id or e["ticket"] == ticket_id][:limit]

    def verify_audit(self) -> dict:
        with self._lock, self.engine.connect() as c:
            rows = c.execute(sa.select(audit).order_by(audit.c.seq)).all()
        previous = GENESIS
        for expected, row in enumerate(rows, 1):
            if row.seq != expected or row.hash != _hash(previous, row.body):
                return {"ok": False, "entries": len(rows), "broken_at": expected}
            previous = row.hash
        return {"ok": True, "entries": len(rows), "broken_at": None, "last_hash": previous}

    # --- small values ---
    def get_value(self, key: str):
        with self._lock, self.engine.connect() as c:
            row = c.execute(sa.select(kv.c.value).where(kv.c.key == key)).first()
        return json.loads(row.value) if row else None

    def set_value(self, key: str, value) -> None:
        with self._lock, self.engine.begin() as c:
            c.execute(kv.delete().where(kv.c.key == key))
            c.execute(kv.insert().values(key=key, value=json.dumps(value)))

    def count_up(self, key: str) -> int:
        with self._lock:
            total = (self.get_value(key) or 0) + 1
            self.set_value(key, total)
            return total

    def clear_tickets(self) -> None:
        """Demo reset. The audit log is kept on purpose."""
        with self._lock, self.engine.begin() as c:
            c.execute(tickets.delete())
