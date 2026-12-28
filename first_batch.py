"""The first 15 sites: where to ask, what to expect, and when somebody last looked.

`seen` is what the project saw when it opened the page on that date, with no name
entered and nothing submitted. It is not a result for you: only your own check counts
in the app. Sources: the master plan, and the pages themselves."""

import time

DAY = 86400
STALE_DAYS = 120         # routes break often, so a check is due again after about four months
RESULTS = {'works': 'The page works', 'submitted': 'Request submitted', 'refuses': 'Refuses my state', 'broken': 'Page is broken'}

SEEN = '2026-12-28'
OPENED, UNREAD, REFUSES = 'opened', 'unread', 'refuses'
TURNED_AWAY = 'The site turned the project\'s test browser away. Your own browser may do better.'
CANNOT = 'The project\'s test browser cannot open this site. Your own browser can.'

SITES = [
    {'id': 'peopleconnect', 'name': 'PeopleConnect', 'covers': 'Intelius, TruthFinder, Instant Checkmate, US Search',
     'brokers': ['ca-1242', 'ca-1241', 'ca-1243'], 'url': 'https://suppression.peopleconnect.us/login',
     'expect': 'Enter an email address, then follow the link they send. It hides your report when somebody searches your name. It does not delete your data.',
     'seen': OPENED, 'saw': 'The page opened and asked for an email address.'},
    {'id': 'spokeo', 'name': 'Spokeo', 'covers': '', 'brokers': ['ca-1361'], 'url': 'https://www.spokeo.com/optout',
     'expect': 'Paste the address of your listing. Expect a CAPTCHA and an emailed link, once for each listing.', 'seen': UNREAD, 'saw': TURNED_AWAY},
    {'id': 'thatsthem', 'name': 'ThatsThem', 'covers': '', 'brokers': [], 'url': 'https://thatsthem.com/optout',
     'expect': 'The form requires your street address, phone and email. Give only what your listing already shows. Check it even after Spokeo.',
     'seen': OPENED, 'saw': 'The form opened and lists every state. It says requests take about 72 hours.'},
    {'id': 'whitepages', 'name': 'Whitepages', 'covers': '', 'brokers': ['ca-1170'], 'url': 'https://www.whitepages.com/suppression-requests',
     'expect': 'Expect an automated call to your phone, once for each listing.', 'seen': UNREAD, 'saw': CANNOT},
    {'id': 'beenverified', 'name': 'BeenVerified', 'covers': 'PeopleLooker, NeighborWho, Ownerly, NumberGuru, Bumper', 'brokers': ['ca-1322'],
     'url': 'https://www.beenverified.com/svc/optout/search/comprehensive_optouts', 'expect': 'One company with several sites. Check each site afterwards.',
     'seen': UNREAD, 'saw': CANNOT},
    {'id': 'mylife', 'name': 'MyLife', 'covers': '', 'brokers': ['ca-1387'], 'url': 'https://www.mylife.com/privacyrequest',
     'expect': 'The form requires your birth year, ZIP code, an email check and a CAPTCHA. For states without a privacy law, they say they accept requests at their own discretion.',
     'seen': OPENED, 'saw': 'The form opened and lists every state.'},
    {'id': 'checkpeople', 'name': 'CheckPeople', 'covers': 'FreePeopleSearch, Information.com, PublicRecord.com and Unmask each need their own request',
     'brokers': ['ca-1532', 'ca-1535', 'ca-1533', 'ca-1545', 'ca-1534'], 'url': 'https://checkpeople.com/opt-out',
     'expect': 'Enter an email address, then follow the link they send. A guide reported this form broken in October 2026. If it fails, send the letter instead.',
     'seen': OPENED, 'saw': 'The first page opened. Whether the emailed link works is not known.'},
    {'id': 'ohioresident', 'name': 'Ohio Resident Database', 'covers': '', 'brokers': ['more-ohio-resident-database'],
     'url': 'https://www.ohioresidentdatabase.com/opt-out', 'expect': 'You need the address of your listing.', 'seen': UNREAD, 'saw': TURNED_AWAY},
    {'id': 'infotracer', 'name': 'InfoTracer', 'covers': '', 'brokers': ['ca-1020'], 'url': 'https://infotracer.com/optout/', 'expect': 'Nobody has tried this one yet.',
     'seen': UNREAD, 'saw': TURNED_AWAY},
    {'id': 'veripages', 'name': 'Veripages', 'covers': '', 'brokers': [], 'url': 'https://veripages.com/inner/control-privacy',
     'expect': 'Press "Start removal process", then confirm by email. Online they remove one record. For more, write to the support address on the page.',
     'seen': OPENED, 'saw': 'The first page opened. The form behind it turned the test browser away.'},
    {'id': 'spyfly', 'name': 'SpyFly', 'covers': '', 'brokers': ['ca-1543'], 'url': 'https://www.spyfly.com/help-center/privacy-requests',
     'expect': 'Use the form, or send the letter.', 'seen': UNREAD, 'saw': TURNED_AWAY},
    {'id': 'nuwber', 'name': 'Nuwber', 'covers': '', 'brokers': ['ca-1042'], 'url': 'https://nuwber.com/removal/link',
     'expect': 'Paste the address of your listing, or send the letter.', 'seen': UNREAD, 'saw': TURNED_AWAY},
    {'id': 'openpeoplesearch', 'name': 'OpenPeopleSearch', 'covers': '', 'brokers': ['more-openpeoplesearch'], 'url': 'https://openpeoplesearch.com/Consumer',
     'expect': 'Choose your state first. They confirm the opt-out, not a deletion.', 'seen': OPENED, 'saw': 'The page opened. It says it accepts every state, and lists Ohio.'},
    {'id': 'gladiknow', 'name': 'GladIKnow', 'covers': '', 'brokers': ['more-gladiknow'], 'url': 'https://gladiknow.com/opt-out',
     'expect': 'You must choose a state, and only some are offered. Never choose a state you do not live in.',
     'states': 'CA CO CT DE IN IA KY MD MN MT NE NH NJ OR RI TN TX UT VA', 'seen': OPENED, 'saw': 'The form opened, and it offers only 19 states.'},
    {'id': 'acxiom', 'name': 'Acxiom', 'covers': '', 'brokers': ['ca-1175'], 'url': 'https://www.acxiom.com/optout/',
     'expect': 'Choose addresses, phones and emails, then answer the email they send. This is marketing data, so there is no public listing to check.',
     'seen': OPENED, 'saw': 'The form opened. It says it accepts requests nationwide.'},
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
            return f"{site['name']}'s form did not offer {region} on {SEEN}. Never choose a state you do not live in."
    if key in REPORTED and no_law:
        return f'{REPORTED[key]}: reported to turn away people in states without a privacy law, such as {region}. Try once, with your real state.'
    return ''


def is_due(check, now=None):
    return not check or (now or time.time()) - check['at'] > STALE_DAYS * DAY


def checklist(profile, rows, checks, now=None):
    """The 15 sites for this person, with their own checks. The number done leaves out checks that are too old."""
    by_key = {row['key']: row for row in rows}
    sites = []
    for number, site in enumerate(SITES, 1):
        check = checks.get(site['id'])
        sites.append({
            **{field: site[field] for field in ('id', 'name', 'covers', 'url', 'expect', 'seen', 'saw')},
            'number': number, 'left_out': leaves_out(site, profile), 'due': is_due(check, now),
            'result': check['result'] if check else '', 'label': RESULTS[check['result']] if check else '',
            'at': check['at'] if check else 0, 'note': (check or {}).get('note') or '',
            'brokers': [{'key': key, 'name': by_key[key]['name'], 'status': by_key[key]['status'], 'status_label': by_key[key]['status_label']}
                        for key in site['brokers'] if key in by_key]})
    return {'sites': sites, 'total': len(sites), 'done': sum(not site['due'] for site in sites), 'seen_on': SEEN, 'stale_days': STALE_DAYS,
            'region': (profile or {}).get('region') or ''}
