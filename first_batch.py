"""The first 15 sites: where to ask, what to expect, and what somebody found there.

Two records are kept apart. `test` is what the project saw when it opened the page once,
with nothing entered. The person's own check is stored with their data, and only that
counts. The full test record is docs/first-15-test.md."""

import time

DAY = 86400
STALE_DAYS = 120         # routes break often, so a check is due again after about four months
REPLY_DAYS = 14          # after this long without news, look again. It does not mean that the request failed
NOTE_LIMIT = 500

# What a person can record. Each is one fact, and none of them says that a listing is gone.
RESULTS = {
    'works': 'Page and form are accessible, nothing submitted',
    'submitted': 'Submitted, waiting for confirmation',
    'unclear': 'Submitted, not clear if they received it',
    'confirmed': 'They confirmed the request',
    'refuses': 'My state is not accepted',
    'broken': 'Page or form is unavailable',
}

ASKED = ('submitted', 'unclear', 'confirmed')      # a request is out, whatever became of it

# How far the project's test got. No form was filled in, so none is proven to work.
REACHED = {
    'form': 'The form was visible. It was not filled in.',
    'first': 'Only the first step was visible. The steps after it were not tested.',
    'left_out': 'The form was visible, but it leaves out some states.',
    'refused': 'The site turned the test browser away. Your own browser may work.',
    'not_opened': 'The test browser is not able to open this site. Your own browser may work.',
}
TESTED = '2026-12-28'
RECORD = 'docs/first-15-test.md'
RECORD_LINK = 'https://github.com/Ncaofa1996/optout-hq/blob/main/' + RECORD

SITES = [
    {'id': 'peopleconnect', 'name': 'PeopleConnect', 'covers': 'Intelius, TruthFinder, Instant Checkmate, US Search',
     'brokers': ['ca-1242', 'ca-1241', 'ca-1243'], 'url': 'https://suppression.peopleconnect.us/login',
     'asks': 'Email address', 'expect': 'Enter an email address, then follow the link they send. It hides your report when somebody searches your name. It does not delete your data.',
     'reached': 'first', 'saw': 'It asked for an email address.'},
    {'id': 'spokeo', 'name': 'Spokeo', 'covers': '', 'brokers': ['ca-1361'], 'url': 'https://www.spokeo.com/optout',
     'asks': 'The link to your listing, and an email address', 'expect': 'Paste the link to your listing. Expect a CAPTCHA and an emailed link, once for each listing.', 'reached': 'refused', 'saw': 'Access denied (HTTP 403).'},
    {'id': 'thatsthem', 'name': 'ThatsThem', 'covers': '', 'brokers': [], 'url': 'https://thatsthem.com/optout',
     'asks': 'Name, street address, phone and email address', 'expect': 'The form requires your street address, phone and email. Give only what your listing already shows. Check it even after Spokeo.',
     'reached': 'form', 'saw': 'It lists every state, and says requests take about 72 hours.'},
    {'id': 'whitepages', 'name': 'Whitepages', 'covers': '', 'brokers': ['ca-1170'], 'url': 'https://www.whitepages.com/suppression-requests',
     'asks': 'The link to your listing, and an automated call to your phone', 'expect': 'Expect an automated call to your phone, once for each listing.', 'reached': 'not_opened', 'saw': ''},
    {'id': 'beenverified', 'name': 'BeenVerified', 'covers': 'PeopleLooker, NeighborWho, Ownerly, NumberGuru, Bumper', 'brokers': ['ca-1322'],
     'url': 'https://www.beenverified.com/svc/optout/search/comprehensive_optouts', 'asks': 'Not known yet', 'expect': 'One company with several sites. Check each site afterwards.',
     'reached': 'not_opened', 'saw': ''},
    {'id': 'mylife', 'name': 'MyLife', 'covers': '', 'brokers': ['ca-1387'], 'url': 'https://www.mylife.com/privacyrequest',
     'asks': 'Name, city, ZIP code, birth year and email address', 'expect': 'The form requires your birth year, ZIP code, an email check and a CAPTCHA. For states without a privacy law, they say they accept requests at their own discretion.',
     'reached': 'form', 'saw': 'It lists every state.'},
    {'id': 'checkpeople', 'name': 'CheckPeople', 'covers': 'FreePeopleSearch, Information.com, PublicRecord.com and Unmask each need their own request',
     'brokers': ['ca-1532', 'ca-1535', 'ca-1533', 'ca-1545', 'ca-1534'], 'url': 'https://checkpeople.com/opt-out',
     'asks': 'Email address', 'expect': 'Enter an email address, then follow the link they send. A guide reported this form broken in October 2026. If it fails, send the letter instead.',
     'reached': 'first', 'saw': 'It asked for an email address. Whether the emailed link works is not known.'},
    {'id': 'ohioresident', 'name': 'Ohio Resident Database', 'covers': '', 'brokers': ['more-ohio-resident-database'],
     'url': 'https://www.ohioresidentdatabase.com/opt-out', 'asks': 'The link to your listing', 'expect': 'You need the link to your listing.', 'reached': 'refused', 'saw': 'A security check did not let the test browser through.'},
    {'id': 'infotracer', 'name': 'InfoTracer', 'covers': '', 'brokers': ['ca-1020'], 'url': 'https://infotracer.com/optout/', 'asks': 'Not known yet', 'expect': 'Nobody has tried this one yet.',
     'reached': 'refused', 'saw': 'It answered that the page was requested too many times.'},
    {'id': 'veripages', 'name': 'Veripages', 'covers': '', 'brokers': [], 'url': 'https://veripages.com/inner/control-privacy',
     'asks': 'Email address, and a check that it is you', 'expect': 'Press "Start removal process", then confirm by email. Online they remove one record. For more, write to the support address on the page.',
     'reached': 'first', 'saw': 'The form behind the first page turned the test browser away.'},
    {'id': 'spyfly', 'name': 'SpyFly', 'covers': '', 'brokers': ['ca-1543'], 'url': 'https://www.spyfly.com/help-center/privacy-requests',
     'asks': 'Not known yet', 'expect': 'Use the form, or send the letter.', 'reached': 'refused', 'saw': 'A security check did not let the test browser through.'},
    {'id': 'nuwber', 'name': 'Nuwber', 'covers': '', 'brokers': ['ca-1042'], 'url': 'https://nuwber.com/removal/link',
     'asks': 'The link to your listing, and an email address', 'expect': 'Paste the link to your listing, or send the letter.', 'reached': 'refused', 'saw': 'It answered "you have been blocked".'},
    {'id': 'openpeoplesearch', 'name': 'OpenPeopleSearch', 'covers': '', 'brokers': ['more-openpeoplesearch'], 'url': 'https://openpeoplesearch.com/Consumer',
     'asks': 'Your state first. The rest is not known yet', 'expect': 'Choose your state first. They confirm the opt-out, not a deletion.', 'reached': 'first', 'saw': 'It says it accepts every state, and its list includes Ohio.'},
    {'id': 'gladiknow', 'name': 'GladIKnow', 'covers': '', 'brokers': ['more-gladiknow'], 'url': 'https://gladiknow.com/opt-out',
     'asks': 'Name, city and state', 'expect': 'You must choose a state, and only some are offered. Never choose a state you do not live in.',
     'states': 'CA CO CT DE IN IA KY MD MN MT NE NH NJ OR RI TN TX UT VA', 'reached': 'left_out', 'saw': 'It offers 19 states. Ohio is not one of them.'},
    {'id': 'acxiom', 'name': 'Acxiom', 'covers': '', 'brokers': ['ca-1175'], 'url': 'https://www.acxiom.com/optout/',
     'asks': 'Name, and the addresses, phones or emails to opt out', 'expect': 'Choose addresses, phones and emails, then answer the email they send. This is marketing data, so there is no public listing to check.',
     'reached': 'form', 'saw': 'It says it accepts requests nationwide.'},
]
BY_ID = {site['id']: site for site in SITES}

# EasyOptOuts reports that these turn away people in states without a privacy law (easyoptouts.com/sites, read 27 December 2026)
REPORTED = {'ca-1366': 'FastPeopleSearch, USPhoneBook and Advanced Background Checks', 'ca-1346': 'TruePeopleSearch', 'ca-1347': 'FamilyTreeNow',
            'ca-1180': 'PeopleFinders', 'ca-1393': 'Spy Dialer'}

NAMES = ('AL Alabama;AK Alaska;AZ Arizona;AR Arkansas;CA California;CO Colorado;CT Connecticut;DE Delaware;DC District of Columbia;FL Florida;GA Georgia;'
         'HI Hawaii;ID Idaho;IL Illinois;IN Indiana;IA Iowa;KS Kansas;KY Kentucky;LA Louisiana;ME Maine;MD Maryland;MA Massachusetts;MI Michigan;MN Minnesota;'
         'MS Mississippi;MO Missouri;MT Montana;NE Nebraska;NV Nevada;NH New Hampshire;NJ New Jersey;NM New Mexico;NY New York;NC North Carolina;ND North Dakota;'
         'OH Ohio;OK Oklahoma;OR Oregon;PA Pennsylvania;RI Rhode Island;SC South Carolina;SD South Dakota;TN Tennessee;TX Texas;UT Utah;VT Vermont;VA Virginia;'
         'WA Washington;WV West Virginia;WI Wisconsin;WY Wyoming')
CODES = {name.lower(): code for code, name in (item.split(' ', 1) for item in NAMES.split(';'))}


def state_code(region):
    text = (region or '').strip()
    return text.upper() if text.upper() in CODES.values() else CODES.get(text.lower(), '')


def leaves_out(site, profile):
    """True when the site's own list of states does not have the person's state."""
    code = state_code((profile or {}).get('region'))
    return bool(site.get('states') and code and code not in site['states'].split())


def warning(key, profile):
    """What to know before asking this broker, or ''."""
    region, place = (profile or {}).get('region') or 'your state', (profile or {}).get('place')
    no_law = place == 'us_other' or place == 'other' and state_code(region)      # a US state the engine has no law for
    for site in SITES:
        if key in site['brokers'] and leaves_out(site, profile):
            return f"{site['name']}'s form did not offer {region} on {TESTED}. Never choose a state you do not live in."
    if key in REPORTED and no_law:
        return f'{REPORTED[key]}: reported to turn away people in states without a privacy law, such as {region}. Try once, with your real state.'
    return ''


def is_due(check, now=None):
    """True when the person has to look: never checked, or too long ago."""
    return not check or not check['result'] or (now or time.time()) - check['at'] > STALE_DAYS * DAY


def is_late(check, now=None):
    """True when there has been no news of a request for a while."""
    return bool(check) and check['result'] in ('submitted', 'unclear') and (now or time.time()) - check['at'] > REPLY_DAYS * DAY


def may_record(check, result, again=False):
    """Why this result does not fit, or ''. News of a request needs a request, and a second
    request gives the site your details again, so it is never recorded by accident."""
    asked = bool(check) and check['result'] in ASKED
    if not isinstance(result, str) or result and result not in RESULTS:
        return 'unknown result'
    if result in ('unclear', 'confirmed') and not asked:
        return 'Record first that you submitted the request.'
    if result == 'submitted' and asked and not again:
        return 'You already recorded a request to this site.'
    return ''


def checklist(profile, rows, checks, now=None):
    """The 15 sites for this person, with their own checks. A check that is too old is not counted."""
    by_key = {row['key']: row for row in rows}
    tested = time.mktime(time.strptime(TESTED, '%Y-%m-%d'))
    old_test = (now or time.time()) - tested > STALE_DAYS * DAY
    sites = []
    for number, site in enumerate(SITES, 1):
        check = checks.get(site['id'])
        result = check['result'] if check else ''
        sites.append({
            **{field: site[field] for field in ('id', 'name', 'covers', 'url', 'asks', 'expect')},
            'number': number, 'left_out': leaves_out(site, profile), 'due': is_due(check, now), 'late': is_late(check, now),
            'result': result, 'label': RESULTS.get(result, ''), 'at': check['at'] if result else 0,
            'submitted_at': (check or {}).get('submitted_at') or 0, 'note': (check or {}).get('note') or '',
            'test': {'date': TESTED, 'url': site['url'], 'category': site['reached'], 'reached': REACHED[site['reached']], 'saw': site['saw'],
                     'record': f"{RECORD_LINK}#{site['id']}", 'old': old_test},
            'brokers': [{'key': key, 'name': by_key[key]['name'], 'status': by_key[key]['status'], 'status_label': by_key[key]['status_label']}
                        for key in site['brokers'] if key in by_key]})
    count = lambda *results: sum(site['result'] in results for site in sites)
    return {'sites': sites, 'total': len(sites), 'checked': sum(not site['due'] for site in sites), 'waiting': count('submitted'), 'unclear': count('unclear'),
            'confirmed': count('confirmed'), 'late': sum(site['late'] for site in sites), 'stale_days': STALE_DAYS, 'reply_days': REPLY_DAYS,
            'note_limit': NOTE_LIMIT, 'region': (profile or {}).get('region') or ''}
