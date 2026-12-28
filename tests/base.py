"""Shared test setup: invented people, a temporary data folder, no network, no Chrome.

OPTOUT_HQ_DATA is set before the app is imported, so running the tests never
opens the real data folder.
"""

import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ['OPTOUT_HQ_DATA'] = tempfile.mkdtemp(prefix='optout-hq-import-')
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import engine  # noqa: E402
import people  # noqa: E402
import shots  # noqa: E402
import store  # noqa: E402


def no_network(*_args, **_kwargs):
    raise OSError('tests never use the network')


class Case(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp(prefix='optout-hq-test-'))
        self.kept = [(people, 'DATA', people.DATA), (people, 'REGISTRY', people.REGISTRY),
                     (engine, 'DATA', engine.DATA), (store, 'DATA', store.DATA),
                     (engine.roster, 'load_brokers', engine.roster.load_brokers),
                     (shots, 'capture', shots.capture), (shots, 'page_text', shots.page_text)]
        people.DATA = engine.DATA = store.DATA = self.data
        people.REGISTRY = self.data / 'people.json'
        engine.roster.load_brokers = no_network      # falls back to the shipped list
        shots.capture = self.fake_capture
        self.page('')

    def tearDown(self):
        self.wait_for_scan()
        for module, name, value in self.kept:
            setattr(module, name, value)
        shutil.rmtree(self.data, ignore_errors=True)

    def fake_capture(self, _url, path, **_kwargs):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'not a real picture')
        return {'ok': True, 'path': str(path)}

    def page(self, text, blocked=False, delay=0):
        def page_text(_url, **_kwargs):
            time.sleep(delay)
            return {'ok': True, 'text': text, 'blocked': blocked, 'error': ''}
        shots.page_text = page_text

    def person(self, name='Ann Miller', place='other', region='Ohio'):
        email = name.split()[0].lower() + '@example.com'
        slug = people.add(name, email, 'Cleveland', region, 'United States', place)
        engine.set_profile(name, email, 'Cleveland', region, 'United States', place)
        return slug

    def wait_for_scan(self):
        until = time.time() + 20
        while app.SCAN['running'] and time.time() < until:
            time.sleep(0.02)

    def scan(self, limit=1):
        started = app.scan_start(limit)
        self.assertTrue(started['started'], started)
        self.wait_for_scan()
        return [entry['broker'] for entry in app.SCAN['log']]

    def row(self, key):
        return next(r for r in app.collect()[1] if r['key'] == key)

    def sent_letter(self):
        """One people-search letter, drafted and marked sent. Nothing is emailed."""
        engine.give_consent()
        made = engine.draft_letters(1, 'people-search')[0]
        engine.mark_sent([made['ref']])
        return made


class Web(Case):
    """The same, with the real server on a free local port."""

    def setUp(self):
        super().setUp()
        self.server = app.Server(('127.0.0.1', 0), app.Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def ask(self, method, path, body=None, headers=None):
        import http.client
        import json
        link = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        link.request(method, path, None if body is None else json.dumps(body), headers or {})
        reply = link.getresponse()
        raw = reply.read().decode('utf-8', 'replace')
        link.close()
        try:
            return reply.status, json.loads(raw)
        except ValueError:
            return reply.status, raw

    def page_headers(self):
        """What the app's own page sends."""
        import re
        _, html = self.ask('GET', '/')
        found = re.search(r'name="optout-token" content="([^"]+)"', str(html))
        return {'Content-Type': 'application/json', 'Origin': f'http://127.0.0.1:{self.port}',
                'X-OptOut-Token': found.group(1) if found else ''}
