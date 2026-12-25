from dataclasses import dataclass, replace
from typing import Literal, TypedDict

from .classifier import LABELS, conflicts_with_answer, safety_override
from .protocol import payload

SAFE = 'Contactez les secours et suivez leurs consignes. Aucun geste spécifique n’est proposé.'
INITIAL = 'Décrivez une urgence fictive. Pour une urgence réelle, contactez les secours.'
CHANGE = 'Évaluation interrompue. Contactez les secours. Décrivez la situation actuelle.'
PAUSE = 'Appel simulé : le guidage est suspendu. Priorité aux professionnels.'
RESUME = 'Reprise de l’évaluation. Décrivez la situation actuelle.'


@dataclass(frozen=True)
class Session:
    node: str = 'intake'
    paused: bool = False
    pending: Literal['yes', 'no'] | None = None
    revision: int = 0
    clarifications: int = 0


class FlowState(TypedDict, total=False):
    session: Session
    action: str
    text: str
    label: str
    candidate: Session
    notice: str | None
    error: bool
    reply: dict


class Workflow:
    def __init__(self, protocol, classifier, repository, engine):
        self.protocol = protocol
        self.classifier = classifier
        self.repository = repository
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

    def options(self, session):
        if session.paused:
            return ['resume']
        if session.node == 'intake':
            return ['message', 'change', 'pause']
        if session.pending:
            actions = ['confirm', 'reject', 'message']
        else:
            kind = self.protocol.nodes[session.node].kind
            actions = {
                'question': ['yes', 'no', 'unknown', 'message'],
                'instruction': ['next', 'message'],
                'terminal': [],
            }[kind]
        return [*actions, 'change', 'pause']

    def reply(self, session, notice, record=None, error=False):
        return {
            'node': session.node,
            'revision': session.revision,
            'paused': session.paused,
            'pending': session.pending,
            'notice': notice,
            'record': record,
            'options': self.options(session),
            'error': error,
        }

    async def interpret(self, state):
        if state['action'] != 'message':
            return {'label': 'unknown'}

        session, text = state['session'], state['text']
        stage, question = 'intake', ''
        if session.node != 'intake':
            node = self.protocol.nodes[session.node]
            # Only the buttons are valid confirmations or instruction acknowledgements.
            # New free text at these stages must invalidate the old path immediately.
            if session.pending or node.kind != 'question':
                return {'label': 'changed'}
            stage, question = 'answer', node.text

        override = safety_override(text, stage)
        if override:
            return {'label': override}
        try:
            label = await self.classifier.classify(text, stage, question)
        except Exception:  # noqa: BLE001 - never continue from an unclassified update
            return {'label': 'unavailable'}
        if label not in LABELS[stage]:
            return {'label': 'unavailable'}
        # An unrecognised description could be a new symptom. Only allow a
        # clarification on a plain expression of uncertainty, or its button.
        if stage == 'answer' and (label == 'unknown' or conflicts_with_answer(text, label)):
            return {'label': 'changed'}
        return {'label': label}

    def clarify(self, session, notice):
        rules = self.protocol.safety
        target = session.node
        if target != 'intake':
            target = self.protocol.nodes[target].unknown
        if target == rules.referral or session.clarifications >= rules.max_clarifications:
            return self.move(session, rules.referral)
        return {
            'candidate': replace(session, pending=None, clarifications=session.clarifications + 1),
            'notice': notice,
        }

    @staticmethod
    def move(session, target, notice=None):
        # Only the revision survives a change of step. In particular, there
        # is no stored confirmation that could be reused after reassessment.
        return {'candidate': Session(node=target, revision=session.revision), 'notice': notice}

    async def transition(self, state):
        old, action, label = state['session'], state['action'], state['label']
        session = replace(old, revision=old.revision + 1)
        if action == 'pause':
            return {'candidate': Session(paused=True, revision=session.revision), 'notice': PAUSE}
        if action in ('change', 'resume'):
            return self.move(session, 'intake', CHANGE if action == 'change' else RESUME)
        if label == 'unavailable':
            return {
                **self.move(session, 'intake', 'Classification indisponible. ' + SAFE),
                'error': True,
            }
        if label == 'changed':
            return self.move(session, self.protocol.safety.referral, 'Évaluation interrompue.')

        if old.node == 'intake':
            if label == 'bleeding':
                return self.move(session, self.protocol.entry)
            if label == 'unsupported':
                return self.move(session, 'intake', SAFE)
            if label == 'non_emergency':
                return self.move(
                    session,
                    'intake',
                    'Assistant réservé aux urgences simulées. Décrivez un incident fictif.',
                )
            return self.clarify(
                session, 'Situation incertaine. Décrivez brièvement ce qui se passe. ' + SAFE
            )

        node = self.protocol.nodes[old.node]
        if action == 'reject':
            return self.clarify(session, 'Réponse non retenue. Répondez avec les boutons.')
        if action == 'confirm':
            return self.move(session, getattr(node, old.pending))
        if action == 'next':
            return self.move(session, node.next)
        if action in ('yes', 'no'):
            return self.move(session, getattr(node, action))
        if label in ('yes', 'no'):
            return {
                'candidate': replace(session, pending=label),
                'notice': 'Confirmez la réponse interprétée.',
            }
        return self.clarify(session, 'Réponse incertaine. Vérifiez la question avant de répondre.')

    async def retrieve(self, state):
        session, notice = state['candidate'], state['notice']
        error = state.get('error', False)
        record = None
        if not session.paused and session.node != 'intake':
            try:
                record = await self.repository.get(session.node)
                if record != payload(self.protocol, session.node):
                    raise ValueError('Fiche non conforme')
            except Exception:  # noqa: BLE001 - fail closed on any repository failure
                # Never fall back to a previous question, confirmation or instruction.
                record = None
                session = Session(revision=session.revision, paused=True)
                notice = 'Référentiel indisponible ou incohérent. ' + SAFE
                error = True
        return {'candidate': session, 'reply': self.reply(session, notice, record, error)}

    async def run(self, session, action, text=''):
        if action not in self.options(session):
            raise ValueError('Action non autorisée dans cet état')
        state = {'session': session, 'action': action, 'text': text}
        if self.graph:
            state = await self.graph.ainvoke(state)
        else:
            for step in (self.interpret, self.transition, self.retrieve):
                state.update(await step(state))
        return state['candidate'], state['reply']
