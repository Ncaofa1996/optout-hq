"""One clear next step for every broker, and a short list in the right order."""

import time
from pathlib import Path

import app
import engine
import mcp_server
import steps
import store
from tests.base import Case, Web


def row(status='new', **more):
    return {'key': 'a', 'name': 'A', 'status': status, 'status_label': status, 'state': '', 'type': 'people-search', 'email': 'p@a.example',
            'rights_url': 'https://a.example/privacy', 'website': 'a.example', 'search_url': '', 'ref': None, 'reminded': 0,
            'overdue': False, 'due_at': 0, 'verdict_by': None, 'suggestion': None, **more}


def stepped(rows):
    for one in rows:
        one['step'] = steps.next_step(one)
    return rows


class OneStepPerBroker(Case):
    def test_every_status_has_a_step_or_a_reason(self):
        groups = {key for key, _, _ in steps.GROUPS}
        for status in app.STATUS_META:
            with self.subTest(status=status):
                step = steps.next_step(row(status))
                self.assertTrue(step['say'])
                self.assertIn(step['group'], groups | {None})
                self.assertEqual(bool(step['act']), bool(step['button']))

    def test_what_each_status_asks_for(self):
        overdue = {'overdue': True, 'due_at': 1}
        for one, expected in (
                (row('draft'), ('ready', 'compose')), (row('form_ready'), ('ready', 'form')), (row('review'), ('review', 'look')),
                (row('exposed'), ('listed', 'start')), (row('still_listed', ref='r'), ('listed', 'page')),
                (row('reappeared', ref='r'), ('listed', 'page')), (row('reappeared'), ('listed', 'start')),
                (row('claimed'), ('check', 'look')), (row('claimed', type='advertising'), (None, '')),
                (row('in_progress'), (None, '')), (row('in_progress', **overdue), ('overdue', 'chase')),
                (row('in_progress', reminded=1, **overdue), ('stuck', 'reply')), (row('in_progress', state='form_blocked'), ('stuck', 'page')),
                (row('refused'), ('stuck', 'page')), (row('bounced'), ('stuck', 'page')), (row('id_wall'), ('stuck', 'page')),
                (row('verified'), (None, '')), (row('opted_out'), (None, '')), (row('skipped'), (None, ''))):
            with self.subTest(status=one['status'], overdue=one['overdue']):
                step = steps.next_step(one)
                self.assertEqual((step['group'], step['act']), expected)

    def test_a_written_follow_up_comes_first(self):
        step = steps.next_step(row('refused', ref='r'), letter={'label': 'reminder'})
        self.assertEqual((step['group'], step['act']), ('followup', 'compose'))
        self.assertIsNone(steps.next_step(row('skipped'), letter={'label': 'reminder'})['group'])

    def test_an_assistants_report_is_looked_at_first(self):
        self.assertEqual(steps.next_step(row('exposed', verdict_by='assistant'))['act'], 'look')

    def test_no_letter_before_the_sharing_notice(self):
        self.assertEqual(steps.next_step(row('exposed'), consent=False)['act'], 'consent')

    def test_only_ordinary_secure_links(self):
        for text, expected in (('a.example;b.example', 'https://a.example'), ('http://a.example/x', 'https://a.example/x'),
                               ('javascript:alert(1)', ''), ('javascript:a.b', ''), ('data:text/html,x', ''), ('', ''), (None, ''), ('none known', '')):
            with self.subTest(text=text):
                self.assertEqual(steps.web_address(text), expected)


class NeedsMyAttention(Case):
    def test_most_pressing_first(self):
        rows = stepped([row('new', search_url='https://a.example/s'), row('refused'), row('claimed'), row('review'), row('exposed'),
                        row('draft'), row('in_progress', overdue=True, due_at=1)])
        self.assertEqual([g['key'] for g in steps.attention(rows)], ['overdue', 'ready', 'listed', 'review', 'check', 'stuck'])

    def test_the_count_is_the_whole_group(self):
        group = steps.attention(stepped([row('draft', key=str(n)) for n in range(9)]))[0]
        self.assertEqual((group['count'], len(group['items'])), (9, steps.SHOWN))

    def test_finished_and_untouched_brokers_stay_out(self):
        rows = stepped([row(s) for s in ('verified', 'no_record', 'opted_out', 'clear', 'skipped', 'new', 'in_progress')])
        self.assertEqual(steps.attention(rows), [])


class WhatIsNext(Case):
    def test_replies_by_date(self):
        rows = stepped([row('in_progress', key=k, due_at=d) for k, d in (('none', 0), ('late', 30), ('soon', 10))]
                       + [row('in_progress', key='overdue', due_at=1, overdue=True)])
        self.assertEqual([i['key'] for i in steps.upcoming(rows)['items']], ['soon', 'late', 'none'])

    def test_new_letters_wait_for_the_ones_that_are_ready(self):
        free = steps.upcoming(stepped([row('new')]))['work'][0]
        held = steps.upcoming(stepped([row('new'), row('draft')]))['work'][0]
        self.assertEqual((free['key'], free['act'], held['key'], held['act']), ('batch', 'batch', 'batch', ''))
        self.assertIn('First send the 1 that is ready', held['why'])

    def test_nothing_is_in_two_answers(self):
        rows = stepped([row(s, key=s) for s in app.STATUS_META])
        now = {i['key'] for g in steps.attention(rows) for i in g['items']}
        self.assertFalse(now & {i['key'] for i in steps.upcoming(rows)['items']})


class OnRealRequests(Web):
    def setUp(self):
        super().setUp()
        self.person()

    def post(self, path, body):
        return self.ask('POST', path, body, self.page_headers())

    def test_start_writes_to_exactly_one_broker(self):
        key = next(r['key'] for r in app.collect()[1] if r['type'] == 'people-search' and r['email'])
        self.assertEqual(self.post('/api/start', {'key': key})[0], 409)          # the notice comes first
        engine.give_consent()
        self.assertEqual(self.post('/api/start', {'key': key})[0], 200)
        self.assertEqual([r['key'] for r in app.collect()[1] if r['ref']], [key])
        self.assertEqual(self.row(key)['status'], 'draft')
        self.assertEqual(self.post('/api/start', {'key': key})[0], 409)          # never twice
        self.assertEqual(self.post('/api/start', {'key': 'nobody'})[0], 404)

    def test_overdue_then_reminder_then_silence(self):
        made = self.sent_letter()
        key = made['broker']
        self.assertIsNone(self.row(key)['step']['group'])

        def past():
            state = engine.load()
            state['requests'][made['ref']]['due_at'] = time.time() - 86400
            engine.save(state)
        past()
        self.assertEqual(self.row(key)['step']['act'], 'chase')
        self.assertEqual(self.post('/api/chase', {})[1]['reminders'], 1)
        step = self.ask('GET', '/api/broker?key=' + key)[1]['step']
        self.assertEqual((step['group'], step['letter']['label']), ('followup', 'reminder'))
        self.assertEqual(self.post('/api/sent', {'refs': [step['letter']['name']], 'confirmed': 1})[0], 200)
        past()
        self.assertEqual(self.row(key)['step']['act'], 'reply')

    def test_a_form_that_became_the_way_on_is_not_hidden(self):
        made = self.sent_letter()
        state = engine.load()
        state['requests'][made['ref']].update(state='form', via='form')
        engine.save(state)
        row = self.row(made['broker'])
        self.assertEqual((row['status'], row['step']['group']), ('form_ready', 'ready'))

    def test_dashboard_and_list_agree(self):
        self.sent_letter()
        for r in [r for r in app.collect()[1] if r['status'] == 'new'][:6]:
            store.set_verdict(r['key'], 'found')
        seen = self.ask('GET', '/api/overview')[1]
        groups = {g['key']: g['count'] for g in seen['attention']}
        self.assertEqual((groups['listed'], seen['upcoming']['count'], seen['kpis']['requested']), (6, 1, 1))
        for group, count in (('listed', 6), ('waiting', 1), ('asked', 1)):
            self.assertEqual(self.ask('GET', '/api/brokers?group=' + group)[1]['total'], count)

    def test_a_scan_is_offered_once_and_not_while_one_runs(self):
        self.assertEqual([w['key'] for w in app.overview()['upcoming']['work']], ['lookup', 'first', 'scan', 'batch'])
        self.scan()
        self.assertEqual([w['key'] for w in app.overview()['upcoming']['work']], ['lookup', 'first', 'batch'])

    def test_completed_shows_what_you_finished_by_name(self):
        engine.give_consent()
        key = next(r['key'] for r in app.collect()[1] if r['type'] == 'people-search' and r['email'])
        ref = self.post('/api/start', {'key': key})[1]['ref']
        name = self.row(key)['name']
        self.assertEqual(app.overview()['done'], [])                             # a written letter is not finished
        self.post('/api/sent', {'refs': [ref], 'confirmed': 1})
        self.post('/api/outcome', {'ref': ref, 'outcome': 'done'})
        self.post('/api/verdict', {'key': key, 'verdict': 'clear'})
        done = app.overview()['done']
        self.assertEqual([(e['kind'], e['broker']) for e in done], [('verdict', key), ('outcome', key), ('sent', key)])
        self.assertTrue(all(name in e['message'] for e in done))


class NothingIsOutOfReach(Web):
    """Every entry can be reached: no list is cut short without a page to turn to."""

    def test_the_whole_history(self):
        self.person()
        for n in range(230):
            store.add_event('scan', f'entry {n}')
        seen = [e['message'] for page in (1, 2, 3) for e in self.ask('GET', f'/api/history?page={page}')[1]['events']]
        self.assertEqual(seen, [f'entry {n}' for n in range(229, -1, -1)])

    def test_the_whole_request_log(self):
        self.person()
        made = self.sent_letter()
        state = engine.load()
        state['requests'][made['ref']]['log'] = [f'line {n}' for n in range(12)]
        engine.save(state)
        self.assertEqual(len(self.ask('GET', '/api/broker?key=' + made['broker'])[1]['log']), 12)

    def test_every_gap_candidate(self):
        self.person()
        gaps = self.ask('GET', '/api/coverage')[1]['gaps']
        self.assertEqual(len(gaps['candidates']), gaps['candidate_count'])


class TheAssistantGetsNoNewPower(Case):
    def test_start_is_only_in_the_browser(self):
        self.assertNotIn('start_request', Path(mcp_server.__file__).read_text())
