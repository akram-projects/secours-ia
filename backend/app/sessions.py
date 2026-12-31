"""SQLite-backed session persistence with optimistic revisions and non-blocking turns."""

import hashlib
import secrets
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Literal, cast

from pydantic import TypeAdapter

from .bilan import build_bilan, normalize_location, unknown_location
from .decisions import MAX_OBSERVATIONS, Session, options
from .models import (
    Action,
    Answer,
    Bilan,
    CreatedSession,
    DeclaredGesture,
    GestureInput,
    LocationInput,
    LocationView,
    SessionView,
    Turn,
)
from .protocol import Protocol
from .workflow import Workflow

SessionCode = Literal[
    'session_not_found', 'session_capacity', 'stale_revision', 'invalid_action', 'turn_in_progress'
]
INTERRUPT_PRIORITY: dict[Action, int] = {
    'change': 1,
    'pause': 2,
    'operator': 3,
    'on_site': 4,
    'close': 5,
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    protocol_id TEXT NOT NULL,
    protocol_version TEXT NOT NULL,
    node TEXT NOT NULL,
    paused INTEGER NOT NULL,
    pending TEXT,
    revision INTEGER NOT NULL,
    clarifications INTEGER NOT NULL,
    view_json TEXT NOT NULL,
    location_json TEXT,
    gestures_json TEXT NOT NULL DEFAULT '[]',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    running_action TEXT,
    running_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions (expires_at);
"""

_GESTURE_LIST = TypeAdapter(tuple[DeclaredGesture, ...])


class SessionError(Exception):
    def __init__(self, code: SessionCode) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Entry:
    session: Session
    view: SessionView
    expires: float
    running: Action | None = None


@dataclass(frozen=True)
class _Reservation:
    token_hash: str
    reservation_id: str
    session: Session


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


class SessionService:
    """Reserve in SQLite, run workflow I/O outside locks, commit by reservation identity."""

    def __init__(
        self,
        workflow: Workflow,
        *,
        capacity: int = 500,
        ttl: float = 3600,
        clock: Callable[[], float] = time.time,
        db_path: str | Path = ':memory:',
    ) -> None:
        if capacity < 1 or ttl <= 0:
            raise ValueError('Capacité et durée de session strictement positives requises.')
        self.workflow = workflow
        self.capacity = capacity
        self.ttl = ttl
        self.clock = clock
        self.db_path = str(db_path)
        self._is_memory = self.db_path == ':memory:' or self.db_path.startswith('file::memory:')
        self._lock = Lock()
        self._conn: sqlite3.Connection | None = self._open()

    def _open(self) -> sqlite3.Connection:
        if not self._is_memory and not self.db_path.startswith('file:'):
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
            uri=self.db_path.startswith('file:'),
        )
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA busy_timeout = 5000')
        if not self._is_memory:
            conn.execute('PRAGMA journal_mode = WAL')
            conn.execute('PRAGMA synchronous = NORMAL')
        conn.executescript(_SCHEMA)
        cols = {row['name'] for row in conn.execute('PRAGMA table_info(sessions)').fetchall()}
        if 'location_json' not in cols:
            conn.execute('ALTER TABLE sessions ADD COLUMN location_json TEXT')
        if 'gestures_json' not in cols:
            conn.execute("ALTER TABLE sessions ADD COLUMN gestures_json TEXT NOT NULL DEFAULT '[]'")
        return conn

    def _connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = self._open()
        return self._conn

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Cursor]:
        with self._lock:
            conn = self._connection()
            conn.execute('BEGIN IMMEDIATE')
            try:
                cur = conn.cursor()
                yield cur
                conn.execute('COMMIT')
            except Exception:
                conn.execute('ROLLBACK')
                raise

    def close(self) -> None:
        with self._lock:
            if self._conn is not None and not self._is_memory:
                self._conn.close()
                self._conn = None

    def release_stale_reservations(self) -> None:
        """Clear leftover in-flight locks after an unclean server restart."""
        with self._tx() as cur:
            cur.execute(
                'UPDATE sessions SET running_action = NULL, running_id = NULL '
                'WHERE running_action IS NOT NULL OR running_id IS NOT NULL'
            )

    def _purge(self, cur: sqlite3.Cursor, now: float) -> None:
        cur.execute('DELETE FROM sessions WHERE expires_at <= ?', (now,))

    def _load(self, cur: sqlite3.Cursor, token_hash: str) -> sqlite3.Row:
        row = cur.execute('SELECT * FROM sessions WHERE token_hash = ?', (token_hash,)).fetchone()
        if row is None:
            raise SessionError('session_not_found')
        # Intake has no active card, including after change/resume. Older rows
        # may carry a placeholder unrelated to the incident kept in the report.
        if row['node'] == 'intake':
            return row
        protocol = self._stored_protocol(row)
        if protocol is None or row['protocol_version'] != protocol.version:
            raise SessionError('session_not_found')
        if row['node'] not in protocol.nodes:
            raise SessionError('session_not_found')
        return row

    def _stored_protocol(self, row: sqlite3.Row) -> Protocol | None:
        protocols = self.workflow.protocols.values()
        return next((p for p in protocols if p.id == row['protocol_id']), None)

    def _to_entry(self, row: sqlite3.Row) -> Entry:
        emergency = None
        if row['node'] != 'intake':
            protocol = self._stored_protocol(row)
            assert protocol is not None  # checked by _load
            emergency = protocol.emergency
        view = SessionView.model_validate_json(row['view_json'])
        session = Session(
            emergency=emergency,
            node=row['node'],
            paused=bool(row['paused']),
            pending=cast(Answer | None, row['pending']),
            revision=row['revision'],
            clarifications=row['clarifications'],
            relay=view.relay,
            incident=view.incident,
            incident_protocol=view.incident_protocol,
            observations=view.observations,
        )
        # Permissions are derived from the workflow, including for pre-upgrade rows.
        view = view.model_copy(update={'options': options(self.workflow.protocols, session)})
        return Entry(
            session=session,
            view=view,
            expires=row['expires_at'],
            running=cast(Action | None, row['running_action']),
        )

    def create(self) -> CreatedSession:
        token = secrets.token_urlsafe(32)
        token_hash = _hash_token(token)
        session, view = self.workflow.initial()
        view_json = view.model_dump_json()

        with self._tx() as cur:
            now = self.clock()
            self._purge(cur, now)
            count = cur.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]
            if count >= self.capacity:
                raise SessionError('session_capacity')
            cur.execute(
                """
                INSERT INTO sessions (
                    token_hash, protocol_id, protocol_version,
                    node, paused, pending, revision, clarifications,
                    view_json, created_at, updated_at, expires_at,
                    running_action, running_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                """,
                (
                    token_hash,
                    '',
                    '',
                    session.node,
                    int(session.paused),
                    session.pending,
                    session.revision,
                    session.clarifications,
                    view_json,
                    now,
                    now,
                    now + self.ttl,
                ),
            )
        return CreatedSession(session_id=token, **view.model_dump())

    def get(self, token: str) -> SessionView:
        token_hash = _hash_token(token)
        with self._tx() as cur:
            self._purge(cur, self.clock())
            row = self._load(cur, token_hash)
            return self._to_entry(row).view

    def set_location(self, token: str, location: LocationInput) -> LocationView:
        token_hash = _hash_token(token)
        with self._tx() as cur:
            now = self.clock()
            self._purge(cur, now)
            row = self._load(cur, token_hash)
            entry = self._to_entry(row)
            if entry.session.relay == 'closed':
                raise SessionError('invalid_action')
            saved = normalize_location(location, now)
            cur.execute(
                """
                UPDATE sessions
                SET location_json = ?, updated_at = ?, expires_at = ?
                WHERE token_hash = ?
                """,
                (saved.model_dump_json(), now, now + self.ttl, token_hash),
            )
            return saved

    def get_location(self, token: str) -> LocationView:
        token_hash = _hash_token(token)
        with self._tx() as cur:
            self._purge(cur, self.clock())
            row = self._load(cur, token_hash)
            raw = row['location_json']
            return LocationView.model_validate_json(raw) if raw else unknown_location()

    def declare_gesture(self, token: str, gesture: GestureInput) -> DeclaredGesture:
        token_hash = _hash_token(token)
        with self._tx() as cur:
            now = self.clock()
            self._purge(cur, now)
            row = self._load(cur, token_hash)
            entry = self._to_entry(row)
            if entry.session.relay == 'closed':
                raise SessionError('invalid_action')
            emergency = entry.session.incident
            reference = entry.session.incident_protocol
            if (emergency is None or reference is None
                    or gesture.emergency not in (None, emergency)
                    or gesture.protocol not in (None, reference)):
                raise SessionError('invalid_action')
            # A paused session can outlive its original catalogue. Never use the
            # wording of a newer card just because its node ID still exists.
            protocol = self.workflow.protocols.get(emergency)
            if protocol is None or (protocol.id, protocol.version, protocol.language) != (
                reference.id, reference.version, reference.language
            ):
                raise SessionError('invalid_action')
            node = protocol.nodes.get(gesture.node_id)
            if node is None or node.kind != 'instruction':
                raise SessionError('invalid_action')
            existing = _GESTURE_LIST.validate_json(row['gestures_json'])
            declared = DeclaredGesture(
                emergency=emergency,
                protocol=reference,
                node_id=gesture.node_id,
                text=node.text,
                declared_at=now,
            )
            updated = (*existing, declared)[-MAX_OBSERVATIONS:]
            cur.execute(
                """
                UPDATE sessions
                SET gestures_json = ?, updated_at = ?, expires_at = ?
                WHERE token_hash = ?
                """,
                (_GESTURE_LIST.dump_json(updated).decode('utf-8'), now, now + self.ttl, token_hash),
            )
            return declared

    def get_bilan(self, token: str) -> Bilan:
        token_hash = _hash_token(token)
        with self._tx() as cur:
            now = self.clock()
            self._purge(cur, now)
            row = self._load(cur, token_hash)
            entry = self._to_entry(row)
            raw_location = row['location_json']
            location = LocationView.model_validate_json(raw_location) if raw_location else None
            gestures = _GESTURE_LIST.validate_json(row['gestures_json'])
            return build_bilan(self.workflow.protocols, entry.session, location, gestures, now)

    def delete(self, token: str) -> None:
        token_hash = _hash_token(token)
        with self._tx() as cur:
            cur.execute('DELETE FROM sessions WHERE token_hash = ?', (token_hash,))

    def _reserve(self, token: str, turn: Turn) -> _Reservation:
        token_hash = _hash_token(token)
        reservation_id = secrets.token_hex(16)
        with self._tx() as cur:
            self._purge(cur, self.clock())
            row = self._load(cur, token_hash)
            current = self._to_entry(row)
            if current.session.revision != turn.revision:
                raise SessionError('stale_revision')
            if turn.action not in current.view.options:
                raise SessionError('invalid_action')
            # Never queue an answer behind a different question. Only higher
            # priority interruptions may replace an existing reservation.
            if current.running and INTERRUPT_PRIORITY.get(turn.action, 0) <= INTERRUPT_PRIORITY.get(
                current.running, 0
            ):
                raise SessionError('turn_in_progress')
            cur.execute(
                """
                UPDATE sessions
                SET running_action = ?, running_id = ?
                WHERE token_hash = ? AND revision = ?
                """,
                (turn.action, reservation_id, token_hash, current.session.revision),
            )
            return _Reservation(
                token_hash=token_hash,
                reservation_id=reservation_id,
                session=current.session,
            )

    def _commit(self, reserved: _Reservation, session: Session, view: SessionView) -> SessionView:
        protocol = self.workflow.protocols[session.protocol] if session.node != 'intake' else None
        view_json = view.model_dump_json()
        with self._tx() as cur:
            now = self.clock()
            self._purge(cur, now)
            row = cur.execute(
                'SELECT revision, running_id FROM sessions WHERE token_hash = ?',
                (reserved.token_hash,),
            ).fetchone()
            if row is None:
                raise SessionError('session_not_found')
            if row['running_id'] != reserved.reservation_id or row['revision'] != reserved.session.revision:
                raise SessionError('stale_revision')
            cur.execute(
                """
                UPDATE sessions
                SET protocol_id = ?, protocol_version = ?,
                    node = ?, paused = ?, pending = ?, revision = ?, clarifications = ?,
                    view_json = ?, updated_at = ?, expires_at = ?,
                    running_action = NULL, running_id = NULL
                WHERE token_hash = ? AND running_id = ?
                """,
                (
                    protocol.id if protocol else '',
                    protocol.version if protocol else '',
                    session.node,
                    int(session.paused),
                    session.pending,
                    session.revision,
                    session.clarifications,
                    view_json,
                    now,
                    now + self.ttl,
                    reserved.token_hash,
                    reserved.reservation_id,
                ),
            )
            return view

    def _release(self, reserved: _Reservation) -> None:
        with self._tx() as cur:
            cur.execute(
                """
                UPDATE sessions
                SET running_action = NULL, running_id = NULL
                WHERE token_hash = ? AND running_id = ?
                """,
                (reserved.token_hash, reserved.reservation_id),
            )

    async def turn(self, token: str, turn: Turn) -> SessionView:
        reserved = self._reserve(token, turn)
        committed = False
        try:
            session, view = await self.workflow.run(
                reserved.session, turn.action, turn.text.strip()
            )
            result = self._commit(reserved, session, view)
            committed = True
            return result
        finally:
            # Cancellation, deletion or a competing interruption must never restore
            # an older revision or leave a live session permanently busy.
            if not committed:
                self._release(reserved)
