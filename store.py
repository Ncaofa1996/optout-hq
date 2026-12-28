"""App-level progress store (SQLite): activity log, exposure verdicts, proof
snapshots and scan runs. The engine's own request history stays in
data/fdb_home/state.json and is never duplicated here."""

import contextlib
import datetime
import sqlite3
import threading
import time

import people

DATA = people.DATA
LOCK = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    kind TEXT NOT NULL,
    broker TEXT,
    ref TEXT,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS extras (
    broker TEXT PRIMARY KEY,
    verdict TEXT,
    verdict_at REAL,
    note TEXT,
    priority INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    broker TEXT NOT NULL,
    ref TEXT,
    kind TEXT NOT NULL,
    path TEXT NOT NULL,
    url TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    checked INTEGER,
    found INTEGER,
    blocked INTEGER,
    note TEXT
);
CREATE TABLE IF NOT EXISTS site_checks (
    site TEXT PRIMARY KEY,
    at REAL NOT NULL,
    result TEXT NOT NULL,
    submitted_at REAL,
    note TEXT
);
CREATE TABLE IF NOT EXISTS lookups (
    site TEXT PRIMARY KEY,
    at REAL NOT NULL,
    answer TEXT NOT NULL
);
"""


# Columns added since the first version. Older databases get them on opening.
ADDED = {'verdict_by': 'TEXT', 'suggestion': 'TEXT', 'suggestion_at': 'REAL', 'suggestion_why': 'TEXT'}
SCAN_NOTE = 'auto scan: '
VERSION = 5      # raise this, and add a step to _upgrade, whenever saved data changes shape


def _db_path():
    slug = people.active()
    return people.person_db(slug) if slug else (DATA / 'scratch.db')


def _connect():
    db = _db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db, timeout=10)
    conn.row_factory = sqlite3.Row
    if conn.execute('PRAGMA user_version').fetchone()[0] < VERSION:
        _upgrade(conn, db)
    return conn


def _upgrade(conn, db):
    """Bring a database up to date, after saving a copy of an existing one beside it."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'extras'").fetchone():
        copy = db.with_name(f'{db.stem}.before-upgrade-{time.strftime("%Y%m%d-%H%M%S")}.db')
        with contextlib.closing(sqlite3.connect(copy)) as target:
            conn.backup(target)
    conn.executescript(SCHEMA)
    if 'submitted_at' not in {r['name'] for r in conn.execute('PRAGMA table_info(site_checks)')}:
        conn.execute('ALTER TABLE site_checks ADD COLUMN submitted_at REAL')
        conn.execute("UPDATE site_checks SET submitted_at = at WHERE result = 'submitted'")
        conn.commit()
    have = {r['name'] for r in conn.execute('PRAGMA table_info(extras)')}
    if 'verdict_by' not in have:
        _verdicts_with_authors(conn, have)
    with conn:
        # pictures of a block page were once saved as proof
        conn.execute("UPDATE snapshots SET kind = 'blocked' WHERE note IN ('blocked or unreadable', 'page blocked or unreadable')")
        conn.execute("UPDATE snapshots SET kind = 'blocked' WHERE EXISTS (SELECT 1 FROM events e WHERE e.kind = 'shot' "
                     "AND e.broker = snapshots.broker AND e.message LIKE '%(page blocked or unreadable)' "
                     "AND e.ts BETWEEN snapshots.ts AND snapshots.ts + 60)")
        conn.execute(f'PRAGMA user_version = {VERSION}')


def _verdicts_with_authors(conn, have):
    """The first version let the scan write verdicts, with no record of who decided.
    Its guesses become suggestions. A verdict a person set is kept: the app logged
    a 'verdict' event at the same moment, even when the scan's note stayed behind."""
    with conn:
        for name, kind in ADDED.items():
            if name not in have:
                conn.execute(f'ALTER TABLE extras ADD COLUMN {name} {kind}')
        for r in conn.execute('SELECT broker, verdict, verdict_at, note FROM extras WHERE verdict IS NOT NULL').fetchall():
            note, at = r['note'] or '', r['verdict_at'] or 0
            by_hand = conn.execute("SELECT 1 FROM events WHERE kind = 'verdict' AND broker = ? AND ABS(ts - ?) < 5",
                                   (r['broker'], at)).fetchone()
            if note.startswith(SCAN_NOTE) and not by_hand:
                seen = 'name_seen' if r['verdict'] == 'found' else 'name_not_seen'
                conn.execute('UPDATE extras SET verdict = NULL, verdict_at = NULL, note = NULL, '
                             'suggestion = ?, suggestion_at = ?, suggestion_why = ? WHERE broker = ?',
                             (seen, at, note[len(SCAN_NOTE):], r['broker']))
            else:
                by = 'optery' if note.startswith('Optery ') and not by_hand else 'person'
                conn.execute('UPDATE extras SET verdict_by = ? WHERE broker = ?', (by, r['broker']))


@contextlib.contextmanager
def _open():
    """One transaction, and the file closed afterwards."""
    conn = _connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init():
    with LOCK:
        _connect().close()


def add_event(kind, message, broker=None, ref=None):
    with LOCK, _open() as conn:
        conn.execute('INSERT INTO events (ts, kind, broker, ref, message) VALUES (?,?,?,?,?)',
                     (time.time(), kind, broker, ref, message))


def events(limit=25, kinds=(), skip=0):
    """The history, newest first. `kinds` keeps it to those."""
    only = f"WHERE kind IN ({','.join('?' * len(kinds))}) " if kinds else ''
    with LOCK, _open() as conn:
        rows = conn.execute('SELECT ts, kind, broker, ref, message FROM events ' + only + 'ORDER BY id DESC LIMIT ? OFFSET ?',
                            (*kinds, limit, skip)).fetchall()
        return [dict(r) for r in rows]


def event_count():
    with LOCK, _open() as conn:
        return conn.execute('SELECT COUNT(*) FROM events').fetchone()[0]


def activity(days=30):
    """Events per day, oldest first, ending today. Days are this computer's own."""
    today = datetime.date.fromtimestamp(time.time())
    wanted = [(today - datetime.timedelta(days=back)).isoformat() for back in range(days - 1, -1, -1)]
    with LOCK, _open() as conn:
        counts = {r['day']: r['n'] for r in conn.execute(
            "SELECT date(ts, 'unixepoch', 'localtime') AS day, COUNT(*) AS n FROM events WHERE ts >= ? GROUP BY 1",
            (time.time() - (days + 1) * 86400,))}
    return [{'day': day, 'count': counts.get(day, 0)} for day in wanted]


def extras():
    with LOCK, _open() as conn:
        return {r['broker']: dict(r) for r in conn.execute('SELECT * FROM extras')}


def get_extra(broker):
    with LOCK, _open() as conn:
        row = conn.execute('SELECT * FROM extras WHERE broker = ?', (broker,)).fetchone()
        return dict(row) if row else None


def set_verdict(broker, verdict, note=None, by='person'):
    """What a person saw, or what an imported report said. A person's own verdict
    is only ever replaced by a person. Returns whether it was saved."""
    with LOCK, _open() as conn:
        row = conn.execute('SELECT verdict, verdict_by, note FROM extras WHERE broker = ?', (broker,)).fetchone()
        if row and row['verdict'] and row['verdict_by'] == 'person' and by != 'person':
            return False
        kept_note = row['note'] if row and note is None else note
        conn.execute('INSERT INTO extras (broker, verdict, verdict_at, verdict_by, note) VALUES (?,?,?,?,?) '
                     'ON CONFLICT(broker) DO UPDATE SET verdict=excluded.verdict, verdict_at=excluded.verdict_at, '
                     'verdict_by=excluded.verdict_by, note=excluded.note',
                     (broker, verdict, time.time() if verdict else None, by, kept_note))
        return True


def set_suggestion(broker, suggestion, why):
    """What the scan noticed: name_seen, name_not_seen or blocked. Never a verdict:
    a namesake, a "no results" page and a dead page can all look like an answer."""
    with LOCK, _open() as conn:
        conn.execute('INSERT INTO extras (broker, suggestion, suggestion_at, suggestion_why) VALUES (?,?,?,?) '
                     'ON CONFLICT(broker) DO UPDATE SET suggestion=excluded.suggestion, '
                     'suggestion_at=excluded.suggestion_at, suggestion_why=excluded.suggestion_why',
                     (broker, suggestion, time.time(), why))


def set_note(broker, note):
    with LOCK, _open() as conn:
        conn.execute('INSERT INTO extras (broker, note) VALUES (?,?) '
                     'ON CONFLICT(broker) DO UPDATE SET note=excluded.note', (broker, note))


def add_snapshot(broker, kind, path, url=None, ref=None, note=None):
    with LOCK, _open() as conn:
        cur = conn.execute('INSERT INTO snapshots (ts, broker, ref, kind, path, url, note) VALUES (?,?,?,?,?,?,?)',
                           (time.time(), broker, ref, kind, path, url, note))
        return cur.lastrowid


def snapshots(broker=None):
    with LOCK, _open() as conn:
        if broker:
            rows = conn.execute('SELECT * FROM snapshots WHERE broker = ? ORDER BY id DESC', (broker,)).fetchall()
        else:
            rows = conn.execute('SELECT * FROM snapshots ORDER BY id DESC LIMIT 200').fetchall()
        return [dict(r) for r in rows]


def proof_pairs():
    """Before/after screenshot pairs: an exposure shot ('before') and a later
    proof shot ('after') of the same broker."""
    with LOCK, _open() as conn:
        rows = [dict(r) for r in conn.execute('SELECT * FROM snapshots ORDER BY ts ASC, id ASC')]
    by = {}
    for r in rows:
        by.setdefault(r['broker'], []).append(r)
    pairs = []
    for broker, items in by.items():
        before = [s for s in items if s['kind'] == 'before']
        after = [s for s in items if s['kind'] == 'after']
        if not before or not after:
            continue
        last_after = after[-1]
        earlier = [s for s in before if s['ts'] <= last_after['ts']]
        if earlier:
            pairs.append({'broker': broker, 'before': earlier[-1], 'after': last_after,
                          'days': round((last_after['ts'] - earlier[-1]['ts']) / 86400, 1)})
    pairs.sort(key=lambda p: p['after']['ts'], reverse=True)
    return pairs


def site_checks():
    """What the person found on the first 15 sites: {site: {result, at, submitted_at, note}}."""
    with LOCK, _open() as conn:
        return {r['site']: dict(r) for r in conn.execute('SELECT * FROM site_checks')}


def set_site_check(site, result, note=None):
    """Record a check with today's date. A note that is not given stays as it is, and so does
    the date of the first request while there is one."""
    now = time.time()
    with LOCK, _open() as conn:
        old = conn.execute('SELECT * FROM site_checks WHERE site = ?', (site,)).fetchone()
        note = (old['note'] if old else '') if note is None else note
        first = old['submitted_at'] if old else None
        submitted = {'submitted': first or now, 'unclear': first, 'confirmed': first}.get(result)
        conn.execute('INSERT OR REPLACE INTO site_checks (site, at, result, submitted_at, note) VALUES (?,?,?,?,?)',
                     (site, now, result, submitted, note))


def set_site_note(site, note):
    """Change only the note. The check and its date stay."""
    with LOCK, _open() as conn:
        conn.execute("INSERT INTO site_checks (site, at, result, note) VALUES (?, 0, '', ?) "
                     'ON CONFLICT(site) DO UPDATE SET note = excluded.note', (site, note))


def lookups():
    """What the person saw on each search page: {site: {answer, at}}."""
    with LOCK, _open() as conn:
        return {r['site']: dict(r) for r in conn.execute('SELECT * FROM lookups')}


def set_lookup(site, answer):
    with LOCK, _open() as conn:
        conn.execute('INSERT OR REPLACE INTO lookups (site, at, answer) VALUES (?,?,?)', (site, time.time(), answer))


def add_scan(checked, found, blocked, note=''):
    with LOCK, _open() as conn:
        conn.execute('INSERT INTO scans (ts, checked, found, blocked, note) VALUES (?,?,?,?,?)',
                     (time.time(), checked, found, blocked, note))


def last_scan():
    with LOCK, _open() as conn:
        row = conn.execute('SELECT * FROM scans ORDER BY id DESC LIMIT 1').fetchone()
        return dict(row) if row else None
