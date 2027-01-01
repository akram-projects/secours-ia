"""Run from the disposable Compose project created by the HTTPS CI job."""

import os
import ssl
import subprocess
import time

import httpx

from live_smoke import exercise


def check(client):
    for _ in range(45):
        try:
            if client.get('/api/health/ready').status_code == 200:
                break
        except httpx.TransportError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError('HTTPS readiness failed')

    response = client.get(f"http://127.0.0.1:{os.environ['HTTP_PORT']}/", follow_redirects=False)
    assert response.status_code == 308
    # HTTPX can omit the trailing slash on a bare base URL. Nginx preserves the requested /.
    assert response.headers['location'] == str(client.base_url.join('/'))
    assert client.get('/').status_code == 200
    assert client.get('/sw.js').headers['cache-control'] == 'no-cache'
    assert client.get('/.hidden').status_code == 404
    health = client.get('/api/health')
    assert health.json()['transcription'] is False
    assert health.headers['cache-control'] == 'no-store'
    assert health.headers['x-frame-options'] == 'DENY'
    assert health.headers['referrer-policy'] == 'no-referrer'
    assert health.headers['x-content-type-options'] == 'nosniff'
    assert 'max-age=' in health.headers['strict-transport-security']
    policy = health.headers['permissions-policy']
    assert 'geolocation=(self)' in policy and 'microphone=(self)' in policy
    exercise(client, 'fixture', 'langgraph', 'qdrant')

    created = client.post('/api/sessions')
    assert created.status_code == 201
    token = created.json()['session_id']
    path = '/api/sessions/' + token
    try:
        response = client.put(path + '/location', json={
            'address': 'fiction-address', 'latitude': 12.34567, 'confirmed': True,
        })
        assert response.status_code == 422
        response = client.post(path + '/turn', content=b'fiction-input' * 6000)
        assert response.status_code == 413
        assert response.json()['code'] == 'request_too_large'
    finally:
        client.delete(path)

    # Both upload names share the same quota, even with changing forwarded headers.
    statuses = []
    for index in range(10):
        route, field = ('transcribe', 'file') if index % 2 else ('transcriptions', 'audio')
        response = client.post(
            '/api/' + route,
            files={field: ('fiction-name.txt', b'fiction-sound', 'text/plain')},
            headers={'X-Real-IP': f'192.0.2.{index + 1}'},
        )
        statuses.append(response.status_code)
        if response.status_code == 429:
            assert response.json()['code'] == 'rate_limited'
            assert int(response.headers['retry-after']) > 0
            assert response.headers['cache-control'] == 'no-store'
            break
    assert statuses[:2] == [415, 415] and statuses[-1] == 429
    logs = subprocess.check_output(
        ['docker', 'compose', 'logs', '--no-color', 'nginx', 'api'], stderr=subprocess.STDOUT
    )
    sensitive = [token, 'fiction-', '12.34567', os.environ['QDRANT_READ_KEY'],
                 os.environ['QDRANT_WRITE_KEY']]
    if any(value.encode() in logs for value in sensitive):
        raise RuntimeError('Sensitive data detected in service logs')


if __name__ == '__main__':
    tls = ssl.create_default_context(cafile='nginx/certs/server.crt')
    # Trust this exact disposable certificate with either OpenSSL or mkcert.
    tls.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    url = f"https://127.0.0.1:{os.environ['HTTPS_PORT']}"
    with httpx.Client(base_url=url, verify=tls, trust_env=False, timeout=10) as client:
        check(client)
    print('HTTPS, headers, workflow, rate limits and log checks passed.')
