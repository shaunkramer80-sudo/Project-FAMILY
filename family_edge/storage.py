"""Separate append-only local stores. This is not OS/user/container isolation."""
from __future__ import annotations
from contextlib import closing
from pathlib import Path
from typing import Any
import hashlib
import json
import os
import sqlite3
from .domain import FamilyError, canonical, digest, identifier, now

COMPARTMENTS = {'public', 'outcomes', 'predictions', 'cases', 'patterns', 'film', 'genesis'}

class Repository:
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()

    def initialize(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / 'raw').mkdir(exist_ok=True)
        (self.root / 'exports').mkdir(exist_ok=True)
        for name in COMPARTMENTS:
            path = self.root / f'{name}.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('PRAGMA synchronous=FULL')
                db.execute('''CREATE TABLE IF NOT EXISTS records (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    id TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, event_id TEXT,
                    knowledge_at TEXT NOT NULL, created_at TEXT NOT NULL,
                    payload TEXT NOT NULL, content_hash TEXT NOT NULL)''')
                db.execute('CREATE INDEX IF NOT EXISTS by_event ON records(event_id, kind)')
                db.execute('CREATE INDEX IF NOT EXISTS by_knowledge ON records(kind, knowledge_at)')
                db.execute("CREATE TRIGGER IF NOT EXISTS deny_update BEFORE UPDATE ON records BEGIN SELECT RAISE(ABORT, 'append-only records'); END")
                db.execute("CREATE TRIGGER IF NOT EXISTS deny_delete BEFORE DELETE ON records BEGIN SELECT RAISE(ABORT, 'append-only records'); END")
                db.commit()
            os.chmod(path, 0o600)

    def _path(self, name: str) -> Path:
        if name not in COMPARTMENTS:
            raise FamilyError('Unknown compartment.')
        return self.root / f'{name}.sqlite3'

    def append(self, compartment: str, kind: str, key: str, payload: dict,
               knowledge_at: str, event_id: str | None = None) -> dict:
        identifier(key)
        body = canonical(payload).decode()
        sha = digest(payload)
        with closing(sqlite3.connect(self._path(compartment), timeout=30)) as db:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT payload,content_hash FROM records WHERE id=?', (key,)).fetchone()
            if old:
                if old[1] != sha:
                    raise FamilyError(f'Immutable record collision: {key}')
                return json.loads(old[0])
            db.execute('INSERT INTO records(id,kind,event_id,knowledge_at,created_at,payload,content_hash) VALUES (?,?,?,?,?,?,?)',
                       (key, kind, event_id, knowledge_at, now(), body, sha))
            db.commit()
        return payload

    def rows(self, compartment: str, kind: str | None = None,
             event_id: str | None = None, before: str | None = None) -> list[dict]:
        clauses, args = [], []
        if kind is not None: clauses.append('kind=?'); args.append(kind)
        if event_id is not None: clauses.append('event_id=?'); args.append(event_id)
        if before is not None: clauses.append('knowledge_at<=?'); args.append(before)
        query = 'SELECT payload FROM records'
        if clauses: query += ' WHERE ' + ' AND '.join(clauses)
        query += ' ORDER BY knowledge_at, seq'
        uri = self._path(compartment).as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as db:
            return [json.loads(row[0]) for row in db.execute(query, args)]

    def get(self, compartment: str, key: str) -> dict | None:
        uri = self._path(compartment).as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as db:
            row = db.execute('SELECT payload FROM records WHERE id=?', (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def put_raw(self, data: bytes) -> str:
        sha = hashlib.sha256(data).hexdigest()
        path = self.root / 'raw' / sha
        try:
            with path.open('xb') as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            os.chmod(path, 0o400)
        except FileExistsError:
            if path.read_bytes() != data:
                raise FamilyError('Raw object collision or changed bytes.')
        return sha

    def log(self, action: str, data: dict, knowledge_at: str | None = None) -> None:
        body = {'action': action, 'data': data, 'recorded_at': now()}
        self.append('genesis', 'log', digest(body), body, knowledge_at or now())

    def export(self, key: str, payload: dict) -> Path:
        identifier(key)
        folder = self.root / 'exports' / key
        folder.mkdir(exist_ok=False)
        (folder / 'record.json').write_bytes(canonical(payload) + b'\n')
        return folder

class PublicReader:
    """Only the public-facing repository interface is passed into snapshot creation."""
    def __init__(self, repository: Repository):
        self.__repo = repository

    def event(self, event_id: str) -> dict:
        row = self.__repo.get('public', 'event:' + identifier(event_id))
        if row is None: raise FamilyError('Event not found.')
        return row

    def facts(self, event_id: str) -> list[dict]:
        return self.__repo.rows('public', 'fact', event_id)

    def feed_batch(self, batch_id: str) -> dict | None:
        return self.__repo.get('public', identifier(batch_id))

    def source(self, source_id: str) -> dict:
        value = self.__repo.get('public', 'source:' + identifier(source_id))
        if value is None: raise FamilyError('Source not found.')
        return value
