"""Recette S3-06 après exercise_voice, avec son Chromium muet et dictée simulée."""

import json
from pathlib import Path

from playwright.sync_api import expect


ROUTES = {
    'bleeding': ['scene', 'adult', 'breathing', 'wound', 'object', 'pressure'],
    'cardiac_arrest': ['scene', 'adult', 'response', 'breathing', 'cpr_start'],
    'choking': ['scene', 'adult', 'choking', 'conscious', 'effective_cough', 'cough_support'],
}


def check_layout(page):
    assert page.evaluate("""() => {
        const controls = document.querySelectorAll('header button, .actions button, .composer button');
        return document.documentElement.scrollWidth <= innerWidth &&
            [...controls].every(button => {
                const r = button.getBoundingClientRect();
                return r.height >= 44 && r.width >= 44 && r.left >= 0 && r.right <= innerWidth;
            });
    }""")
    for selector in ('.call', '.change', '.relay-link', '.instruction', '.actions button:last-child'):
        expect(page.locator(selector)).to_be_in_viewport()


def exercise_matrix(page, report):
    """Traverser chaque parcours jusqu’à la première consigne puis au bilan clôturé."""
    books = [json.loads(p.read_text(encoding='utf-8')) for p in
             (Path(__file__).resolve().parents[1] / 'backend/data').glob('protocol*.json')]
    field = page.locator('.composer textarea')
    question = page.locator('.instruction')
    # Le statut React précède le décodage. Mesurer le véritable événement playing.
    page.evaluate("""() => {
        window.Audio = function () {
            const audio = new window.nativeAudio();
            audio.muted = true;
            const play = audio.play.bind(audio);
            audio.play = () => {
                const start = performance.now();
                const path = new URL(audio.src).pathname;
                audio.addEventListener('playing', () => {
                    window.started = {path, ms: performance.now() - start};
                }, {once: true});
                return play();
            };
            return audio;
        };
    }""")

    def button(key):
        return page.get_by_role('button', name=t[key], exact=True)

    def enter(text):
        before = page.evaluate('turns')
        if mode == 'voice':
            page.evaluate('value => { window.dictation = value; }', text + '...')
            button('mic').click()
            button('stop').click()
            expect(field).to_have_value(text + '...')
            assert page.evaluate('lang => spoken === lang && !tracks', code)
        field.fill(text)
        assert page.evaluate('turns') == before
        button('send').click()

    results = []
    for code in ('fr', 'ar', 'ary'):
        page.get_by_role('combobox').select_option(code)
        expect(field).to_be_editable()
        expect(page.locator('html')).to_have_attribute('dir', 'ltr' if code == 'fr' else 'rtl')
        expect(page.locator('.languages bdi')).to_have_count(0)
        t, descriptions = page.evaluate("""async code => {
            const {ui, examples} = await import('/i18n.js');
            return [JSON.parse(JSON.stringify(ui(code))), examples[code]];
        }""", code)
        for width in (320, 360, 390, 1024):
            page.set_viewport_size({'width': width, 'height': 740})
            expect(page.locator('.composer .dictate')).to_be_in_viewport()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(report / f's306-{code}-{width}-accueil.png'))
        for incident, route in ROUTES.items():
            book = next(p for p in books if p['language'] == code and p['id'] == incident + '_adult_simple')
            for mode in ('text', 'voice'):
                width = 320 if mode == 'voice' else 390
                page.set_viewport_size({'width': width, 'height': 740})
                enter(descriptions[incident])
                for i, node in enumerate(route):
                    expect(question).to_have_text(book['nodes'][node]['text'])
                    expect(question).to_have_attribute('lang', code)
                    if i == len(route) - 1:
                        break
                    check_layout(page)
                    if i == 0:
                        page.evaluate('window.started = null')
                        button('replay').click()
                        page.wait_for_function('!!window.started', timeout=12000)
                        audio = page.evaluate('window.started')
                        assert audio['path'] == f"/audio/{code}/{book['id']}-{book['version']}/scene.mp3"
                    if i == len(route) - 2:
                        page.screenshot(path=str(report / f's306-{code}-{incident}-{width}.png'))
                    choice = page.locator('.actions .direct').first
                    label = choice.inner_text()
                    if i == 0 or i == len(route) - 2:
                        enter(label)
                        confirm = page.locator('.actions .primary')
                        expect(confirm).to_contain_text(label)
                        expect(question).to_have_text(book['nodes'][node]['text'])
                        confirm.click()
                    else:
                        choice.click()
                button('gesture').click()
                button('gestureConfirm').click()
                expect(page.locator('.gesture')).to_have_text(t['gestureSaved'])
                button('operator').click()
                expect(question).to_have_count(0)
                expect(page.locator('.actions')).to_contain_text(t['on_site'])
                button('on_site').click()
                expect(page.locator('.actions')).not_to_contain_text(t['on_site'])
                button('close').click()
                expect(page.locator('.actions')).to_have_count(0)
                expect(page.locator('.current')).to_be_visible()
                button('reportPanel').click()
                instruction = book['nodes'][route[-1]]['text']
                expect(page.locator('.bilan')).to_contain_text(t['closed'])
                expect(page.locator('.bilan')).to_contain_text(instruction)
                page.evaluate('window.copied = null')
                button('copy').click()
                page.wait_for_function('text => window.copied?.includes(text)', arg=instruction)
                button('newSession').click()
                expect(button('cancel')).to_be_focused()
                button('resetConfirm').click()
                expect(field).to_have_value('')
                results.append(dict(language=code, incident=incident, mode=mode, width=width,
                                    instruction=route[-1], play_to_playing_ms=audio['ms']))
    assert len(results) == 18
    (report / 's306-browser.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
