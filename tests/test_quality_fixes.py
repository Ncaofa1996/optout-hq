"""Fixes 10 to 20, numbered as in the review, and two extra safeguards."""

import datetime
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path

from tests.base import ROOT, Case, Web, app, engine, people, shots, store


class Fix10TestsRunOnEveryPush(unittest.TestCase):
    def test_workflow(self):
        text = (ROOT / '.github' / 'workflows' / 'tests.yml').read_text()
        for needed in ('push:', 'pull_request:', 'python -m unittest', 'contents: read'):
            self.assertIn(needed, text)


class Fix11DailyJobStaysInScope(Case):
    def run_daily(self):
        import optout_daily
        optout_daily.main()
        state = engine.load()
        return [engine.kinds.kind(r['broker'], state['brokers'][r['broker']])
                for r in state['requests'].values() if r['state'] == 'draft']

    def test_first_picks_are_people_search(self):
        self.person()
        engine.give_consent()
        self.assertEqual(self.run_daily(), ['people-search'] * 5)

    def test_marketing_is_never_drafted(self):
        self.person()
        engine.give_consent()
        engine.draft_letters(500, 'people-search')
        engine.draft_letters(500, 'public-records')
        engine.mark_sent(['all'])
        self.assertEqual(self.run_daily(), [])

    def test_other_waiting_drafts_do_not_block_it(self):
        self.person()
        engine.give_consent()
        engine.draft_letters(5, 'marketing')
        self.assertEqual(self.run_daily().count('people-search'), 5)

    def test_nothing_before_consent(self):
        self.person()
        self.assertEqual(self.run_daily(), [])


class Fix12DraftsAreNotProgress(Case):
    def test_counts(self):
        self.person()
        engine.give_consent()
        made = engine.draft_letters(3, 'people-search')
        self.assertEqual((app.overview()['kpis']['requested'], app.overview()['kpis']['drafts']), (0, 3))
        self.assertEqual(app.overview()['kpis']['coverage'], 0)
        engine.mark_sent([made[0]['ref']])
        self.assertEqual((app.overview()['kpis']['requested'], app.overview()['kpis']['drafts']), (1, 2))


class Fix13OptOutIsNotDeletion(Case):
    def test_label(self):
        self.person()
        made = self.sent_letter()
        engine.read_reply(made['ref'], 'You have been opted out of the sale of your personal information.')
        row = self.row(made['broker'])
        self.assertEqual((row['status'], row['status_label']), ('opted_out', 'Opt-out only, deletion unconfirmed'))
        self.assertEqual(app.overview()['kpis']['opted_out'], 1)
        store.set_verdict(made['broker'], 'found')
        self.assertEqual(self.row(made['broker'])['status'], 'still_listed')


class Fix14BlockedPagesProveNothing(Web):
    def pair(self, blocked_after):
        self.person()
        key = app._scan_targets(1)[0]['key']
        self.page('Ann Miller, Cleveland')
        self.assertEqual(self.ask('POST', '/api/shot', {'key': key, 'kind': 'before'}, self.page_headers())[0], 200)
        self.page('Just a moment', blocked=blocked_after)
        code, reply = self.ask('POST', '/api/shot', {'key': key, 'kind': 'after'}, self.page_headers())
        self.assertEqual((code, reply['blocked']), (200, blocked_after))
        return store.proof_pairs()

    def test_readable_pages_make_a_pair(self):
        self.assertEqual(len(self.pair(False)), 1)

    def test_blocked_after_picture_does_not(self):
        self.assertEqual(self.pair(True), [])
        self.assertEqual(store.snapshots()[0]['kind'], 'blocked')      # kept, but not as proof

    def test_blocked_scan_is_not_a_before_picture(self):
        self.person()
        self.page('x', blocked=True)
        self.scan()
        self.assertEqual(store.snapshots()[0]['kind'], 'blocked')


class Fix15BadDetailsLeaveNothingBehind(Web):
    def test_bad_email(self):
        ann = self.person()
        for body in ({'name': 'Bob Rivers', 'email': 'nope', 'region': 'Ohio'}, {'name': '', 'email': 'b@example.com', 'region': 'Ohio'}):
            code, _ = self.ask('POST', '/api/person', body, self.page_headers())
            self.assertEqual(code, 400)
        self.assertEqual([p['slug'] for p in people.list_people()], [ann])
        self.assertEqual(people.active(), ann)

    def test_failure_after_the_check_is_undone(self):
        ann = self.person()
        kept, engine.set_profile = engine.set_profile, lambda *a, **k: (_ for _ in ()).throw(engine.EngineError('no list'))
        try:
            code, _ = self.ask('POST', '/api/person', {'name': 'Bob Rivers', 'email': 'b@example.com', 'region': 'Ohio'}, self.page_headers())
        finally:
            engine.set_profile = kept
        self.assertEqual((code, people.active(), len(people.list_people())), (400, ann, 1))

    def test_assistant_too(self):
        import mcp_server
        with self.assertRaises(engine.EngineError):
            mcp_server.t_person({'name': 'Bob Rivers', 'email': 'nope', 'region': 'Ohio'})
        self.assertEqual(people.list_people(), [])

    def test_editing_updates_the_switcher(self):
        self.person()
        self.ask('POST', '/api/profile', {'name': 'Ann Stone', 'email': 'ann@example.com', 'region': 'Ohio'}, self.page_headers())
        self.assertEqual(people.list_people()[0]['name'], 'Ann Stone')


@unittest.skipIf(os.name == 'nt', 'POSIX permissions')
class Fix16FilesArePrivate(Case):
    def open_to_others(self):
        return [str(p) for p in [self.data, *self.data.rglob('*')] if stat.S_IMODE(p.stat().st_mode) & 0o077]

    def test_new_files(self):
        self.person()
        self.scan()
        store.add_event('note', 'x')
        self.assertEqual(self.open_to_others(), [])

    def test_older_files_are_closed_at_start(self):
        self.person()
        for path in [self.data, *self.data.rglob('*')]:
            path.chmod(0o755 if path.is_dir() else 0o644)
        people.protect()
        self.assertEqual(self.open_to_others(), [])


class Fix17ComparisonsAreCurrent(Case):
    def test_added_broker_counts(self):
        import coverage
        self.person()
        before = coverage.compare(app.collect()[1])
        engine.add_broker('Missing Site', 'privacy@' + before['missing'][0], 'https://' + before['missing'][0])
        after = coverage.compare(app.collect()[1])
        self.assertEqual(after['covered_count'], before['covered_count'] + 1)
        self.assertEqual(coverage.compare([])['covered_count'], 0)
        self.assertEqual((coverage.compare_optery([])['matched_count'], coverage.compare_deleteme([])['covered_count']), (0, 0))


class Fix18EngineVersion(unittest.TestCase):
    def test_commit_is_recorded(self):
        self.assertRegex((ROOT / 'vendor' / 'UPSTREAM.md').read_text(), r'Commit: `[0-9a-f]{40}`')

    def test_wording_fix_still_applies(self):
        """An engine update that renames these would quietly bring the untrue sentence back."""
        shipped = (ROOT / 'vendor' / 'fuck_data_brokers' / 'laws.py').read_text(encoding='utf-8')
        self.assertIn("'us_other': 'Under the privacy law of my state of residence", shipped)
        self.assertNotIn('law of my state', engine.laws.LAW_TEXT['us_other'])


@unittest.skipUnless(hasattr(time, 'tzset'), 'needs tzset')
class Fix19ActivityOnTheRightDay(Case):
    def setUp(self):
        super().setUp()
        self.zone, self.clock = os.environ.get('TZ'), time.time

    def tearDown(self):
        time.time = self.clock
        os.environ.pop('TZ') if self.zone is None else os.environ.update(TZ=self.zone)
        time.tzset()
        super().tearDown()

    def test_evening_and_morning(self):
        self.person()
        for zone, hour in (('America/New_York', 21), ('America/New_York', 1), ('Asia/Tokyo', 2), ('Asia/Tokyo', 23)):
            with self.subTest(zone=zone, hour=hour):
                os.environ['TZ'] = zone
                time.tzset()
                people.person_db(people.active()).unlink(missing_ok=True)
                now = datetime.datetime(2026, 12, 27, hour, 30).timestamp()
                time.time = lambda: now
                store.add_event('note', 'today')
                days = store.activity(30)
                self.assertEqual((len(days), days[-1], sum(d['count'] for d in days)), (30, {'day': '2026-12-27', 'count': 1}, 1))


class Fix20DailyJobFindsItsOwnFolder(Case):
    def test_any_folder_and_wrapper(self):
        """From another folder, directly and through a wrapper that only runs its text."""
        copy = self.data / 'somewhere else'
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns('.git', 'data', '__pycache__'))
        env = {**os.environ, 'HOME': str(self.data), 'OPTOUT_HQ_DATA': str(self.data / 'empty')}
        wrapper = self.data / 'wrapper.py'
        wrapper.write_text(f'import runpy\nrunpy.run_path({str(copy / "optout_daily.py")!r}, run_name="__main__")\n')
        for script in (copy / 'optout_daily.py', wrapper):
            with self.subTest(script=script.name):
                ran = subprocess.run([sys.executable, str(script)], cwd='/', env=env, capture_output=True, text=True)
                self.assertEqual((ran.returncode, ran.stdout), (0, ''), ran.stderr)


class ExtraOnlyBrokerPagesAreOpened(Web):
    def shot(self, url):
        self.person()
        self.asked = []
        opened = shots.look
        shots.look = lambda link, path, sites=None: (self.asked.append(link), opened(link, path, sites))[1]
        key = next(r['key'] for r in app.collect()[1] if 'spokeo.com' in r['website'])
        return self.ask('POST', '/api/shot', {'key': key, 'url': url}, self.page_headers())[0]

    def test_other_addresses_are_refused(self):
        for url in ('http://127.0.0.1:8787/api/overview', 'http://192.168.1.1/', 'https://evil.example/', 'file:///etc/hosts',
                    'https://spokeo.com.evil.example/', 'https://user@www.spokeo.com/', 'https://notspokeo.com/'):
            with self.subTest(url=url):
                self.assertEqual((self.shot(url), self.asked), (400, []))

    def test_the_brokers_own_listing_is_opened(self):
        self.assertEqual(self.shot('https://www.spokeo.com/Ann-Miller/Ohio/Cleveland'), 200)

    def test_a_name_that_leads_to_this_computer(self):
        kept, shots.guard.socket.getaddrinfo = shots.guard.socket.getaddrinfo, lambda *a, **k: [(2, 1, 6, '', ('10.0.0.5', 443))]
        try:
            self.assertIn('private', shots.refusal('https://broker.example/'))
        finally:
            shots.guard.socket.getaddrinfo = kept


class ExtraBackupBeforeUpgrade(Case):
    def test_old_database_is_copied_first(self):
        slug = self.person()
        path = people.person_db(slug)
        path.unlink(missing_ok=True)
        old = sqlite3.connect(path)
        old.executescript('''CREATE TABLE extras (broker TEXT PRIMARY KEY, verdict TEXT, verdict_at REAL, note TEXT, priority INTEGER DEFAULT 0);
            INSERT INTO extras (broker, verdict, verdict_at, note) VALUES ('a', 'found', 1, 'auto scan: name found on the page');''')
        old.close()
        self.assertIsNone(store.extras()['a']['verdict'])
        copies = list(path.parent.glob('app.before-upgrade-*.db'))
        self.assertEqual(len(copies), 1)
        saved = sqlite3.connect(copies[0])
        self.assertEqual(saved.execute('SELECT verdict FROM extras').fetchone(), ('found',))
        saved.close()
        store.extras()
        self.assertEqual(len(list(path.parent.glob('app.before-upgrade-*.db'))), 1)


if __name__ == '__main__':
    unittest.main()
