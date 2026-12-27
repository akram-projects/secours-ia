"""Explicit ingestion. Runtime uses a separate read-only Qdrant credential."""

import os

import httpx

from .config import Settings
from .protocol import COLLECTION, load_protocols, payload, point_id, verified_record


def main() -> None:
    s = Settings.env()
    protocols = load_protocols()
    key = os.getenv('QDRANT_WRITE_KEY', '')
    headers = {'api-key': key} if key else {}
    with httpx.Client(base_url=s.qdrant_url, headers=headers, timeout=15, trust_env=False) as c:
        path = f'/collections/{COLLECTION}'
        r = c.get(path)
        if r.status_code == 404:
            c.put(path, json={'vectors': {}}).raise_for_status()
        else:
            r.raise_for_status()
        for p in protocols:
            points = [
                {'id': point_id(p, k), 'vector': {}, 'payload': payload(p, k)} for k in p.nodes
            ]
            c.put(path + '/points?wait=true', json={'points': points}).raise_for_status()
            for k in p.nodes:
                response = c.get(path + '/points/' + point_id(p, k))
                response.raise_for_status()
                verified_record(p, k, response.json()['result'])
    total = sum(len(p.nodes) for p in protocols)
    print(f'{total} fiches de simulation vérifiées par ID.')


if __name__ == '__main__':
    main()