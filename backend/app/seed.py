"""Explicit ingestion. Runtime uses a separate read-only Qdrant credential."""
import os, httpx
from .protocol import load_protocol, payload, point_id, COLLECTION
from .config import Settings

def main():
    s=Settings.env(); p=load_protocol(); key=os.getenv('QDRANT_WRITE_KEY',''); headers={'api-key':key} if key else {}
    with httpx.Client(base_url=s.qdrant_url,headers=headers,timeout=15,trust_env=False) as c:
        path=f'/collections/{COLLECTION}'; r=c.get(path)
        if r.status_code==404:
            c.put(path,json={'vectors':{}}).raise_for_status()
        else: r.raise_for_status()
        points=[{'id':point_id(p,k),'vector':{},'payload':payload(p,k)} for k in p.nodes]
        c.put(path+'/points?wait=true',json={'points':points}).raise_for_status()
        for k in p.nodes:
            r=c.get(path+'/points/'+point_id(p,k)); r.raise_for_status(); assert r.json()['result']['payload']==payload(p,k)
    print(f'{len(points)} fiches de simulation vérifiées par ID.')
if __name__=='__main__': main()
