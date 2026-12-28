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
                self.assertTrue(site['expect'] and site['saw'])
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
        self.assertEqual(self.seen()['done'], 0)

    def test_recording_and_clearing(self):
        self.assertEqual(self.save(site='spokeo', result='works'), 200)
        site = next(s for s in self.seen()['sites'] if s['id'] == 'spokeo')
        self.assertEqual((self.seen()['done'], site['result'], site['due']), (1, 'works', False))
        self.assertAlmostEqual(site['at'], time.time(), delta=60)
        self.assertEqual(self.save(site='spokeo', result=''), 200)
        self.assertEqual(self.seen()['done'], 0)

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
        self.assertEqual(self.ask('POST', '/api/first', {'site': 'spokeo', 'result': 'works'}, {'Content-Type': 'application/json'})[0], 403)

    def test_an_old_check_is_due_again(self):
        self.save(site='spokeo', result='works')
        later = time.time() + (first_batch.STALE_DAYS + 1) * first_batch.DAY
        listed = first_batch.checklist(engine.profile(), app.collect()[1], store.site_checks(), later)
        site = next(s for s in listed['sites'] if s['id'] == 'spokeo')
        self.assertEqual((listed['done'], site['due'], site['result']), (0, True, 'works'))

    def test_the_dashboard_leads_there_until_all_are_done(self):
        work = lambda: app.overview()['upcoming']['work'][0]
        self.assertEqual((work()['key'], work()['button']), ('first', 'Start'))
        for site in first_batch.SITES:
            store.set_site_check(site['id'], 'works')
        self.assertNotEqual(work()['key'], 'first')

    def test_each_person_has_their_own(self):
        self.save(site='spokeo', result='works')
        self.person('Bob Smith')
        self.assertEqual(self.seen()['done'], 0)

    def test_an_assistant_cannot_record_a_check(self):
        self.assertNotIn('site_check', Path(mcp_server.__file__).read_text())
