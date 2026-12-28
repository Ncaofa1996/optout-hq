"""Optery history imported from saved Optery reports (data_sources/optery_reports/parsed.json).

The PDFs give summary counts plus two itemized lists: 11 brokers removed
(Removal Report, May 2026) and 15 exposed profiles still found (Exposure Report,
July 2026). Items are matched to this app's broker list by name, which is
approximate; anything unmatched is reported as unmatched rather than guessed.
"""

import json
import re
from pathlib import Path

import store

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'data_sources' / 'optery_reports' / 'parsed.json'
_CACHE = {'data': None}


def _norm(name):
    text = re.sub(r'\(.*?\)', ' ', (name or '').lower())
    text = re.sub(r'\b(llc|inc|corp|corporation|ltd|limited|co|company|gmbh|plc|lp|llp|the|group|holdings)\b', ' ', text)
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def load():
    if _CACHE['data'] is None:
        _CACHE['data'] = json.loads(SOURCE.read_text(encoding='utf-8'))
    return _CACHE['data']


def _hosts(broker):
    out = set()
    for part in re.split(r'[;,\s|/]+', ' '.join([broker.get('website') or '', broker.get('rights_url') or ''])):
        host = re.sub(r'^https?://', '', part.strip().lower()).split('/')[0]
        host = re.sub(r'^www\.', '', host)
        if re.fullmatch(r'[a-z0-9-]+(\.[a-z0-9-]+)+', host):
            out.add(host)
    return out


def _find(catalogue, items):
    by_norm, by_stem = {}, {}
    for broker in catalogue:
        key = _norm(broker['name'])
        if key:
            by_norm.setdefault(key, {})[broker['key']] = broker
        for host in _hosts(broker):
            by_stem.setdefault(host.split('.')[0], {})[broker['key']] = broker
    out = []
    for item in items:
        name = item['name']
        fits = by_norm.get(_norm(name)) or {}
        if not fits:
            # domain-style names ("PropertyRecord.com") and smashed names
            # ("Public Data Check" -> publicdatacheck) are looked up against
            # the broker websites' stems. No token-overlap guessing.
            stem = name.lower().strip().rstrip('.')
            candidates = {stem.split('.')[0]} if '.' in stem else set()
            candidates.add(_norm(name).replace(' ', ''))
            for one in candidates:
                fits = {**fits, **by_stem.get(one, {})}
        hit = next(iter(fits.values())) if len(fits) == 1 else None      # a name that fits several is not a match
        out.append({**item, 'broker': {'key': hit['key'], 'name': hit['name']} if hit else None,
                    'could_be': [] if hit else [f['name'] for f in fits.values()]})
    return out


def summary(catalogue):
    """The report history, or None when no report was imported (the folder is private, so a fresh copy has none)."""
    if not SOURCE.exists():
        return None
    data = load()
    removed = _find(catalogue, data['removal_report']['itemized'])
    exposed = _find(catalogue, data['exposure_report']['items'])
    applied = {k: v['verdict'] for k, v in store.extras().items() if v.get('verdict')}
    return {
        'progress_update': data['progress_update'],
        'removal_report': {k: v for k, v in data['removal_report'].items() if k != 'itemized'},
        'exposure_report': {k: v for k, v in data['exposure_report'].items() if k != 'items'},
        'removed_items': removed,
        'exposed_items': exposed,
        'matched_exposed': sum(1 for i in exposed if i['broker']),
        'matched_removed': sum(1 for i in removed if i['broker']),
        'applied': len(applied),
    }


def apply(catalogue):
    """Write the two itemized lists into the tracker: removed -> clear, exposed -> found.
    A verdict you set yourself is kept."""
    if not SOURCE.exists():
        return 0
    data = load()
    changed = 0
    for item in _find(catalogue, data['exposure_report']['items']):
        if item['broker']:
            if not store.set_verdict(item['broker']['key'], 'found', 'Optery exposure report 2026-07-30 (' + item['tier'] + ')', by='optery'):
                continue
            store.add_event('optery', f"Optery reported exposed: {item['name']}", broker=item['broker']['key'])
            changed += 1
    for item in _find(catalogue, data['removal_report']['itemized']):
        if item['broker']:
            if not store.set_verdict(item['broker']['key'], 'clear', 'Optery removal report 2026-05 (' + item['tier'] + ')', by='optery'):
                continue
            store.add_event('optery', f"Optery reported removed: {item['name']}", broker=item['broker']['key'])
            changed += 1
    return changed
