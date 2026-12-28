#!/usr/bin/env python3
"""OptOutHQ - a local dashboard that drives the f*ck_data_brokers engine and
tracks removal progress per broker (a self-hosted take on an Optery-style
data-removal console). Standard library only.

    python3 app.py            # http://127.0.0.1:8787
    python3 app.py --port 9000
"""

import argparse
import base64
import html
import json
import mimetypes
import re
import secrets
import threading
import time
import urllib.parse
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import engine
import first_batch
import lookup
import people
import search_urls
import shots
import steps
import store

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / 'static'

store.init()


def _shots_dir():
    slug = people.active()
    return people.person_shots(slug) if slug else (people.DATA / 'shots')

STATUS_META = {
    'new': {'label': 'Not started', 'tone': 'muted'},
    'exposed': {'label': 'Exposed', 'tone': 'danger'},
    'review': {'label': 'Needs review', 'tone': 'warn'},
    'clear': {'label': 'Clear', 'tone': 'good'},
    'draft': {'label': 'Draft ready', 'tone': 'warn'},
    'form_ready': {'label': 'Form ready', 'tone': 'warn'},
    'in_progress': {'label': 'Removal in progress', 'tone': 'info'},
    'claimed': {'label': 'Broker says removed', 'tone': 'info'},
    'verified': {'label': 'Verified gone', 'tone': 'good'},
    'still_listed': {'label': 'Still listed', 'tone': 'danger'},
    'no_record': {'label': 'No record held', 'tone': 'good'},
    'reappeared': {'label': 'Reappeared', 'tone': 'danger'},
    'opted_out': {'label': 'Opt-out only, deletion unconfirmed', 'tone': 'warn'},
    'refused': {'label': 'Refused', 'tone': 'danger'},
    'bounced': {'label': 'Email bounced', 'tone': 'danger'},
    'id_wall': {'label': 'ID demanded', 'tone': 'danger'},
    'skipped': {'label': 'Skipped', 'tone': 'muted'},
}

IN_PROGRESS_STATES = ('sent', 'acknowledged', 'answered', 'answer_waiting',
                      'form_blocked', 'form_followup')
WAITING_STATES = ('sent', 'acknowledged', 'answered')
VERDICTS = ('found', 'clear', 'reappeared')
NOTICE_FIRST = 'Accept the sharing notice on the Removals page first: a request tells brokers your name and email.'
FINISHED = ('site', 'sent', 'reply', 'outcome', 'verdict')      # history that means a step was completed, not only prepared
SAW = {'found': 'found your listing', 'clear': 'did not find you', 'reappeared': 'found you listed again'}
SAID = {'done': 'says it deleted your data', 'no_record': 'says it holds nothing', 'refused': 'refused'}


def derive_status(req, extra):
    extra = extra or {}
    verdict = extra.get('verdict')
    if verdict == 'reappeared':
        return 'reappeared'
    if req:
        state = req['state']
        # what a person saw after the request went out outranks what the broker said
        looked = extra.get('verdict_by') == 'person' and (extra.get('verdict_at') or 0) >= (req['sent_at'] or 0) > 0
        if looked and verdict == 'found' and state in ('done', 'no_record', 'suppressed'):
            return 'still_listed'
        if looked and verdict == 'clear' and state in ('done', 'suppressed'):
            return 'verified'
        if req['form']:             # also a form that became the way on after a letter bounced or a reminder
            return 'form_ready'
        if state == 'draft':
            return 'draft'
        if state in IN_PROGRESS_STATES:
            return 'in_progress'
        if state == 'done':
            return 'claimed'
        if state == 'no_record':
            return 'no_record'
        if state == 'suppressed':
            return 'opted_out'
        if state in ('refused', 'bounced', 'id_wall'):
            return state
    if verdict == 'found':
        return 'exposed'
    if verdict == 'clear':
        return 'review' if extra.get('verdict_by') == 'assistant' else 'clear'
    if extra.get('suggestion'):
        return 'review'
    return 'new'


def collect():
    """Join the engine state with the app's own tracking into one row per broker."""
    profile = engine.profile()
    brokers = engine.catalogue()
    requests = engine.requests()
    extras = store.extras()
    snaps = {}
    for shot in store.snapshots():
        snaps.setdefault(shot['broker'], []).append(shot)
    consent = engine.consent_given()
    letters = {}
    for item in engine.followups():
        letters.setdefault(item['key'], item)
    now = time.time()
    rows = []
    for broker in brokers:
        key = broker['key']
        req = requests.get(key)
        extra = extras.get(key) or {}
        status = 'skipped' if broker['skipped'] else derive_status(req, extra)
        rows.append({
            **broker,
            'status': status,
            'status_label': STATUS_META[status]['label'],
            'is_exposed': (extra.get('verdict') == 'found' and status not in ('claimed', 'no_record'))
                          or status == 'reappeared',
            'ref': req['ref'] if req else None,
            'words': req['words'] if req else '',
            'state': req['state'] if req else '',
            'reminded': req['reminded'] if req else 0,
            'sent_at': req['sent_at'] if req else 0,
            'due_at': req['due_at'] if req else 0,
            'overdue': bool(req and req['state'] in WAITING_STATES and req['due_at'] and req['due_at'] < now),
            'subject': req['subject'] if req else '',
            'body': req['body'] if req else '',
            'via': req['via'] if req else '',
            'form': bool(req and req['form']),
            'verdict': extra.get('verdict'),
            'verdict_at': extra.get('verdict_at'),
            'verdict_by': extra.get('verdict_by'),
            'suggestion': extra.get('suggestion'),
            'suggestion_at': extra.get('suggestion_at'),
            'suggestion_why': extra.get('suggestion_why'),
            'note': extra.get('note') or '',
            'photo': snaps[key][0]['path'].rsplit('/', 1)[-1] if snaps.get(key) else None,
            'search_url': search_urls.build_search_url(profile or {}, broker),
        })
        rows[-1]['privacy_url'] = steps.web_address(broker['rights_url']) or steps.web_address(broker['website'])
        rows[-1]['warning'] = first_batch.warning(key, profile)
        rows[-1]['step'] = steps.next_step(rows[-1], consent, letters.get(key))
    return profile, rows


def overview():
    profile, rows = collect()
    counts = Counter(r['status'] for r in rows)
    last_scan = store.last_scan()
    kpis = {
        'sites': len(rows),
        'claimed': counts['claimed'],
        'verified': counts['verified'],
        'review': counts['review'],
        'opted_out': counts['opted_out'],
        'requested': sum(1 for r in rows if r['sent_at']),
        'no_record': counts['no_record'],
        'in_progress': counts['in_progress'],
        'drafts': counts['draft'] + counts['form_ready'],
        'exposed': sum(1 for r in rows if r.get('is_exposed')),
        'reappeared': counts['reappeared'],
        'overdue': sum(1 for r in rows if r['overdue']),
        'scanned': sum(1 for r in rows if r['verdict'] or r['suggestion']),
        'people_search': sum(1 for r in rows if r['type'] == 'people-search'),
        'with_email': sum(1 for r in rows if r['email']),
    }
    total_active = kpis['in_progress'] + kpis['drafts']
    # a draft has not asked anyone for anything, so it is not progress
    kpis['coverage'] = round(100 * kpis['requested'] / max(1, kpis['sites']), 1) if kpis['sites'] else 0
    first = first_batch.checklist(profile, rows, store.site_checks())
    looked = lookup.checklist(profile, rows, store.lookups())
    types = Counter(r['type'] for r in rows)
    removed_by_type = Counter(r['type'] for r in rows if r['status'] in ('verified', 'claimed', 'no_record'))
    return {
        'profile': profile,
        'consent': engine.consent_given(),
        'mail_configured': engine.mail_configured(),
        'kpis': kpis,
        'attention': steps.attention(rows),
        'done': store.events(5, FINISHED),
        'upcoming': steps.upcoming(rows, bool(kpis['scanned']), SCAN['running'], bool(((profile or {}).get('city') or '').strip()),
                                   (first['checked'], first['total'], first['late']), (looked['left'], looked['total'])) if profile else steps.upcoming([]),
        'pipeline': [
            {'key': 'verified', 'label': 'Verified gone', 'count': counts['verified']},
            {'key': 'claimed', 'label': 'Broker says removed', 'count': counts['claimed']},
            {'key': 'opted_out', 'label': 'Opt-out only', 'count': counts['opted_out']},
            {'key': 'no_record', 'label': 'No record', 'count': counts['no_record']},
            {'key': 'in_progress', 'label': 'In progress', 'count': counts['in_progress']},
            {'key': 'drafts', 'label': 'Drafts & forms', 'count': kpis['drafts']},
            {'key': 'exposed', 'label': 'Exposed', 'count': kpis['exposed']},
            {'key': 'review', 'label': 'Needs review', 'count': kpis['review']},
            {'key': 'new', 'label': 'Not started', 'count': counts['new'] + counts['clear'] + counts['skipped']},
        ],
        'types': [{'type': t, 'label': t, 'total': n, 'resolved': removed_by_type.get(t, 0)}
                  for t, n in types.most_common()],
        'activity': store.activity(30),
        'events': store.events(20),
        'last_scan': last_scan,
        'total_active': total_active,
    }


def filtered_rows(params):
    profile, rows = collect()
    q = (params.get('q', [''])[0] or '').strip().lower()
    typ = (params.get('type', [''])[0] or '').strip()
    status = (params.get('status', [''])[0] or '').strip()
    if q:
        rows = [r for r in rows if q in r['name'].lower() or q in r['key'].lower() or q in (r['website'] or '').lower()]
    if typ:
        rows = [r for r in rows if r['type'] == typ]
    if status:
        rows = [r for r in rows if r['status'] == status]
    group = (params.get('group', [''])[0] or '').strip()
    if group == 'waiting':
        rows = [r for r in rows if steps.waiting(r)]
    elif group == 'asked':
        rows = [r for r in rows if r['sent_at']]
    elif group:
        rows = [r for r in rows if r['step']['group'] == group]
    order = {'exposed': 0, 'still_listed': 0, 'reappeared': 1, 'review': 1, 'draft': 2, 'form_ready': 3,
             'in_progress': 4, 'claimed': 5, 'opted_out': 5, 'verified': 5, 'no_record': 6, 'refused': 7, 'bounced': 8, 'id_wall': 9, 'clear': 10, 'new': 11, 'skipped': 12}
    rows.sort(key=lambda r: (order.get(r['status'], 99), r['name'].lower()))
    page = max(1, int(params.get('page', ['1'])[0] or 1))
    size = min(100, max(1, int(params.get('size', ['50'])[0] or 50)))
    total = len(rows)
    page_rows = rows[(page - 1) * size: page * size]
    if params.get('with_body', [''])[0] != '1':
        page_rows = [{k: v for k, v in r.items() if k not in ('body', 'subject', 'step')} for r in page_rows]
    return {'total': total, 'page': page, 'size': size, 'rows': page_rows}


# --- background scan --------------------------------------------------------

SCAN = {'running': False, 'done': 0, 'total': 0, 'current': '', 'found': 0, 'blocked': 0, 'log': [], 'started': 0}
SCAN_LOCK = threading.Lock()


def _scan_targets(limit):
    profile, rows = collect()
    targets = [r for r in rows if r['search_url'] and r['status'] in ('new', 'exposed', 'clear', 'review')]
    # fresh checks first: anything a report already flagged as exposed (Optery
    # exposure list, or a previous scan) is re-checked before untouched sites
    targets.sort(key=lambda r: 0 if r['status'] == 'exposed' else 1)
    return targets[:limit]


def _scan_worker(slug, targets, profile):
    """Everything here belongs to the person who was active when the scan started."""
    with people.acting_as(slug):
        _scan(targets, profile)


def _scan(targets, profile):
    name = (profile or {}).get('name', '')
    family = name.split()[-1].lower() if name else ''
    try:
        for row in targets:
            with SCAN_LOCK:
                SCAN['current'] = row['name']
            url = row['search_url']
            stamp = time.strftime('%Y%m%d-%H%M%S')
            path = _shots_dir() / f"{row['key']}-{stamp}.png"
            page = shots.look(url, path, broker_sites(row))
            text = (page.get('text') or '').lower()
            blocked = page.get('blocked') or (not page.get('ok'))
            if blocked:
                seen, why = 'blocked', page.get('error') or 'page blocked or unreadable'
                with SCAN_LOCK:
                    SCAN['blocked'] += 1
            else:
                hit = bool(family) and family in text
                # Only a hint. A namesake or "no results for Ann Miller" contains the name,
                # and a dead page does not, so a person looks and decides.
                seen, why = ('name_seen', 'name seen on the page') if hit else ('name_not_seen', 'name not seen on the page')
                if hit:
                    with SCAN_LOCK:
                        SCAN['found'] += 1
            if page.get('path'):
                store.add_snapshot(row['key'], 'blocked' if blocked else 'before', str(path), url=url, ref=row['ref'], note=why)
            store.set_suggestion(row['key'], seen, why)
            store.add_event('scan', f"{row['name']}: {why}, needs your review", broker=row['key'], ref=row['ref'])
            with SCAN_LOCK:
                SCAN['done'] += 1
                SCAN['log'].append({'broker': row['key'], 'name': row['name'], 'seen': seen, 'why': why})
        store.add_scan(SCAN['done'], SCAN['found'], SCAN['blocked'], 'auto scan run')
    finally:
        with SCAN_LOCK:
            SCAN['running'] = False
            SCAN['current'] = ''


def broker_name(key):
    return next((b['name'] for b in engine.catalogue() if b['key'] == key), key)


def broker_sites(row):
    """The host names on a broker's own record: the only ones its screenshots may come from."""
    text = ' '.join(row.get(field) or '' for field in ('website', 'rights_url', 'search_url'))
    found = {host_name(re.sub(r'^https?://', '', part, flags=re.I).split('/')[0]) for part in re.split(r'[;,\s]+', text)}
    return {re.sub(r'^www\.', '', host) for host in found if '.' in host}


def scan_start(limit=10):
    with SCAN_LOCK:
        if SCAN['running']:
            return {'started': False, 'message': 'A scan is already running'}
        slug = people.active()
        profile = engine.profile()
        if profile and not (profile.get('city') or '').strip():
            return {'started': False, 'needs': 'city', 'message': 'Add your city first. Without it, most search pages find nothing, which can look like good news.'}
        targets = _scan_targets(limit)
        if not targets:
            return {'started': False, 'message': 'Nothing to scan. Set your profile first, or all checkable sites are already settled.'}
        SCAN.update({'running': True, 'done': 0, 'total': len(targets), 'current': targets[0]['name'],
                     'found': 0, 'blocked': 0, 'log': [], 'started': time.time(),
                     'person': (profile or {}).get('name', '')})
    threading.Thread(target=_scan_worker, args=(slug, targets, profile), daemon=True).start()
    return {'started': True, 'total': len(targets)}


# --- report -----------------------------------------------------------------

def proof_pairs_named():
    pairs = store.proof_pairs()
    if not pairs:
        return []
    _, rows = collect()
    names = {r['key']: r['name'] for r in rows}
    out = []
    for p in pairs:
        out.append({
            'key': p['broker'], 'name': names.get(p['broker'], p['broker']), 'days': p['days'],
            'before': {'photo': Path(p['before']['path']).name, 'ts': p['before']['ts'],
                       'url': p['before'].get('url'), 'note': p['before'].get('note')},
            'after': {'photo': Path(p['after']['path']).name, 'ts': p['after']['ts'],
                      'url': p['after'].get('url'), 'note': p['after'].get('note')},
        })
    return out


def report_html():
    profile, rows = collect()
    count = Counter(r['status'] for r in rows)
    name = html.escape((profile or {}).get('name', 'Not set'))
    when = time.strftime('%Y-%m-%d %H:%M')
    def cell(text):
        return f'<td>{html.escape(str(text))}</td>'
    tracked = [r for r in rows if r['status'] in ('claimed', 'verified', 'opted_out', 'still_listed', 'no_record', 'in_progress', 'draft', 'form_ready',
                                                  'refused', 'bounced', 'id_wall', 'exposed', 'reappeared')]
    tracked.sort(key=lambda r: r['name'].lower())
    lines = []
    for r in tracked:
        when_text = time.strftime('%Y-%m-%d', time.localtime(r['sent_at'])) if r['sent_at'] else 'not sent'
        lines.append('<tr>' + cell(r['name']) + cell(r['type']) +
                     f'<td><span class="pill {r["status"]}">{html.escape(r["status_label"])}</span></td>' +
                     cell(r['words']) + cell(when_text) + cell(r['ref'] or '') + '</tr>')
    pairs = proof_pairs_named()
    proof_html = ''
    if pairs:
        cards = []
        for p in pairs:
            b, a = p['before'], p['after']
            cards.append(
                '<div class="pair"><h3>' + html.escape(p['name']) + '</h3><div class="imgs">'
                f'<figure><img src="/shots/{b["photo"]}" alt="before"><figcaption>Before &middot; '
                f'{time.strftime("%Y-%m-%d", time.localtime(b["ts"]))}</figcaption></figure>'
                f'<figure><img src="/shots/{a["photo"]}" alt="after"><figcaption>After &middot; '
                f'{time.strftime("%Y-%m-%d", time.localtime(a["ts"]))}</figcaption></figure>'
                '</div></div>')
        proof_html = ('<h2 style="margin-top:34px;font-size:20px">Proof pairs</h2>'
                      '<p class="sub">Screenshots of the same site before and after the removal.</p>'
                      + ''.join(cards))
    kpi_css = '''
    body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:#0f172a;margin:40px;max-width:1000px}
    h1{font-size:26px;margin:0 0 4px} .sub{color:#64748b;margin-bottom:28px}
    .kpis{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:28px}
    .kpi{border:1px solid #e2e8f0;border-radius:12px;padding:14px 18px;min-width:120px}
    .kpi b{display:block;font-size:26px} .kpi span{color:#64748b;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
    table{width:100%;border-collapse:collapse;font-size:13px} th{text-align:left;border-bottom:2px solid #e2e8f0;padding:8px}
    td{border-bottom:1px solid #f1f5f9;padding:8px;vertical-align:top}
    .pill{padding:2px 8px;border-radius:999px;font-size:11px;white-space:nowrap;background:#e2e8f0}
    .pill.verified,.pill.no_record{background:#dcfce7;color:#166534}.pill.exposed,.pill.reappeared,.pill.still_listed{background:#fee2e2;color:#991b1b}
    .pill.in_progress,.pill.claimed{background:#dbeafe;color:#1e40af}.pill.draft,.pill.form_ready,.pill.opted_out{background:#fef3c7;color:#92400e}
    @media print{body{margin:12mm}}
    .pair{margin-bottom:22px;page-break-inside:avoid} .pair h3{font-size:15px;margin:0 0 8px}
    .imgs{display:flex;gap:12px} figure{margin:0;flex:1}
    figure img{width:100%;border:1px solid #e2e8f0;border-radius:8px}
    figcaption{color:#64748b;font-size:12px;margin-top:4px}
    '''
    return f'''<!doctype html><html><head><meta charset="utf-8"><title>Removal progress report - {name}</title>
<style>{kpi_css}</style></head><body>
<h1>Data removal progress report</h1>
<div class="sub">{name} &middot; generated {when} &middot; engine: f*ck_data_brokers (local)</div>
<div class="kpis">
<div class="kpi"><b>{len(rows)}</b><span>Sites tracked</span></div>
<div class="kpi"><b>{count['verified']}</b><span>Verified gone</span></div>
<div class="kpi"><b>{count['claimed']}</b><span>Broker says removed</span></div>
<div class="kpi"><b>{count['opted_out']}</b><span>Opt-out only</span></div>
<div class="kpi"><b>{count['no_record']}</b><span>No record</span></div>
<div class="kpi"><b>{count['in_progress'] + count['draft'] + count['form_ready']}</b><span>In progress</span></div>
<div class="kpi"><b>{count['exposed'] + count['reappeared'] + count['still_listed']}</b><span>Exposed</span></div>
<div class="kpi"><b>{count['review']}</b><span>Needs review</span></div>
<div class="kpi"><b>{count['new']}</b><span>Not started</span></div>
</div>
<table><thead><tr><th>Broker</th><th>Type</th><th>Status</th><th>Last state</th><th>Sent</th><th>Ref</th></tr></thead>
<tbody>{''.join(lines) or '<tr><td colspan="6">No removals recorded yet.</td></tr>'}</tbody></table>
{proof_html}
<p class="sub" style="margin-top:24px">Generated locally by OptOutHQ. A sent letter is not a deletion, and "Broker says removed" is their claim. "Verified gone" means you looked afterwards and it was not there.</p>
</body></html>'''


# --- HTTP -------------------------------------------------------------------

# Any website open in the same browser can send requests to this address. These
# three checks keep them out: the host name must be local (or one you allowed),
# a change must come from the app's own page, and it must carry the token that
# only that page was given. The token is new at every start.
TOKEN = secrets.token_urlsafe(32)
LOCAL_HOSTS = {'127.0.0.1', 'localhost', '::1'}
ALLOWED_HOSTS = set(LOCAL_HOSTS)
MAX_BODY = 85_000_000      # an Optery report with its pictures, packed as text


def host_name(value):
    try:
        return urllib.parse.urlsplit('//' + (value or '')).hostname or ''
    except ValueError:
        return ''


class Handler(BaseHTTPRequestHandler):
    server_version = 'OptOutHQ/1.0'

    def log_message(self, fmt, *args):
        pass

    def _json(self, payload, code=200):
        body = json.dumps(payload).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _html(self, text, code=200):
        body = text.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path):
        if not path.is_file():
            self._json({'error': 'not found'}, 404)
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get('Content-Length') or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode('utf-8'))
        except ValueError:
            return {}

    def _refusal(self, change=False):
        """Why this request is not answered, or None."""
        host = self.headers.get('Host') or ''
        if host_name(host) not in ALLOWED_HOSTS:
            return 'This address is not allowed. Open the app at http://127.0.0.1, or start it with --allow-host.'
        if not change:
            return None
        origin = self.headers.get('Origin')
        if origin and urllib.parse.urlsplit(origin).netloc != host:
            return 'Changes are only accepted from the app\'s own page.'
        if (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json':
            return 'Changes must be sent as JSON.'
        if not secrets.compare_digest((self.headers.get('X-OptOut-Token') or '').encode(), TOKEN.encode()):
            return 'The app was restarted. Reload this page and try again.'
        return None

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Referrer-Policy', 'no-referrer')
        super().end_headers()

    def do_GET(self):
        refusal = self._refusal()
        if refusal:
            return self._json({'error': refusal}, 403)
        with people.acting_as(people.active()):
            return self._get()

    def do_POST(self):
        refusal = self._refusal(change=True)
        if refusal:
            return self._json({'error': refusal}, 403)
        if int(self.headers.get('Content-Length') or 0) > MAX_BODY:
            self.close_connection = True
            return self._json({'error': 'That file is too large.'}, 413)
        with people.acting_as(people.active()):
            return self._post()

    def _get(self):
        parsed = urllib.parse.urlparse(self.path)
        path, params = parsed.path, urllib.parse.parse_qs(parsed.query)
        try:
            if path in ('/', '/index.html'):
                page = (STATIC / 'index.html').read_text(encoding='utf-8')
                return self._html(page.replace('__OPTOUT_TOKEN__', TOKEN))
            if path.startswith('/static/'):
                name = path[len('/static/'):]
                if '..' in name or '/' in name:
                    return self._json({'error': 'bad path'}, 400)
                return self._file(STATIC / name)
            if path.startswith('/shots/'):
                name = path[len('/shots/'):]
                if '..' in name or '/' in name:
                    return self._json({'error': 'bad path'}, 400)
                return self._file(_shots_dir() / name)
            if path == '/api/overview':
                return self._json(overview())
            if path == '/api/brokers':
                return self._json(filtered_rows(params))
            if path == '/api/broker':
                _, rows = collect()
                key = params.get('key', [''])[0]
                row = next((r for r in rows if r['key'] == key), None)
                if not row:
                    return self._json({'error': 'unknown broker'}, 404)
                return self._json({**row, 'snapshots': store.snapshots(key), 'log': engine.requests().get(key, {}).get('log', [])})
            if path == '/api/first':
                profile, rows = collect()
                return self._json(first_batch.checklist(profile, rows, store.site_checks()))
            if path == '/api/lookup':
                profile, rows = collect()
                return self._json(lookup.checklist(profile, rows, store.lookups()))
            if path == '/api/history':
                page = max(1, int(params.get('page', ['1'])[0] or 1))
                return self._json({'total': store.event_count(), 'page': page, 'size': 100, 'events': store.events(100, (), (page - 1) * 100)})
            if path == '/api/scan':
                with SCAN_LOCK:
                    return self._json({k: v for k, v in SCAN.items() if k != 'log'} | {'log': SCAN['log'][-10:]})
            if path == '/api/proofs':
                pairs = proof_pairs_named()
                return self._json({'pairs': pairs, 'total': len(pairs)})
            if path == '/api/report':
                return self._html(report_html())
            if path == '/api/places':
                from fuck_data_brokers import laws
                return self._json([{'value': key, 'label': label} for key, (label, _law) in laws.PLACES.items()])
            if path == '/api/coverage':
                import coverage
                _, rows = collect()
                data = coverage.compare(rows)
                data['optery'] = coverage.compare_optery(rows)
                data['deleteme'] = coverage.compare_deleteme(rows)
                import gap
                data['gaps'] = gap.gaps(rows)
                for item in data['gaps'].get('candidates', []):
                    item['opt_out_url'] = steps.web_address(item['opt_out_url'])
                for item in data['optery'].get('only_theirs', []):
                    item['href'] = steps.web_address(item['href'])
                return self._json(data)
            if path == '/api/optery':
                import optery_history
                _, rows = collect()
                return self._json(optery_history.summary(rows))
            if path == '/api/followups':
                return self._json({'items': engine.followups()})
            if path == '/api/people':
                return self._json({'people': people.list_people(), 'active': people.active()})
            if path == '/api/health':
                return self._json({'ok': True, 'engine': 'fuck_data_brokers (vendored, unmodified)'})
            return self._json({'error': 'not found'}, 404)
        except engine.EngineError as problem:
            return self._json({'error': str(problem)}, 400)
        except Exception as problem:  # keep the console usable, show the reason
            import traceback
            traceback.print_exc()
            return self._json({'error': f'{type(problem).__name__}: {problem}'}, 500)

    def _lookup(self, body):
        """One answer about one site. The company's own result follows from all of its sites."""
        site, said = body.get('site'), body.get('answer')
        if body.get('person') != people.active():
            return self._json({'error': 'Another person is selected now. Reload the page.'}, 409)
        _, rows = collect()
        by_site = lookup.owners(rows)
        if site not in by_site:
            return self._json({'error': 'unknown site'}, 404)
        if said not in lookup.ANSWERS:
            return self._json({'error': 'The answer must be listed, clear or unsure.'}, 400)
        row, answers = by_site[site], store.lookups()
        family = [s for s, r in by_site.items() if r['key'] == row['key']]
        before = lookup.verdict(family, answers)
        store.set_lookup(site, said)
        after = lookup.verdict(family, {**answers, site: {'answer': said}})
        if after:
            store.set_verdict(row['key'], after)
        elif before and row['verdict'] == before and row['verdict_by'] == 'person':
            store.set_verdict(row['key'], None)              # you took back the answer it rested on
        name = lookup.NAMES.get(site, site)
        store.add_event('note' if said == 'unsure' else 'verdict',
                        {'listed': f'You looked at {name} and found your listing', 'clear': f'You looked at {name} and did not find you',
                         'unsure': f'You looked at {name} and could not tell'}[said], broker=row['key'], ref=row['ref'])
        return self._json({'ok': True, 'verdict': after})

    def _optery(self, step, body):
        """'read' shows what a report names and saves nothing. 'add' saves the brokers the person ticked,
        only from a report read for this person, and only after they confirmed whose report it is."""
        import optery_report
        if body.get('person') != people.active():
            return self._json({'error': 'Another person is selected now. Reload the page.'}, 409)
        profile, rows = collect()
        if not profile:
            return self._json({'error': 'Set up your profile first.'}, 400)
        if step == 'read':
            text, data = body.get('text') or '', b''
            if not isinstance(text, str) or len(text) > optery_report.TEXT_LIMIT:
                return self._json({'error': 'That text is too long.'}, 400)
            try:
                data = base64.b64decode(body.get('file') or '', validate=True)
            except (TypeError, ValueError):
                return self._json({'error': 'The file did not arrive in one piece. Try again.'}, 400)
            if len(data) > optery_report.FILE_LIMIT:
                return self._json({'error': 'That file is too large.'}, 400)
            if not data and not text.strip():
                return self._json({'error': 'Choose the report, or paste its text.'}, 400)
            try:
                found = optery_report.read(data, text, profile, rows)
                return self._json({**found, 'report': optery_report.remember(people.active(), found)})
            except optery_report.NotAReport as problem:
                return self._json({'error': str(problem)}, 400)
        kept = optery_report.recall(body.get('report'), people.active())
        if not kept:
            return self._json({'error': 'Read the report again first. Nothing was added.'}, 409)
        if body.get('confirmed') is not True:
            return self._json({'error': f"Confirm that this report is about {profile['name']}. Nothing was added."}, 400)
        if not kept['names_you'] and body.get('name_missing_ok') is not True:
            return self._json({'error': f"This report does not name {profile['name']}. Confirm that it is still theirs. Nothing was added."}, 400)
        keys, choices = body.get('keys') or [], body.get('choices') or {}
        if not isinstance(keys, list) or not isinstance(choices, dict) or not keys and not choices \
                or any(not isinstance(k, str) or k not in kept['keys'] for k in keys) \
                or any(not isinstance(k, str) or k not in kept['could_be'].get(line, ()) for line, k in choices.items()):
            return self._json({'error': 'Choose companies that this report names.'}, 400)
        by_key, added = {r['key']: r for r in rows}, 0
        report = 'an Optery report' + (f" of {kept['date']}" if kept['date'] else '')
        store.add_event('optery', f"You confirmed that {report} is about {profile['name']}"
                        + ('' if kept['names_you'] else ', although the report does not name them'))
        for key in dict.fromkeys([*keys, *choices.values()]):
            if by_key[key]['status'] in optery_report.OPEN and store.set_verdict(key, 'found', by='optery'):
                store.add_event('optery', f"A{report[1:]} found you at {by_key[key]['name']}", broker=key)
                added += 1
        optery_report.forget(body['report'])
        return self._json({'added': added})

    def _post(self):
        parsed = urllib.parse.urlparse(self.path)
        path, body = parsed.path, self._body()
        try:
            if path == '/api/person':
                slug, profile = engine.create_person(
                    body.get('name', ''), body.get('email', ''), body.get('city', ''), body.get('region', ''),
                    body.get('country', ''), body.get('place', ''), body.get('email2', ''))
                store.add_event('profile', f"Profile created for {profile.get('name')}")
                return self._json({'slug': slug, 'profile': profile})
            if path == '/api/person/switch':
                people.set_active(body.get('slug', ''))
                store.add_event('switch', f"Switched active person to {body.get('slug')}")
                return self._json(overview())
            if path == '/api/profile':
                profile = engine.set_profile(
                    body.get('name', ''), body.get('email', ''), body.get('city', ''),
                    body.get('region', ''), body.get('country') or 'United States',
                    body.get('place'), body.get('email2', ''))
                store.add_event('profile', f"Profile saved for {profile.get('name')}")
                return self._json({'profile': profile})
            if path == '/api/consent':
                engine.give_consent()
                store.add_event('consent', 'Accepted the sharing notice')
                return self._json({'ok': True})
            if path == '/api/letters':
                if not engine.consent_given():
                    return self._json({'error': NOTICE_FIRST}, 409)
                made = engine.draft_letters(int(body.get('limit') or 20), body.get('kind', ''), body.get('match', ''))
                for item in made:
                    store.add_event('draft', f"Letter drafted for {item['name']}", broker=item['broker'], ref=item['ref'])
                return self._json({'made': made, 'count': len(made)})
            if path == '/api/start':
                row = next((r for r in collect()[1] if r['key'] == body.get('key')), None)
                if not row:
                    return self._json({'error': 'unknown broker'}, 404)
                if not engine.consent_given():
                    return self._json({'error': NOTICE_FIRST}, 409)
                item = engine.start_request(row['key'])
                if not item:
                    return self._json({'error': 'The app cannot write to this broker now. Use their own privacy page.'}, 409)
                store.add_event('draft', f"{'Letter drafted' if row['email'] else 'Form sheet written'} for {item['name']}", broker=item['broker'], ref=item['ref'])
                return self._json(item)
            if path == '/api/forms':
                if not engine.consent_given():
                    return self._json({'error': NOTICE_FIRST}, 409)
                made = engine.draft_forms(int(body.get('limit') or 10), body.get('kind', ''), body.get('match', ''))
                for item in made:
                    store.add_event('draft', f"Form sheet written for {item['name']}", broker=item['broker'], ref=item['ref'])
                return self._json({'made': made, 'count': len(made)})
            if path == '/api/sent':
                # only letters named one by one, with the number the person agreed to
                refs = body.get('refs')
                if not isinstance(refs, list) or not refs or 'all' in refs or len(set(refs)) != len(refs):
                    return self._json({'error': 'Choose the letters you sent.'}, 400)
                if body.get('confirmed') != len(refs):
                    return self._json({'error': 'Confirm how many letters you sent.'}, 400)
                names = {r['ref']: r for r in collect()[1] if r['ref']}
                done = engine.mark_sent(refs)
                for ref in refs:
                    row = names.get(str(ref).partition(':')[0]) or {}
                    what = 'submitted the form for' if row.get('form') and ':' not in str(ref) else 'sent a request to'
                    store.add_event('sent', f"You {what} {row.get('name', ref)}", broker=row.get('key'), ref=row.get('ref'))
                return self._json({'done': done})
            if path == '/api/skip':
                done = engine.skip_broker(body.get('text', ''), bool(body.get('undo')))
                return self._json(done)
            if path == '/api/first':
                site, result, note = first_batch.BY_ID.get(body.get('site')), body.get('result'), body.get('note')
                if not site:
                    return self._json({'error': 'unknown site'}, 404)
                # notes save by themselves, so a page left open on another person must not write here
                if 'person' in body and body['person'] != people.active():
                    return self._json({'error': 'Another person is selected now. Reload the page.'}, 409)
                if note is not None and (not isinstance(note, str) or len(note) > first_batch.NOTE_LIMIT):
                    return self._json({'error': f'A note can have up to {first_batch.NOTE_LIMIT} characters.'}, 400)
                if result is None:                      # only the note
                    store.set_site_note(site['id'], note or '')
                    return self._json({'ok': True})
                problem = first_batch.may_record(store.site_checks().get(site['id']), result, body.get('again') is True)
                if problem:
                    return self._json({'error': problem}, 400)
                if result == 'submitted' and body.get('confirmed') is not True:
                    return self._json({'error': 'Confirm that you submitted the request yourself.'}, 400)
                store.set_site_check(site['id'], result, note)
                name = site['name']
                said = {'works': f"You checked {name}: page and form are accessible", 'submitted': f"You submitted a request to {name} on their site",
                        'unclear': f"It is not clear if {name} received your request", 'confirmed': f"{name} confirmed your request", 'refuses': f"{name} does not accept your state",
                        'broken': f"You checked {name}: page or form is unavailable", '': f"You cleared your check of {name}"}
                if result == 'submitted' and body.get('again') is True:
                    said['submitted'] = f'You submitted another request to {name} on their site'
                # not knowing is no finished step
                store.add_event('site' if result not in ('', 'unclear') else 'note', said[result])
                return self._json({'ok': True})
            if path == '/api/lookup':
                return self._lookup(body)
            if path in ('/api/optery/read', '/api/optery/add'):
                return self._optery(path.rsplit('/', 1)[1], body)
            if path == '/api/verdict':
                key, verdict = body.get('key'), body.get('verdict')
                if verdict not in VERDICTS:
                    return self._json({'error': 'verdict must be found, clear or reappeared'}, 400)
                store.set_verdict(key, verdict, body.get('note'))
                store.add_event('verdict', f"You looked at {broker_name(key)} and {SAW[verdict]}", broker=key)
                return self._json({'ok': True})
            if path == '/api/note':
                store.set_note(body.get('key', ''), body.get('note', ''))
                return self._json({'ok': True})
            if path == '/api/shot':
                key = body.get('key', '')
                _, rows = collect()
                row = next((r for r in rows if r['key'] == key), None)
                if not row:
                    return self._json({'error': 'unknown broker'}, 404)
                url = body.get('url') or row['search_url'] or row['rights_url'] or (row['website'] or '').split(';')[0].strip()
                if url and not url.startswith('http'):
                    url = 'https://' + url
                if not url:
                    return self._json({'error': 'no page URL for this broker'}, 400)
                refused = shots.refusal(url, broker_sites(row))
                if refused:
                    return self._json({'error': refused}, 400)
                path = _shots_dir() / f"{key}-{time.strftime('%Y%m%d-%H%M%S')}.png"
                page = shots.look(url, path, broker_sites(row))
                if not page.get('path'):
                    return self._json({'error': page.get('error') or 'The page could not be opened'}, 502)
                # a picture of a Cloudflare wall proves nothing: it is kept, but as
                # "blocked", so it can never become half of a before/after pair
                blocked = bool(page.get('blocked') or not page.get('ok'))
                kind = body.get('kind') if body.get('kind') in ('before', 'after') else 'proof'
                store.add_snapshot(key, 'blocked' if blocked else kind, str(path), url=page['url'], ref=row['ref'],
                                   note='page blocked or unreadable' if blocked else None)
                if blocked:
                    store.add_event('shot', f"Screenshot saved for {row['name']} (page blocked or unreadable)", broker=key, ref=row['ref'])
                else:
                    store.add_event('shot', f"Screenshot saved for {row['name']}", broker=key, ref=row['ref'])
                return self._json({'ok': True, 'photo': path.name, 'url': url, 'blocked': blocked})
            if path == '/api/scan/run':
                return self._json(scan_start(int(body.get('limit') or 10)))
            if path == '/api/reply':
                result = engine.read_reply(body.get('ref', ''), body.get('text', ''))
                row = next((r for r in collect()[1] if r['ref'] == result.get('ref')), {})
                store.add_event('reply', f"Read the reply from {row.get('name', result.get('ref'))}: {result.get('kind')}", broker=row.get('key'), ref=result.get('ref'))
                return self._json(result)
            if path == '/api/gaps/add':
                key = engine.add_broker(body.get('name', ''), body.get('email', ''), body.get('website', ''))
                store.add_event('add', f"Added {body.get('name')} from the coverage-gap worklist", broker=key)
                return self._json({'ok': True, 'key': key})
            if path == '/api/chase':
                result = engine.chase()
                store.add_event('chase', f"Chased overdue requests: {result['reminders']} reminder(s) drafted, {result['complaint_count']} complaint route(s)")
                return self._json(result)
            if path == '/api/outcome':
                ref = body.get('ref', '')
                outcome = body.get('outcome', '')
                state_word = engine.set_outcome(ref, outcome)
                row = next((r for r in collect()[1] if r['ref'] == ref), {})
                store.add_event('outcome', f"{row.get('name', ref)} {SAID[outcome]}", broker=row.get('key'), ref=ref)
                return self._json({'ok': True, 'state': state_word})
            if path == '/api/optery/apply':
                import optery_history
                if not optery_history.SOURCE.exists():
                    return self._json({'error': 'No Optery reports have been imported on this computer.'}, 404)
                profile, rows = collect()
                if not profile:
                    return self._json({'error': 'Set up your profile first.'}, 400)
                if body.get('person') != people.active():
                    return self._json({'error': 'Another person is selected now. Reload the page.'}, 409)
                if body.get('confirmed') is not True:
                    return self._json({'error': f"Confirm that these reports are about {profile['name']}. Nothing was imported."}, 400)
                store.add_event('optery', f"You confirmed that the saved Optery reports are about {profile['name']}")
                applied = optery_history.apply(rows)
                store.add_event('optery', f'Imported Optery report history: {applied} broker(s) marked')
                return self._json({'applied': applied})
            return self._json({'error': 'not found'}, 404)
        except engine.EngineError as problem:
            return self._json({'error': str(problem)}, 400)
        except Exception as problem:
            import traceback
            traceback.print_exc()
            return self._json({'error': f'{type(problem).__name__}: {problem}'}, 500)


class Server(ThreadingHTTPServer):
    """Bind without a reverse-DNS lookup: socket.getfqdn() on 127.0.0.1 can
    stall for half a minute on a machine with slow or blocked DNS."""
    allow_reuse_address = True
    daemon_threads = True

    def server_bind(self):
        import socketserver
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = 'localhost'
        self.server_port = port


def main():
    parser = argparse.ArgumentParser(description='OptOutHQ local dashboard')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--allow-host', action='append', default=[], metavar='NAME',
                        help='also answer to this host name, for example a private Tailscale name (repeatable)')
    args = parser.parse_args()
    ALLOWED_HOSTS.update(name.lower() for name in args.allow_host)
    people.protect()
    for person in people.list_people():
        with people.acting_as(person['slug']):
            engine.refresh_drafts()     # letters written before a wording fix are corrected before they go
    server = Server((args.host, args.port), Handler)
    print(f'OptOutHQ running at http://{args.host}:{args.port}  (Ctrl+C to stop)')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')


if __name__ == '__main__':
    main()
