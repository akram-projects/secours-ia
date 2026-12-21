import asyncio, time, secrets
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict, model_validator
from .config import Settings, ROOT
from .protocol import load_protocol, JsonRepository, QdrantRepository
from .classifier import FixtureClassifier, RemoteClassifier
from .workflow import Session, Workflow

class Turn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    revision: int=Field(ge=0)
    action: Literal['message','yes','no','unknown','next','confirm','reject','pause','resume']
    text: str=Field(default='',max_length=500)
    @model_validator(mode='after')
    def check(self):
        if (self.action=='message') != bool(self.text.strip()): raise ValueError('Texte requis uniquement pour message')
        return self

class Store:
    def __init__(self): self.items={}; self.lock=asyncio.Lock()
    def purge(self):
        now=time.monotonic()
        for key,(_,_,t) in list(self.items.items()):
            if now-t>3600: self.items.pop(key,None)


def create_app(settings=None, classifier=None, repository=None):
    s=settings or Settings.env(); s.validate(); p=load_protocol()
    c=classifier or (FixtureClassifier() if s.classifier=='fixture' else RemoteClassifier(s))
    r=repository or (JsonRepository(p) if s.repository=='json' else QdrantRepository(p,s.qdrant_url,s.qdrant_key))
    flow=Workflow(p,c,r,s.graph); store=Store(); app=FastAPI(title='Secours IA – Sprint 1 (simulation)',version='0.1.1')
    @app.middleware('http')
    async def headers(request,call_next):
        res=await call_next(request)
        if request.url.path.startswith('/api'): res.headers['Cache-Control']='no-store'
        res.headers['X-Content-Type-Options']='nosniff'; res.headers['Referrer-Policy']='no-referrer'; res.headers['X-Frame-Options']='DENY'
        return res
    @app.get('/api/health')
    async def health(): return {'status':'process_ready','mode':'demo','classifier':s.classifier,'graph':s.graph,'repository':s.repository,'clinical_ready':False,'dependency_checks':'not_performed'}
    @app.post('/api/sessions',status_code=201)
    async def start():
        async with store.lock:
            store.purge()
            if len(store.items)>=500: raise HTTPException(503,'Capacité de démonstration atteinte')
            token=secrets.token_urlsafe(32); session=Session(); reply={'node':'intake','revision':0,'paused':False,'pending':None,'notice':'Décrivez une urgence fictive. Pour une urgence réelle, contactez les secours.','record':None,'options':['pause'],'error':False}; store.items[token]=(session,reply,time.monotonic())
        return {'session_id':token,**reply}
    @app.get('/api/sessions/{token}')
    async def get(token:str):
        async with store.lock:
            store.purge(); row=store.items.get(token)
            if not row: raise HTTPException(404,'Session inconnue ou expirée')
            return row[1]
    @app.post('/api/sessions/{token}/turn')
    async def turn(token:str,body:Turn):
        # Snapshot under lock; release during remote calls. Commit only if revision is unchanged.
        async with store.lock:
            store.purge(); row=store.items.get(token)
            if not row: raise HTTPException(404,'Session inconnue ou expirée')
            old=row[0]
            if body.revision!=old.revision: raise HTTPException(409,'Révision obsolète ; rechargez la session')
            # Prevent skipping questions, forced resume, unsolicited instructions.
            allowed=set(row[1]['options'])
            if body.action=='message' and not old.paused and not old.pending and (old.node=='intake' or p.nodes[old.node].kind=='question'): allowed.add('message')
            if body.action not in allowed: raise HTTPException(409,'Action non autorisée dans cet état')
        new,reply=await flow.run(old,body.action,body.text.strip())
        async with store.lock:
            store.purge(); current=store.items.get(token)
            if not current: raise HTTPException(404,'Session inconnue ou expirée')
            if current[0].revision!=old.revision: raise HTTPException(409,'Révision obsolète ; rechargez la session')
            store.items[token]=(new,reply,time.monotonic()); return reply
    @app.delete('/api/sessions/{token}',status_code=204)
    async def delete(token:str):
        async with store.lock: store.items.pop(token,None)
        return Response(status_code=204)
    web=Path(__file__).resolve().parents[2]/'frontend'/'public'
    if not web.exists(): web=ROOT/'web'
    if web.exists(): app.mount('/',StaticFiles(directory=web,html=True),name='web')
    return app

app=create_app()
