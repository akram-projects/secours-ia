"""Exercise the same UI without opening a port or activating the service worker."""

import shutil
import sys

from browser_live import ROOT, URL, exercise, exercise_voice
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(ROOT / 'backend'))
from app.config import Settings
from app.main import create_app


def main():
    with TestClient(create_app(Settings())) as client, sync_playwright() as playwright:

        def serve(route):
            request = route.request
            if not request.url.startswith(URL + '/'):
                route.abort()
                return
            response = client.request(
                request.method,
                request.url,
                headers={key: value for key, value in request.headers.items()
                         if key in ('content-type', 'range')},
                content=request.post_data_buffer,
            )
            route.fulfill(
                status=response.status_code,
                headers=dict(response.headers),
                body=response.content,
            )

        executable = (
            shutil.which('chromium')
            or shutil.which('chromium-browser')
            or shutil.which('google-chrome')
        )
        browser = playwright.chromium.launch(executable_path=executable, headless=True)
        page = browser.new_page(
            viewport={'width': 390, 'height': 844},
            is_mobile=True,
            has_touch=True,
            service_workers='block',
        )
        page.route('**/*', serve)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        exercise(page)
        exercise_voice(page)
        assert not errors, errors
        browser.close()
        print('PASS: React and FastAPI with in-process requests.')


if __name__ == '__main__':
    main()
