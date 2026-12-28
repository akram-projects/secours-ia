"""Shared, validated HTTP contracts for the French simulator."""

from typing import Literal, NotRequired, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing_extensions import TypedDict

Action = Literal[
    'message',
    'yes',
    'no',
    'unknown',
    'next',
    'confirm',
    'reject',
    'pause',
    'resume',
    'change',
    'operator',
    'on_site',
    'close',
]
Answer = Literal['yes', 'no']
# 'call' means a call was started and its result is unknown.
Relay = Literal['call', 'operator', 'on_site', 'closed']
Incident = Literal['bleeding', 'cardiac_arrest', 'choking']
TurnFailure = Literal['classifier_unavailable', 'protocol_unavailable', 'protocol_mismatch']


class Observation(TypedDict):
    """An answer confirmed by the witness, not a medical finding."""

    emergency: Incident
    node_id: str
    answer: Answer


class Record(TypedDict):
    protocol_id: str
    version: str
    language: Literal['fr']
    approval: Literal['draft_simulation_only']
    source: str
    node_id: str
    kind: Literal['question', 'instruction', 'terminal']
    text: str
    contact: NotRequired[str]


class Turn(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    revision: int = Field(ge=0)
    action: Action
    text: str = Field(default='', max_length=500)

    @model_validator(mode='after')
    def check_text(self) -> Self:
        if (self.action == 'message') != bool(self.text.strip()):
            raise ValueError('Texte requis uniquement pour message')
        return self


class SessionView(BaseModel):
    """Only verified content and state are returned. User text stays out of the view."""

    model_config = ConfigDict(extra='forbid', frozen=True)
    node: str
    revision: int
    paused: bool
    pending: Answer | None
    notice: str | None
    record: Record | None
    options: tuple[Action, ...]
    error: bool
    error_code: TurnFailure | None
    relay: Relay | None = None
    incident: Incident | None = None
    observations: tuple[Observation, ...] = ()


class CreatedSession(SessionView):
    session_id: str


class ApiError(BaseModel):
    code: str
    detail: str


class Health(BaseModel):
    status: Literal['process_ready'] = 'process_ready'
    mode: Literal['demo'] = 'demo'
    clinical_ready: Literal[False] = False
    dependency_checks: Literal['not_performed'] = 'not_performed'
    classifier: str
    graph: str
    repository: str


class Checks(BaseModel):
    classifier: bool
    graph: bool
    repository: bool


class Readiness(BaseModel):
    status: Literal['ready', 'unavailable']
    clinical_ready: Literal[False] = False
    checks: Checks