"""Chrome end-to-end safety checks using the local FastAPI simulation only."""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from browser_s306 import exercise_matrix

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'playwright-report'
URL = 'http://127.0.0.1:8765'
DESCRIPTION = 'Un adulte saigne abondamment du bras'
NO_OBJECT = 'Aucun objet fiché dans la plaie'
CHANGE = 'La situation a changé'
CALL = 'SAMU 141 (Maroc) · Ouvrir le composeur'
RESUME = 'Reprendre sans guidage professionnel'


def intercept_devices(page):
    # Neutraliser le composeur avant de charger l'application, y compris au rechargement.
    page.add_init_script("""
        window.dials = [];
        const click = HTMLAnchorElement.prototype.click;
        HTMLAnchorElement.prototype.click = function () {
            if (this.protocol !== 'tel:') return click.call(this);
            window.dials.push([this.href, !!document.querySelector('.instruction')]);
        };
        Object.defineProperty(navigator, 'geolocation', {value: {
            getCurrentPosition(ok, fail) {
                window.gps = {accept: () => ok({coords: {latitude: 0, longitude: 0, accuracy: 12}}),
                              refuse: () => fail({code: 1})};
            },
        }});
        Object.defineProperty(navigator, 'clipboard', {value: {
            async writeText(text) { window.copied = text; },
        }});
    """)


def exercise_dialer_outage(page):
    intercept_devices(page)
    page.goto(URL)
    message = page.get_by_label('Message', exact=True)
    expect(message).to_be_enabled()
    # Leave both the classification and the pause unresolved.
    page.evaluate("""() => {
        const original = window.fetch;
        window.fetch = (path, options) => {
            if (path.endsWith('/turn')) {
                window.waiting = true;
                return new Promise(() => {});
            }
            return original(path, options);
        };
    }""")
    # Simuler la réduction de la fenêtre lorsque le clavier est ouvert.
    page.set_viewport_size({'width': 320, 'height': 360})
    message.fill(DESCRIPTION)
    expect(message).to_be_focused()
    expect(page.locator('.call')).to_be_in_viewport()
    page.get_by_role('button', name='Envoyer', exact=True).click()
    page.wait_for_function('window.waiting === true')
    expect(page.locator('.change')).to_be_in_viewport()
    expect(page.locator('.relay-link')).to_be_in_viewport()
    page.locator('.relay-link').click()
    expect(page.locator('#handover')).to_be_focused()
    expect(page.get_by_role('button', name='Un opérateur me guide')).to_be_in_viewport()
    page.get_by_role('button', name=CALL).click()
    assert page.evaluate('window.dials') == [['tel:141', False]]
    expect(page.locator('.dialer-help')).to_be_visible(timeout=1000)

    page.locator('.relay-link').click()
    page.get_by_role('button', name='Un opérateur me guide').click()
    expect(page.get_by_role('button', name='Les secours sont sur place')).to_be_enabled()
    assert page.evaluate('dials.length') == 1

    # A fresh shell with no API connection must also expose the dialer.
    page.add_init_script("""
        sessionStorage.clear();
        const fetchResource = window.fetch;
        window.fetch = (path, options) => path.startsWith('/api/')
            ? Promise.reject(new TypeError('offline')) : fetchResource(path, options);
    """)
    page.reload()
    expect(page.get_by_role('alert')).to_be_visible()
    page.get_by_role('button', name=CALL).click()
    assert page.evaluate('window.dials') == [['tel:141', False]]
    expect(page.locator('.dialer-help')).to_be_visible(timeout=1000)


def exercise(page):
    intercept_devices(page)
    REPORT.mkdir(exist_ok=True)
    protocol = json.loads((ROOT / 'backend/data/protocol.json').read_text(encoding='utf-8'))
    current = page.locator('.current')
    message = page.get_by_label('Message')

    def button(label):
        return page.get_by_role('button', name=label, exact=True)

    def send(text):
        message.fill(text)
        button('Envoyer').click()

    def check_step(node):
        expect(current.get_by_role('heading')).to_have_text(protocol['nodes'][node]['text'])
        expect(current).not_to_contain_text(protocol['version'])
        expect(page.locator('footer .reference')).to_be_hidden()

    def reach_object():
        send(DESCRIPTION)
        for node in ['scene', 'adult', 'breathing', 'wound']:
            check_step(node)
            button('Oui').click()
        check_step('object')

    def hold_response(action):
        page.evaluate(
            """action => {
            const original = window.fetch;
            window.releaseReply = null;
            window.fetch = async (path, opts={}) => {
                const response = await original(path, opts);
                if (opts.body && JSON.parse(opts.body).action === action) {
                    window.fetch = original;
                    await new Promise(resolve => {window.releaseReply = resolve;});
                }
                return response;
            };
        }""",
            action,
        )

    page.goto(URL)
    expect(page.get_by_text('Démo', exact=True)).to_be_visible()
    expect(page.get_by_text('Simulation uniquement')).to_have_count(0)
    expect(page.locator('#privacy')).to_be_visible()
    expect(message).to_be_enabled()
    about = page.locator('footer summary')
    for width in (320, 360, 390, 1024):
        page.set_viewport_size({'width': width, 'height': 740})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        expect(message).to_be_in_viewport()
        expect(button(CALL)).to_be_in_viewport()
    page.set_viewport_size({'width': 390, 'height': 844})
    expect(message).to_be_in_viewport()
    page.screenshot(path=str(REPORT / 'ui-start.png'), full_page=True)
    expect(button('Hémorragie')).to_be_hidden()
    page.locator('.examples summary').click()
    button('Hémorragie').click()
    expect(message).to_have_value(DESCRIPTION)
    message.press('Enter')
    check_step('scene')
    expect(page.get_by_text('Simulation uniquement', exact=True)).to_be_visible()
    expect(page.locator('.contact')).to_contain_text('Simulez l’appel aux secours')
    about.click()
    reference = page.locator('footer .reference')
    expect(reference).to_be_visible()
    expect(reference).to_contain_text(protocol['version'])
    expect(reference).to_contain_text('Étape scene')
    expect(page.get_by_text('Maroc · SAMU 141', exact=False)).to_be_visible()
    about.click()
    send('oui')
    expect(current).to_contain_text('La scène est-elle sûre pour vous ?')
    button('Confirmer « Oui »').click()
    for node in ['adult', 'breathing', 'wound', 'object']:
        check_step(node)
        button(NO_OBJECT if node == 'object' else 'Oui').click()
    check_step('pressure')
    expect(page.get_by_text('Simulation uniquement', exact=True)).to_be_visible()
    expect(button(CHANGE)).to_be_enabled()
    page.screenshot(path=str(REPORT / 'ui-guidance.png'), full_page=True)
    button('Bilan pour les secours').click()
    button('Déclarer ce geste dans le bilan').click()
    button('Annuler la déclaration').click()
    expect(page.locator('.bilan')).to_contain_text('Aucun geste déclaré')
    button('Déclarer ce geste dans le bilan').click()
    button('Je confirme avoir effectué ce geste').click()
    expect(page.locator('.bilan')).to_contain_text(protocol['nodes']['pressure']['text'])
    button('Bilan pour les secours').click()
    assert page.evaluate('window.dials.length') == 0
    button(CALL).dblclick()
    assert page.evaluate('window.dials') == [['tel:141', False]]
    expect(current).to_contain_text('Issue de l’appel inconnue')
    expect(page.locator('.instruction')).to_have_count(0)
    expect(button(CHANGE)).to_have_count(0)
    button(RESUME).click()
    send('Il ne respire plus')
    expect(current).to_contain_text('Aucun geste spécifique')
    button('Nouvelle session').click()
    button('Nouvelle simulation').click()
    expect(message).to_be_enabled()

    # Un tiers a appelé. Le message est déjà validé, mais sa réponse attend encore.
    before = page.evaluate('window.dials.length')
    hold_response('message')
    send(DESCRIPTION)
    page.wait_for_function("typeof window.releaseReply === 'function'")
    button('Un opérateur me guide').click()
    expect(current).to_contain_text('Un opérateur vous guide')
    page.evaluate('window.releaseReply()')
    expect(page.locator('.instruction')).to_have_count(0)
    button(RESUME).click()
    message.fill('Brouillon fictif')
    button('Les secours sont sur place').click()
    expect(current).to_contain_text('ont pris le relais')
    assert page.evaluate('window.dials.length') == before
    button(RESUME).click()
    send(DESCRIPTION)
    check_step('scene')
    button('Non').click()
    check_step('refer')
    expect(message).to_have_count(0)
    button(CHANGE).click()

    # Audit regression: the preceding checks no longer qualify this user for a gesture.
    reach_object()
    message.fill('Il ne respire plus')
    expect(button(NO_OBJECT)).to_be_disabled()
    button('Envoyer').click()
    check_step('refer')
    expect(button(NO_OBJECT)).to_have_count(0)
    expect(button('Suite')).to_have_count(0)
    button(CHANGE).click()
    expect(current).to_contain_text('Décrivez la situation actuelle')
    send(DESCRIPTION)
    button('Je ne sais pas').click()
    expect(current).to_contain_text('Réponse incertaine')
    button('Je ne sais pas').click()
    check_step('refer')
    button(CHANGE).click()

    # Delay a committed instruction so the change must recover from HTTP 409.
    reach_object()
    hold_response('yes')
    button(NO_OBJECT).click()
    page.wait_for_function("typeof window.releaseReply === 'function'")
    button(CHANGE).click()
    expect(current).to_contain_text('Décrivez la situation actuelle')
    page.evaluate('window.releaseReply()')
    send(DESCRIPTION)
    check_step('scene')
    expect(button('Suite')).to_have_count(0)

    for node in ['scene', 'adult', 'breathing', 'wound', 'object']:
        check_step(node)
        button(NO_OBJECT if node == 'object' else 'Oui').click()
    check_step('pressure')
    send('La situation a changé')
    check_step('refer')
    expect(button('Suite')).to_have_count(0)

    # A late server reply must also be discarded after a pause.
    button(CHANGE).click()
    hold_response('message')
    send(DESCRIPTION)
    page.wait_for_function("typeof window.releaseReply === 'function'")
    button(CALL).click()
    expect(current).to_contain_text('Issue de l’appel inconnue')
    page.evaluate('window.releaseReply()')
    expect(button(RESUME)).to_be_enabled()
    expect(page.locator('.instruction')).to_have_count(0)

    # Reloading preserves the valid session state.
    page.reload()
    expect(button(RESUME)).to_be_enabled()
    expect(current).to_contain_text('Issue de l’appel inconnue')
    assert page.evaluate('window.dials.length') == 0
    button('Un opérateur me guide').click()
    expect(current).to_contain_text('Un opérateur vous guide')
    button(RESUME).click()
    expect(message).to_be_enabled()
    send(DESCRIPTION)
    send('oui')
    expect(button('Confirmer « Oui »')).to_be_enabled()
    page.reload()
    expect(button('Confirmer « Oui »')).to_be_enabled()
    # Simuler la suspension de la page avant l'envoi de la pause.
    page.evaluate("() => { window.fetch = () => new Promise(() => {}); }")
    button(CALL).click()
    expect(page.locator('.instruction')).to_have_count(0)
    page.reload()
    expect(current).to_contain_text('Issue de l’appel inconnue')
    assert page.evaluate('window.dials.length') == 0
    exercise_resources(page)


def exercise_resources(page):
    def button(label):
        return page.get_by_role('button', name=label, exact=True)

    def copy_report(expected):
        expect(report).to_contain_text(expected)
        page.evaluate("window.copied = ''")
        button('Copier le bilan').click()
        expect(page.get_by_text('Bilan copié.', exact=True)).to_be_visible()
        assert page.evaluate(
            "s => copied.includes(s) && copied.includes('Synthèse de simulation')", expected
        )

    report = page.locator('.bilan')
    location = button('Lieu de l’incident')
    summary = button('Bilan pour les secours')
    gps = button('Obtenir ma position GPS')
    save = button('Confirmer le lieu')
    address = page.get_by_label('Adresse', exact=True)
    landmark = page.get_by_label('Repère', exact=True)
    message = page.get_by_label('Message')
    button('Nouvelle session').click()
    button('Nouvelle simulation').click()
    expect(message).to_be_enabled()
    summary.click()
    copy_report('Lieu inconnu')
    location.click()
    expect(save).to_be_disabled()
    assert page.evaluate('!window.gps')
    gps.click()
    page.evaluate('gps.refuse()')
    expect(page.get_by_text('Accès à la position refusé.', exact=False)).to_be_visible()
    gps.click()
    expect(message).to_be_enabled()
    expect(button(CALL)).to_be_enabled()
    address.fill('Adresse fictive')
    page.evaluate('gps.accept()')
    expect(page.locator('#location')).not_to_contain_text('Latitude')
    gps.click()
    page.evaluate('gps.accept()')
    expect(page.locator('#location')).to_contain_text('Latitude 0')
    landmark.fill('Repère fictif')
    button('Actualiser le bilan').click()
    expect(report).to_contain_text('Lieu inconnu')
    page.evaluate("""() => {
        const original = window.fetch;
        window.fetch = async (path, opts = {}) => {
            const response = await original(path, opts);
            if (opts.method === 'PUT' && path.endsWith('/location')) {
                window.fetch = original;
                await new Promise(done => { window.loseResponse = done; });
                throw new TypeError('Réponse perdue');
            }
            return response;
        };
    }""")
    save.click()
    page.wait_for_function("typeof window.loseResponse === 'function'")
    expect(button('Copier le bilan')).to_have_count(0)
    page.evaluate('window.loseResponse()')
    expect(page.locator('.place')).to_contain_text('Adresse fictive')
    copy_report('Repère fictif')
    expect(report).to_contain_text('Révision 0')
    expect(report).to_contain_text('Longitude 0')
    for width in (320, 360, 390, 1024):
        page.set_viewport_size({'width': width, 'height': 740})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.reload()
    # La session restaurée contient un lieu sans avoir encore reçu de message.
    expect(message).to_be_enabled()
    page.get_by_role('combobox').select_option('ary')
    expect(page.locator('.languages bdi')).to_have_text('Français')
    page.get_by_role('combobox').select_option('fr')
    location.click()
    expect(page.locator('.place')).to_contain_text('Repère fictif')
    button('Modifier le lieu').click()
    button('Retirer le GPS').click()
    address.fill('')
    save.click()
    expect(button('Modifier le lieu')).to_be_visible()
    summary.click()
    expect(report).to_contain_text('Repère fictif')
    expect(report).not_to_contain_text('Latitude')

    page.evaluate('''() => {
        const original = window.fetch;
        window.deletions = 0;
        window.fetch = (path, options) => {
            if (options?.method === 'DELETE') window.deletions++;
            return original(path, options);
        };
    }''')
    message.fill('Brouillon fictif')
    button('Nouvelle session').click()
    dialog = page.get_by_role('dialog')
    expect(dialog).to_contain_text('brouillons')
    expect(dialog).to_contain_text('lieu enregistré')
    expect(dialog).to_contain_text('bilan actuel')
    expect(dialog.get_by_role('button', name='Annuler')).to_be_focused()
    dialog.get_by_role('button', name='Annuler').click()
    expect(dialog).to_have_count(0)
    assert page.evaluate('deletions === 0')
    expect(report).to_contain_text('Repère fictif')
    expect(message).to_have_value('Brouillon fictif')

    for text in ['Un adulte ne respire plus', 'oui']:
        message.fill(text)
        button('Envoyer').click()
    expect(button('Confirmer « Oui »')).to_be_enabled()
    expect(report).to_contain_text('Aucune réponse confirmée')
    button('Corriger').click()
    button('Oui').click()
    expect(report).to_contain_text('Réponse du témoin : Oui')
    button(CHANGE).click()
    message.fill('Un adulte s’étouffe')
    button('Envoyer').click()
    expect(report).to_contain_text('Étouffement')
    button(CALL).click()
    copy_report('résultat inconnu')
    button('Un opérateur me guide').click()
    copy_report('Guidage par un opérateur')
    button('Les secours sont sur place').click()
    button('Terminer').click()
    copy_report('Session clôturée')
    expect(button('Modifier le lieu')).to_have_count(0)
    page.evaluate("() => { navigator.clipboard.writeText = async () => { throw new Error() }; }")
    button('Copier le bilan').click()
    expect(page.get_by_label('Texte du bilan à copier')).to_be_focused()

    button('Nouvelle session').click()
    button('Nouvelle simulation').click()
    expect(message).to_be_enabled()
    location.click()
    gps.click()
    button('Nouvelle session').click()
    button('Nouvelle simulation').click()
    expect(message).to_be_enabled()
    page.evaluate('gps.accept()')
    location.click()
    expect(page.locator('#location')).not_to_contain_text('Latitude')
    summary.click()
    expect(report).to_contain_text('Lieu inconnu')
    page.reload()
    expect(message).to_be_enabled()
    button(CALL).click()
    expect(button(RESUME)).to_be_enabled()


def exercise_pwa(page):
    message = page.get_by_label('Message')
    page.wait_for_function('navigator.serviceWorker.controller !== null')
    assert page.evaluate("""async () => {
        for (const key of await caches.keys()) {
            const entries = await (await caches.open(key)).keys();
            if (entries.some(r => r.url.includes('/api/'))) return false;
        }
        return true;
    }""")
    page.context.set_offline(True)
    page.reload()
    expect(page.get_by_role('alert')).to_be_visible()
    expect(message).to_have_count(0)
    page.context.set_offline(False)
    page.get_by_role('button', name='Réessayer').click()
    expect(page.get_by_role('button', name='Reprendre sans guidage professionnel')).to_be_enabled()
    page.get_by_role('button', name='Nouvelle session').click()
    page.get_by_role('button', name='Nouvelle simulation').click()
    expect(message).to_be_enabled()
    expect(page.get_by_text('Démo', exact=True)).to_be_visible()


def exercise_voice(page):
    """Simulate S3-03, the microphone and the player without accessing real devices."""
    def button(text):
        return page.get_by_role('button', name=text, exact=True)

    page.add_init_script("""
        window.tracks = 0;
        window.turns = 0;
        window.creations = 0;
        window.deny = true;
        window.players = [];
        window.nativeAudio = window.Audio;
        window.AudioContext = window.webkitAudioContext = undefined;
        window.Audio = class {
            constructor() { window.players.push(this); }
            play() {
                if (window.tracks) throw new Error('Le micro est encore actif');
                this.playing = true;
                this.finish = this.onended;
                this.onplaying();
                return Promise.resolve();
            }
            pause() { this.playing = false; }
            removeAttribute(key) { delete this[key]; }
            load() {}
        };
        Object.defineProperty(navigator, 'mediaDevices', {value: {
            async getUserMedia() {
                if (window.deny) throw new DOMException('', 'NotAllowedError');
                window.tracks++;
                return {getTracks: () => [{stop() { window.tracks--; }}]};
            },
        }});
        window.MediaRecorder = class {
            mimeType = 'audio/webm';
            start() { this.state = 'recording'; }
            stop() {
                this.state = 'inactive';
                this.ondataavailable?.({data: new Blob(['test'])});
                queueMicrotask(() => this.onstop?.());
            }
        };
        const original = window.fetch;
        window.fetch = async (path, options) => {
            if (path === '/api/health') {
                const health = await (await original(path, options)).json();
                return Response.json({...health, transcription: true});
            }
            if (path === '/api/transcriptions') {
                window.spoken = options.body.get('language');
                if (window.deferUpload) await new Promise(done => {window.finishUpload = done;});
                return Response.json({text: window.dictation ?? 'Description à corriger'});
            }
            if (path.endsWith('/turn')) window.turns++;
            if (path === '/api/sessions' && options.method === 'POST') window.creations++;
            return original(path, options);
        };
    """)
    page.reload()
    button('Nouvelle session').click()
    if page.get_by_role('dialog').is_visible():
        button('Nouvelle simulation').click()
    message = page.get_by_label('Message', exact=True)
    expect(message).to_be_enabled()
    lang = page.get_by_role('combobox')
    message.fill('Exercice')
    for code in ['ar', 'ary', 'fr']:
        lang.select_option(code)
        expect(page.locator('html')).to_have_attribute('lang', code)
        expect(page.locator('html')).to_have_attribute('dir', 'ltr' if code == 'fr' else 'rtl')
        expect(page.locator('.composer textarea')).to_have_value('Exercice')
    message.fill('')
    button('Dicter').click()
    expect(page.get_by_text('Accès au microphone refusé.', exact=False)).to_be_visible()
    expect(message).to_be_enabled()
    page.evaluate('window.deny = false')
    button('Dicter').click()
    button('Arrêter et transcrire').click()
    expect(message).to_have_value('Description à corriger')
    assert page.evaluate("spoken === 'fr' && !tracks && !turns")
    message.fill(DESCRIPTION)
    button('Envoyer').click()
    expect(page.locator('.instruction')).to_be_visible()
    button('Dicter').click()
    button(CALL).click()
    expect(button(RESUME)).to_be_enabled()
    assert page.evaluate('!tracks && dials.length === 1')

    # Vrai manifeste S3-08, lecteur simulé. Vérifier aussi la distribution des MP3.
    protocol = json.loads((ROOT / 'backend/data/protocol.json').read_text(encoding='utf-8'))
    folder = f"/audio/fr/{protocol['id']}-{protocol['version']}"
    for node in ('scene', 'adult'):
        assert page.evaluate('''async path => {
            const clip = await fetch(path, {headers: {Range: 'bytes=0-9'}});
            return clip.status === 206 && clip.headers.get('content-type').startsWith('audio/mpeg')
                && (await clip.arrayBuffer()).byteLength === 10;
        }''', f'{folder}/{node}.mp3')

    button(RESUME).click()
    message.fill(DESCRIPTION)
    button('Envoyer').click()
    expect(page.locator('.instruction')).to_be_visible()
    button('Mode vocal automatique').click()
    page.wait_for_function('src => players[0]?.src === src', arg=folder + '/scene.mp3')
    button('Oui').click()
    page.wait_for_function('src => players[1]?.src === src', arg=folder + '/adult.mp3')
    page.evaluate('players[0].finish()')
    assert page.evaluate('!tracks && !players[0].playing && players[1].playing')
    page.evaluate('players[1].finish()')
    expect(button('Arrêter et transcrire')).to_be_enabled()
    assert page.evaluate('tracks === 1')
    button('Répéter la fiche').click()
    page.wait_for_function('!tracks && players[2]?.playing')
    button('Un opérateur me guide').click()
    expect(button(RESUME)).to_be_enabled()
    page.evaluate('players[2].finish()')
    assert page.evaluate('!tracks && !players[2].playing && dials.length === 1')
    button(RESUME).click()
    expect(button('Mode vocal automatique')).to_be_enabled()
    assert page.evaluate('!tracks')

    button('Nouvelle session').click()
    button('Nouvelle simulation').click()
    expect(message).to_be_enabled()

    # L'arrêt doit précéder la boîte modale, même si elle est ensuite annulée.
    button('Dicter').click()
    expect(button('Arrêter et transcrire')).to_be_visible()
    button('Nouvelle session').click()
    expect(page.get_by_role('dialog')).to_be_visible()
    assert page.evaluate('!tracks')
    button('Annuler').click()
    expect(message).to_have_value('')
    message.fill(DESCRIPTION)
    button('Envoyer').click()
    expect(page.locator('.instruction')).to_be_visible()
    button('Mode vocal automatique').click()
    page.wait_for_function('players.at(-1)?.playing')
    button('Nouvelle session').click()
    expect(page.get_by_role('dialog')).to_be_visible()
    page.evaluate('players.at(-1).finish()')
    assert page.evaluate('!tracks && !players.at(-1).playing')
    button('Annuler').click()
    expect(button('Mode vocal automatique')).to_have_attribute('aria-pressed', 'false')
    expect(page.locator('.instruction')).to_have_text(protocol['nodes']['scene']['text'])
    assert page.evaluate('!tracks')
    button('Nouvelle session').click()
    button('Nouvelle simulation').click()
    expect(message).to_have_value('')
    exercise_examples(page)


def exercise_examples(page):
    # Le micro, le lecteur et le composeur de exercise_voice restent simulés.
    field = page.locator('.composer textarea')
    for code, mic, stop, sample in [
        ('ary', 'جاوب بالصوت', 'حبس وحوّل الكلام لنص', 'واحد راشد كينزف بزاف'),
        ('ar', 'إملاء', 'إيقاف وتحويل إلى نص', 'نزيف شديد عند شخص بالغ'),
        ('fr', 'Dicter', 'Arrêter et transcrire', DESCRIPTION),
    ]:
        page.get_by_role('combobox').select_option(code)
        expect(page.locator('html')).to_have_attribute('dir', 'ltr' if code == 'fr' else 'rtl')
        expect(field).to_be_enabled()
        expect(page.locator('.languages bdi')).to_have_count(0)
        for index, incident in enumerate(['bleeding', 'cardiac_arrest', 'choking']):
            page.set_viewport_size({'width': 320, 'height': 740})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            expect(page.locator('.composer .dictate')).to_be_in_viewport()
            expect(page.locator('.example').first).to_be_hidden()
            before = page.evaluate('turns')
            if index == 0:
                page.get_by_role('button', name=mic, exact=True).click()
                page.wait_for_function('tracks === 1')
                page.evaluate('window.deferUpload = true; window.finishUpload = null')
                page.get_by_role('button', name=stop, exact=True).click()
                page.wait_for_function("typeof finishUpload === 'function'")
            page.locator('.examples summary').click()
            expect(page.locator('.example')).to_have_count(3)
            page.locator('.example').nth(index).click()
            expect(field).to_be_editable()
            expect(field).to_be_focused()
            expect(page.locator('.composer .dictate')).to_have_count(0)
            expect(page.locator('.composer [type=submit]')).to_be_enabled()
            expect(page.locator('.example')).to_have_count(0)
            if index == 0:
                page.evaluate('window.deferUpload = false; window.finishUpload()')
                expect(field).to_have_value(sample)
            assert page.evaluate('count => !tracks && turns === count', before)
            page.locator('.composer button').click()
            question = page.locator('.instruction')
            expect(question).to_have_attribute('lang', code)
            expect(page.locator('.actions button')).to_have_count(3)
            for width in (320, 360, 390):
                page.set_viewport_size({'width': width, 'height': 740})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                expect(question).to_be_in_viewport()
                expect(page.locator('.actions button').last).to_be_in_viewport()
            page.locator('.voice [aria-pressed]').click()
            page.wait_for_function('''prefix => players.at(-1)?.playing &&
                players.at(-1).src.startsWith(prefix) && players.at(-1).src.endsWith('/scene.mp3')
            ''', arg=f'/audio/{code}/{incident}_adult_simple-')
            expect(page.locator('.voice-status [role=status]')).to_be_in_viewport()
            expect(page.locator('.call')).to_be_in_viewport()
            page.evaluate('players.at(-1).finish()')
            page.get_by_role('button', name=stop, exact=True).click()
            expect(field).to_have_value('Description à corriger')
            assert page.evaluate('lang => spoken === lang && !tracks', code)
            assert page.evaluate('count => turns === count + 1', before)
            if incident == 'cardiac_arrest':
                # Deux réponses directes puis une dictée corrigée sur la question négative.
                field.fill('')
                for step in range(2):
                    page.locator('.actions .direct').first.click()
                    page.wait_for_function('players.at(-1)?.playing')
                    page.evaluate('players.at(-1).finish()')
                    page.get_by_role('button', name=stop, exact=True).click()
                    expect(field).to_have_value('Description à corriger')
                    if step == 0:
                        field.fill('')
                label = {'fr': 'Elle ne réagit pas', 'ar': 'لا يستجيب', 'ary': 'ما كيردش'}[code]
                expect(page.locator('.actions .direct').first).to_have_text(label)
                field.fill(label)
                page.locator('.composer button').click()
                expect(page.locator('.actions .primary')).to_contain_text(label)
                assert page.evaluate('!tracks && !players.at(-1).playing')
                page.locator('.actions .primary').click()
                page.wait_for_function("players.at(-1)?.src?.endsWith('/breathing.mp3')")
                page.locator('.recent summary').click()
                expect(page.locator('.recent li').last).to_have_text(label)
                page.locator('button[aria-controls=report]').click()
                expect(page.locator('.bilan')).to_contain_text(label)
            count = page.evaluate('creations')
            page.locator('.reset').click()
            page.locator('dialog .primary').click()
            expect(field).to_have_value('')
            assert page.evaluate('count => creations === count + 1', count)


def main():
    env = {
        **os.environ,
        'PYTHONPATH': str(ROOT / 'backend'),
        'APP_MODE': 'demo',
        'CLASSIFIER': 'fixture',
        'ALLOW_SYNTHETIC_CLOUD': '0',
        'GRAPH_ENGINE': 'python',
        'PROTOCOL_REPOSITORY': 'json',
        'SESSION_DB_PATH': str(REPORT / 'browser-sessions.db'),
    }
    REPORT.mkdir(exist_ok=True)
    with open(REPORT / 'browser-server.log', 'w') as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                '-m',
                'uvicorn',
                'app.main:app',
                '--host',
                '127.0.0.1',
                '--port',
                '8765',
                '--no-access-log',
            ],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError('Local simulation server exited')
                try:
                    with urllib.request.urlopen(URL + '/api/health', timeout=1) as r:
                        if r.status == 200:
                            break
                except OSError:
                    time.sleep(0.15)
            else:
                raise RuntimeError('API not started')
            with sync_playwright() as p:
                executable = (
                    shutil.which('chromium')
                    or shutil.which('chromium-browser')
                    or shutil.which('google-chrome')
                )
                browser = p.chromium.launch(
                    executable_path=None if Path(p.chromium.executable_path).exists() else executable,
                    headless=True,
                )
                page = browser.new_page(
                    viewport={'width': 390, 'height': 844},
                    device_scale_factor=1,
                    is_mobile=True,
                    has_touch=True,
                )
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                outage = browser.new_page(viewport={'width': 390, 'height': 844})
                exercise_dialer_outage(outage)
                outage.close()
                exercise(page)
                exercise_pwa(page)
                exercise_voice(page)
                exercise_matrix(page, REPORT)
                assert not errors, errors
                browser.close()
            print(
                'PASS: mobile PWA, referral, change, confirmation, pause, stale response, reconnect.'
            )
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == '__main__':
    main()
