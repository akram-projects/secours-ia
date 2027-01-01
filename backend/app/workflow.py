"""The Python and LangGraph runners share the same three steps and state contract."""

from collections.abc import Mapping
from typing import TypedDict, cast

from .classifier import (
    COMPATIBLE,
    LABELS,
    Classifier,
    FixtureClassifier,
    Stage,
    conflicts_with_answer,
    conflicts_with_emergency,
    normalize_answer,
    safety_override,
    signals,
)
from .decisions import INITIAL, SAFE, Decision, Interpretation, Protocols, Session, decide, options
from .models import Action, Language, Record, SessionView, TurnFailure
from .protocol import Protocol, ProtocolMismatch, Repository, index_protocols, payload


class FlowState(TypedDict, total=False):
    session: Session
    action: Action
    text: str
    label: Interpretation
    decision: Decision
    reply: SessionView


class Cards:
    """Readiness probe covering the cards of every loaded protocol."""

    def __init__(self, repositories: list[Repository]) -> None:
        self.repositories = repositories

    async def check(self) -> bool:
        for repository in self.repositories:
            if not await repository.check():
                return False
        return True


class Workflow:
    def __init__(
        self,
        protocol: Protocol,
        classifier: Classifier,
        repository: Repository,
        engine: str,
        extra: tuple[tuple[Protocol, Repository], ...] = (),
        language_classifiers: Mapping[Language, Classifier] | None = None,
    ) -> None:
        books = ((protocol, repository), *extra)
        self.catalog = index_protocols(tuple(p for p, _ in books))
        self.repositories = {(p.language, p.emergency): r for p, r in books}
        self.classifier = classifier
        # A staged translation must cover every French protocol before use.
        self._extra_classifiers = {
            language: adapter
            for language, adapter in (language_classifiers or {}).items()
            if language != 'fr'
            and self.protocols_for(language).keys() == self.catalog['fr'].keys()
        }
        self.cards = Cards([r for _, r in books])
        self.graph = None
        if engine == 'langgraph':
            from langgraph.graph import END, START, StateGraph

            graph = StateGraph(FlowState)
            graph.add_node('interpret', self.interpret)
            graph.add_node('transition', self.transition)
            graph.add_node('retrieve', self.retrieve)
            graph.add_edge(START, 'interpret')
            graph.add_edge('interpret', 'transition')
            graph.add_edge('transition', 'retrieve')
            graph.add_edge('retrieve', END)
            self.graph = graph.compile()
        elif engine != 'python':
            raise ValueError('Moteur de guidage inconnu')

    def protocols_for(self, language: Language) -> Protocols:
        return self.catalog.get(language, {})

    @property
    def classifiers(self) -> dict[Language, Classifier]:
        return {'fr': self.classifier, **self._extra_classifiers}

    def view(self, decision: Decision, record: Record | None = None) -> SessionView:
        session = decision.session
        return SessionView(
            language=session.language,
            node=session.node,
            revision=session.revision,
            paused=session.paused,
            pending=session.pending,
            notice=decision.notice,
            record=record,
            options=options(self.protocols_for(session.language), session),
            error=decision.failure is not None,
            error_code=decision.failure,
            relay=session.relay,
            incident=session.incident,
            incident_protocol=session.incident_protocol,
            observations=session.observations,
        )

    def initial(self, language: Language = 'fr') -> tuple[Session, SessionView]:
        session = Session(language=language)
        return session, self.view(Decision(session, INITIAL))

    async def interpret(self, state: FlowState) -> FlowState:
        if state['action'] != 'message':
            return {'label': 'unknown'}
        session, text = state['session'], state['text']
        classifier = self.classifiers.get(session.language)
        if classifier is None:
            return {'label': 'unavailable'}
        protocols = self.protocols_for(session.language)
        stage: Stage = 'intake'
        question = ''
        if session.node != 'intake':
            node = protocols[session.protocol].nodes[session.node]
            if session.pending or node.kind != 'question':
                return {'label': 'changed'}
            stage, question = 'answer', node.text
            if isinstance(classifier, FixtureClassifier):
                text = classifier.normalize_choice(text, session.protocol, session.node, session.language)
            text = normalize_answer(text, session.protocol, session.node, session.language)

        override = safety_override(text, stage, session.language)
        if stage == 'intake':
            # Refuse signals that no loaded protocol can handle.
            found = signals(text, session.language)
            if found and not any(found <= COMPATIBLE[e] for e in protocols):
                override = 'unsupported'
        if override:
            return {'label': override}
        try:
            label = await classifier.classify(text, stage, question)
        except Exception:  # noqa: BLE001 - never continue from an unclassified update
            return {'label': 'unavailable'}
        if label not in LABELS[stage]:
            return {'label': 'unavailable'}
        # Plain uncertainty was handled locally. An unknown description could be a change.
        if stage == 'answer' and (
            label == 'unknown' or conflicts_with_answer(text, label, session.language, session.node)
        ):
            return {'label': 'changed'}
        if stage == 'intake' and conflicts_with_emergency(text, label, session.language):
            return {'label': 'unsupported'}
        return {'label': label}

    async def transition(self, state: FlowState) -> FlowState:
        session = state['session']
        protocols = self.protocols_for(session.language)
        return {'decision': decide(protocols, session, state['action'], state['label'])}

    async def retrieve(self, state: FlowState) -> FlowState:
        decision = state['decision']
        session = decision.session
        record = None
        if not session.paused and session.node != 'intake':
            try:
                repository = self.repositories[session.language, session.protocol]
                record = await repository.get(session.node)
                if record != payload(self.catalog[session.language][session.protocol], session.node):
                    raise ProtocolMismatch('Fiche non conforme')
            except Exception as exc:  # noqa: BLE001 - fail closed for all repository adapters
                failure: TurnFailure = (
                    'protocol_mismatch'
                    if isinstance(exc, ProtocolMismatch)
                    else 'protocol_unavailable'
                )
                record = None
                decision = Decision(
                    Session(
                        language=session.language,
                        revision=session.revision,
                        paused=True,
                        incident=session.incident,
                        incident_protocol=session.incident_protocol,
                        observations=session.observations,
                    ),
                    'Référentiel indisponible ou incohérent. ' + SAFE,
                    failure,
                )
        return {'decision': decision, 'reply': self.view(decision, record)}

    async def run(
        self, session: Session, action: Action, text: str = ''
    ) -> tuple[Session, SessionView]:
        if action not in options(self.protocols_for(session.language), session):
            raise ValueError('Action non autorisée dans cet état')
        state: FlowState = {'session': session, 'action': action, 'text': text}
        if self.graph is not None:
            state = cast(FlowState, await self.graph.ainvoke(state))
        else:
            for step in (self.interpret, self.transition, self.retrieve):
                state.update(await step(state))
        return state['decision'].session, state['reply']

    async def check(self) -> bool:
        # Exercise the actual runner without a persisted session, message or card lookup.
        state, view = await self.run(Session(), 'pause')
        return state.relay == 'call' and view.record is None and 'resume' in view.options
