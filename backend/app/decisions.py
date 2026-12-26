"""Pure simulation rules. No provider calls, free text, HTTP or storage."""

from dataclasses import dataclass, replace
from typing import Literal

from .classifier import Label
from .models import Action, Answer, TurnFailure
from .protocol import Protocol

SAFE = 'Contactez les secours et suivez leurs consignes. Aucun geste spécifique n’est proposé.'
INITIAL = 'Décrivez une urgence fictive. Pour une urgence réelle, contactez les secours.'
CHANGE = 'Évaluation interrompue. Contactez les secours. Décrivez la situation actuelle.'
PAUSE = 'Appel simulé : le guidage est suspendu. Priorité aux professionnels.'
RESUME = 'Reprise de l’évaluation. Décrivez la situation actuelle.'
Interpretation = Label | Literal['unavailable']


@dataclass(frozen=True)
class Session:
    node: str = 'intake'
    paused: bool = False
    pending: Answer | None = None
    revision: int = 0
    clarifications: int = 0


@dataclass(frozen=True)
class Decision:
    session: Session
    notice: str | None = None
    failure: TurnFailure | None = None


def options(protocol: Protocol, session: Session) -> tuple[Action, ...]:
    if session.paused:
        return ('resume',)
    interrupts: tuple[Action, ...] = ('change', 'pause')
    if session.node == 'intake':
        return ('message', *interrupts)
    if session.pending:
        return ('confirm', 'reject', 'message', *interrupts)
    kind = protocol.nodes[session.node].kind
    if kind == 'question':
        return ('yes', 'no', 'unknown', 'message', *interrupts)
    if kind == 'instruction':
        return ('next', 'message', *interrupts)
    return interrupts


def clarify(protocol: Protocol, session: Session, notice: str) -> Decision:
    rules = protocol.safety
    target = session.node
    if target != 'intake':
        target = protocol.nodes[target].target('unknown')
    if target == rules.referral or session.clarifications >= rules.max_clarifications:
        return Decision(Session(node=rules.referral, revision=session.revision))
    return Decision(
        replace(session, pending=None, clarifications=session.clarifications + 1), notice
    )


def decide(protocol: Protocol, old: Session, action: Action, label: Interpretation) -> Decision:
    """Advance one revision. Only a clarification or pending answer retains step state."""
    if action not in options(protocol, old):
        raise ValueError('Action non autorisée dans cet état')
    fresh = Session(revision=old.revision + 1)
    if action == 'pause':
        return Decision(replace(fresh, paused=True), PAUSE)
    if action in ('change', 'resume'):
        return Decision(fresh, CHANGE if action == 'change' else RESUME)
    if label == 'unavailable':
        return Decision(fresh, 'Classification indisponible. ' + SAFE, 'classifier_unavailable')
    if label == 'changed':
        return Decision(replace(fresh, node=protocol.safety.referral), 'Évaluation interrompue.')

    current = replace(old, revision=fresh.revision)
    if old.node == 'intake':
        if label == 'bleeding':
            return Decision(replace(fresh, node=protocol.entry))
        if label == 'unsupported':
            return Decision(fresh, SAFE)
        if label == 'non_emergency':
            return Decision(
                fresh, 'Assistant réservé aux urgences simulées. Décrivez un incident fictif.'
            )
        return clarify(
            protocol, current, 'Situation incertaine. Décrivez brièvement ce qui se passe. ' + SAFE
        )

    node = protocol.nodes[old.node]
    if action == 'reject':
        return clarify(protocol, current, 'Réponse non retenue. Répondez avec les boutons.')
    if action == 'confirm' and old.pending:
        return Decision(replace(fresh, node=node.target(old.pending)))
    if action in ('yes', 'no', 'next'):
        return Decision(replace(fresh, node=node.target(action)))
    if label in ('yes', 'no'):
        return Decision(replace(current, pending=label), 'Confirmez la réponse interprétée.')
    return clarify(protocol, current, 'Réponse incertaine. Vérifiez la question avant de répondre.')
