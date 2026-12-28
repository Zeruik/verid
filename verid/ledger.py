"""Small append-only ledger. One transaction records a change and its object bytes."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

SCHEMA = 1
APP_ID = 0x56455249
ZERO = "0" * 64
MAX_BYTES = 256 * 1024 * 1024
MAX_EVENTS = 20000
SCHEMA_SQL = f"""
CREATE TABLE objects(
  sha TEXT PRIMARY KEY CHECK(length(sha)=64),
  bytes BLOB NOT NULL
) WITHOUT ROWID;
CREATE TABLE events(
  seq INTEGER PRIMARY KEY,
  study INTEGER NOT NULL,
  kind TEXT NOT NULL,
  actor TEXT NOT NULL,
  at TEXT NOT NULL,
  body TEXT NOT NULL,
  prev TEXT NOT NULL,
  digest TEXT NOT NULL UNIQUE
);
CREATE INDEX study_events ON events(study,seq);
CREATE TRIGGER immutable_event BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER retain_event BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER immutable_bytes BEFORE UPDATE ON objects BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER retain_bytes BEFORE DELETE ON objects BEGIN SELECT RAISE(ABORT,'immutable'); END;
PRAGMA application_id={APP_ID};
PRAGMA user_version={SCHEMA};
"""


class Problem(ValueError):
    """Stable public error. Internal errors and untrusted input never go into API messages."""
    def __init__(self, code: str, status: int = 400):
        self.code = code
        self.status = status
        super().__init__(code)


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _attributes(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def is_link(path: Path) -> bool:
    info = _attributes(path)
    return info is not None and _linked(info)


def assure(path: Path) -> bool:
    """One non-following stat is enough to check type, link count and reparse flags."""
    info = _attributes(path)
    if info is None:
        return False
    if _linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Problem("unsafe_database", 409)
    return True


def private_folder(folder: Path):
    """Create missing components only beneath an existing non-link directory."""
    missing = []
    while (info := _attributes(folder)) is None:
        missing.append(folder)
        if folder == folder.parent:
            raise Problem("unsafe_database", 409)
        folder = folder.parent
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise Problem("unsafe_database", 409)
    for path in reversed(missing):
        path.mkdir(mode=0o700, exist_ok=True)
        if is_link(path):
            raise Problem("unsafe_database", 409)


def require_clear_sidecars(path):
    for suffix in ("-shm", "-journal", "-wal"):
        if assure(Path(str(path) + suffix)):
            raise Problem("unsafe_database", 409)


class Ledger:
    """Connections belong to one request. SQLite serializes updates across processes."""
    def __init__(self, path: Path, *, readonly=False, create=False, exclusive=False):
        self.path = path = Path(path).absolute()
        self.readonly = readonly
        if create and not readonly:
            private_folder(path.parent)
        elif is_link(path.parent):
            raise Problem("unsafe_database", 409)
        new = not assure(path)
        if exclusive and not new:
            raise Problem("destination_exists", 409)
        if new:
            require_clear_sidecars(path)
        else:
            for suffix in ("-shm", "-journal", "-wal"):
                assure(Path(str(path) + suffix))
        if new and (not create or readonly):
            raise Problem("database_missing", 404)
        if new:
            fd = os.open(path, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600)
            os.close(fd)
        uri = path.as_uri() + ("?mode=ro" if readonly else "?mode=rw")
        self.db = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=5)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA trusted_schema=OFF")
            self.db.execute("PRAGMA temp_store=MEMORY")
            if readonly:
                self.db.execute("PRAGMA query_only=ON")
            else:
                self.db.execute("PRAGMA synchronous=FULL")
                self.db.execute("PRAGMA foreign_keys=ON")
            if new:
                self.db.executescript("BEGIN EXCLUSIVE;\n" + SCHEMA_SQL + "\nCOMMIT;")
            if self.scalar("PRAGMA user_version") != SCHEMA or self.scalar("PRAGMA application_id") != APP_ID:
                raise Problem("unsupported_schema", 409)
        except Exception:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()

    def scalar(self, sql: str, args=()):
        row = self.db.execute(sql, args).fetchone()
        return row[0] if row else None

    @contextmanager
    def transaction(self, *, write=False) -> Iterator[None]:
        if write and self.readonly:
            raise Problem("read_only", 403)
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def revision(self, study: int) -> int:
        if type(study) is not int or not 1 <= study <= MAX_EVENTS:
            return 0
        return self.scalar("SELECT max(seq) FROM events WHERE study=?", (study,)) or 0

    def head(self):
        row = self.db.execute("SELECT seq,digest FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        return tuple(row) if row else (0, ZERO)

    def check_revision(self, study: int, revision: int):
        if type(study) is not int or not study or not self.revision(study):
            raise Problem("no_study", 404)
        if type(revision) is not int or revision != self.revision(study):
            raise Problem("revision_changed", 409)

    def put(self, data: bytes) -> str:
        if not self.db.in_transaction or self.readonly:
            raise Problem("write_requires_transaction", 403)
        key = sha(data)
        row = self.db.execute("SELECT bytes FROM objects WHERE sha=?", (key,)).fetchone()
        if row is not None:
            if row[0] != data:
                raise Problem("object_corrupt", 409)
            return key
        used = self.scalar("SELECT coalesce(sum(length(bytes)),0) FROM objects")
        if used + len(data) > MAX_BYTES:
            raise Problem("storage_limit", 413)
        self.db.execute("INSERT INTO objects VALUES(?,?)", (key, data))
        return key

    def get(self, key: str) -> bytes:
        data = self.scalar("SELECT bytes FROM objects WHERE sha=?", (key,))
        if data is None or sha(data) != key:
            raise Problem("object_corrupt", 409)
        return data

    def add(self, study: int | None, kind: str, body: dict, *, actor="reviewer") -> int:
        if not self.db.in_transaction or self.readonly:
            raise Problem("write_requires_transaction", 403)
        count, prev = self.head()
        seq = count + 1
        if seq > MAX_EVENTS:
            raise Problem("event_limit", 413)
        event = dict(seq=seq, study=seq if study is None else study, kind=kind,
                     actor=actor, at=utc(), body=body, prev=prev)
        digest = sha(canonical(event))
        self.db.execute("INSERT INTO events VALUES(:seq,:study,:kind,:actor,:at,:body,:prev,:digest)",
                        {**event, "body": canonical(body).decode(), "digest": digest})
        return seq

    def events(self, study: int | None = None, *, through=None, after=None, files_only=False) -> Iterator[dict]:
        if study is not None and (type(study) is not int or not 1 <= study <= MAX_EVENTS):
            raise Problem("no_study", 404)
        where, args = ("", ()) if study is None else (" WHERE study=?", (study,))
        if files_only:
            where += (" AND" if where else " WHERE") + " kind IN ('file.added','file.selected')"
        if after is not None:
            where += (" AND" if where else " WHERE") + " seq>?"
            args += (after,)
        if through is not None:
            where += (" AND" if where else " WHERE") + " seq<=?"
            args += (through,)
        for row in self.db.execute("SELECT * FROM events" + where + " ORDER BY seq", args):
            item = dict(row)
            item["body"] = json.loads(item["body"])
            yield item

    def run_chart(self, study, run):
        if not self.revision(study):
            raise Problem("no_study", 404)
        if type(run) is not int or not 1 <= run <= MAX_EVENTS:
            raise Problem("no_run", 404)
        body = self.scalar("SELECT body FROM events WHERE seq=? AND study=? AND kind='run.completed'",
                           (run, study))
        if body is None:
            raise Problem("no_run", 404)
        return self.get(json.loads(body)["objects"]["chart"])

    def focus(self, study: int) -> None:
        """Author-local preference only. It is deliberately excluded from study evidence."""
        if self.readonly or not self.db.in_transaction:
            raise Problem("read_only", 403)
        if type(study) is not int or not self.revision(study):
            raise Problem("no_study", 404)
        self.db.execute("CREATE TABLE IF NOT EXISTS preference (slot INTEGER PRIMARY KEY, study INTEGER)")
        self.db.execute("INSERT INTO preference VALUES(1,?) ON CONFLICT(slot) DO UPDATE SET study=excluded.study",
                        (study,))

    def preferred(self):
        if self.scalar("SELECT 1 FROM sqlite_master WHERE type='table' AND name='preference'"):
            value = self.scalar("SELECT study FROM preference WHERE slot=1")
            if type(value) is int and self.revision(value):
                return value
        return None

    def studies(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT study,body FROM events WHERE kind='study.created' ORDER BY seq DESC"
        )
        return [dict(id=r["study"], **json.loads(r["body"])) for r in rows]

    def verify(self, *, retain=None, needed=frozenset()) -> dict:
        if self.scalar("PRAGMA quick_check") != "ok":
            raise Problem("database_corrupt", 409)
        prev, count, studies, refs = ZERO, 0, set(), set()
        for event in self.events():
            digest = event.pop("digest")
            count += 1
            if (event["seq"] != count or event["prev"] != prev
                    or sha(canonical(event)) != digest):
                raise Problem("event_corrupt", 409)
            if event["kind"] == "study.created" and event["study"] == count:
                studies.add(count)
            if event["study"] not in studies:
                raise Problem("study_corrupt", 409)
            refs.update(event["body"].get("objects", {}).values())
            prev = digest
        objects = 0
        total = 0
        for key, data in self.db.execute("SELECT sha,bytes FROM objects"):
            if sha(data) != key:
                raise Problem("object_corrupt", 409)
            refs.discard(key)
            if retain is not None and key in needed:
                retain[key] = data
            total += len(data)
            objects += 1
        if refs:
            raise Problem("missing_object", 409)
        self._validate_studies(studies)
        return {"events": count, "head": prev, "studies": len(studies), "objects": objects,
                "object_bytes": total, "schema": SCHEMA}

    def _validate_studies(self, studies):
        from .integrity import validate_history
        from .review import project
        for sid in studies:
            try:
                events = list(self.events(sid))
                validate_history(events)
                state = project(events, ZERO)
                graph = state["graph"]
                if state.get("statistics"):
                    from .stat_records import check_table
                    from .previews import verified_preview
                    from itertools import groupby
                    files = {f["id"]: f for f in state["files"]}
                    ordered = sorted(state["statistics"], key=lambda row: row["file"])
                    for fid, records in groupby(ordered, key=lambda row: row["file"]):
                        table = verified_preview(self, files[fid])["table"]
                        for stat in records:
                            check_table(stat, table)
                ids = {node["id"] for node in graph["nodes"]}
                if len(ids) != len(graph["nodes"]) or any(
                        e["source"] not in ids or e["target"] not in ids for e in graph["links"]):
                    raise Problem("broken_link", 409)
            except Problem as exc:
                if exc.code in ("projection_mismatch", "source_mismatch", "output_mismatch"):
                    raise
                raise Problem("study_corrupt", 409) from exc
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                raise Problem("study_corrupt", 409) from exc

    def verify_since(self, after, head):
        """Recheck a previously observed anchor, appended events and their object references.

        This deliberately does not certify unchanged historical objects or replace a full check.
        """
        if (type(after) is not int or not 1 <= after <= MAX_EVENTS or type(head) is not str
                or len(head) != 64 or any(ch not in "0123456789abcdef" for ch in head)):
            raise Problem("bad_anchor", 400)
        anchor = next(self.events(after=after-1, through=after), None)
        if not anchor or anchor.pop("digest") != head or sha(canonical(anchor)) != head:
            raise Problem("anchor_mismatch", 409)
        current, prev, refs, touched = after, head, set(), set()
        for event in self.events(after=after):
            current += 1
            digest = event.pop("digest")
            if (current > MAX_EVENTS or event["seq"] != current or event["prev"] != prev
                    or sha(canonical(event)) != digest):
                raise Problem("event_corrupt", 409)
            touched.add(event["study"])
            refs.update(event["body"].get("objects", {}).values())
            prev = digest
        total = sum(len(self.get(key)) for key in refs)
        self._validate_studies(touched)
        return dict(mode="incremental", after=after, events=current, added=current-after,
                    head=prev, touched_studies=len(touched), referenced_objects=len(refs),
                    object_bytes=total, schema=SCHEMA)

    def backup(self, destination: Path):
        """Never replace an existing file. Validate the copy before reporting success."""
        destination = Path(destination).absolute()
        if destination.exists() or is_link(destination) or is_link(destination.parent):
            raise Problem("destination_exists", 409)
        private_folder(destination.parent)
        require_clear_sidecars(destination)
        fd = os.open(destination, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            copy = sqlite3.connect(destination)
            try:
                self.db.backup(copy)
            finally:
                copy.close()
            with Ledger(destination, readonly=True) as snapshot:
                return snapshot.verify()
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
