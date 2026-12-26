"""Coverage gaps: brokers other services list that the engine's registry does not.

Source: Optery's open-source directory
(github.com/optery/optery-data-brokers-directory, 942 brokers with website,
privacy email, opt-out URL and type), captured 2026-12-26 into
data_sources/optery_github_brokers.json.

The engine can take a broker that no list of its own carries:
roster.add_broker(state, name, email, website) saves it as key 'me-xxxx' and it
then appears in the catalogue like any other. A privacy email is required, which
is why only candidates that carry one are offered for adding.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'data_sources' / 'optery_github_brokers.json'

TIER_ORDER = {'Core': 0, 'Extended': 1, 'Ultimate': 2, 'Custom Removals': 3}

DISHONORABLE_SOURCE = ROOT / 'data_sources' / 'optery_dishonorable.json'
_BAD_CACHE = {}


def dishonorable():
    """Lower-cased names Optery calls dishonorable (expect obstruction from them)."""
    if 'names' not in _BAD_CACHE:
        try:
            data = json.loads(DISHONORABLE_SOURCE.read_text(encoding='utf-8'))
            names = {n.strip().lower() for n in data.get('not_covered_by_optery', []) if n.strip()}
        except OSError:
            names = set()
        _BAD_CACHE['names'] = names
    return _BAD_CACHE['names']


def is_dishonorable(name):
    def flat(value):
        return re.sub(r'[^a-z0-9]+', '', (value or '').lower())
    low = flat(name)
    if not low:
        return False
    return any(low == flat(bad) or (flat(bad).split('.')[0] and flat(bad).split('.')[0] in low)
               for bad in dishonorable())


def _host(value):
    host = (value or '').strip().lower()
    host = re.sub(r'^https?://', '', host).split('/')[0]
    return re.sub(r'^www\.', '', host)


def _index(catalogue):
    hosts = set()
    for broker in catalogue:
        blobs = [broker.get('website') or '', broker.get('rights_url') or '',
                 (broker.get('email') or '').split('@')[-1]]
        for blob in blobs:
            for token in re.split(r'[;,\s]+', blob):
                host = _host(token)
                if '.' in host:
                    hosts.add(host)
    return hosts


def gaps(catalogue):
    """Brokers Optery's open directory lists that this list does not cover."""
    try:
        listed = json.loads(SOURCE.read_text(encoding='utf-8'))
    except OSError:
        return {'available': False, 'error': 'data_sources/optery_github_brokers.json not found'}
    index = _index(catalogue)
    matched, candidates = 0, []
    for entry in listed:
        domain = _host(entry.get('website'))
        mail_host = _host((entry.get('email') or '').split('@')[-1]) if entry.get('email') else ''
        if (domain and domain in index) or (mail_host and mail_host in index):
            matched += 1
            continue
        candidates.append({
            'name': entry.get('title', ''),
            'website': entry.get('website', ''),
            'domain': domain,
            'email': entry.get('email', ''),
            'opt_out_url': entry.get('opt_out_url') or entry.get('opt_out_guide_url') or '',
            'type': entry.get('type', ''),
            'tier': entry.get('optery_support_tier', ''),
            'dishonorable': is_dishonorable(entry.get('title', '')),
        })
    candidates.sort(key=lambda c: (0 if c['email'] else 1, TIER_ORDER.get(c['tier'], 9),
                                   c['name'].lower()))
    flagged = [b['name'] for b in catalogue if is_dishonorable(b.get('name'))]
    return {
        'available': True,
        'listed': len(listed),
        'matched': matched,
        'candidate_count': len(candidates),
        'with_email': sum(1 for c in candidates if c['email']),
        'candidates': candidates,
        'dishonorable_in_list': sorted(set(flagged)),
        'source': 'github.com/optery/optery-data-brokers-directory data-brokers.json, captured 2026-12-26',
    }
