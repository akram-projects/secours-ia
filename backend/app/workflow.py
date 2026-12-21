from dataclasses import dataclass, replace
from typing import TypedDict, Literal
from .protocol import payload

@dataclass(frozen=True)
class Session:
    node: str = 'intake'
    paused: bool = False
    pending: str | None = None
    revision: int = 0

class FlowState(TypedDict, total=False):
    session: Session
    action: str
    text: str
    label: str
    candidate: Session
    reply: dict

SAFE='Contactez les secours et suivez leurs consignes. Aucun geste spécifique n’est proposé.'
class Workflow:
    def __init__(self, protocol, classifier, repository, engine):
        self.p=protocol; self.c=classifier; self.r=repository; self.engine=engine
        self.graph=None
        if engine=='langgraph':
            from langgraph.graph import StateGraph, START, END
            b=StateGraph(FlowState)
            b.add_node('interpret',self.interpret); b.add_node('transition',self.transition); b.add_node('retrieve',self.retrieve)
            b.add_edge(START,'interpret'); b.add_edge('interpret','transition'); b.add_edge('transition','retrieve'); b.add_edge('retrieve',END)
            self.graph=b.compile()

    async def interpret(self,s):
        session=s['session']; action=s['action']; label='unknown'
        if action=='message' and not session.paused and session.pending is None:
            if session.node=='intake' or self.p.nodes[session.node].kind=='question':
                try: label=await self.c.classify(s['text'],'intake' if session.node=='intake' else 'answer', '' if session.node=='intake' else self.p.nodes[session.node].text)
                except Exception: label='unavailable'
        return {'label':label}

    async def transition(self,s):
        old=s['session']; action=s['action']; label=s['label']; new=replace(old,revision=old.revision+1); note=None
        if action=='pause': new=replace(new,paused=True,pending=None); note='Appel simulé : le guidage est suspendu. Priorité aux professionnels.'
        elif action=='resume':
            if old.paused: new=replace(new,paused=False,node='intake',pending=None); note='Reprise de l’évaluation. Décrivez la situation actuelle.'
            else: note='Aucune suspension en cours.'
        elif old.paused: note='Guidage suspendu. Reprenez uniquement si aucun professionnel ne vous guide.'
        elif old.pending:
            if action=='confirm': new=replace(new,node=getattr(self.p.nodes[old.node],old.pending),pending=None)
            elif action=='reject': new=replace(new,pending=None); note='Réponse non retenue. Répondez avec les boutons.'
            else: note='Confirmez ou corrigez l’interprétation avant de continuer.'
        elif old.node=='intake':
            if action=='message':
                if label=='bleeding': new=replace(new,node=self.p.entry)
                elif label=='non_emergency': note='Assistant réservé aux urgences simulées. Décrivez un incident fictif.'
                elif label=='unsupported': note=SAFE
                elif label=='unavailable': note='Classification indisponible. '+SAFE
                else: note='Situation incertaine. Décrivez brièvement ce qui se passe. '+SAFE
            else: note='Décrivez la situation fictive par texte.'
        else:
            n=self.p.nodes[old.node]
            if n.kind=='question':
                if action in ('yes','no','unknown'): new=replace(new,node=getattr(n,action))
                elif action=='message':
                    if label in ('yes','no'): new=replace(new,pending=label); note='Confirmez la réponse interprétée.'
                    elif label=='unavailable': note='Classification indisponible. Utilisez les boutons. '+SAFE
                    else:
                        new=replace(new,node=n.unknown); note='Réponse incertaine.'
                else: note='Répondez à la question affichée.'
            elif n.kind=='instruction':
                if action=='next': new=replace(new,node=n.next)
                else: note='Pour continuer la simulation, utilisez « Suite ». En cas de changement, réévaluez ou suivez les secours.'
            else: note=SAFE
        return {'candidate':new,'reply':{'notice':note}}

    async def retrieve(self,s):
        old=s['session']; new=s['candidate']; note=s['reply']['notice']; record=None; error=False
        if not new.paused and new.node!='intake' and not new.pending:
            try:
                record=await self.r.get(new.node)
                if record!=payload(self.p,new.node): raise ValueError('Fiche non conforme')
            except Exception:
                # Fail closed: no instruction, never use stale/fallback content.
                record=None; new=replace(old,revision=new.revision,paused=True,pending=None); note='Référentiel indisponible ou incohérent. '+SAFE; error=True
        options=[]
        if new.paused: options=['resume']
        elif new.pending: options=['confirm','reject','pause']
        elif new.node=='intake': options=['pause']
        elif record['kind']=='question': options=['yes','no','unknown','pause']
        elif record['kind']=='instruction': options=['next','pause']
        else: options=['pause']
        return {'candidate':new,'reply':{'node':new.node,'revision':new.revision,'paused':new.paused,'pending':new.pending,'notice':note,'record':record,'options':options,'error':error}}

    async def run(self,session,action,text=''):
        s={'session':session,'action':action,'text':text}
        if self.graph: s=await self.graph.ainvoke(s)
        else:
            for fn in (self.interpret,self.transition,self.retrieve): s.update(await fn(s))
        return s['candidate'],s['reply']
