"""Read one Optery Exposure Report and match its sites to the broker list.

In the report each screenshot has the site's name on a line of its own. Those lines are
looked up here by exact name or web address, never by resemblance. A name that fits several
brokers is a question for the person, never a guess. Reading saves nothing: the server only
remembers what it read for a while, so that adding can be held to it. The report is not kept."""

import json
import re
import secrets
import threading
import time

import coverage
import optery_history
import pdf_text

FILE_LIMIT = 60_000_000
TEXT_LIMIT = 2_000_000
OPEN = ('new', 'review', 'clear')       # with any other status there is already something under way
MONTHS = 'january february march april may june july august september october november december'.split()


# lines that every report has and that name no site
PLAIN = re.compile(r'optery|exposure report|scan summary|terms of use|\bpage\b|:|20\d\d', re.I)


REMEMBER = 2 * 3600                    # seconds between reading a report and adding from it
_READ, _LOCK = {}, threading.Lock()     # {ticket: what that report offered, and for whom}


class NotAReport(ValueError):
    pass


def _tight(text):
    return re.sub(r'[^a-z0-9]+', '', (text or '').lower())


def _date(text):
    """The first date in the report, as YYYY-MM-DD, or ''."""
    spots = []
    for found in re.finditer(r'\b([A-Z][a-z]{2,8})\.?\s*(\d{1,2})(?:st|nd|rd|th)?\s*,\s*(20\d\d)\b', text):
        month = next((n for n, name in enumerate(MONTHS, 1) if name.startswith(found[1].lower())), 0)
        spots.append((found.start(), (int(found[3]), month, int(found[2]))))
    for found in re.finditer(r'\b(20\d\d)-(\d\d)-(\d\d)\b', text):
        spots.append((found.start(), (int(found[1]), int(found[2]), int(found[3]))))
    for found in re.finditer(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b', text):
        spots.append((found.start(), (int(found[3]), int(found[1]), int(found[2]))))
    for _, parts in sorted(spots):
        try:
            day = time.strftime('%Y-%m-%d', time.strptime('%d-%d-%d' % parts, '%Y-%m-%d'))
        except ValueError:
            continue
        if day <= time.strftime('%Y-%m-%d', time.localtime(time.time() + 86400)):
            return day
    return ''


def _index(rows):
    """{name or address without spaces and dots: the brokers it can mean}."""
    index = {}
    for row in rows:
        words = {_tight(optery_history._norm(row['name'])), _tight(row['name'])}
        for host in optery_history._hosts(row):
            words |= {_tight(host), _tight(host.rsplit('.', 1)[0])}
        for word in words:
            if len(word) > 3:
                index.setdefault(word, {})[row['key']] = row
    return index


def _can_add(row):
    return row['status'] in OPEN and not (row['status'] == 'clear' and row['verdict_by'] == 'person')


def remember(person, found):
    """Keep what was read, for this person only, and return the ticket that adding needs."""
    ticket, now = secrets.token_urlsafe(16), time.time()
    with _LOCK:
        for old in [t for t, r in _READ.items() if now - r['at'] > REMEMBER] + list(_READ)[:-9]:
            _READ.pop(old, None)
        _READ[ticket] = {'at': now, 'person': person, 'date': found['date'], 'names_you': found['names_you'],
                         'keys': {f['key'] for f in found['found']},
                         'could_be': {a['line']: {o['key'] for o in a['could_be']} for a in found['ambiguous']}}
    return ticket


def recall(ticket, person):
    with _LOCK:
        kept = _READ.get(ticket) if isinstance(ticket, str) else None
    return kept if kept and kept['person'] == person and time.time() - kept['at'] <= REMEMBER else None


def forget(ticket):
    with _LOCK:
        _READ.pop(ticket, None)


def read(data, text, profile, rows):
    """What the report names: {date, names_you, found, ambiguous, others, unknown}."""
    if data:
        try:
            lines = pdf_text.lines(data)
        except pdf_text.Unreadable as problem:
            raise NotAReport(f'{problem} Open the report, select all of its text, and paste it below instead.') from None
    else:
        lines = [' '.join(line.split()) for line in text.splitlines()]
    whole = _tight(' '.join(lines))
    if not whole:
        raise NotAReport('No text was found in that file. Open the report, select all of its text, and paste it below instead.')
    if 'removalsreport' in whole or 'removalreport' in whole:
        raise NotAReport('This looks like a Removals Report, which lists sites that took you down. Choose the Exposure Report instead.')
    if 'optery' not in whole:
        raise NotAReport('This does not look like an Optery report.')
    index, found, ambiguous, others, unknown = _index(rows), {}, {}, [], []
    try:
        directory = {_tight(item['name']): item['name'] for item in json.loads(coverage.OPTERY_SOURCE.read_text(encoding='utf-8'))}
    except (OSError, ValueError):
        directory = {}
    for line in lines:
        word = _tight(re.sub(r'^https?://(www\.)?|/$', '', line.lower()))
        if len(word) < 4 or len(line) > 80 or word == 'optery':
            continue
        fits = list((index.get(word) or index.get(_tight(optery_history._norm(line))) or {}).values())
        if len(fits) > 1:
            ambiguous.setdefault(word, {'line': line, 'could_be': [
                {'key': r['key'], 'name': r['name'], 'status_label': r['status_label'], 'can_add': _can_add(r)} for r in fits]})
        elif fits:
            row = fits[0]
            one = found.setdefault(row['key'], {'key': row['key'], 'name': row['name'], 'status': row['status'], 'status_label': row['status_label'],
                                                'sites': [], 'can_add': _can_add(row)})
            if line not in one['sites']:
                one['sites'].append(line)
        elif word in directory and directory[word] not in others:
            others.append(directory[word])
        elif word not in directory and len(line) <= 40 and lines.count(line) == 1 and not PLAIN.search(line):
            unknown.append(line)                              # perhaps a site the app has never heard of
    return {'date': _date('\n'.join(lines)), 'names_you': _names(profile, lines), 'found': list(found.values()),
            'ambiguous': list(ambiguous.values()), 'others': others, 'unknown': unknown[:60]}


def _names(profile, lines):
    """Is the person's first and last name on one line? 'Ann' inside 'Annapolis' does not count."""
    words = lambda text: re.findall(r"[^\W\d_]+", text.lower())
    name = words((profile or {}).get('name') or '')
    if not name:
        return False
    for line in lines:
        said = words(line)
        if name[0] in said and name[-1] in said[said.index(name[0]):] or _tight(line) == ''.join(name):
            return True
    return False
