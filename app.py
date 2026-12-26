#!/usr/bin/env python3
"""OptOutHQ - a local dashboard that drives the f*ck_data_brokers engine and
tracks removal progress per broker (a self-hosted take on an Optery-style
data-removal console). Standard library only.

    python3 app.py            # http://127.0.0.1:8787
    python3 app.py --port 9000
"""

import argparse
import html
import json
import mimetypes
import re
import threading
import time
import urllib.parse
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import engine
import people
import search_urls
import shots
import store

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / 'static'

store.init()


def _shots_dir():
    slug = people.active()
    return people.person_shots(slug) if slug else (ROOT / 'data' / 'shots')

STATUS_META = {
    'new': {'label': 'Not started', 'tone': 'muted'},
    'exposed': {'label': 'Exposed', 'tone': 'danger'},
    'clear': {'label': 'Clear', 'tone': 'good'},
    'draft': {'label': 'Draft ready', 'tone': 'warn'},
    'form_ready': {'label': 'Form ready', 'tone': 'warn'},
    'in_progress': {'label': 'Removal in progress', 'tone': 'info'},
    'removed': {'label': 'Removed', 'tone': 'good'},
    'no_record': {'label': 'No record held', 'tone': 'good'},
    'reappeared': {'label': 'Reappeared', 'tone': 'danger'},
    'refused': {'label': 'Refused', 'tone': 'danger'},
    'bounced': {'label': 'Email bounced', 'tone': 'danger'},
    'id_wall': {'label': 'ID demanded', 'tone': 'danger'},
    'skipped': {'label': 'Skipped', 'tone': 'muted'},
}

IN_PROGRESS_STATES = ('sent', 'acknowledged', 'answered', 'answer_waiting', 'suppressed',
                      'form_blocked', 'form_followup')
WAITING_STATES = ('sent', 'acknowledged', 'answered')
VERDICTS = ('found', 'clear', 'reappeared')


def derive_status(req, extra):
    verdict = (extra or {}).get('verdict')
    if verdict == 'reappeared':
        return 'reappeared'
    if req:
        state = req['state']
        if state == 'draft':
            return 'form_ready' if req['form'] else 'draft'
        if state in IN_PROGRESS_STATES:
            return 'in_progress'
        if state == 'done':
            return 'removed'
        if state == 'no_record':
            return 'no_record'
        if state in ('refused', 'bounced', 'id_wall'):
            return state
    if verdict == 'found':
        return 'exposed'
    if verdict == 'clear':
        return 'clear'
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
            'is_exposed': (extra.get('verdict') == 'found' and status not in ('removed', 'no_record'))
                          or status == 'reappeared',
            'ref': req['ref'] if req else None,
            'words': req['words'] if req else '',
            'sent_at': req['sent_at'] if req else 0,
            'due_at': req['due_at'] if req else 0,
            'overdue': bool(req and req['state'] in WAITING_STATES and req['due_at'] and req['due_at'] < now),
            'subject': req['subject'] if req else '',
            'body': req['body'] if req else '',
            'via': req['via'] if req else '',
            'form': bool(req and req['form']),
            'verdict': extra.get('verdict'),
            'verdict_at': extra.get('verdict_at'),
            'note': extra.get('note') or '',
            'photo': snaps[key][0]['path'].rsplit('/', 1)[-1] if snaps.get(key) else None,
            'search_url': search_urls.build_search_url(profile or {}, broker),
        })
    return profile, rows


def overview():
    profile, rows = collect()
    counts = Counter(r['status'] for r in rows)
    last_scan = store.last_scan()
    kpis = {
        'sites': len(rows),
        'removed': counts['removed'],
        'no_record': counts['no_record'],
        'in_progress': counts['in_progress'],
        'drafts': counts['draft'] + counts['form_ready'],
        'exposed': sum(1 for r in rows if r.get('is_exposed')),
        'reappeared': counts['reappeared'],
        'overdue': sum(1 for r in rows if r['overdue']),
        'scanned': sum(1 for r in rows if r['verdict']),
        'people_search': sum(1 for r in rows if r['type'] == 'people-search'),
        'with_email': sum(1 for r in rows if r['email']),
    }
    total_active = kpis['in_progress'] + kpis['drafts']
    handled = kpis['removed'] + kpis['no_record'] + kpis['in_progress'] + kpis['drafts']
    kpis['coverage'] = round(100 * handled / max(1, kpis['sites']), 1) if kpis['sites'] else 0
    types = Counter(r['type'] for r in rows)
    removed_by_type = Counter(r['type'] for r in rows if r['status'] in ('removed', 'no_record'))
    return {
        'profile': profile,
        'consent': engine.consent_given(),
        'mail_configured': engine.mail_configured(),
        'kpis': kpis,
        'pipeline': [
            {'key': 'removed', 'label': 'Removed', 'count': counts['removed']},
            {'key': 'no_record', 'label': 'No record', 'count': counts['no_record']},
            {'key': 'in_progress', 'label': 'In progress', 'count': counts['in_progress']},
            {'key': 'drafts', 'label': 'Drafts & forms', 'count': kpis['drafts']},
            {'key': 'exposed', 'label': 'Exposed', 'count': kpis['exposed']},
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
    order = {'exposed': 0, 'reappeared': 1, 'draft': 2, 'form_ready': 3, 'in_progress': 4, 'removed': 5,
             'no_record': 6, 'refused': 7, 'bounced': 8, 'id_wall': 9, 'clear': 10, 'new': 11, 'skipped': 12}
    rows.sort(key=lambda r: (order.get(r['status'], 99), r['name'].lower()))
    page = max(1, int(params.get('page', ['1'])[0] or 1))
    size = min(100, max(1, int(params.get('size', ['50'])[0] or 50)))
    total = len(rows)
    page_rows = rows[(page - 1) * size: page * size]
    if params.get('with_body', [''])[0] != '1':
        page_rows = [{k: v for k, v in r.items() if k not in ('body', 'subject')} for r in page_rows]
    return {'total': total, 'page': page, 'size': size, 'rows': page_rows}


# --- background scan --------------------------------------------------------

SCAN = {'running': False, 'done': 0, 'total': 0, 'current': '', 'found': 0, 'blocked': 0, 'log': [], 'started': 0}
SCAN_LOCK = threading.Lock()


def _scan_targets(limit):
    profile, rows = collect()
    targets = [r for r in rows if r['search_url'] and r['status'] in ('new', 'exposed', 'clear')]
    # fresh checks first: anything a report already flagged as exposed (Optery
    # exposure list, or a previous scan) is re-checked before untouched sites
    targets.sort(key=lambda r: 0 if r['status'] == 'exposed' else 1)
    return targets[:limit]


def _scan_worker(targets, profile):
    name = (profile or {}).get('name', '')
    family = name.split()[-1].lower() if name else ''
    city = ((profile or {}).get('city') or '').lower()
    try:
        for row in targets:
            with SCAN_LOCK:
                SCAN['current'] = row['name']
            url = row['search_url']
            stamp = time.strftime('%Y%m%d-%H%M%S')
            path = _shots_dir() / f"{row['key']}-{stamp}.png"
            cap = shots.capture(url, path)
            page = shots.page_text(url)
            text = (page.get('text') or '').lower()
            blocked = page.get('blocked') or (not page.get('ok'))
            if blocked:
                verdict, why = 'unresolved', 'blocked or unreadable'
                with SCAN_LOCK:
                    SCAN['blocked'] += 1
            else:
                hit = bool(family) and family in text
                verdict, why = ('found', 'name found on the page') if hit else ('clear', 'name not found on the page')
                if hit:
                    with SCAN_LOCK:
                        SCAN['found'] += 1
            if cap.get('ok'):
                store.add_snapshot(row['key'], 'before', str(path), url=url, ref=row['ref'], note=why)
            if verdict in VERDICTS:
                store.set_verdict(row['key'], verdict, note='auto scan: ' + why)
            store.add_event('scan', f"{row['name']}: {why}", broker=row['key'], ref=row['ref'])
            with SCAN_LOCK:
                SCAN['done'] += 1
                SCAN['log'].append({'broker': row['key'], 'name': row['name'], 'verdict': verdict, 'why': why})
        store.add_scan(SCAN['done'], SCAN['found'], SCAN['blocked'], 'auto scan run')
    finally:
        with SCAN_LOCK:
            SCAN['running'] = False
            SCAN['current'] = ''


def scan_start(limit=10):
    with SCAN_LOCK:
        if SCAN['running']:
            return {'started': False, 'message': 'A scan is already running'}
        profile = engine.profile()
        targets = _scan_targets(limit)
        if not targets:
            return {'started': False, 'message': 'Nothing to scan. Set your profile first, or all checkable sites are already settled.'}
        SCAN.update({'running': True, 'done': 0, 'total': len(targets), 'current': targets[0]['name'],
                     'found': 0, 'blocked': 0, 'log': [], 'started': time.time()})
    threading.Thread(target=_scan_worker, args=(targets, profile), daemon=True).start()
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
    tracked = [r for r in rows if r['status'] in ('removed', 'no_record', 'in_progress', 'draft', 'form_ready',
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
    .pill.removed,.pill.no_record{background:#dcfce7;color:#166534}.pill.exposed,.pill.reappeared{background:#fee2e2;color:#991b1b}
    .pill.in_progress{background:#dbeafe;color:#1e40af}.pill.draft,.pill.form_ready{background:#fef3c7;color:#92400e}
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
<div class="kpi"><b>{count['removed']}</b><span>Removed</span></div>
<div class="kpi"><b>{count['no_record']}</b><span>No record</span></div>
<div class="kpi"><b>{count['in_progress'] + count['draft'] + count['form_ready']}</b><span>In progress</span></div>
<div class="kpi"><b>{count['exposed'] + count['reappeared']}</b><span>Exposed</span></div>
<div class="kpi"><b>{count['new']}</b><span>Not started</span></div>
</div>
<table><thead><tr><th>Broker</th><th>Type</th><th>Status</th><th>Last state</th><th>Sent</th><th>Ref</th></tr></thead>
<tbody>{''.join(lines) or '<tr><td colspan="6">No removals recorded yet.</td></tr>'}</tbody></table>
{proof_html}
<p class="sub" style="margin-top:24px">Generated locally by OptOutHQ. A sent letter is not a deletion: "Removed" means the broker said so or you verified it.</p>
</body></html>'''


# --- HTTP -------------------------------------------------------------------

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

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path, params = parsed.path, urllib.parse.parse_qs(parsed.query)
        try:
            if path in ('/', '/index.html'):
                return self._file(STATIC / 'index.html')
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
                return self._json({**row, 'snapshots': store.snapshots(key)})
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
                g = gap.gaps(rows)
                if g.get('available'):
                    g['candidates'] = g['candidates'][:120]
                data['gaps'] = g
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

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path, body = parsed.path, self._body()
        try:
            if path == '/api/person':
                slug = people.add(body.get('name', ''), body.get('email', ''), body.get('city', ''),
                                  body.get('region', ''), body.get('country', 'United States'),
                                  body.get('place', 'us_other'), body.get('email2', ''))
                profile = engine.set_profile(body.get('name', ''), body.get('email', ''), body.get('city', ''),
                                             body.get('region', ''), body.get('country', 'United States'),
                                             body.get('place', 'us_other'), body.get('email2', ''))
                store.add_event('profile', f"Profile created for {profile.get('name')}")
                return self._json({'slug': slug, 'profile': profile})
            if path == '/api/person/switch':
                people.set_active(body.get('slug', ''))
                store.add_event('switch', f"Switched active person to {body.get('slug')}")
                return self._json(overview())
            if path == '/api/profile':
                profile = engine.set_profile(
                    body.get('name', ''), body.get('email', ''), body.get('city', ''),
                    body.get('region', ''), body.get('country', 'United States'),
                    body.get('place', 'texas'), body.get('email2', ''))
                store.add_event('profile', f"Profile saved for {profile.get('name')}")
                applied = 0
                try:
                    import optery_history
                    _, rows = collect()
                    applied = optery_history.apply(rows)
                    if applied:
                        store.add_event('optery', f'Optery report history imported automatically: {applied} broker(s) marked')
                except Exception:
                    applied = 0
                return self._json({'profile': profile, 'optery_applied': applied})
            if path == '/api/consent':
                engine.give_consent()
                store.add_event('consent', 'Accepted the warning before the first batch of letters')
                return self._json({'ok': True})
            if path == '/api/letters':
                if not engine.consent_given():
                    return self._json({'error': 'Confirm the warning first: these letters tell brokers your name and email.'}, 409)
                made = engine.draft_letters(int(body.get('limit') or 20), body.get('kind', ''), body.get('match', ''))
                for item in made:
                    store.add_event('draft', f"Letter drafted for {item['name']}", broker=item['broker'], ref=item['ref'])
                return self._json({'made': made, 'count': len(made)})
            if path == '/api/forms':
                made = engine.draft_forms(int(body.get('limit') or 10), body.get('kind', ''), body.get('match', ''))
                for item in made:
                    store.add_event('draft', f"Form sheet written for {item['name']}", broker=item['broker'], ref=item['ref'])
                return self._json({'made': made, 'count': len(made)})
            if path == '/api/sent':
                refs = body.get('refs') or []
                done = engine.mark_sent(refs if isinstance(refs, list) else [refs])
                store.add_event('sent', f'Marked {len(done)} request(s) as sent')
                return self._json({'done': done})
            if path == '/api/skip':
                done = engine.skip_broker(body.get('text', ''), bool(body.get('undo')))
                return self._json(done)
            if path == '/api/verdict':
                key, verdict = body.get('key'), body.get('verdict')
                if verdict not in VERDICTS:
                    return self._json({'error': 'verdict must be found, clear or reappeared'}, 400)
                store.set_verdict(key, verdict, body.get('note'))
                store.add_event('verdict', f"Marked {key} as {verdict}", broker=key)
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
                path = _shots_dir() / f"{key}-{time.strftime('%Y%m%d-%H%M%S')}.png"
                cap = shots.capture(url, path)
                if not cap.get('ok'):
                    return self._json({'error': cap.get('error', 'capture failed')}, 502)
                store.add_snapshot(key, body.get('kind', 'proof'), str(path), url=url, ref=row['ref'])
                # say whether the page was really readable: an "after" shot of a
                # Cloudflare wall proves nothing, so flag it instead of hiding it
                page = shots.page_text(url)
                blocked = bool(page.get('blocked') or not page.get('ok'))
                if blocked:
                    store.add_event('shot', f"Screenshot saved for {row['name']} (page blocked or unreadable)", broker=key, ref=row['ref'])
                else:
                    store.add_event('shot', f"Screenshot saved for {row['name']}", broker=key, ref=row['ref'])
                return self._json({'ok': True, 'photo': path.name, 'url': url, 'blocked': blocked})
            if path == '/api/scan/run':
                return self._json(scan_start(int(body.get('limit') or 10)))
            if path == '/api/reply':
                result = engine.read_reply(body.get('ref', ''), body.get('text', ''))
                store.add_event('reply', f"Read reply for {result.get('ref')}: {result.get('kind')}", ref=result.get('ref'))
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
                store.add_event('outcome', f'Recorded outcome for {ref}: {outcome}', ref=ref)
                return self._json({'ok': True, 'state': state_word})
            if path == '/api/optery/apply':
                import optery_history
                _, rows = collect()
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
    args = parser.parse_args()
    server = Server((args.host, args.port), Handler)
    print(f'OptOutHQ running at http://{args.host}:{args.port}  (Ctrl+C to stop)')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')


if __name__ == '__main__':
    main()
