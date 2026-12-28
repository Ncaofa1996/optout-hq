"""One group of tests per fix, numbered as in the review."""

import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.base import ROOT, Case, Web, app, engine, people, store

LISTS = ROOT / 'vendor' / 'fuck_data_brokers' / 'data'
OHIO_CLAIM = 'privacy law of my state'


class Fix1FreshCloneHasBrokerLists(Case):
    def test_git_does_not_ignore_the_engine_lists(self):
        asked = subprocess.run(['git', 'check-ignore', '-q', str(LISTS / 'brokers.json')], cwd=ROOT)
        self.assertEqual(asked.returncode, 1, 'git still ignores the engine\'s broker lists')

    def test_git_still_ignores_personal_data(self):
        for private in ('data/people.json', 'data/people/ann/app.db', 'data_sources/optery_reports/parsed.json'):
            asked = subprocess.run(['git', 'check-ignore', '-q', private], cwd=ROOT)
            self.assertEqual(asked.returncode, 0, private + ' would be committed')

    def test_new_person_gets_about_a_thousand_brokers(self):
        self.person()
        self.assertGreater(len(engine.catalogue()), 900)


class Fix2DashboardWithoutOpteryReports(Web):
    def setUp(self):
        super().setUp()
        import optery_history
        self.history, self.source = optery_history, optery_history.SOURCE
        optery_history.SOURCE = self.data / 'missing.json'
        optery_history._CACHE['data'] = None

    def tearDown(self):
        self.history.SOURCE = self.source
        self.history._CACHE['data'] = None
        super().tearDown()

    def test_missing_report_is_empty_not_an_error(self):
        self.assertEqual(self.ask('GET', '/api/optery'), (200, None))

    def test_import_says_there_is_nothing_to_import(self):
        code, reply = self.ask('POST', '/api/optery/apply', {}, self.page_headers())
        self.assertEqual(code, 404)
        self.assertIn('No Optery reports', reply['error'])


class Fix3ScanNeverDecides(Case):
    def check(self, text, blocked=False):
        self.person()
        self.page(text, blocked)
        key = self.scan()[0]
        self.assertIsNone(self.row(key)['verdict'])
        return self.row(key)

    def test_no_results_page_that_repeats_the_name(self):
        self.assertEqual(self.check('Sorry, no results for Ann Miller in Cleveland.')['status'], 'review')

    def test_someone_else_with_the_same_surname(self):
        self.assertEqual(self.check('George Miller, age 81, Tampa FL')['status'], 'review')

    def test_blocked_page_is_not_a_result(self):
        row = self.check('Just a moment', blocked=True)
        self.assertEqual(row['suggestion'], 'blocked')

    def test_a_person_settles_it(self):
        key = self.check('George Miller, age 81, Tampa FL')['key']
        store.set_verdict(key, 'clear')
        self.assertEqual(self.row(key)['status'], 'clear')


class Fix4YourVerdictSurvives(Case):
    def test_dead_page_is_not_clear(self):
        self.person()
        self.page('404 Page not found')
        key = self.scan()[0]
        self.assertNotEqual(self.row(key)['status'], 'clear')

    def test_rescan_keeps_verdict_and_note(self):
        self.person()
        key = app._scan_targets(1)[0]['key']
        store.set_verdict(key, 'found', 'I saw my address')
        self.page('404 Page not found')
        self.assertEqual(self.scan(), [key])
        extra = store.get_extra(key)
        self.assertEqual((extra['verdict'], extra['note'], extra['verdict_by']), ('found', 'I saw my address', 'person'))

    def test_optery_import_keeps_verdict(self):
        self.person()
        key = app._scan_targets(1)[0]['key']
        store.set_verdict(key, 'clear', 'checked today')
        store.set_verdict(key, 'found', 'old report', by='optery')
        self.assertEqual(store.get_extra(key)['verdict'], 'clear')

    def test_old_scan_verdicts_become_suggestions(self):
        """A database written before this fix: scan guesses are demoted, a person's verdict is kept."""
        slug = self.person()
        path = people.person_db(slug)
        path.unlink(missing_ok=True)
        old = sqlite3.connect(path)
        old.executescript('''
            CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, kind TEXT NOT NULL,
                                 broker TEXT, ref TEXT, message TEXT NOT NULL);
            CREATE TABLE extras (broker TEXT PRIMARY KEY, verdict TEXT, verdict_at REAL, note TEXT, priority INTEGER DEFAULT 0);
        ''')
        rows = [('guess', 'found', 1000, 'auto scan: name found on the page'),
                ('mine', 'found', 2000, 'auto scan: name found on the page'),   # marked by hand after a scan
                ('noted', 'clear', 3000, 'looked myself'),
                ('report', 'found', 4000, 'Optery exposure report 2026-07-30 (Core)')]
        old.executemany('INSERT INTO extras (broker, verdict, verdict_at, note) VALUES (?,?,?,?)', rows)
        old.execute("INSERT INTO events (ts, kind, broker, message) VALUES (2000.1, 'verdict', 'mine', 'Marked mine as found')")
        old.commit()
        old.close()
        found = store.extras()
        self.assertEqual((found['guess']['verdict'], found['guess']['suggestion']), (None, 'name_seen'))
        self.assertEqual((found['mine']['verdict'], found['mine']['verdict_by']), ('found', 'person'))
        self.assertEqual((found['noted']['verdict'], found['noted']['verdict_by']), ('clear', 'person'))
        self.assertEqual((found['report']['verdict'], found['report']['verdict_by']), ('found', 'optery'))


class Fix5PeopleStaySeparate(Case):
    def test_switching_during_a_scan(self):
        bob, ann = self.person('Bob Rivers'), self.person('Ann Miller')
        self.page('Ann Miller, Cleveland', delay=0.15)
        self.assertTrue(app.scan_start(4)['started'])
        time.sleep(0.2)
        people.set_active(bob)
        self.wait_for_scan()
        self.assertEqual(app.SCAN['done'], 4)
        self.assertEqual((store.extras(), store.snapshots(), store.last_scan()), ({}, [], None))
        self.assertFalse(people.person_shots(bob).exists())
        people.set_active(ann)
        self.assertEqual((len(store.snapshots()), store.last_scan()['checked']), (4, 4))

    def test_two_threads_two_people(self):
        """The engine finds its folder through one environment variable shared by every thread."""
        import threading
        slugs = {'Bob Rivers': self.person('Bob Rivers'), 'Ann Miller': self.person('Ann Miller')}
        wrong = []

        def read(name):
            with people.acting_as(slugs[name]):
                for _ in range(15):
                    got = engine.profile()['name']
                    if got != name:
                        wrong.append((name, got))
        threads = [threading.Thread(target=read, args=(name,)) for name in slugs]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(wrong, [])


class Fix6ClaimedIsNotVerified(Case):
    def deleted(self):
        self.person()
        made = self.sent_letter()
        reply = engine.read_reply(made['ref'], 'Your personal information has been deleted from our database.')
        self.assertEqual(reply['kind'], 'done')
        return made['broker']

    def test_the_brokers_word_is_a_claim(self):
        key = self.deleted()
        self.assertEqual(self.row(key)['status_label'], 'Broker says removed')
        self.assertEqual((app.overview()['kpis']['claimed'], app.overview()['kpis']['verified']), (1, 0))

    def test_checked_and_gone(self):
        key = self.deleted()
        store.set_verdict(key, 'clear')
        self.assertEqual(self.row(key)['status_label'], 'Verified gone')

    def test_checked_and_still_there(self):
        key = self.deleted()
        store.set_verdict(key, 'found')
        self.assertEqual(self.row(key)['status_label'], 'Still listed')
        self.assertTrue(self.row(key)['is_exposed'])

    def test_found_before_the_request_is_not_still_listed(self):
        self.person()
        engine.give_consent()
        made = engine.draft_letters(1, 'people-search')[0]
        store.set_verdict(made['broker'], 'found')
        time.sleep(1.1)       # the engine keeps whole seconds
        engine.mark_sent([made['ref']])
        engine.read_reply(made['ref'], 'Your personal information has been deleted from our database.')
        self.assertEqual(self.row(made['broker'])['status'], 'claimed')

    def test_the_scan_cannot_verify(self):
        key = self.deleted()
        store.set_suggestion(key, 'name_not_seen', 'name not seen on the page')
        self.assertEqual(self.row(key)['status'], 'claimed')


class Fix7OtherSitesCannotUseTheApp(Web):
    ANN = {'name': 'Ann Miller', 'email': 'ann@example.com', 'city': 'Cleveland', 'region': 'Ohio',
           'country': 'United States', 'place': 'other'}

    def test_the_apps_own_page_works(self):
        code, reply = self.ask('POST', '/api/person', self.ANN, self.page_headers())
        self.assertEqual((code, reply.get('slug')), (200, 'ann-miller'))

    def refused(self, **change):
        headers = {**self.page_headers(), **{k.replace('_', '-'): v for k, v in change.items()}}
        code, _ = self.ask('POST', '/api/person', self.ANN, {k: v for k, v in headers.items() if v is not None})
        self.assertEqual(code, 403)
        self.assertEqual(people.list_people(), [])

    def test_another_website(self):
        self.refused(Origin='https://evil.example')

    def test_a_plain_form_post(self):
        self.refused(Content_Type='text/plain')

    def test_no_token(self):
        self.refused(X_OptOut_Token=None)

    def test_wrong_token(self):
        self.refused(X_OptOut_Token='guess')

    def test_another_local_port(self):
        self.refused(Origin='http://127.0.0.1:1')

    def test_a_false_host_name_cannot_read_anything(self):
        self.person()
        for path in ('/', '/api/overview', '/api/people', '/api/report', '/static/app.js'):
            code, reply = self.ask('GET', path, headers={'Host': f'evil.example:{self.port}'})
            self.assertEqual(code, 403, path)
            self.assertNotIn('Miller', json.dumps(reply))

    def test_localhost_works(self):
        self.assertEqual(self.ask('GET', '/api/health', headers={'Host': f'localhost:{self.port}'})[0], 200)


class Fix8LettersFitTheState(Web):
    def letter(self, **change):
        body = {'name': 'Ann Miller', 'email': 'ann@example.com', 'city': 'Cleveland', 'region': 'Ohio',
                'country': 'United States', **change}
        code, reply = self.ask('POST', '/api/person', body, self.page_headers())
        self.assertEqual(code, 200, reply)
        engine.give_consent()
        engine.draft_letters(1, 'people-search')
        return reply['profile'], next(iter(engine.requests().values()))

    def test_ohio_by_default(self):
        for region in ('Ohio', 'OH', ' ohio '):
            with self.subTest(region=region):
                _, request = self.letter(region=region)
                self.assertNotIn(OHIO_CLAIM, request['body'])
                self.assertIn('Under your own privacy policy', request['body'])
                self.assertNotIn('State privacy law', request['subject'])

    def test_ohio_keeps_its_local_brokers(self):
        """"Anywhere else" words the letter well too, but leaves these out."""
        self.letter()
        made = {item['name'] for item in engine.draft_forms(100)} | {item['name'] for item in engine.draft_letters(100, 'people-search')}
        for name in ('Ohio Resident Database', 'OpenPeopleSearch', 'GladIKnow', 'PublicRecords.us'):
            self.assertIn(name, made)

    def test_a_state_with_a_law_keeps_it(self):
        for region, place, law in (('Texas', 'texas', 'Texas'), ('CA', 'california', 'California Consumer Privacy Act')):
            with self.subTest(region=region):
                profile, request = self.letter(region=region)
                self.assertEqual(profile['place'], place)
                self.assertIn(law, request['body'])

    def test_the_first_profile_too(self):
        body = {'name': 'Ann Miller', 'email': 'ann@example.com', 'city': 'Cleveland', 'region': 'Ohio'}
        code, reply = self.ask('POST', '/api/profile', body, self.page_headers())
        self.assertEqual((code, reply['profile']['place']), (200, 'us_other'))

    def test_letters_already_drafted_are_corrected(self):
        self.letter()
        state = engine.load()
        for request in state['requests'].values():
            request['body'] = 'Under the privacy law of my state of residence, delete my data.'
        engine.save(state)
        self.assertEqual(engine.refresh_drafts(), 1)
        self.assertNotIn(OHIO_CLAIM, next(iter(engine.requests().values()))['body'])

    def test_abroad_must_be_chosen(self):
        body = {'name': 'Ann Miller', 'email': 'ann@example.com', 'city': 'Lyon', 'region': '', 'country': 'France'}
        code, _ = self.ask('POST', '/api/person', body, self.page_headers())
        self.assertEqual((code, people.list_people()), (400, []))


class Fix9OnlyAPersonAccepts(Case):
    def call(self, tool, **arguments):
        import mcp_server
        return mcp_server._handle_call({'params': {'name': tool, 'arguments': arguments}})

    def test_the_assistant_has_no_consent_tool(self):
        import mcp_server
        self.assertNotIn('optout_consent', [t['name'] for t in mcp_server._tool_definitions()])
        self.person()
        self.call('optout_consent')
        self.assertFalse(engine.consent_given())

    def test_the_assistant_cannot_draft_first(self):
        self.person()
        reply = self.call('optout_draft_letters', limit=1)
        self.assertTrue(reply.get('isError'))
        self.assertIn('browser', reply['content'][0]['text'])
        self.assertEqual(engine.requests(), {})

    def test_after_a_person_accepts(self):
        self.person()
        engine.give_consent()
        self.assertEqual(json.loads(self.call('optout_draft_letters', limit=1)['content'][0]['text'])['count'], 1)

    def test_the_assistant_uses_the_state_too(self):
        reply = self.call('optout_person', name='Ann Miller', email='ann@example.com', city='Cleveland', region='Ohio')
        self.assertEqual(json.loads(reply['content'][0]['text'])['profile']['place'], 'us_other')


if __name__ == '__main__':
    unittest.main()
