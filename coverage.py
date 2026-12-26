"""Coverage comparison against EasyOptOuts' published site list.

EasyOptOuts (easyoptouts.com/pricing, $19.99/yr) publishes the sites it covers.
The domains were captured from easyoptouts.com/sites on 2026-12-26 and are kept
in data_sources/easyoptouts_domains.json. We match them against the domains in
the engine's broker list to show what the two lists each have and what only
EasyOptOuts lists.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'data_sources' / 'easyoptouts_domains.json'
_CACHE = {'data': None}


def _reg(host):
    parts = host.lower().strip('.').split('.')
    if len(parts) < 2:
        return host
    if parts[-1] in ('us', 'uk') and len(parts) >= 3:
        return '.'.join(parts[-3:])
    return '.'.join(parts[-2:])


def _domains(text):
    return {_reg(tok) for tok in re.findall(r'[a-z0-9][a-z0-9.-]*\.[a-z]{2,}', (text or '').lower())}


def broker_domains(broker):
    blob = ' '.join([
        broker.get('website', '') or '',
        broker.get('rights_url', '') or '',
        (broker.get('email', '') or '').split('@')[-1] if broker.get('email') else '',
    ])
    return _domains(blob)


def compare(catalogue):
    if _CACHE['data'] is not None:
        return _CACHE['data']
    try:
        listed = json.loads(SOURCE.read_text(encoding='utf-8'))
    except OSError:
        return {'available': False, 'error': 'data_sources/easyoptouts_domains.json not found'}
    index = {}
    for broker in catalogue:
        for domain in broker_domains(broker):
            index.setdefault(domain, []).append({'key': broker['key'], 'name': broker['name'], 'status': broker.get('status', 'new')})
    covered, missing = [], []
    for domain in sorted(set(listed)):
        if domain in index:
            covered.append({'domain': domain, 'brokers': index[domain][:3]})
        else:
            missing.append(domain)
    our_domains = set(index)
    result = {
        'available': True,
        'easyoptouts_total': len(set(listed)),
        'covered_count': len(covered),
        'missing_count': len(missing),
        'overlap_pct': round(100 * len(covered) / max(1, len(set(listed))), 1),
        'covered': covered,
        'missing': missing,
        'our_extra_domains': len(our_domains - set(listed)),
        'source': 'easyoptouts.com/sites, captured 2026-12-26',
    }
    _CACHE['data'] = result
    return result


OPTERY_SOURCE = ROOT / 'data_sources' / 'optery_directory.json'
_OPTERY_CACHE = {'data': None}


def _norm(name):
    text = re.sub(r'\(.*?\)', ' ', (name or '').lower())
    text = re.sub(r'\b(llc|inc|corp|corporation|ltd|limited|co|company|gmbh|plc|lp|llp|the|group|holdings)\b', ' ', text)
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def compare_optery(catalogue):
    """Name-based match against Optery's public directory (optery.com/data-brokers).
    Names, not domains, so this is approximate: a match means the two lists
    describe the same company, not that the same record is covered."""
    if _OPTERY_CACHE['data'] is not None:
        return _OPTERY_CACHE['data']
    try:
        listed = json.loads(OPTERY_SOURCE.read_text(encoding='utf-8'))
    except OSError:
        return {'available': False, 'error': 'data_sources/optery_directory.json not found'}
    ours = {}
    for broker in catalogue:
        key = _norm(broker['name'])
        if key:
            ours.setdefault(key, []).append(broker)
    matched, only_theirs = [], []
    for row in listed:
        key = _norm(row.get('name', ''))
        hit = ours.get(key)
        if not hit and len(key) >= 5:
            # only compare against names of a similar length: short normalised
            # tokens like "data" or "itl" match half the directory
            hit = next((v for k, v in ours.items() if len(k) >= 5 and (key in k or k in key)), None)
        if hit:
            matched.append({'name': row.get('name'), 'tier': row.get('covered'), 'type': row.get('type'),
                            'href': row.get('href'), 'brokers': [{'key': b['key'], 'name': b['name']} for b in hit[:2]]})
        else:
            only_theirs.append({'name': row.get('name'), 'tier': row.get('covered'), 'type': row.get('type'),
                                'href': row.get('href')})
    listed_names = {_norm(r.get('name', '')) for r in listed}
    ours_extra = sum(1 for k in ours if k not in listed_names)
    from collections import Counter
    tiers = Counter(r.get('tier', '') for r in matched)
    types = Counter(r.get('type', '') for r in matched)
    result = {
        'available': True,
        'total': len(listed),
        'matched_count': len(matched),
        'only_theirs_count': len(only_theirs),
        'overlap_pct': round(100 * len(matched) / max(1, len(listed)), 1),
        'matched': matched,
        'only_theirs': only_theirs,
        'ours_extra': ours_extra,
        'by_tier': dict(tiers),
        'by_type': dict(types),
        'source': 'optery.com/data-brokers, captured 2026-12-26 (public directory, 954 profiles)',
        'method': 'name match, approximate',
    }
    _OPTERY_CACHE['data'] = result
    return result


DELETEME_SOURCE = ROOT / 'data_sources' / 'deleteme_domains.json'
_DELETEME_CACHE = {'data': None}


def compare_deleteme(catalogue):
    """DeleteMe publishes its list as domains (joindeleteme.com/sites-we-remove-from)."""
    if _DELETEME_CACHE['data'] is not None:
        return _DELETEME_CACHE['data']
    try:
        listed = json.loads(DELETEME_SOURCE.read_text(encoding='utf-8'))
    except OSError:
        return {'available': False, 'error': 'data_sources/deleteme_domains.json not found'}
    index = {}
    for broker in catalogue:
        for domain in broker_domains(broker):
            index.setdefault(domain, []).append({'key': broker['key'], 'name': broker['name'],
                                                 'status': broker.get('status', 'new')})
    covered, missing = [], []
    for domain in sorted(set(listed)):
        if domain in index:
            covered.append({'domain': domain, 'brokers': index[domain][:3]})
        else:
            missing.append(domain)
    result = {
        'available': True,
        'publisher': 'DeleteMe',
        'total': len(set(listed)),
        'covered_count': len(covered),
        'missing_count': len(missing),
        'overlap_pct': round(100 * len(covered) / max(1, len(set(listed))), 1),
        'covered': covered,
        'missing': missing,
        'our_extra_domains': len(set(index) - set(listed)),
        'source': 'joindeleteme.com/sites-we-remove-from, captured 2026-12-26 (page says 969 brokers; 957 domains parsed)',
        # Incogni advertises 420+ brokers but publishes no enumerable list (its
        # /data-brokers URL redirects to a blog guide covering 85+), so it can be
        # cited for scale but not compared domain by domain.
        'incogni': {'claimed_brokers': 420, 'list_published': False,
                    'note': 'incogni.com claims 420+ data brokers; no public list to compare against'},
    }
    _DELETEME_CACHE['data'] = result
    return result
