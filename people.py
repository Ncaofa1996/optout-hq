"""Per-person data folders and an active-person pointer.

Every person gets their own engine home (fdb_home), their own SQLite app.db and
their own screenshots folder under data/people/<slug>/. The registry
(data/people.json) remembers the people and which one is active; the app, the
MCP server and the cron all work on the active person.

The engine reads FDB_HOME from the environment on every storage call (it does
not cache it), so switching the active person and re-setting FDB_HOME is enough
to redirect the vendored engine - no reload needed.
"""

import json
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
REGISTRY = DATA / 'people.json'
LOCK = threading.RLock()


def _load():
    if REGISTRY.exists():
        try:
            reg = json.loads(REGISTRY.read_text(encoding='utf-8'))
            if isinstance(reg, dict) and 'people' in reg:
                return reg
        except (ValueError, OSError):
            pass
    return {'active': None, 'people': {}}


def _save(reg):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = REGISTRY.with_suffix('.tmp')
    tmp.write_text(json.dumps(reg, indent=1, ensure_ascii=False), encoding='utf-8')
    tmp.replace(REGISTRY)


def slugify(name):
    slug = re.sub(r'[^a-z0-9]+', '-', (name or '').lower()).strip('-')
    return slug or 'person'


def list_people():
    reg = _load()
    out = [{'slug': slug, **person} for slug, person in reg['people'].items()]
    out.sort(key=lambda p: (p.get('name') or '').lower())
    return out


def get(slug):
    return _load()['people'].get(slug)


def active():
    return _load().get('active')


def person_dir(slug):
    return DATA / 'people' / slug


def person_home(slug):
    return DATA / 'people' / slug / 'fdb_home'


def person_db(slug):
    return DATA / 'people' / slug / 'app.db'


def person_shots(slug):
    return DATA / 'people' / slug / 'shots'


def set_active(slug):
    with LOCK:
        reg = _load()
        if slug and slug not in reg['people']:
            raise KeyError('no such person: ' + slug)
        reg['active'] = slug
        _save(reg)


def add(name, email, city, region, country, place, email2='', slug=None):
    with LOCK:
        reg = _load()
        slug = slug or slugify(name)
        base, n = slug, 2
        while slug in reg['people']:
            slug = f'{base}-{n}'
            n += 1
        reg['people'][slug] = {
            'name': name, 'email': email, 'city': city, 'region': region,
            'country': country, 'place': place, 'email2': email2 or '',
            'created': time.time(),
        }
        reg['active'] = slug
        _save(reg)
        return slug
