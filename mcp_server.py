#!/usr/bin/env python3
"""OptOutHQ as an MCP (Model Context Protocol) server over stdio.

Lets an AI client (Hermes, Claude Desktop, Codex, ...) chat with the app: read
status, list brokers, draft and mark letters, hand replies to the engine, chase
overdue requests, record verdicts, run the assisted exposure scan, and read the
coverage/gap numbers — the same engine + store the browser UI and the daily cron
already drive.

Standard library only. Register with:

    hermes mcp add optouthq -- python3 ~/optout-hq/mcp_server.py

Speaks JSON-RPC 2.0, newline-delimited, on stdin/stdout.
"""

import json
import sys
import time

# Reuse the app's own join logic so the MCP tools can never drift from the
# dashboard. Importing app.py runs store.init() and pins FDB_HOME, but does not
# start the HTTP server (that only happens under __main__).
import app
import engine
import people
import store

NAME = "optouthq"
VERSION = "1.0.0"
PROTOCOL = "2024-11-05"


# --- tiny helpers -----------------------------------------------------------

def _names(rows):
    return {r['key']: r['name'] for r in rows}


def _find(rows, key):
    key = (key or '').strip()
    if not key:
        return None
    for r in rows:
        if r['key'] == key:
            return r
    # allow a name lookup (first unambiguous match)
    hits = [r for r in rows if key.lower() in r['name'].lower()]
    return hits[0] if len(hits) == 1 else None


def _draft_letters():
    reqs = engine.requests()
    out = []
    for ref, item in reqs.items():
        if item['state'] == 'draft':
            out.append({'ref': ref, 'broker': item['broker'], 'name': item['name'] if 'name' in item else item['broker'],
                        'subject': item['subject'], 'body': item['body'], 'via': item['via']})
    return out


# --- tool handlers ----------------------------------------------------------

def t_status(_args):
    ov = app.overview()
    k = ov['kpis']
    profile = ov['profile'] or {}
    followups = engine.followups()
    _, rows = app.collect()
    exposed = [{'key': r['key'], 'name': r['name'], 'search_url': r['search_url']}
               for r in rows if r.get('is_exposed')]
    overdue = [{'key': r['key'], 'name': r['name'], 'ref': r['ref'], 'due_at': r['due_at']}
               for r in rows if r.get('overdue')]
    needs = []
    if not profile:
        needs.append('No profile set — send optout_profile with name, email, city, region, place.')
    if k['exposed']:
        needs.append(f"{k['exposed']} site(s) still exposed.")
    if k['review']:
        needs.append(f"{k['review']} scanned site(s) need the person to look and decide.")
    if k['drafts']:
        needs.append(f"{k['drafts']} letter(s)/form(s) drafted and waiting to be sent.")
    if overdue:
        needs.append(f"{len(overdue)} request(s) overdue for a reminder.")
    if followups:
        needs.append(f"{len(followups)} follow-up(s) waiting to send.")
    return {
        'profile': profile,
        'consent': ov['consent'],
        'mail_configured': ov['mail_configured'],
        'kpis': k,
        'pipeline': ov['pipeline'],
        'exposed': exposed,
        'overdue': overdue,
        'followups': [{'ref': f['ref'], 'name': f['name'], 'to': f['to'], 'subject': f['subject']} for f in followups],
        'needs_attention': needs or ['Nothing outstanding.'],
    }


def t_profile(args):
    if not args.get('name'):
        return engine.profile() or {'error': 'no profile set'}
    return engine.set_profile(
        args.get('name'), args.get('email', ''), args.get('city', ''),
        args.get('region', ''), args.get('country') or 'United States',
        args.get('place'), args.get('email2', ''))


def t_people(_args):
    return {'people': people.list_people(), 'active': people.active()}


def t_person(args):
    country = args.get('country') or 'United States'
    place = engine.resolve_place(args.get('place'), args.get('region'), country)
    slug = people.add(args.get('name', ''), args.get('email', ''), args.get('city', ''),
                      args.get('region', ''), country, place, args.get('email2', ''))
    profile = engine.set_profile(args.get('name', ''), args.get('email', ''), args.get('city', ''),
                                 args.get('region', ''), country, place, args.get('email2', ''))
    store.add_event('profile', f"Profile created for {profile.get('name')} (via MCP)")
    return {'slug': slug, 'profile': profile}


def t_person_switch(args):
    people.set_active(args.get('slug', ''))
    store.add_event('switch', f"Switched active person to {args.get('slug')} (via MCP)")
    return t_status({})


def t_brokers(args):
    params = {'q': [args.get('q', '')], 'status': [args.get('status', '')],
              'type': [args.get('type', '')], 'size': [str(min(100, int(args.get('size', 50)) or 50))],
              'page': ['1']}
    return app.filtered_rows(params)


def t_broker(args):
    _, rows = app.collect()
    row = _find(rows, args.get('key') or args.get('name') or '')
    if not row:
        return {'error': 'unknown broker; try optout_brokers to find the key'}
    snapshots = store.snapshots(row['key'])
    return {**row, 'snapshots': snapshots,
            'proof_pairs': [p for p in store.proof_pairs() if p['broker'] == row['key']]}


def t_draft(args):
    if not engine.consent_given():
        return {'error': 'The person has not accepted the sharing warning yet: these letters give brokers their name and '
                         'email. Only they can accept it, on the Removals page in the browser.'}
    made = engine.draft_letters(int(args.get('limit', 20) or 20), args.get('kind', ''), args.get('match', ''))
    for item in made:
        store.add_event('draft', f"Letter drafted for {item['name']} (via MCP)", broker=item['broker'], ref=item['ref'])
    return {'made': made, 'count': len(made)}


def t_letters(_args):
    return {'letters': _draft_letters()}


def t_mark_sent(args):
    refs = args.get('refs') or []
    if isinstance(refs, str):
        refs = [refs]
    done = engine.mark_sent(refs)
    store.add_event('sent', f'Marked {len(done)} request(s) as sent (via MCP)')
    return {'done': done}


def t_reply(args):
    result = engine.read_reply(args.get('ref', ''), args.get('text', ''))
    store.add_event('reply', f"Read reply for {result.get('ref')}: {result.get('kind')} (via MCP)", ref=result.get('ref'))
    return result


def t_chase(_args):
    result = engine.chase()
    store.add_event('chase', f"Chased overdue (via MCP): {result['reminders']} reminder(s)")
    return result


def t_followups(_args):
    return {'items': engine.followups()}


def t_verdict(args):
    key, verdict = args.get('key'), args.get('verdict')
    if verdict not in ('found', 'clear', 'reappeared'):
        return {'error': 'verdict must be found, clear or reappeared'}
    store.set_verdict(key, verdict, args.get('note'))
    store.add_event('verdict', f"Marked {key} as {verdict} (via MCP)", broker=key)
    return {'ok': True}


def t_scan(args):
    return app.scan_start(int(args.get('limit', 10) or 10))


def t_coverage(_args):
    import coverage, gap
    _, rows = app.collect()
    eo = coverage.compare(rows)
    op = coverage.compare_optery(rows)
    dm = coverage.compare_deleteme(rows)
    gp = gap.gaps(rows)
    return {
        'easyoptouts': {k: eo[k] for k in ('easyoptouts_total', 'covered_count', 'missing_count', 'overlap_pct', 'source')},
        'optery_directory': {k: op[k] for k in ('total', 'matched_count', 'only_theirs_count', 'overlap_pct', 'by_tier', 'method')},
        'deleteme': {k: dm[k] for k in ('total', 'covered_count', 'missing_count', 'overlap_pct', 'our_extra_domains')},
        'gaps': {k: gp[k] for k in ('listed', 'matched', 'candidate_count', 'with_email', 'dishonorable_in_list')},
    }


def t_gaps(_args):
    import gap
    _, rows = app.collect()
    gp = gap.gaps(rows)
    top = gp['candidates'][:40]
    return {'listed': gp['listed'], 'matched': gp['matched'], 'candidate_count': gp['candidate_count'],
            'with_email': gp['with_email'], 'dishonorable_in_list': gp['dishonorable_in_list'],
            'top_candidates': [{'name': c['name'], 'domain': c['domain'], 'email': c['email'],
                                'type': c['type'], 'dishonorable': c['dishonorable']} for c in top]}


def t_add_gap(args):
    key = engine.add_broker(args.get('name', ''), args.get('email', ''), args.get('website', ''))
    store.add_event('add', f"Added {args.get('name')} from the gap worklist (via MCP)", broker=key)
    return {'ok': True, 'key': key}


def t_report(_args):
    ov = app.overview()
    _, rows = app.collect()
    k = ov['kpis']
    name = (ov['profile'] or {}).get('name', 'Not set')
    when = time.strftime('%Y-%m-%d %H:%M')
    lines = [f"# Data removal progress - {name}", f"_Generated {when}_", "",
             f"- Sites tracked: **{k['sites']}**  |  Verified gone: **{k['verified']}**  |  Broker says removed: **{k['claimed']}**  |  No record: **{k['no_record']}**",
             f"- In progress: **{k['in_progress']}**  |  Drafts & forms: **{k['drafts']}**  |  Exposed: **{k['exposed']}**",
             f"- Overdue: **{k['overdue']}**  |  Scanned: **{k['scanned']}**  |  Coverage: **{k['coverage']}%**", ""]
    exposed = [r for r in rows if r.get('is_exposed')]
    if exposed:
        lines.append("## Exposed (still listed)")
        lines += [f"- {r['name']} ({r['type']}) - {r['search_url'] or 'no search template'}" for r in exposed]
        lines.append("")
    overdue = [r for r in rows if r.get('overdue')]
    if overdue:
        lines.append("## Overdue (waiting on a reply)")
        lines += [f"- {r['name']} (ref {r['ref']})" for r in overdue]
        lines.append("")
    pairs = app.proof_pairs_named()
    if pairs:
        lines.append("## Proof pairs (before/after)")
        lines += [f"- {p['name']}: {p['before']['photo']} -> {p['after']['photo']} ({p['days']} days)" for p in pairs]
        lines.append("")
    lines.append("## Recent activity")
    lines += [f"- {e['kind']}: {e['message']}" for e in ov['events'][:15]]
    lines.append("")
    lines.append("_A sent letter is not a deletion. 'Broker says removed' is their claim; 'Verified gone' means the person looked afterwards._")
    return {'markdown': '\n'.join(lines)}


# --- MCP wire protocol ------------------------------------------------------

TOOLS = [
    ('optout_status', 'Overall progress, KPIs and what needs attention today.', {},
     t_status),
    ('optout_profile', 'Read the current profile, or set name/email/city/region/place.',
     {'name': {'type': 'string'}, 'email': {'type': 'string'}, 'city': {'type': 'string'},
      'region': {'type': 'string'}, 'country': {'type': 'string'}, 'place': {'type': 'string'},
      'email2': {'type': 'string'}}, t_profile),
    ('optout_people', 'List the people in this install and which is active.',
     {}, t_people),
    ('optout_person', 'Add a new person and make them active (name, email, city, region, place).',
     {'name': {'type': 'string'}, 'email': {'type': 'string'}, 'city': {'type': 'string'},
      'region': {'type': 'string'}, 'country': {'type': 'string'}, 'place': {'type': 'string'},
      'email2': {'type': 'string'}}, t_person),
    ('optout_person_switch', 'Switch the active person by slug (from optout_people).',
     {'slug': {'type': 'string'}}, t_person_switch),
    ('optout_brokers', 'Search/filter the broker list. Returns name, key, status, type, email.',
     {'q': {'type': 'string'}, 'status': {'type': 'string'}, 'type': {'type': 'string'},
      'size': {'type': 'integer'}}, t_brokers),
    ('optout_broker', 'Full detail for one broker: state, request log, snapshots, proof pairs.',
     {'key': {'type': 'string'}, 'name': {'type': 'string'}}, t_broker),
    ('optout_draft_letters', 'Draft removal letters. The person must first accept the sharing warning in the browser.',
     {'limit': {'type': 'integer'}, 'kind': {'type': 'string'}, 'match': {'type': 'string'}}, t_draft),
    ('optout_letters', 'List the draft letters and forms waiting to be sent, with their bodies.',
     {}, t_letters),
    ('optout_mark_sent', 'Mark requests as sent by reference.',
     {'refs': {'type': 'array', 'items': {'type': 'string'}}}, t_mark_sent),
    ('optout_reply', 'Hand a broker reply to the engine: it classifies it, updates state, drafts a counter.',
     {'ref': {'type': 'string'}, 'text': {'type': 'string'}}, t_reply),
    ('optout_chase', 'Draft reminders for overdue requests and list where to complain.', {}, t_chase),
    ('optout_followups', 'List queued follow-up mail (reminders, counters) not yet sent.', {}, t_followups),
    ('optout_verdict', 'Record what the person says they saw on a broker\'s site: found, clear or reappeared. Never decide this from a scan hint.',
     {'key': {'type': 'string'}, 'verdict': {'type': 'string'}, 'note': {'type': 'string'}}, t_verdict),
    ('optout_scan', 'Run the assisted exposure scan on up to N checkable sites. It saves screenshots and hints; only the person decides.',
     {'limit': {'type': 'integer'}}, t_scan),
    ('optout_coverage', 'Coverage comparison numbers vs EasyOptOuts, Optery, DeleteMe and the gap worklist.',
     {}, t_coverage),
    ('optout_gaps', 'Top coverage-gap candidates with privacy emails, from Optery\'s open directory.',
     {}, t_gaps),
    ('optout_add_gap', 'Add one gap-candidate broker to the list by name + email.',
     {'name': {'type': 'string'}, 'email': {'type': 'string'}, 'website': {'type': 'string'}}, t_add_gap),
    ('optout_report', 'A markdown progress report: KPIs, exposed, overdue, proof pairs, activity.',
     {}, t_report),
]


def _tool_definitions():
    return [
        {'name': name, 'description': desc,
         'inputSchema': {'type': 'object', 'properties': schema or {}, 'additionalProperties': False}}
        for name, desc, schema, _fn in TOOLS
    ]


def _dispatch_tool(name, arguments):
    for tool_name, _desc, _schema, fn in TOOLS:
        if tool_name == name:
            return fn(arguments or {})
    return {'error': f'unknown tool: {name}'}


def _send(payload):
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + '\n')
    sys.stdout.flush()


def main():
    handlers = {
        'initialize': lambda msg: {
            'protocolVersion': PROTOCOL,
            'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': {'name': NAME, 'version': VERSION},
        },
        'ping': lambda _msg: {},
        'tools/list': lambda _msg: {'tools': _tool_definitions()},
        'tools/call': lambda msg: _handle_call(msg),
    }
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        method = msg.get('method')
        msg_id = msg.get('id')
        if method == 'notifications/initialized' or (method is None and 'id' not in msg):
            continue
        handler = handlers.get(method)
        if handler is None:
            _send({'jsonrpc': '2.0', 'id': msg_id, 'error': {'code': -32601, 'message': f'Method not found: {method}'}})
            continue
        try:
            _send({'jsonrpc': '2.0', 'id': msg_id, 'result': handler(msg)})
        except engine.EngineError as problem:
            _send({'jsonrpc': '2.0', 'id': msg_id, 'error': {'code': -32000, 'message': str(problem)}})
        except Exception as problem:  # keep the server alive, tell the client
            _send({'jsonrpc': '2.0', 'id': msg_id,
                   'error': {'code': -32603, 'message': f'{type(problem).__name__}: {problem}'}})


def _handle_call(msg):
    params = msg.get('params', {}) or {}
    name = params.get('name', '')
    arguments = params.get('arguments') or {}
    with people.acting_as(people.active()):      # one person per call, whoever is switched to meanwhile
        result = _dispatch_tool(name, arguments)
    if isinstance(result, dict) and 'error' in result and set(result.keys()) == {'error'}:
        return {'content': [{'type': 'text', 'text': result['error']}], 'isError': True}
    return {'content': [{'type': 'text', 'text': json.dumps(result, ensure_ascii=False, default=str)}]}


if __name__ == '__main__':
    main()
