"""S3-08 : liste les audios attendus et construit le manifeste.

python scripts/audio_manifest.py          -> audio_lines.csv + fichiers manquants
python scripts/audio_manifest.py --write  -> remplit audio-manifest.js (après S3-02)
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / 'frontend/public/audio'
MANIFEST = ROOT / 'frontend/public/audio-manifest.js'

rows = []
for source in sorted((ROOT / 'backend/data').glob('*.json')):
    p = json.loads(source.read_text(encoding='utf-8'))
    for node_id, node in p['nodes'].items():
        if node['kind'] not in ('question', 'instruction'):
            continue
        rows.append({
            'protocol_id': p['id'], 'version': p['version'],
            'language': p['language'], 'node_id': node_id,
            'file': f"{p['language']}/{p['id']}-{p['version']}/{node_id}.mp3",
            # La première fiche contient aussi le rappel d'appel aux secours.
            'text': ' '.join(filter(None, [node.get('contact'), node['text']])),
        })

with open(ROOT / 'audio_lines.csv', 'w', encoding='utf-8-sig', newline='') as out:
    writer = csv.DictWriter(out, ['file', 'text'], extrasaction='ignore')
    writer.writeheader()
    writer.writerows(rows)

present = [r for r in rows if (AUDIO / r['file']).is_file()]
expected = {r['file'] for r in rows}
for r in rows:
    if r not in present:
        print('manquant :', r['file'])
for f in sorted(AUDIO.rglob('*')):
    if f.is_file() and f.relative_to(AUDIO).as_posix() not in expected:
        print('inattendu :', f.relative_to(AUDIO).as_posix())
print(f'{len(present)}/{len(rows)} fichiers présents')

if '--write' in sys.argv:
    if not MANIFEST.exists():
        sys.exit('audio-manifest.js absent : fusionnez d’abord S3-02.')
    keys = ('protocol_id', 'version', 'language', 'node_id', 'file')
    entries = [{k: r[k] for k in keys} for r in present]
    MANIFEST.write_text(
        '// Généré par scripts/audio_manifest.py.\n'
        f'export const recordings = {json.dumps(entries, indent=2)};\n',
        encoding='utf-8', newline='\n')
    print(f'Manifeste écrit : {len(entries)} entrées')