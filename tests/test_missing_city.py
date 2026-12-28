"""A profile with gaps: found by running an invented Ohio resident with no city through the app."""

import re

import app
import engine
import people
import search_urls
import steps
import store
from tests.base import Web


def address(domain, **profile):
    return search_urls.build_search_url({'name': 'Barbara Simms', **profile}, {'website': domain})


class SearchAddresses(Web):
    def test_every_address_is_a_working_link(self):
        for domain in search_urls.SEARCH_URLS:
            for profile in ({'city': 'Cuyahoga Falls', 'region': 'Ohio'}, {'city': '', 'region': 'Ohio'}, {'city': 'Akron', 'region': ''}, {}):
                with self.subTest(domain=domain, profile=profile):
                    url = address(domain, **profile)
                    self.assertEqual(steps.web_address(url), url)

    def test_a_missing_part_leaves_no_gap(self):
        gap = re.compile(r'=(&|$)|=%2C|/%2C|/-|-$|%2C%20$|,')
        for domain in search_urls.SEARCH_URLS:
            for profile in ({'region': 'Ohio'}, {'city': 'Akron'}, {}):
                with self.subTest(domain=domain, profile=profile):
                    self.assertIsNone(gap.search(address(domain, **profile)), address(domain, **profile))

    def test_a_full_profile_keeps_both_parts(self):
        self.assertEqual(address('truepeoplesearch.com', city='Akron', region='Ohio'),
                         'https://www.truepeoplesearch.com/results?name=Barbara+Simms&citystatezip=Akron%2C%20Ohio')
        self.assertTrue(address('whitepages.com', city='Akron', region='Ohio').endswith('/Akron-Ohio'))


class ScanningNeedsACity(Web):
    def person_without_city(self):
        people.add('Barbara Simms', 'barbara@example.com', '', 'Ohio', 'United States', 'other')
        engine.set_profile('Barbara Simms', 'barbara@example.com', '', 'Ohio', 'United States', 'other')

    def test_no_scan_and_a_clear_reason(self):
        self.person_without_city()
        status, answer = self.ask('POST', '/api/scan/run', {'limit': 2}, self.page_headers())
        self.assertEqual((status, answer['started'], answer.get('needs')), (200, False, 'city'))
        self.assertIn('city', answer['message'])
        self.assertIsNone(store.last_scan())
        work = next(w for w in app.overview()['upcoming']['work'] if w['key'] == 'scan')
        self.assertEqual((work['key'], work['act'], work['button']), ('scan', 'add-city', 'Add your city'))

    def test_letters_still_work_without_a_city(self):
        self.person_without_city()
        engine.give_consent()
        self.assertEqual(len(engine.draft_letters(1, 'people-search')), 1)

    def test_with_a_city_the_scan_runs(self):
        self.person()
        self.assertIn('run-scan', [w['act'] for w in app.overview()['upcoming']['work']])
        self.assertEqual(len(self.scan(1)), 1)
