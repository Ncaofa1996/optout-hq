"""Per-person data folders and an active-person pointer.

Every person gets their own engine home (fdb_home), their own SQLite app.db and
their own screenshots folder under data/people/<slug>/. The registry
(data/people.json) remembers the people and which one is active; the app, the
MCP server and the cron all work on the active person.

The engine reads FDB_HOME from the environment on every storage call (it does
not cache it), so switching the active person and re-setting FDB_HOME is enough
to redirect the vendored engine - no reload needed.
"""

import contextlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('OPTOUT_HQ_DATA') or ROOT / 'data')   # the tests point this at a temporary folder
REGISTRY = DATA / 'people.json'
LOCK = threading.RLock()
os.umask(0o077)      # whatever this app writes, screenshots included, only you can read
_PINNED = threading.local()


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


def protect():
    """Close files an earlier version left readable to other accounts on this computer."""
    if os.name != 'posix' or not DATA.exists():
        return
    for path in [DATA, *DATA.rglob('*')]:
        if not path.is_symlink():
            path.chmod(0o700 if path.is_dir() else 0o600)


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
    """The person this thread works for: the pinned one, or else the one selected in the app."""
    slug = getattr(_PINNED, 'slug', None)
    return slug if slug is not None else _load().get('active')


@contextlib.contextmanager
def acting_as(slug):
    """Keep this thread on one person, whoever is selected in the meantime.
    A request, a scan and the daily run each start with this, so a switch
    halfway through can never send one person's results to another."""
    before = getattr(_PINNED, 'slug', None)
    _PINNED.slug = slug
    try:
        yield
    finally:
        _PINNED.slug = before


def person_dir(slug):
    return DATA / 'people' / slug


def person_home(slug):
    return DATA / 'people' / slug / 'fdb_home'


def person_db(slug):
    return DATA / 'people' / slug / 'app.db'


def person_shots(slug):
    return DATA / 'people' / slug / 'shots'


def _follow(slug):
    """The thread that switches or adds a person carries on with that person."""
    if getattr(_PINNED, 'slug', None) is not None:
        _PINNED.slug = slug


def set_active(slug):
    with LOCK:
        reg = _load()
        if slug and slug not in reg['people']:
            raise KeyError('no such person: ' + slug)
        reg['active'] = slug
        _save(reg)
        _follow(slug)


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
        _follow(slug)
        return slug


def update(slug, **details):
    """Keep the list of people in step with an edited profile."""
    with LOCK:
        reg = _load()
        if slug in reg['people']:
            reg['people'][slug].update(details)
            _save(reg)


def forget(slug, back_to=None):
    """Undo add() when the rest of setting a person up failed."""
    with LOCK:
        reg = _load()
        reg['people'].pop(slug, None)
        reg['active'] = back_to
        _save(reg)
        if getattr(_PINNED, 'slug', None) is not None:
            _PINNED.slug = back_to
        shutil.rmtree(person_dir(slug), ignore_errors=True)
