"""Pure location normalization and structured first-aid report (bilan) builders."""

from .decisions import Protocols, Session
from .models import (
    Bilan,
    BilanCareStatus,
    BilanDeclaredActions,
    BilanIncident,
    BilanObservation,
    CareStatusCode,
    DeclaredGesture,
    Incident,
    LocationInput,
    LocationSource,
    LocationView,
    Relay,
)

INCIDENT_LABELS: dict[Incident, str] = {
    'bleeding': 'Hémorragie externe sévère',
    'cardiac_arrest': 'Suspicion d’arrêt cardiaque',
    'choking': 'Étouffement',
}

RELAY_STATUSES: dict[Relay, tuple[CareStatusCode, str]] = {
    'call': ('call_in_progress_unknown_outcome', 'Appel aux secours en cours ou résultat inconnu'),
    'operator': ('operator_guided', 'Guidage par un opérateur des secours'),
    'on_site': ('on_site_care', 'Prise en charge sur place par les secours'),
    'closed': ('closed', 'Parcours clôturé'),
}


def unknown_location() -> LocationView:
    """Return an explicit unknown location when none has been confirmed."""
    return LocationView(status='unknown')


def normalize_location(data: LocationInput, updated_at: float) -> LocationView:
    """Normalize a validated location input into a confirmed LocationView."""
    has_gps = data.latitude is not None and data.longitude is not None
    address = (data.address or '').strip() or None
    landmark = (data.landmark or '').strip() or None
    has_manual = address is not None or landmark is not None
    source: LocationSource = (
        'gps_and_manual' if (has_gps and has_manual) else ('gps' if has_gps else 'manual')
    )
    return LocationView(
        status='confirmed',
        confirmed=True,
        source=source,
        latitude=data.latitude,
        longitude=data.longitude,
        accuracy_m=data.accuracy_m,
        address=address,
        landmark=landmark,
        updated_at=updated_at,
    )


def _build_incident(session: Session) -> BilanIncident:
    incident = session.incident
    if incident is None:
        return BilanIncident(status='unknown', label='Inconnu')
    protocol = session.incident_protocol
    return BilanIncident(
        status='identified',
        type=incident,
        label=INCIDENT_LABELS[incident],
        protocol_id=protocol.id if protocol else None,
        protocol_version=protocol.version if protocol else None,
        language=protocol.language if protocol else None,
    )


def _build_care_status(protocols: Protocols, session: Session) -> BilanCareStatus:
    if session.relay is not None:
        code, label = RELAY_STATUSES[session.relay]
    elif (
        session.node != 'intake'
        and protocols[session.protocol].nodes[session.node].kind == 'terminal'
    ):
        code, label = (
            'referred_no_confirmed_relay',
            'Orientation vers les secours, prise en charge non confirmée',
        )
    else:
        code, label = ('no_professional_guidance', 'Aucun guidage professionnel confirmé')
    return BilanCareStatus(code=code, label=label, relay=session.relay, paused=session.paused)


def build_bilan(
    protocols: Protocols,
    session: Session,
    location: LocationView | None,
    gestures: tuple[DeclaredGesture, ...],
    now: float,
) -> Bilan:
    """Assemble a truthful structured report without inferring unconfirmed data."""
    if session.relay == 'closed':
        session_status = 'closed'
    elif session.paused:
        session_status = 'paused'
    else:
        session_status = 'active'
    return Bilan(
        language=session.language,
        session_status=session_status,
        revision=session.revision,
        generated_at=now,
        location=location or unknown_location(),
        incident=_build_incident(session),
        confirmed_observations=tuple(BilanObservation(**obs) for obs in session.observations),
        declared_actions=BilanDeclaredActions(
            status='declared' if gestures else 'none_declared',
            items=gestures,
        ),
        care_status=_build_care_status(protocols, session),
    )
