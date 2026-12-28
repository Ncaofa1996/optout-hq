"""The first 15 sites: only the person's own check counts, and nobody is told to pick another state."""

import time
from pathlib import Path

import app
import engine
import first_batch
import mcp_server
import steps
import store
from tests.base import Case, Web


class TheList(Case):
    def test_fifteen_sites_with_working_links_and_known_brokers(self):
        self.person()
        keys = {r['key'] for r in app.collect()[1]}
        self.assertEqual((len(first_batch.SITES), len(first_batch.BY_ID)), (15, 15))
        for site in first_batch.SITES:
            with self.subTest(site=site['id']):
                self.assertEqual(steps.web_address(site['url']), site['url'])
                self.assertLessEqual(set(site['brokers']), keys)
                self.assertTrue(site['expect'] and site['asks'])
                self.assertIn(site['reached'], first_batch.REACHED)
        self.assertLessEqual(set(first_batch.REPORTED), keys)

    def test_a_form_without_your_state(self):
        site = first_batch.BY_ID['gladiknow']
        for region, out in (('Ohio', True), ('OH', True), ('ohio ', True), ('Texas', False), ('tx', False), ('', False), ('Ontario', False)):
            with self.subTest(region=region):
                self.assertEqual(first_batch.leaves_out(site, {'region': region}), out)

    def test_warnings_reach_the_broker_panel(self):
        self.person()
        self.assertIn('did not offer Ohio', self.row('more-gladiknow')['warning'])
        self.assertIn('reported to turn away', self.row('ca-1346')['warning'])
        self.assertEqual(self.row('ca-1361')['warning'], '')
        for place, region, warned in (('us_other', 'Ohio', True), ('us_tx', 'Texas', False), ('other', 'Ontario', False)):
            self.assertEqual(bool(first_batch.warning('ca-1346', {'region': region, 'place': place})), warned)


class YourOwnChecks(Web):
    def setUp(self):
        super().setUp()
        self.person()

    def save(self, **body):
        return self.ask('POST', '/api/first', body, self.page_headers())[0]

    def seen(self):
        return self.ask('GET', '/api/first')[1]

    def test_the_projects_test_is_not_your_check(self):
        self.assertEqual(self.seen()['checked'], 0)

    def site(self, name='spokeo'):
        return next(s for s in self.seen()['sites'] if s['id'] == name)

    def test_recording_and_clearing(self):
        self.assertEqual(self.save(site='spokeo', result='works'), 200)
        self.assertEqual((self.seen()['checked'], self.site()['result'], self.site()['due']), (1, 'works', False))
        self.assertAlmostEqual(self.site()['at'], time.time(), delta=60)
        self.assertIn('nothing submitted', self.site()['label'])
        self.assertEqual(self.save(site='spokeo', result=''), 200)
        self.assertEqual((self.seen()['checked'], self.site()['result'], self.site()['at']), (0, '', 0))

    def test_every_change_of_state(self):
        """News of a request needs a request, and a second request is never recorded by accident."""
        for before in ('', *first_batch.RESULTS):
            for after in ('', *first_batch.RESULTS):
                with self.subTest(before=before, after=after):
                    store.set_site_check('spokeo', before)
                    asked = before in first_batch.ASKED
                    allowed = not asked if after == 'submitted' else asked or after not in ('unclear', 'confirmed')
                    self.assertEqual(self.save(site='spokeo', result=after, confirmed=True), 200 if allowed else 400)
                    self.assertEqual(self.site()['result'], after if allowed else before)

    def test_not_clear_is_neither_failed_nor_finished(self):
        self.save(site='spokeo', result='submitted', confirmed=True)
        asked, finished = self.site()['submitted_at'], len(app.overview()['done'])
        self.assertEqual(self.save(site='spokeo', result='unclear'), 200)
        seen = self.seen()
        self.assertEqual((seen['unclear'], seen['waiting'], seen['confirmed'], seen['checked']), (1, 0, 0, 1))
        self.assertEqual((self.site()['submitted_at'], len(app.overview()['done'])), (asked, finished))
        kpis = app.overview()['kpis']
        self.assertEqual((kpis['verified'], kpis['claimed'], kpis['requested']), (0, 0, 0))
        self.assertEqual(self.save(site='spokeo', result='confirmed'), 200)
        self.assertEqual(self.site()['submitted_at'], asked)

    def test_a_second_request_keeps_the_first_date(self):
        self.save(site='spokeo', result='submitted', confirmed=True)
        asked = self.site()['submitted_at']
        time.sleep(0.02)
        self.assertEqual(self.save(site='spokeo', result='submitted', confirmed=True), 400)
        self.assertEqual(self.save(site='spokeo', result='submitted', confirmed=True, again=True), 200)
        self.assertEqual(self.site()['submitted_at'], asked)
        self.assertGreater(self.site()['at'], asked)
        self.assertIn('another request', app.overview()['done'][0]['message'])

    def test_silence_is_no_reason_to_send_again(self):
        page = (Path(app.__file__).parent / 'static' / 'app.js').read_text()
        warning = page[page.index('${s.late ?'):page.index('${s.result && s.due ?')]
        self.assertIn('does not mean your request failed', warning)
        self.assertIn('Do not send another request until you have checked', warning)
        self.assertNotIn('submit again', page)
        self.assertNotIn('again', steps.upcoming([], first=(15, 15, 1))['work'][0]['why'])

    def test_submitted_then_confirmed_keeps_both_dates(self):
        self.save(site='spokeo', result='submitted', confirmed=True)
        asked = self.site()['submitted_at']
        self.assertEqual((self.seen()['waiting'], self.seen()['confirmed']), (1, 0))
        time.sleep(0.02)
        self.save(site='spokeo', result='confirmed')
        self.assertEqual((self.site()['submitted_at'], self.seen()['waiting'], self.seen()['confirmed']), (asked, 0, 1))
        self.assertGreater(self.site()['at'], asked)
        self.assertEqual((app.overview()['kpis']['verified'], app.overview()['kpis']['claimed']), (0, 0))
        self.save(site='spokeo', result='broken')
        self.assertEqual(self.site()['submitted_at'], 0)

    def test_no_confirmation_brings_it_back(self):
        for site in first_batch.SITES:
            store.set_site_check(site['id'], 'submitted' if site['id'] == 'spokeo' else 'works')
        later = time.time() + (first_batch.REPLY_DAYS + 1) * first_batch.DAY
        listed = first_batch.checklist(engine.profile(), app.collect()[1], store.site_checks(), later)
        self.assertEqual((listed['checked'], listed['late'], [s['id'] for s in listed['sites'] if s['late']]), (15, 1, ['spokeo']))
        work = steps.upcoming([], first=(15, 15, 1))['work'][0]
        self.assertEqual((work['key'], 'look for a reply before' in work['why']), ('first', True))
        for result in ('confirmed', 'works', 'broken'):
            self.assertFalse(first_batch.is_late({'result': result, 'at': 0}))
        self.assertTrue(first_batch.is_late({'result': 'unclear', 'at': 0}))

    def test_notes(self):
        self.assertEqual(self.save(site='spokeo', note='CAPTCHA would not load'), 200)
        self.assertEqual((self.site()['note'], self.site()['result'], self.seen()['checked']), ('CAPTCHA would not load', '', 0))
        self.save(site='spokeo', result='broken')
        self.assertEqual(self.site()['note'], 'CAPTCHA would not load')           # a result alone keeps the note
        at = self.site()['at']
        self.save(site='spokeo', note='Loaded today')
        self.assertEqual((self.site()['note'], self.site()['result'], self.site()['at']), ('Loaded today', 'broken', at))
        self.save(site='spokeo', result='')
        self.assertEqual(self.site()['note'], 'Loaded today')
        self.save(site='spokeo', note='')
        self.assertEqual(self.site()['note'], '')
        self.assertEqual(self.save(site='spokeo', note='x' * 500), 200)
        for bad in ('x' * 501, 5, ['x']):
            self.assertEqual(self.save(site='spokeo', note=bad), 400)
        self.assertFalse(any('CAPTCHA' in e['message'] for e in store.events(50)))   # a note stays on its card

    def test_an_old_project_test_says_so(self):
        tested = time.mktime(time.strptime(first_batch.TESTED, '%Y-%m-%d'))
        for days, old in ((1, False), (first_batch.STALE_DAYS + 1, True)):
            listed = first_batch.checklist(engine.profile(), [], {}, tested + days * first_batch.DAY)
            self.assertEqual(listed['sites'][0]['test']['old'], old)

    def test_a_page_left_open_on_another_person_cannot_write(self):
        first = app.people.active()
        self.person('Bob Smith')
        for body in ({'note': 'for Ann'}, {'result': 'works'}):
            self.assertEqual(self.save(site='spokeo', person=first, **body), 409)
        self.assertEqual((self.seen()['checked'], self.site()['note']), (0, ''))
        self.assertEqual(self.save(site='spokeo', person=app.people.active(), note='for Bob'), 200)

    def test_what_must_not_be_folded_away(self):
        page = (Path(app.__file__).parent / 'static' / 'app.js').read_text()
        card = page[page.index('<li class="card site'):page.index("more(s, 'record'")]
        for text in ('They ask for', 'was not in their list of states', 'does not mean your request failed', 'This is their word'):
            self.assertIn(text, card)

    def test_the_projects_test_is_a_full_record(self):
        text = (Path(app.__file__).parent / first_batch.RECORD).read_text()
        for site in self.seen()['sites']:
            with self.subTest(site=site['id']):
                test = site['test']
                self.assertEqual((test['date'], test['url']), (first_batch.TESTED, site['url']))
                self.assertIn(test['category'], first_batch.REACHED)
                self.assertTrue(test['record'].endswith(f"/{first_batch.RECORD}#{site['id']}"))
                part = text.split(f'<a id="{site["id"]}"></a>')[1].split('<a id=')[0]
                self.assertIn(site['url'], part)
                self.assertIn(f"`{test['category']}`", part)

    def test_submitted_needs_a_confirmation_and_is_not_a_removal(self):
        for body in ({}, {'confirmed': False}, {'confirmed': 1}):
            self.assertEqual(self.save(site='spokeo', result='submitted', **body), 400)
        self.assertEqual(self.save(site='spokeo', result='submitted', confirmed=True), 200)
        self.assertEqual(self.row('ca-1361')['status'], 'new')
        overview = app.overview()
        self.assertEqual((overview['kpis']['requested'], overview['kpis']['verified']), (0, 0))
        self.assertIn('Spokeo', overview['done'][0]['message'])

    def test_wrong_input(self):
        self.assertEqual(self.save(site='nobody', result='works'), 404)
        self.assertEqual(self.save(site='spokeo', result='gone'), 400)
        self.assertEqual(self.save(site='spokeo', result=['works']), 400)
        self.assertEqual(self.ask('POST', '/api/first', {'site': 'spokeo', 'result': 'works'}, {'Content-Type': 'application/json'})[0], 403)

    def test_an_old_check_is_due_again(self):
        self.save(site='spokeo', result='works')
        later = time.time() + (first_batch.STALE_DAYS + 1) * first_batch.DAY
        listed = first_batch.checklist(engine.profile(), app.collect()[1], store.site_checks(), later)
        site = next(s for s in listed['sites'] if s['id'] == 'spokeo')
        self.assertEqual((listed['checked'], site['due'], site['result']), (0, True, 'works'))

    def test_the_dashboard_leads_there_until_all_are_done(self):
        work = lambda: next(w for w in app.overview()['upcoming']['work'] if w['key'] != 'lookup')
        self.assertEqual((work()['key'], work()['button']), ('first', 'Start'))
        for site in first_batch.SITES:
            store.set_site_check(site['id'], 'works')
        self.assertNotEqual(work()['key'], 'first')

    def test_each_person_has_their_own(self):
        first = app.people.active()
        self.save(site='spokeo', result='works', note='mine')
        self.person('Bob Smith')
        self.assertEqual((self.seen()['checked'], self.site()['note']), (0, ''))
        self.save(site='spokeo', note='his')
        self.assertEqual(self.ask('POST', '/api/person/switch', {'slug': first}, self.page_headers())[0], 200)
        self.assertEqual((self.seen()['checked'], self.site()['note']), (1, 'mine'))

    def test_an_assistant_cannot_record_a_check(self):
        self.assertNotIn('site_check', Path(mcp_server.__file__).read_text())
