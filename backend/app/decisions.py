"""Pure simulation rules. No provider calls, free text, HTTP or storage."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal

from .classifier import Label
from .models import Action, Answer, Language, Observation, ProtocolRef, Relay, TurnFailure
from .protocol import Emergency, Protocol

Protocols = Mapping[Emergency, Protocol]
# Referral used when the emergency could not be identified.
FALLBACK: Emergency = 'bleeding'

SAFE = 'Contactez les secours et suivez leurs consignes. Aucun geste spécifique n’est proposé.'
INITIAL = 'Décrivez une urgence fictive. Pour une urgence réelle, contactez les secours.'
CHANGE = 'Évaluation interrompue. Contactez les secours. Décrivez la situation actuelle.'
PAUSE = 'Guidage suspendu. Issue de l’appel inconnue. Suivez en priorité les consignes des secours.'
RELAYS: dict[Action, tuple[Relay, str]] = {
    'pause': ('call', PAUSE),
    'operator': ('operator', 'Un opérateur vous guide. Suivez uniquement ses consignes.'),
    'on_site': ('on_site', 'Les secours ont pris le relais. Suivez leurs consignes.'),
    'close': ('closed', 'Parcours terminé.'),
}
RELAY_OPTIONS: dict[Relay, tuple[Action, ...]] = {
    'call': ('resume', 'operator', 'on_site', 'close'),
    'operator': ('resume', 'on_site', 'close'),
    'on_site': ('resume', 'close'),
    'closed': (),
}
MAX_OBSERVATIONS = 50
RESUME = 'Reprise de l’évaluation. Décrivez la situation actuelle.'
Interpretation = Label | Literal['unavailable']


@dataclass(frozen=True)
class Session:
    node: str = 'intake'
    language: Language = 'fr'
    paused: bool = False
    pending: Answer | None = None
    revision: int = 0
    clarifications: int = 0
    emergency: Emergency | None = None
    relay: Relay | None = None
    # Kept through pauses and new assessments, for the report.
    incident: Emergency | None = None
    incident_protocol: ProtocolRef | None = None
    observations: tuple[Observation, ...] = ()

    @property
    def protocol(self) -> Emergency:
        return self.emergency or FALLBACK


@dataclass(frozen=True)
class Decision:
    session: Session
    notice: str | None = None
    failure: TurnFailure | None = None


def options(protocols: Protocols, session: Session) -> tuple[Action, ...]:
    if session.paused:
        return RELAY_OPTIONS[session.relay] if session.relay else ('resume',)
    # A third party may have called. A handover does not imply a call in this tab.
    interrupts: tuple[Action, ...] = ('change', 'pause', 'operator', 'on_site', 'close')
    if session.node == 'intake':
        return ('message', *interrupts)
    if session.pending:
        return ('confirm', 'reject', 'message', *interrupts)
    kind = protocols[session.protocol].nodes[session.node].kind
    if kind == 'question':
        return ('yes', 'no', 'unknown', 'message', *interrupts)
    if kind == 'instruction':
        return ('next', 'message', *interrupts)
    return interrupts


def clarify(protocols: Protocols, session: Session, notice: str) -> Decision:
    if session.node == 'intake' and session.protocol not in protocols:
        return Decision(session, SAFE)
    protocol = protocols[session.protocol]
    rules = protocol.safety
    target = session.node
    if target != 'intake':
        target = protocol.nodes[target].target('unknown')
    if target == rules.referral or session.clarifications >= rules.max_clarifications:
        return Decision(
            replace(
                session,
                node=rules.referral,
                pending=None,
                clarifications=0,
                emergency=session.protocol,
            )
        )
    return Decision(
        replace(session, pending=None, clarifications=session.clarifications + 1), notice
    )


def decide(protocols: Protocols, old: Session, action: Action, label: Interpretation) -> Decision:
    """Advance one revision. Only a clarification or pending answer retains step state."""
    if action not in options(protocols, old):
        raise ValueError('Action non autorisée dans cet état')
    fresh = Session(
        language=old.language,
        revision=old.revision + 1,
        incident=old.incident,
        incident_protocol=old.incident_protocol,
        observations=old.observations,
    )
    if action in RELAYS:
        relay, notice = RELAYS[action]
        return Decision(replace(fresh, paused=True, relay=relay), notice)
    if action in ('change', 'resume'):
        return Decision(fresh, CHANGE if action == 'change' else RESUME)
    if label == 'unavailable':
        return Decision(fresh, 'Classification indisponible. ' + SAFE, 'classifier_unavailable')
    if label == 'changed':
        referral = protocols[old.protocol].safety.referral
        return Decision(
            replace(fresh, node=referral, emergency=old.protocol), 'Évaluation interrompue.'
        )

    current = replace(old, revision=fresh.revision)
    if old.node == 'intake':
        for emergency, protocol in protocols.items():
            if label == emergency:
                return Decision(
                    replace(
                        fresh,
                        node=protocol.entry,
                        emergency=emergency,
                        incident=emergency,
                        incident_protocol=ProtocolRef(
                            id=protocol.id, version=protocol.version, language=protocol.language
                        ),
                    )
                )
        if label in ('bleeding', 'cardiac_arrest', 'choking'):
            return Decision(fresh, SAFE)
        if label == 'unsupported':
            return Decision(fresh, SAFE)
        if label == 'non_emergency':
            return Decision(
                fresh, 'Assistant réservé aux urgences simulées. Décrivez un incident fictif.'
            )
        return clarify(
            protocols,
            current,
            'Situation incertaine. Décrivez brièvement ce qui se passe. ' + SAFE,
        )

    protocol = protocols[old.protocol]
    node = protocol.nodes[old.node]
    fresh = replace(fresh, emergency=old.protocol)
    if action == 'reject':
        return clarify(protocols, current, 'Réponse non retenue. Répondez avec les boutons.')
    answer: Answer | None = None
    if action == 'confirm':
        answer = old.pending
    elif action == 'yes' or action == 'no':
        answer = action
    if answer:
        seen: Observation = {
            'emergency': old.protocol,
            'node_id': old.node,
            'answer': answer,
            'question': node.text,
            'protocol_id': protocol.id,
            'protocol_version': protocol.version,
            'language': protocol.language,
        }
        observations = (*old.observations, seen)[-MAX_OBSERVATIONS:]
        return Decision(replace(fresh, node=node.target(answer), observations=observations))
    if action == 'next':
        # Moving on does not prove that the gesture was done, so nothing is recorded.
        return Decision(replace(fresh, node=node.target('next')))
    if label in ('yes', 'no'):
        return Decision(replace(current, pending=label), 'Confirmez la réponse interprétée.')
    return clarify(protocols, current, 'Réponse incertaine. Vérifiez la question avant de répondre.')
