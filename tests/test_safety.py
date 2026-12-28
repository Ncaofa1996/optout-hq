"""Redirects, marking letters as sent, and what an assistant may not do."""

import http.server
import re
import socket
import tempfile
import threading
import unittest
from pathlib import Path

import app
import engine
import guard
import mcp_server
import shots
import store
from tests.base import Case, Web


class Site(http.server.BaseHTTPRequestHandler):
    """An invented broker site and, on the same port, the "private" page nobody may reach."""

    def do_GET(self):
        self.server.seen.append(self.path)
        if self.path.startswith('/to/'):
            self.send_response(302)
            self.send_header('Location', 'http://' + self.path[4:])
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        private = f'http://127.0.0.1:{self.server.server_address[1]}/private'
        page = {'/script': '<p>Hi</p><script>setTimeout(() => location = "http://other.test/", 300)</script>',
                '/frame': f'<p>Hello</p><iframe src="{private}"></iframe>',
                '/wall': '<p>Verify you are human</p>'}.get(self.path, '<p>Ann Miller, Cleveland</p>').encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *_):
        pass


@unittest.skipUnless(shots.chrome(), 'Chrome is not installed here')
class RealChromeStaysOnTheBrokersSite(unittest.TestCase):
    """Real Chrome, a server on this computer, and no internet: only names ending in .test lead anywhere."""

    def setUp(self):
        self.site = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site)
        self.site.seen = []
        self.port = self.site.server_address[1]
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.folder = tempfile.TemporaryDirectory()
        self.picture = Path(self.folder.name) / 'page.png'
        self.connect = guard.connect

        def connect(host, port):
            if host.endswith('.test'):
                return socket.create_connection(('127.0.0.1', self.port))
            guard.public_addresses(host)
            raise OSError('tests never use the network')
        guard.connect = connect

    def tearDown(self):
        guard.connect = self.connect
        self.site.shutdown()
        self.site.server_close()
        self.folder.cleanup()

    def look(self, path):
        self.picture.unlink(missing_ok=True)
        return shots.look('http://broker.test' + path, self.picture, {'broker.test'}, settle=1.5)

    def test_an_ordinary_page_and_a_redirect_within_the_site(self):
        for path, end in (('/listing', 'http://broker.test/listing'), ('/to/www.broker.test/listing', 'http://www.broker.test/listing')):
            with self.subTest(path=path):
                page = self.look(path)
                self.assertEqual((page['ok'], page['url'], page['status'], page['text']), (True, end, 200, 'Ann Miller, Cleveland'), page)
                self.assertEqual(self.picture.read_bytes()[:4], b'\x89PNG')

    def test_redirects_to_private_addresses(self):
        for end in (f'127.0.0.1:{self.port}/private', '127.0.0.1/private', 'localhost/private', '192.168.1.1/', '[::1]/private'):
            with self.subTest(end=end):
                page = self.look('/to/' + end)
                self.assertEqual((page['ok'], page['text'], self.picture.exists()), (False, '', False))
                self.assertIn('private', page['error'])
        self.assertNotIn('/private', self.site.seen)

    def test_redirects_to_an_unrelated_site(self):
        for path in ('/to/other.test/', '/script'):
            with self.subTest(path=path):
                page = self.look(path)
                self.assertEqual((page['ok'], page['text'], self.picture.exists()), (False, '', False))
                self.assertIn('other.test', page['error'])

    def test_a_frame_cannot_reach_this_computer(self):
        self.assertTrue(self.look('/frame')['ok'])
        self.assertNotIn('/private', self.site.seen)

    def test_a_wall_is_blocked(self):
        self.assertTrue(self.look('/wall')['blocked'])


class TheGuard(unittest.TestCase):
    def test_private_names_ports_and_mixed_answers(self):
        kept = guard.socket.getaddrinfo
        try:
            for answer in (['10.0.0.5'], ['8.8.8.8', '192.168.1.1'], ['169.254.169.254'], ['224.0.0.1'], ['::1'], ['fd00::1']):
                guard.socket.getaddrinfo = lambda *_a, **_k: [(2, 1, 6, '', (ip, 0)) for ip in answer]
                with self.subTest(answer=answer), self.assertRaises(guard.Refused):
                    guard.connect('broker.example', 443)
        finally:
            guard.socket.getaddrinfo = kept
        with self.assertRaises(guard.Refused):
            guard.connect('8.8.8.8', 22)


class AStoppedPageLeavesNoProof(Web):
    def setUp(self):
        super().setUp()
        self.person()
        shots.look = lambda url, path, sites=None: {'ok': False, 'blocked': False, 'text': '', 'url': url, 'status': None,
                                                    'path': None, 'error': 'The page sent the browser to other.test'}

    def test_scan_and_screenshot(self):
        key = self.scan()[0]
        self.assertEqual(self.row(key)['suggestion'], 'blocked')
        self.assertIn('other.test', app.SCAN['log'][-1]['why'])
        status, answer = self.ask('POST', '/api/shot', {'key': key}, self.page_headers())
        self.assertEqual(status, 502)
        self.assertIn('other.test', answer['error'])
        self.assertEqual(store.snapshots(key), [])

    def test_every_search_page_is_on_its_brokers_own_record(self):
        for row in app.collect()[1]:
            if row['search_url']:
                host = shots.urllib.parse.urlsplit(row['search_url']).hostname
                self.assertTrue(shots.on_site(host, app.broker_sites(row)), row['search_url'])


class MarkingLettersAsSent(Web):
    def setUp(self):
        super().setUp()
        self.person()
        engine.give_consent()
        self.refs = [made['ref'] for made in engine.draft_letters(3, 'people-search')]

    def sent(self, body):
        return self.ask('POST', '/api/sent', body, self.page_headers())[0]

    def test_only_named_letters_with_the_number_confirmed(self):
        two = self.refs[:2]
        for body in ({'refs': ['all'], 'confirmed': 1}, {'refs': 'all', 'confirmed': 1}, {'refs': [], 'confirmed': 0}, {},
                     {'refs': two}, {'refs': two, 'confirmed': 3}, {'refs': [two[0], two[0]], 'confirmed': 2}):
            with self.subTest(body=body):
                self.assertEqual(self.sent(body), 400)
        self.assertEqual({r['ref'] for r in app.collect()[1] if r['status'] == 'draft'}, set(self.refs))
        self.assertEqual(self.sent({'refs': two, 'confirmed': 2}), 200)
        waiting = [r['ref'] for r in app.collect()[1] if r['status'] == 'draft']
        self.assertEqual(waiting, self.refs[2:])

    def test_the_page_never_asks_for_all(self):
        page = (Path(app.__file__).parent / 'static' / 'app.js').read_text()
        self.assertNotIn("['all']", page)
        for action in re.findall(r"if \(name === 'mark-sent[^{]*\{.*?api\('/api/sent'", page, re.S):
            self.assertIn('confirm(', action)


class WhatAnAssistantMayNotDo(Case):
    def test_it_cannot_mark_letters_as_sent(self):
        self.assertNotIn('mark_sent', Path(mcp_server.__file__).read_text())

    def test_it_cannot_verify_a_removal(self):
        self.person()
        made = self.sent_letter()
        engine.set_outcome(made['ref'], 'done')
        before = self.row(made['broker'])['status']
        self.assertTrue(mcp_server.t_verdict({'key': made['broker'], 'verdict': 'clear'})['ok'])
        row = self.row(made['broker'])
        self.assertEqual((row['status'], row['verdict_by']), (before, 'assistant'))
        self.assertNotEqual(row['status'], 'verified')

    def test_its_not_found_waits_for_the_person(self):
        self.person()
        key = app.collect()[1][0]['key']
        mcp_server.t_verdict({'key': key, 'verdict': 'clear'})
        self.assertEqual(self.row(key)['status'], 'review')

    def test_it_cannot_replace_what_the_person_saw(self):
        self.person()
        key = app.collect()[1][0]['key']
        store.set_verdict(key, 'found')
        self.assertIn('error', mcp_server.t_verdict({'key': key, 'verdict': 'clear'}))
        self.assertEqual(self.row(key)['verdict'], 'found')


if __name__ == '__main__':
    unittest.main()
