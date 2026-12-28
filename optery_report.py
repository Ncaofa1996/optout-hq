"""Read one Optery Exposure Report and match its sites to the broker list.

In the report each screenshot has the site's name on a line of its own. Those lines are
looked up here by exact name or web address, never by resemblance. Reading saves nothing:
the person sees the matches first and chooses. The report itself is not kept."""

import json
import re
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


def _pick(found):
    """One broker, or None when a name could mean several. A site with public listings is the likely one."""
    found = list(found.values())
    public = [row for row in found if row['type'] in ('people-search', 'public-records')]
    return found[0] if len(found) == 1 else public[0] if len(public) == 1 else None


def read(data, text, profile, rows):
    """What the report names: {date, names_you, found: [...], others: [...], unknown: [...]}."""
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
    index, found, others, unknown = _index(rows), {}, [], []
    try:
        directory = {_tight(item['name']): item['name'] for item in json.loads(coverage.OPTERY_SOURCE.read_text(encoding='utf-8'))}
    except (OSError, ValueError):
        directory = {}
    for line in lines:
        word = _tight(re.sub(r'^https?://(www\.)?|/$', '', line.lower()))
        if len(word) < 4 or len(line) > 80 or word == 'optery':
            continue
        row = _pick(index.get(word) or index.get(_tight(optery_history._norm(line))) or {})
        if row:
            one = found.setdefault(row['key'], {'key': row['key'], 'name': row['name'], 'status': row['status'], 'status_label': row['status_label'],
                                                'sites': [], 'can_add': row['status'] in OPEN and not (row['status'] == 'clear' and row['verdict_by'] == 'person')})
            if line not in one['sites']:
                one['sites'].append(line)
        elif word in directory and directory[word] not in others:
            others.append(directory[word])
        elif word not in directory and len(line) <= 40 and lines.count(line) == 1 and not PLAIN.search(line):
            unknown.append(line)                              # perhaps a site the app has never heard of
    return {'date': _date('\n'.join(lines)), 'names_you': _names(profile, whole), 'found': list(found.values()), 'others': others, 'unknown': unknown[:60]}


def _names(profile, whole):
    parts = [_tight(part) for part in ((profile or {}).get('name') or '').split()]
    return bool(parts) and parts[0] in whole and parts[-1] in whole
