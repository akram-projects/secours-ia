"""Single-process sessions. Only the latest state and verified view are retained."""

import secrets
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace
from threading import Lock
from typing import Literal

from .decisions import Session
from .models import Action, CreatedSession, SessionView, Turn
from .workflow import Workflow

SessionCode = Literal[
    'session_not_found', 'session_capacity', 'stale_revision', 'invalid_action', 'turn_in_progress'
]
INTERRUPT_PRIORITY: dict[Action, int] = {'change': 1, 'pause': 2}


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


class SessionService:
    """Reserve synchronously, run I/O outside the lock, commit by reservation identity."""

    def __init__(
        self,
        workflow: Workflow,
        *,
        capacity: int = 500,
        ttl: float = 3600,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if capacity < 1 or ttl <= 0:
            raise ValueError('Capacité et durée de session strictement positives requises.')
        self.workflow = workflow
        self.capacity = capacity
        self.ttl = ttl
        self.clock = clock
        self._entries: OrderedDict[str, Entry] = OrderedDict()
        self._lock = Lock()

    def _purge(self) -> None:
        # All sessions have the same TTL and successful turns move to the end.
        now = self.clock()
        while self._entries and next(iter(self._entries.values())).expires <= now:
            self._entries.popitem(last=False)

    def _lookup(self, token: str) -> Entry:
        self._purge()
        entry = self._entries.get(token)
        if entry is None:
            raise SessionError('session_not_found')
        return entry

    def create(self) -> CreatedSession:
        with self._lock:
            self._purge()
            if len(self._entries) >= self.capacity:
                raise SessionError('session_capacity')
            token = secrets.token_urlsafe(32)
            session, view = self.workflow.initial()
            self._entries[token] = Entry(session, view, self.clock() + self.ttl)
            return CreatedSession(session_id=token, **view.model_dump())

    def get(self, token: str) -> SessionView:
        with self._lock:
            return self._lookup(token).view

    def delete(self, token: str) -> None:
        with self._lock:
            self._entries.pop(token, None)

    def _reserve(self, token: str, turn: Turn) -> Entry:
        with self._lock:
            current = self._lookup(token)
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
            reserved = replace(current, running=turn.action)
            self._entries[token] = reserved
            return reserved

    async def turn(self, token: str, turn: Turn) -> SessionView:
        reserved = self._reserve(token, turn)
        try:
            session, view = await self.workflow.run(
                reserved.session, turn.action, turn.text.strip()
            )
            with self._lock:
                if self._lookup(token) is not reserved:
                    raise SessionError('stale_revision')
                self._entries[token] = Entry(session, view, self.clock() + self.ttl)
                self._entries.move_to_end(token)
                return view
        finally:
            # Cancellation, deletion or a competing interruption must never restore
            # an older revision or leave a live session permanently busy.
            with self._lock:
                if self._entries.get(token) is reserved:
                    self._entries[token] = replace(reserved, running=None)
