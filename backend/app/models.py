"""Shared, validated HTTP contracts for the simulator."""

import math
from typing import Annotated, Literal, NotRequired, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator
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
# 'call' records the witness's intent only. Dialing and connection are unverified.
Relay = Literal['call', 'operator', 'on_site', 'closed']
Incident = Literal['bleeding', 'cardiac_arrest', 'choking']
Language = Literal['fr', 'ar', 'ary']
TurnFailure = Literal['classifier_unavailable', 'protocol_unavailable', 'protocol_mismatch']
LocationSource = Literal['gps', 'manual', 'gps_and_manual']
CareStatusCode = Literal[
    'no_professional_guidance',
    'call_in_progress_unknown_outcome',
    'operator_guided',
    'on_site_care',
    'closed',
    'referred_no_confirmed_relay',
]


class ProtocolRef(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    id: str
    version: str
    # All references written before language selection were French.
    language: Language = 'fr'


class Observation(TypedDict):
    """An answer confirmed by the witness, not a medical finding."""

    emergency: Incident
    node_id: str
    answer: Answer
    # Older sessions stored only the three fields above.
    question: NotRequired[str]
    protocol_id: NotRequired[str]
    protocol_version: NotRequired[str]
    language: NotRequired[Language]


class Record(TypedDict):
    protocol_id: str
    version: str
    language: Language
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


class StartSession(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    language: Language = 'fr'


class SessionView(BaseModel):
    """Only verified content and state are returned. User text stays out of the view."""

    model_config = ConfigDict(extra='forbid', frozen=True)
    language: Language = 'fr'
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
    incident_protocol: ProtocolRef | None = None
    observations: tuple[Observation, ...] = ()


class CreatedSession(SessionView):
    session_id: str


def _require_true(value: object) -> Literal[True]:
    # Literal[True] alone also accepts numeric 1.
    if value is not True:
        raise ValueError('Confirmation explicite requise.')
    return True


ExplicitTrue = Annotated[Literal[True], BeforeValidator(_require_true)]


class LocationInput(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    accuracy_m: float | None = Field(default=None, ge=0.0, le=100000.0)
    address: str | None = Field(default=None, max_length=300)
    landmark: str | None = Field(default=None, max_length=300)
    confirmed: ExplicitTrue

    @model_validator(mode='after')
    def check_location(self) -> Self:
        has_lat = self.latitude is not None
        has_lon = self.longitude is not None
        if has_lat != has_lon:
            raise ValueError('Latitude et longitude requises ensemble.')
        if has_lat and not (math.isfinite(self.latitude) and math.isfinite(self.longitude)):
            raise ValueError('Coordonnées GPS invalides.')
        if self.accuracy_m is not None and (not has_lat or not math.isfinite(self.accuracy_m)):
            raise ValueError('Précision GPS invalide.')
        address = (self.address or '').strip()
        landmark = (self.landmark or '').strip()
        if not has_lat and not address and not landmark:
            raise ValueError('Localisation GPS ou adresse/repère requis.')
        return self


class LocationView(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    status: Literal['confirmed', 'unknown']
    confirmed: bool = False
    source: LocationSource | None = None
    latitude: float | None = None
    longitude: float | None = None
    accuracy_m: float | None = None
    address: str | None = None
    landmark: str | None = None
    updated_at: float | None = None


class GestureInput(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    emergency: Incident | None = None
    protocol: ProtocolRef | None = None
    node_id: str = Field(min_length=1, max_length=64)
    performed: ExplicitTrue


class DeclaredGesture(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    emergency: Incident
    node_id: str
    text: str
    declared_at: float
    # Historical items may have only their original text.
    protocol: ProtocolRef | None = None


class BilanIncident(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    status: Literal['identified', 'unknown']
    type: Incident | None = None
    label: str
    protocol_id: str | None = None
    protocol_version: str | None = None
    language: Language | None = None


class BilanObservation(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    emergency: Incident
    node_id: str
    question: str | None = None
    protocol_id: str | None = None
    protocol_version: str | None = None
    language: Language | None = None
    answer: Answer


class BilanDeclaredActions(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    status: Literal['declared', 'none_declared']
    items: tuple[DeclaredGesture, ...] = ()
    note: str = 'Une consigne affichée ne prouve pas qu’un geste a été effectué.'


class BilanCareStatus(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    code: CareStatusCode
    label: str
    relay: Relay | None = None
    paused: bool


class Bilan(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    session_status: Literal['active', 'paused', 'closed']
    language: Language = 'fr'
    revision: int
    generated_at: float
    clinical_ready: Literal[False] = False
    disclaimer: str = 'Synthèse de simulation — ne constitue pas un constat médical.'
    location: LocationView
    incident: BilanIncident
    confirmed_observations: tuple[BilanObservation, ...] = ()
    declared_actions: BilanDeclaredActions
    care_status: BilanCareStatus


class TranscriptionResult(BaseModel):
    """Transcript returned without interpretation or medical decision."""

    model_config = ConfigDict(extra='forbid', frozen=True)
    text: str = Field(min_length=1, max_length=500)
    language: Language
    latency_ms: float
    audio_duration_ms: float | None = None
    clinical_ready: Literal[False] = False


class ApiError(BaseModel):
    code: str
    detail: str


class Health(BaseModel):
    status: Literal['process_ready'] = 'process_ready'
    mode: Literal['demo'] = 'demo'
    clinical_ready: Literal[False] = False
    dependency_checks: Literal['not_performed'] = 'not_performed'
    languages: tuple[Language, ...]
    transcription: bool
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
