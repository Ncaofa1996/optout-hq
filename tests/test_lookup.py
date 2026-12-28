"""Look yourself up, and adding what an Optery report found. Invented people and reports only."""

import base64
import sqlite3
import zlib

import app
import engine
import lookup
import optery_report
import pdf_text
import people
import search_urls
import steps
import store
from tests.base import Case, Web

SPOKEO = ('spokeo.com', 'thatsthem.com', 'anywho.com')       # one company, three sites


def make_pdf(pages, packed=True, title=b''):
    """A small PDF with an embedded font table, the way a printed web page has it."""
    letters = sorted({c for page in pages for line in page for c in line})
    code = {c: n + 1 for n, c in enumerate(letters)}
    table = ('beginbfchar\n' + '\n'.join(f'<{code[c]:04X}> <{ord(c):04X}>' for c in letters) + '\nendbfchar').encode()
    parts = [b'<< /Type /Catalog /Pages 2 0 R >>',
             f"<< /Type /Pages /Count {len(pages)} /Resources << /Font << /F1 3 0 R >> >> /Kids [{' '.join(f'{5 + 2 * n} 0 R' for n in range(len(pages)))}] >>".encode(),
             b'<< /Type /Font /Subtype /Type0 /ToUnicode 4 0 R >>']

    def stream(body):
        body = zlib.compress(body) if packed else body
        return b'<< /Length %d %s>>\nstream\n%s\nendstream' % (len(body), b'/Filter /FlateDecode ' if packed else b'', body)
    parts.append(stream(table))
    for n, page in enumerate(pages):
        parts.append(f'<< /Type /Page /Parent 2 0 R /Contents {6 + 2 * n} 0 R >>'.encode())
        # the lower line is drawn first, so the order comes from the height on the page
        drawn = [f"BT /F1 12 Tf 1 0 0 1 40 {700 - 20 * k} Tm <{''.join(f'{code[c]:04X}' for c in line)}> Tj ET" for k, line in enumerate(page)]
        parts.append(stream('\n'.join(reversed(drawn)).encode()))
    return b'%PDF-1.7\n' + title + b''.join(b'%d 0 obj\n%s\nendobj\n' % (n, part) for n, part in enumerate(parts, 1)) + b'%%EOF'


REPORT = [['Optery', 'Exposure Report', 'Ann Miller', 'July 30, 2026'], ['Spokeo', 'Terms of Use: confidential', 'Page 2 / 4'],
          ['InstantCheckmate', 'CyberBackgroundChecks', '411Quest'], ['Something Unknown']]


class Queue(Case):
    def setUp(self):
        super().setUp()
        self.person()

    def look(self):
        profile, rows = app.collect()
        return lookup.checklist(profile, rows, store.lookups())

    def site(self, name):
        return next(s for s in self.look()['sites'] if s['site'] == name)

    def test_every_search_page_has_a_name_a_company_and_a_safe_link(self):
        found = self.look()
        self.assertEqual((found['total'], found['left'], found['done']), (len(search_urls.SEARCH_URLS),) * 2 + (0,))
        self.assertEqual(set(lookup.NAMES), set(search_urls.SEARCH_URLS))
        for site in found['sites']:
            self.assertTrue(site['url'].startswith('https://') and site['site'] in site['url'] and site['company'], site)
            self.assertIn('miller', site['url'].lower())

    def test_a_company_is_clear_only_when_all_its_sites_are(self):
        self.assertIsNone(lookup.verdict(SPOKEO, {}))
        some = {site: {'answer': 'clear'} for site in SPOKEO[:2]}
        self.assertIsNone(lookup.verdict(SPOKEO, some))
        self.assertIsNone(lookup.verdict(SPOKEO, {**some, SPOKEO[2]: {'answer': 'unsure'}}))
        self.assertEqual(lookup.verdict(SPOKEO, {**some, SPOKEO[2]: {'answer': 'clear'}}), 'clear')
        self.assertEqual(lookup.verdict(SPOKEO, {**some, SPOKEO[2]: {'answer': 'listed'}}), 'found')

    def test_sites_that_turned_the_scan_away_come_first(self):
        self.page('', blocked=True)
        key = self.scan()[0]
        first = self.look()['sites'][0]
        self.assertEqual((first['broker'], first['blocked'], first['state']), (key, True, 'todo'))

    def test_a_company_that_is_settled_elsewhere_is_not_asked_about_again(self):
        key = self.site('spokeo.com')['broker']
        store.set_verdict(key, 'found', by='optery')
        self.assertEqual({self.site(s)['state'] for s in SPOKEO}, {'settled'})
        self.assertIn('Optery', self.site('spokeo.com')['why'])
        store.set_verdict(key, 'found', by='assistant')           # an assistant's word is not an answer
        self.assertEqual(self.site('spokeo.com')['state'], 'todo')

    def test_every_status_is_settled_or_open(self):
        for status in app.STATUS_META:
            row = {'status': status, 'verdict': None, 'verdict_by': None, 'ref': None}
            self.assertEqual(bool(lookup._settled(row)), status not in ('new', 'review'), status)

    def test_it_is_the_first_new_work_until_every_site_has_an_answer(self):
        self.assertEqual(app.overview()['upcoming']['work'][0]['key'], 'lookup')
        self.assertEqual(steps.upcoming([], lookup=(3, 25))['work'][0]['button'], 'Continue')
        for site in search_urls.SEARCH_URLS:
            store.set_lookup(site, 'unsure')
        self.assertNotIn('lookup', [w['key'] for w in app.overview()['upcoming']['work']])

    def test_an_older_database_gets_the_table_and_a_copy_is_kept(self):
        db = people.person_db(people.active())
        store.set_note('ca-1361', 'keep me')
        with sqlite3.connect(db) as conn:
            conn.execute('DROP TABLE lookups')
            conn.execute('PRAGMA user_version = 4')
        conn.close()
        self.assertEqual(store.lookups(), {})
        self.assertEqual(store.get_extra('ca-1361')['note'], 'keep me')
        self.assertTrue(list(db.parent.glob('app.before-upgrade-*.db')))


class Answers(Web):
    def setUp(self):
        super().setUp()
        self.slug = self.person()
        self.headers = self.page_headers()

    def say(self, site, answer, **more):
        return self.ask('POST', '/api/lookup', {'site': site, 'answer': answer, 'person': self.slug, **more}, self.headers)

    def key(self, site):
        return lookup.owners(app.collect()[1])[site]['key']

    def test_listed_puts_the_company_on_the_removal_list_and_writes_nothing_to_it(self):
        self.assertEqual(self.say('anywho.com', 'listed')[0], 200)
        row = self.row(self.key('anywho.com'))
        self.assertEqual((row['status'], row['verdict_by'], row['step']['group']), ('exposed', 'person', 'listed'))
        self.assertEqual(engine.requests(), {})
        listed = self.ask('GET', '/api/lookup')[1]
        self.assertEqual({s['site']: s['state'] for s in listed['sites'] if s['site'] in SPOKEO},
                         {'spokeo.com': 'settled', 'thatsthem.com': 'settled', 'anywho.com': 'listed'})

    def test_not_listed_everywhere_clears_the_company(self):
        for site in SPOKEO:
            self.assertNotEqual(self.row(self.key(site))['status'], 'clear')
            self.say(site, 'clear')
        self.assertEqual(self.row(self.key('spokeo.com'))['status'], 'clear')
        self.assertEqual(engine.requests(), {})

    def test_could_not_tell_is_never_a_result(self):
        self.say('nuwber.com', 'unsure')
        self.assertEqual(self.row(self.key('nuwber.com'))['status'], 'new')
        self.assertEqual(store.events(1)[0]['kind'], 'note')

    def test_an_answer_can_be_taken_back(self):
        self.say('spokeo.com', 'listed')
        self.say('spokeo.com', 'unsure')
        self.assertEqual(self.row(self.key('spokeo.com'))['status'], 'new')
        self.say('nuwber.com', 'clear')
        self.say('nuwber.com', 'listed')
        self.assertEqual(self.row(self.key('nuwber.com'))['status'], 'exposed')

    def test_taking_back_an_answer_keeps_a_result_from_elsewhere(self):
        self.say('spokeo.com', 'listed')
        store.set_verdict(self.key('spokeo.com'), 'reappeared')
        self.say('spokeo.com', 'unsure')
        self.assertEqual(self.row(self.key('spokeo.com'))['status'], 'reappeared')

    def test_wrong_answers_sites_and_people_are_refused(self):
        self.assertEqual(self.say('spokeo.com', 'gone')[0], 400)
        self.assertEqual(self.say('evil.example', 'listed')[0], 404)
        self.assertEqual(self.say('spokeo.com', 'listed', person='someone-else')[0], 409)
        self.assertEqual(self.ask('POST', '/api/lookup', {'site': 'spokeo.com', 'answer': 'listed'}, {'Content-Type': 'application/json'})[0], 403)
        self.assertEqual(store.lookups(), {})

    def test_two_people_never_share_answers(self):
        self.say('spokeo.com', 'listed')
        self.person('Ben Okafor')
        self.assertEqual(store.lookups(), {})
        self.assertEqual(self.row(self.key('spokeo.com'))['status'], 'new')


class Reports(Web):
    def setUp(self):
        super().setUp()
        self.slug = self.person()
        self.headers = self.page_headers()

    def read(self, data=b'', text='', **more):
        return self.ask('POST', '/api/optery/read', {'file': base64.b64encode(data).decode(), 'text': text, 'person': self.slug, **more}, self.headers)

    def add(self, keys, **more):
        return self.ask('POST', '/api/optery/add', {'keys': keys, 'date': '2026-07-30', 'person': self.slug, **more}, self.headers)

    def test_reading_a_report_names_the_companies_and_saves_nothing(self):
        for packed in (True, False):
            code, found = self.read(make_pdf(REPORT, packed))
            self.assertEqual(code, 200, found)
            self.assertEqual([f['sites'] for f in found['found']], [['Spokeo'], ['InstantCheckmate'], ['CyberBackgroundChecks']])
            self.assertEqual((found['date'], found['names_you'], found['others']), ('2026-07-30', True, ['411Quest']))
            self.assertIn('Something Unknown', found['unknown'])      # never dropped without a word
            self.assertFalse([line for line in found['unknown'] if 'Page' in line or 'Terms' in line])
        self.assertFalse([e for e in store.extras().values() if e['verdict']])
        self.assertFalse(list(self.data.rglob('*.pdf')))

    def test_pasted_text_works_the_same(self):
        found = self.read(text='\n'.join(line for page in REPORT for line in page))[1]
        self.assertEqual(len(found['found']), 3)

    def test_only_the_ticked_companies_are_added(self):
        found = self.read(make_pdf(REPORT))[1]['found']
        self.assertEqual(self.add([found[0]['key']]), (200, {'added': 1}))
        first, second = self.row(found[0]['key']), self.row(found[1]['key'])
        self.assertEqual((first['status'], first['verdict_by'], first['step']['group']), ('exposed', 'optery', 'listed'))
        self.assertEqual(second['status'], 'new')
        self.assertIn('2026-07-30', store.events(1)[0]['message'])
        sites = {s['site']: s for s in self.ask('GET', '/api/lookup')[1]['sites']}
        self.assertEqual((sites['spokeo.com']['state'], sites['nuwber.com']['state']), ('settled', 'todo'))

    def test_what_you_saw_yourself_is_kept(self):
        key = next(r['key'] for r in app.collect()[1] if r['name'] == 'Nuwber Inc')
        store.set_verdict(key, 'clear')
        found = self.read(text='Optery Exposure Report\nNuwber')[1]['found']
        self.assertFalse(found[0]['can_add'])
        self.assertEqual(self.add([key])[1], {'added': 0})
        self.assertEqual(self.row(key)['status'], 'clear')

    def test_a_company_you_already_wrote_to_is_not_added_again(self):
        made = self.sent_letter()
        self.assertEqual(self.add([made['broker']])[1], {'added': 0})
        self.assertEqual(self.row(made['broker'])['status'], 'in_progress')

    def test_the_wrong_kind_of_file_is_explained(self):
        for data, text, said in ((b'hello', '', 'not a PDF'), (make_pdf([['Optery', 'Removals Report', 'Spokeo']]), '', 'Removals Report'),
                                 (make_pdf([['A bill', 'Spokeo']]), '', 'does not look like'), (make_pdf([[]]), '', 'No text'),
                                 (make_pdf(REPORT, title=b'9 0 obj << /Encrypt 8 0 R >> endobj\n'), '', 'protected'), (b'', ' ', 'Choose the report')):
            code, reply = self.read(data, text)
            self.assertEqual(code, 400)
            self.assertIn(said, reply['error'])

    def test_a_report_for_somebody_else_is_pointed_out(self):
        self.assertFalse(self.read(text='Optery Exposure Report\nBen Okafor\nSpokeo')[1]['names_you'])

    def test_a_name_must_match_exactly(self):
        found = self.read(text='Optery Exposure Report\nSpokeo is a people search site\nSpokeos\nPage 1')[1]
        self.assertEqual(found['found'], [])

    def test_wrong_requests_are_refused(self):
        self.assertEqual(self.add(['nope'])[0], 400)
        self.assertEqual(self.add([])[0], 400)
        self.assertEqual(self.add(['ca-1361'], date='<b>')[0], 400)
        self.assertEqual(self.add(['ca-1361'], person='other')[0], 409)
        self.assertEqual(self.read(text='x', person='other')[0], 409)
        self.assertEqual(self.ask('POST', '/api/optery/read', {'file': 'not base64!', 'person': self.slug}, self.headers)[0], 400)

    def test_saving_a_profile_no_longer_imports_somebodys_reports(self):
        reply = self.ask('POST', '/api/profile', {'name': 'Ann Miller', 'email': 'ann@example.com', 'city': 'Cleveland', 'region': 'Ohio', 'place': 'other'}, self.headers)[1]
        self.assertEqual(set(reply), {'profile'})


class PdfText(Case):
    def test_lines_come_from_top_to_bottom(self):
        self.assertEqual(pdf_text.lines(make_pdf([['One', 'Two'], ['Three (3)']])), ['One', 'Two', 'Three (3)'])

    def test_joined_letters_are_taken_apart(self):
        self.assertEqual(pdf_text.lines(make_pdf([['People\ufb01nders']])), ['Peoplefinders'])

    def test_a_damaged_file_never_breaks_the_app(self):
        good = make_pdf(REPORT)
        for cut in range(0, len(good), 37):
            for data in (good[:cut], good[:cut] + b'\0\xff<<[(' + good[cut + 6:]):
                try:
                    pdf_text.lines(data)
                except pdf_text.Unreadable:
                    pass

    def test_a_tiny_file_cannot_unpack_without_end(self):
        self.addCleanup(setattr, pdf_text, 'LIMIT_TOTAL', pdf_text.LIMIT_TOTAL)
        pdf_text.LIMIT_TOTAL = 1000
        with self.assertRaises(pdf_text.Unreadable):
            pdf_text.lines(make_pdf([['a' * 60] * 40]))

    def test_dates_are_read_in_the_usual_forms(self):
        for text, day in (('July 30, 2026', '2026-07-30'), ('Generated 07/30/2026', '2026-07-30'), ('2026-07-30', '2026-07-30'),
                          ('Jul 30, 2026', '2026-07-30'), ('Smarch 3, 2026', ''), ('02/31/2026', ''), ('no date', '')):
            self.assertEqual(optery_report._date(text), day)
