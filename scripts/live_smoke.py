"""Manual deployment check. Only synthetic inputs, with no telephone interaction."""

import argparse
import ssl

import httpx


def request(client, method, path, **kwargs):
    # HTTPStatusError includes the URL, which can contain the session token.
    try:
        response = client.request(method, path, **kwargs)
        if not response.is_success:
            raise RuntimeError(f'Échec de {method} (HTTP {response.status_code}).')
        if method == 'DELETE':
            return
        data = response.json()
    except (httpx.HTTPError, ValueError):
        raise RuntimeError(f'Échec de {method} ou réponse illisible.') from None
    if not isinstance(data, dict):
        raise RuntimeError('Réponse inattendue.')
    return data


def exercise(client, classifier, graph, repository):
    health = request(client, 'GET', '/api/health')
    if (health['classifier'], health['graph'], health['repository']) != (classifier, graph, repository):
        raise RuntimeError('Configuration du serveur inattendue.')

    view = request(client, 'POST', '/api/sessions')
    path = '/api/sessions/' + view['session_id']

    def turn(action, expected, text=''):
        nonlocal view
        body = {'action': action, 'text': text, 'revision': view['revision']}
        view = request(client, 'POST', path + '/turn', json=body)
        if view['error'] or view['node'] != expected:
            raise RuntimeError(f'Étape attendue après {action} · {expected}')

    try:
        turn('message', 'scene', 'Un adulte saigne abondamment du bras')
        for node in ['adult', 'breathing', 'wound', 'object', 'pressure']:
            turn('yes', node)
        if view['record']['approval'] != 'draft_simulation_only':
            raise RuntimeError('Statut de simulation attendu.')
        turn('pause', 'intake')
        if view['record'] is not None or view['relay'] != 'call':
            raise RuntimeError('Pause non confirmée.')
        turn('resume', 'intake')
        turn('operator', 'intake')
        if view['relay'] != 'operator':
            raise RuntimeError('Relais direct non confirmé.')
        place = {'landmark': 'Repère fictif', 'confirmed': True}
        request(client, 'PUT', path + '/location', json=place)
        turn('close', 'intake')
        report = request(client, 'GET', path + '/bilan')
        if (
            report['session_status'] != 'closed'
            or report['location']['landmark'] != place['landmark']
            or report['declared_actions']['items']
        ):
            raise RuntimeError('Bilan de clôture incohérent.')
    finally:
        request(client, 'DELETE', path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='https://localhost')
    parser.add_argument('--ca', help='Certificat de confiance local au format PEM')
    parser.add_argument('--classifier', default='fixture')
    parser.add_argument('--graph', default='langgraph')
    parser.add_argument('--repository', default='qdrant')
    args = parser.parse_args()
    tls = ssl.create_default_context(cafile=args.ca)
    with httpx.Client(base_url=args.url, timeout=30, trust_env=False, verify=tls) as client:
        exercise(client, args.classifier, args.graph, args.repository)
    print('Parcours, relais et bilan de simulation vérifiés.')


if __name__ == '__main__':
    main()
