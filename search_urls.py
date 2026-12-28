"""Best-effort people-search URLs, keyed by brand domain.

These are templates only. Broker sites change their search URLs often and some
put Cloudflare in front of them, so the app never treats a template as truth:
the check is assisted and the person confirms what they see.
"""

import re
import urllib.parse


def _without_gaps(template, p):
    """Leave out the city or state that is not known, with its comma, dash or name. A search for ", Ohio" finds
    nothing, and nothing found can look like good news."""
    for part, value in (('{city}', p.get('city')), ('{state}', p.get('region'))):
        if (value or '').strip():
            continue
        template = re.sub(r'(%2C%20|-)' + part + '|' + part + r'(%2C%20|-)', '', template)      # beside the other one
        template = re.sub(r'(?<=[?&])\w+=' + part + '&?', '', template)                         # its own field
        template = template.replace('/' + part, '/')                                            # the last part of a path
    return template.rstrip('?&')


def _fill(template, p):
    template = _without_gaps(template, p)
    first = (p.get('name') or '').split()[0] if p.get('name') else ''
    parts = (p.get('name') or '').split()
    last = parts[-1] if len(parts) > 1 else ''
    values = {
        'name': urllib.parse.quote_plus(p.get('name') or ''),
        'first': urllib.parse.quote_plus(first),
        'last': urllib.parse.quote_plus(last),
        'name_dash': urllib.parse.quote(((p.get('name') or '').strip().replace(' ', '-')).lower()),
        'city': urllib.parse.quote_plus(p.get('city') or ''),
        'state': urllib.parse.quote_plus(p.get('region') or ''),
    }
    return template.format(**values)


SEARCH_URLS = {
    'truepeoplesearch.com': {'template': 'https://www.truepeoplesearch.com/results?name={name}&citystatezip={city}%2C%20{state}', 'note': 'Cloudflare may block automated checks; open in your browser'},
    'fastpeoplesearch.com': {'template': 'https://www.fastpeoplesearch.com/results?name={name}&citystatezip={city}%2C%20{state}', 'note': ''},
    'whitepages.com': {'template': 'https://www.whitepages.com/name/{name_dash}/{city}-{state}', 'note': ''},
    'spokeo.com': {'template': 'https://www.spokeo.com/search/people?q={name}&location={city}%2C%20{state}', 'note': ''},
    'beenverified.com': {'template': 'https://www.beenverified.com/people/{name_dash}/', 'note': ''},
    'peoplefinders.com': {'template': 'https://www.peoplefinders.com/search/people?firstName={first}&lastName={last}&city={city}&state={state}', 'note': ''},
    'thatsthem.com': {'template': 'https://thatsthem.com/name/{name_dash}/{city}-{state}', 'note': ''},
    'anywho.com': {'template': 'https://www.anywho.com/people/search?first={first}&last={last}&city={city}&state={state}', 'note': ''},
    'cyberbackgroundchecks.com': {'template': 'https://www.cyberbackgroundchecks.com/people/{name_dash}/{city}-{state}', 'note': ''},
    'usphonebook.com': {'template': 'https://www.usphonebook.com/{name_dash}/{city}%2C%20{state}', 'note': ''},
    'searchpeoplefree.com': {'template': 'https://www.searchpeoplefree.com/find/{name_dash}/{city}-{state}', 'note': ''},
    'fastbackgroundcheck.com': {'template': 'https://www.fastbackgroundcheck.com/people/{name_dash}/{city}-{state}', 'note': ''},
    'advancedbackgroundchecks.com': {'template': 'https://www.advancedbackgroundchecks.com/people/{name_dash}/{city}-{state}', 'note': ''},
    'unmask.com': {'template': 'https://unmask.com/{name_dash}/', 'note': ''},
    'nuwber.com': {'template': 'https://nuwber.com/search?name={name}&city={city}&state={state}', 'note': ''},
    'mylife.com': {'template': 'https://www.mylife.com/search?q={name}', 'note': ''},
    'instantcheckmate.com': {'template': 'https://www.instantcheckmate.com/search?firstName={first}&lastName={last}&city={city}&state={state}', 'note': ''},
    'truthfinder.com': {'template': 'https://www.truthfinder.com/search?firstName={first}&lastName={last}&city={city}&state={state}', 'note': ''},
    'intelius.com': {'template': 'https://www.intelius.com/people-search/{name_dash}/{city}-{state}', 'note': ''},
    'peoplelooker.com': {'template': 'https://www.peoplelooker.com/find/{name_dash}/{city}-{state}', 'note': ''},
    'neighborwho.com': {'template': 'https://www.neighborwho.com/address/{name_dash}/{city}-{state}', 'note': ''},
    'ownerly.com': {'template': 'https://www.ownerly.com/people/{name_dash}/{city}-{state}', 'note': ''},
    'peoplesmart.com': {'template': 'https://www.peoplesmart.com/people-search/{name_dash}/{city}-{state}', 'note': ''},
    'truthviewer.com': {'template': 'https://www.truthviewer.com/search?name={name}&city={city}&state={state}', 'note': ''},
    'publicrecords.us': {'template': 'https://www.publicrecords.us/search?name={name}&city={city}&state={state}', 'note': ''},
}


def template_for(broker):
    """Match a broker's website field (may list several domains) to a template."""
    site = (broker.get('website') or '').lower()
    for domain, spec in SEARCH_URLS.items():
        if domain in site:
            return domain, spec
    return None, None


def build_search_url(profile, broker):
    domain, spec = template_for(broker)
    if not spec:
        return None
    return _fill(spec['template'], profile or {})


def url_for(profile, domain):
    """The search page of one site. A broker can run several."""
    return _fill(SEARCH_URLS[domain]['template'], profile or {})
