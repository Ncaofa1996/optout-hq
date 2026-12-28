"""Look yourself up: which sites have a listing, before any request goes out.

The person opens each search page in their own browser and says what they saw. Nothing
here opens a page or decides anything. Answers are kept per site, because one company can
run several sites: one listing is enough to put the company on the removal list, but it is
clear only when every one of its sites is."""

import search_urls
import steps

ANSWERS = ('listed', 'clear', 'unsure')
NAMES = {
    'truepeoplesearch.com': 'TruePeopleSearch', 'fastpeoplesearch.com': 'FastPeopleSearch', 'whitepages.com': 'Whitepages',
    'spokeo.com': 'Spokeo', 'beenverified.com': 'BeenVerified', 'peoplefinders.com': 'PeopleFinders', 'thatsthem.com': "That's Them",
    'anywho.com': 'AnyWho', 'cyberbackgroundchecks.com': 'CyberBackgroundChecks', 'usphonebook.com': 'USPhoneBook',
    'searchpeoplefree.com': 'SearchPeopleFree', 'fastbackgroundcheck.com': 'FastBackgroundCheck',
    'advancedbackgroundchecks.com': 'AdvancedBackgroundChecks', 'unmask.com': 'Unmask', 'nuwber.com': 'Nuwber', 'mylife.com': 'MyLife',
    'instantcheckmate.com': 'Instant Checkmate', 'truthfinder.com': 'TruthFinder', 'intelius.com': 'Intelius',
    'peoplelooker.com': 'PeopleLooker', 'neighborwho.com': 'NeighborWho', 'ownerly.com': 'Ownerly', 'peoplesmart.com': 'PeopleSmart',
    'truthviewer.com': 'TruthViewer', 'publicrecords.us': 'PublicRecords.us',
}
HINTS = {'name_seen': 'The scan saw your last name here.', 'name_not_seen': 'The scan did not see your last name here.',
         'blocked': 'This site turned the scan away, so it needs your own browser.'}


def owners(rows):
    """{site: the broker row that runs it}, for every site with a search page."""
    found = {}
    for row in rows:
        listed = (row.get('website') or '').lower()
        for site in search_urls.SEARCH_URLS:
            if site in listed:
                found.setdefault(site, row)
    return found


def verdict(sites, answers):
    """What the answers say about one company: 'found', 'clear', or None while it is open."""
    said = [(answers.get(site) or {}).get('answer') for site in sites]
    if 'listed' in said:
        return 'found'
    return 'clear' if said and all(one == 'clear' for one in said) else None


def _settled(row):
    """Why nobody needs to look at this company's sites now, or ''."""
    if row['status'] == 'skipped':
        return 'You skipped this company.'
    if row['status'] in ('new', 'review') or row['verdict_by'] == 'assistant':
        return ''
    if row['ref']:
        return 'You have already written to this company.'
    if row['verdict'] in ('found', 'reappeared'):
        return 'Found by Optery. It is on your removal list.' if row['verdict_by'] == 'optery' else 'Its company is already on your removal list.'
    return 'An Optery report says this company removed you.' if row['verdict_by'] == 'optery' else 'You already checked this company.'


def checklist(profile, rows, answers):
    """Every site, with what is still to do first. Sites that turned the scan away lead."""
    sites = []
    for site, row in owners(rows).items():
        answer = answers.get(site) or {}
        said, why = answer.get('answer') or '', _settled(row)
        scanned = row['suggestion'] if row['search_url'] and search_urls.template_for(row)[0] == site else None
        sites.append({'site': site, 'name': NAMES.get(site, site), 'url': steps.web_address(search_urls.url_for(profile, site)),
                      'broker': row['key'], 'company': row['name'], 'answer': said, 'at': answer.get('at') or 0,
                      'state': said if said in ('listed', 'clear') else ('settled' if why else said or 'todo'),
                      'why': why, 'hint': HINTS.get(scanned, ''), 'blocked': scanned == 'blocked'})
    sites.sort(key=lambda s: not s['blocked'])
    count = lambda *states: sum(s['state'] in states for s in sites)
    return {'sites': sites, 'total': len(sites), 'left': count('todo'), 'unsure': count('unsure'), 'done': count('listed', 'clear', 'settled'),
            'listed': len({r['key'] for r in rows if r['step']['group'] == 'listed'}),
            'city': bool(((profile or {}).get('city') or '').strip())}
