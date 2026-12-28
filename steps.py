"""What to do next. One place decides it, for the dashboard and the broker panel.

`next_step` gives one broker one step, or says why there is nothing to do.
The dashboard answers three questions: `attention` is what needs the person now,
`upcoming` is what comes next, and what was completed comes from the history.
Nothing here reads files, changes anything or contacts anyone."""

import re
import time
import urllib.parse

# In the order they are shown. The reasons are in docs/design/next-actions-dashboard.md
GROUPS = [
    ('followup', 'Send the follow-ups that are written', 'A reminder or an answer is ready. The broker has not seen it until you send it.'),
    ('overdue', 'Remind brokers that missed their deadline', 'This writes a reminder for each one. Nothing is sent until you send it.'),
    ('ready', 'Send the letters and forms that are ready', 'They are written. Read each one, send it yourself, then say so here.'),
    ('listed', 'Deal with listings that are still up', 'Somebody can find you on these sites today.'),
    ('review', 'Look at what the scan noticed', 'A namesake or a dead page can look like an answer, so only you decide.'),
    ('check', 'Check removals the brokers claim', 'They say you are gone. It counts as verified when you have looked.'),
    ('stuck', 'Unblock requests that hit a wall', 'These will not move without you: a refusal, a dead address, an ID demand or silence after a reminder.'),
]
WORK = [
    ('lookup', 'Look yourself up', ''),
    ('first', 'Check the first 15 sites', ''),
    ('scan', 'Look for yourself on a few sites', 'The scan opens up to 10 people-search pages with your name and city, and saves a picture of each.'),
    ('batch', 'Write the next letters', 'Up to 5 letters to people-search companies. You read and send each one yourself.'),
]
PUBLIC = ('people-search', 'public-records')     # the kinds of broker with a listing anyone can look up
SHOWN = 4
BATCH = 5


# a public name: at least two parts, plain letters, digits and hyphens, ending in letters (or an encoded "xn--" ending)
HOST = re.compile(r'(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:[a-z]{2,}|xn--[a-z0-9-]*[a-z0-9])')


def web_address(text):
    """The first address in a broker's field when it is an ordinary public web page, or ''.
    You may type your details on that page, so it is always https, and a name that hides
    the real site (https://broker.com@other.site) is no address at all."""
    url = (text or '').split(';')[0].strip()
    if re.search(r'[\s\\\x00-\x1f]', url):
        return ''
    if '://' not in url:
        url = 'https://' + url
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        return ''
    host = parts.hostname or ''
    usual = {'http': 80, 'https': 443}
    if parts.scheme not in usual or '@' in parts.netloc or port not in (None, usual[parts.scheme]) or not HOST.fullmatch(host):
        return ''
    return urllib.parse.urlunsplit(('https', host, parts.path, parts.query, parts.fragment))


def day(stamp):
    moment = time.localtime(stamp)
    return time.strftime('%b ', moment) + str(moment.tm_mday)


def _step(group, act, button, say, url=''):
    return {'group': group, 'act': act, 'button': button, 'say': say, 'url': url}


def _page(group, row, say):
    """Their own page is the only way on. Without one, the person reads the record."""
    url = web_address(row['rights_url']) or web_address(row['website'])
    return _step(group, 'page' if url else '', 'Open their privacy page' if url else 'See the details', say, url)


def _look(group, row, say):
    if row['search_url']:
        return _step(group, 'look', 'Open the search page', say, web_address(row['search_url']))
    url = web_address(row['website'])
    return _step(group, 'look', 'Open their site' if url else 'Record what you saw', say, url)


def _start(group, row, consent, say):
    if not row['email'] and not web_address(row['rights_url']):
        return _page(group, row, say)
    if not consent:
        return _step(group, 'consent', 'Read the sharing notice', say + ' Before the first request, read what a request shares.')
    return _step(group, 'start', 'Write the letter' if row['email'] else 'Write the form sheet', say)


def next_step(row, consent=True, letter=None):
    """The one next step for a broker. `group` is None when nothing is needed from the person.
    `letter` is a follow-up that is written and waiting to go."""
    status, by = row['status'], row['verdict_by']
    if status == 'skipped':
        return _step(None, '', '', 'You skipped this broker.')
    if letter:
        what = 'A reminder' if letter['label'] == 'reminder' else 'An answer to them'
        return {**_step('followup', 'compose', 'Read and send', what + ' is written and waiting for you to send it.'), 'letter': letter}
    if status in ('reappeared', 'exposed') and by == 'assistant':
        return _look('listed', row, 'An assistant reported a listing. Look for yourself before you act.')
    if status in ('reappeared', 'still_listed') and row['ref']:
        return _page('listed', row, 'You are listed again after a request. The app cannot write a second first letter yet, so use their own opt-out page.')
    if status in ('reappeared', 'exposed'):
        return _start('listed', row, consent, 'An Optery report listed you here.' if by == 'optery' else 'You found a listing here and have not asked them to remove it.')
    if status == 'draft':
        return _step('ready', 'compose', 'Read and send', 'The letter is written. Nothing is sent until you send it.')
    if status == 'form_ready':
        url = web_address(row['rights_url'])
        return _step('ready', 'form', 'Fill in their form', 'Your answers are ready to paste, but nothing is submitted yet. You fill in their form and press submit there.', url)
    if status == 'review':
        why = {'name_seen': 'The scan saw your last name on the page. It may be a namesake.',
               'name_not_seen': 'The scan did not see your last name. The page may be incomplete.',
               'blocked': 'The site blocked the scan or could not be read.'}.get(row['suggestion'], 'An assistant found no listing. Only you can confirm that.')
        return _look('review', row, why)
    if status == 'bounced':
        return _page('stuck', row, 'Their email address does not work. Look for another way to reach them.')
    if status == 'id_wall':
        return _page('stuck', row, 'They want an ID document. Do not send one. Look for another route.')
    if status == 'refused':
        return _page('stuck', row, 'They refused. Check whether their own privacy page promises more.')
    if status == 'in_progress':
        if row['state'] == 'form_blocked':
            return _page('stuck', row, 'Their form did not work. Look for another route.')
        if row['overdue'] and row['reminded']:
            return _step('stuck', 'reply', 'Check for a reply', 'They missed the deadline again after a reminder. Check your mail, and paste any reply below.')
        if row['overdue']:
            return _step('overdue', 'chase', 'Write overdue reminders', f"Their reply was due {day(row['due_at'])}. This writes a reminder for every overdue broker.")
        return _step(None, '', '', f"Waiting for them. A reply is due by {day(row['due_at'])}." if row['due_at'] else 'Waiting for them.')
    if status == 'claimed':
        if row['search_url'] or row['type'] in PUBLIC:
            return _look('check', row, 'They say you are gone. Look, then record what you saw.')
        return _step(None, '', '', 'They say you are gone. There is no public listing to check, so this stays their word.')
    if status == 'opted_out':
        return _step(None, '', '', 'They opted you out. They did not confirm that they deleted your data.')
    if status == 'no_record':
        return _step(None, '', '', 'They say they hold nothing about you.')
    if status == 'verified':
        return _step(None, '', '', 'You looked after the request, and the listing was gone.')
    if status == 'clear':
        return _step(None, '', '', 'You looked, and you were not listed.')
    if row['search_url']:
        return _look(None, row, 'Nobody has checked this site yet.')
    return _start(None, row, consent, 'Not started. Asking gives them your name and email, so choose it on purpose.')


def attention(rows):
    """What needs the person now, most pressing first: [{key, title, why, count, items, act, button}]."""
    found = {}
    for row in rows:
        if row['step']['group']:
            found.setdefault(row['step']['group'], []).append(row)
    first = {'reappeared': 0, 'still_listed': 1, 'exposed': 2}
    found.get('listed', []).sort(key=lambda r: first.get(r['status'], 9))
    for key in ('overdue', 'stuck'):
        found.get(key, []).sort(key=lambda r: r['due_at'] or 0)
    out = []
    for key, title, why in GROUPS:
        brokers = found.get(key, [])
        if not brokers:
            continue
        count = len(brokers)
        all_at_once = key == 'overdue'
        out.append({'key': key, 'title': title, 'why': why, 'count': count,
                    'act': 'chase' if all_at_once else '',
                    'button': f'Write {count} reminder' + ('' if count == 1 else 's') if all_at_once else '',
                    'items': [{'key': r['key'], 'name': r['name'], 'status': r['status'], 'status_label': r['status_label'],
                               'say': 'To ' + r['email'] if r['status'] == 'draft' else r['step']['say'],
                               'button': r['step']['button']} for r in brokers[:SHOWN]]})
    return out


def waiting(row):
    """A request that is out and on time: the broker's turn, not the person's."""
    return row['status'] == 'in_progress' and not row['step']['group']


def upcoming(rows, scanned=True, scanning=False, city=True, first=(15, 15, 0), lookup=(0, 0)):
    """What comes next without anybody pushing: replies by date, then new work to start."""
    replies = sorted((r for r in rows if waiting(r)), key=lambda r: (not r['due_at'], r['due_at'], r['name'].lower()))
    ready = sum(1 for r in rows if r['step']['group'] == 'ready')
    done, sites, late = first
    left, pages = lookup
    counts = {'lookup': left, 'first': sites - done + late,
              'scan': 0 if scanned or scanning else sum(1 for r in rows if r['search_url'] and r['status'] == 'new'),
              'batch': sum(1 for r in rows if r['status'] == 'new' and r['type'] == 'people-search' and r['email'])}
    buttons = {'lookup': ('look-up', 'Continue' if left < pages else 'Start'),
               'first': ('first-sites', 'Continue' if done else 'Start'),
               'scan': ('run-scan', 'Run exposure scan'),
               'batch': ('batch', f"Write {min(BATCH, counts['batch'])} letter" + ('' if counts['batch'] == 1 else 's'))}
    work = []
    for key, title, why in WORK:
        if not counts[key]:
            continue
        act, button = buttons[key]
        if key == 'lookup':
            why = f'{pages - left} of {pages} people-search sites answered. Open each one, then say if you are listed. You only remove yourself where you need to.'
        if key == 'first':
            why = f'{done} of {sites} checked. Strangers are most likely to find you on these. You open each page yourself.'
            if late:
                why += f' {late} submitted with no news for a while: look for a reply before you do anything else.'
        if key == 'scan' and not city:
            act, button = 'add-city', 'Add your city'
            why = 'The scan needs your city. Without it, most search pages find nothing, which can look like good news.'
        if key == 'batch' and ready:
            # written letters go first, so the pile never grows faster than it is sent
            act, button = '', ''
            why = f"First send the {ready} that {'is' if ready == 1 else 'are'} ready. Then {counts[key]} more people-search companies can be written to."
        work.append({'key': key, 'title': title, 'why': why, 'count': counts[key], 'act': act, 'button': button})
    return {'count': len(replies), 'work': work,
            'items': [{'key': r['key'], 'name': r['name'], 'due_at': r['due_at']} for r in replies[:SHOWN]]}
