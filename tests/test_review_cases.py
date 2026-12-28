"""Cases from the review of pull request 6: statuses in combination, links, consent and sizes."""

import time

import app
import engine
import steps
import store
from tests.base import Case, Web
from tests.test_next_actions import row, stepped


class StatusesInCombination(Case):
    def setUp(self):
        super().setUp()
        self.person()
        self.made = self.sent_letter()
        self.key = self.made['broker']

    def change(self, **values):
        state = engine.load()
        state['requests'][self.made['ref']].update(values)
        engine.save(state)

    def reminder(self):
        self.change(due_at=time.time() - 86400)
        self.assertEqual(engine.chase()['reminders'], 1)

    def ask_again(self):
        """The engine allows a new first letter 180 days after a broker said it was done."""
        self.change(state='done', sent_at=time.time() - 200 * 86400)
        return engine.start_request(self.key)

    def test_a_new_letter_is_not_hidden_by_an_old_request(self):
        new = self.ask_again()
        now = self.row(self.key)
        self.assertEqual((now['ref'], now['status'], now['step']['group']), (new['ref'], 'draft', 'ready'))

    def test_after_the_new_letter_is_sent_the_new_request_still_counts(self):
        new = self.ask_again()
        engine.mark_sent([new['ref']])
        self.assertEqual((self.row(self.key)['ref'], self.row(self.key)['status']), (new['ref'], 'in_progress'))

    def test_a_waiting_reminder_from_an_older_request_comes_before_a_draft(self):
        self.reminder()
        new = self.ask_again()
        step = self.row(self.key)['step']
        self.assertEqual((step['group'], step['letter']['ref']), ('followup', self.made['ref']))
        engine.mark_sent([step['letter']['name']])
        self.assertEqual((self.row(self.key)['step']['group'], self.row(self.key)['ref']), ('ready', new['ref']))

    def test_a_scan_hint_does_not_disturb_an_open_request(self):
        store.set_suggestion(self.key, 'name_seen', 'name seen on the page')
        self.assertEqual((self.row(self.key)['status'], self.row(self.key)['step']['group']), ('in_progress', None))

    def test_a_skipped_broker_with_a_reminder_asks_for_nothing(self):
        self.reminder()
        engine.skip_broker(self.row(self.key)['name'])
        self.assertIsNone(self.row(self.key)['step']['group'])
        self.assertEqual(engine.followups(), [])

    def test_a_bounced_letter_that_became_a_form(self):
        self.change(state='form', via='form', body='answers')          # what the engine does when a letter bounces
        now = self.row(self.key)
        self.assertEqual((now['status'], now['step']['act']), ('form_ready', 'form'))
        engine.mark_sent([self.made['ref']])
        self.assertEqual(self.row(self.key)['status'], 'in_progress')


class Links(Case):
    def test_addresses_that_mislead_are_no_links(self):
        for bad in ('https://spokeo.com@evil.example/x', 'https://user:pw@a.example', 'spokeo.com@evil.example', 'https://', 'https:///x',
                    'https://a', 'https://localhost/x', 'https://127.0.0.1/', 'https://192.168.1.1', 'https://[::1]/', 'https://a.example:8443/',
                    'https://a.example\\@evil.example', 'https://exa mple.com', 'https://\u0430pple.com', 'https://a.example:x/', 'https://-a.example',
                    'https://a..example', 'https://a.example/\nx', 'javascript:alert(1)//a.example', 'data:text/html,a.example', 'ftp://a.example'):
            with self.subTest(address=bad):
                self.assertEqual(steps.web_address(bad), '')

    def test_real_addresses_still_work(self):
        for good, link in (('HTTPS://A.example/X?y=1#z', 'https://a.example/X?y=1#z'), ('a.example', 'https://a.example'), ('http://a.example:80/x', 'https://a.example/x'),
                           ('https://a.example:443', 'https://a.example'), ('https://xn--80ak6aa92e.com/', 'https://xn--80ak6aa92e.com/')):
            with self.subTest(address=good):
                self.assertEqual(steps.web_address(good), link)

    def test_no_broker_on_the_shipped_list_loses_its_link(self):
        self.person()
        lost = [r['name'] for r in app.collect()[1] if (r['rights_url'] or r['website']) and not r['privacy_url']]
        self.assertEqual(lost, [])


class ConsentAndConfirmation(Web):
    def setUp(self):
        super().setUp()
        self.person()

    def post(self, path, body):
        return self.ask('POST', path, body, self.page_headers())

    def test_nothing_is_prepared_before_the_notice(self):
        rows = app.collect()[1]
        letter = next(r['key'] for r in rows if r['type'] == 'people-search' and r['email'])
        form = next(r['key'] for r in rows if not r['email'] and r['step']['act'] in ('consent', 'look') and r['privacy_url'])
        for path, body in (('/api/letters', {'limit': 1}), ('/api/forms', {'limit': 1}), ('/api/start', {'key': letter}), ('/api/start', {'key': form})):
            with self.subTest(path=path, body=body):
                self.assertEqual(self.post(path, body)[0], 409)
        self.assertEqual([r for r in app.collect()[1] if r['ref']], [])
        self.post('/api/consent', {})
        self.assertEqual(self.post('/api/start', {'key': form})[0], 200)
        self.assertEqual(self.post('/api/forms', {'limit': 1})[1]['count'], 1)

    def test_only_a_confirmed_form_counts_as_submitted(self):
        engine.give_consent()
        made = engine.draft_forms(1)[0]
        self.assertEqual(self.post('/api/sent', {'refs': [made['ref']]})[0], 400)
        self.assertEqual(self.row(made['broker'])['status'], 'form_ready')
        self.assertEqual(self.post('/api/sent', {'refs': [made['ref']], 'confirmed': 1})[0], 200)
        self.assertEqual(self.row(made['broker'])['status'], 'in_progress')
        self.assertIn('submitted the form', app.overview()['done'][0]['message'])


class Sizes(Web):
    def test_empty_app(self):
        seen = self.ask('GET', '/api/overview')[1]
        self.assertEqual((seen['profile'], seen['attention'], seen['done'], seen['upcoming']['items']), (None, [], [], []))

    def test_every_broker_at_once(self):
        rows = stepped([row(status, key=f'{status}{n}', due_at=n) for n in range(200) for status in app.STATUS_META])
        groups = steps.attention(rows)
        self.assertTrue(all(len(g['items']) == steps.SHOWN and g['count'] >= 200 for g in groups))
        self.assertEqual((steps.upcoming(rows)['count'], len(steps.upcoming(rows)['items'])), (200, steps.SHOWN))
