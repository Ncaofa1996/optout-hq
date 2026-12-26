"""App-level progress store (SQLite): activity log, exposure verdicts, proof
snapshots and scan runs. The engine's own request history stays in
data/fdb_home/state.json and is never duplicated here."""

import sqlite3
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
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
"""


def _db_path():
    import people
    slug = people.active()
    return people.person_db(slug) if slug else (DATA / 'scratch.db')


def _connect():
    db = _db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def init():
    with LOCK:
        _connect().close()


def add_event(kind, message, broker=None, ref=None):
    with LOCK, _connect() as conn:
        conn.execute('INSERT INTO events (ts, kind, broker, ref, message) VALUES (?,?,?,?,?)',
                     (time.time(), kind, broker, ref, message))


def events(limit=25):
    with LOCK, _connect() as conn:
        rows = conn.execute('SELECT ts, kind, broker, ref, message FROM events ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
        return [dict(r) for r in rows]


def activity(days=30):
    since = time.time() - days * 86400
    with LOCK, _connect() as conn:
        rows = conn.execute('SELECT CAST(strftime("%s", ts, "unixepoch", "localtime", "start of day") AS REAL) AS day, COUNT(*) AS n '
                            'FROM events WHERE ts >= ? GROUP BY 1 ORDER BY 1', (since,)).fetchall()
        out = {}
        for r in rows:
            out[int(r['day'] // 86400)] = r['n']
        days_list = []
        for i in range(days - 1, -1, -1):
            day = int((time.time() - i * 86400) // 86400)
            days_list.append({'day': day, 'count': out.get(day, 0)})
        return days_list


def extras():
    with LOCK, _connect() as conn:
        return {r['broker']: dict(r) for r in conn.execute('SELECT broker, verdict, verdict_at, note, priority FROM extras')}


def get_extra(broker):
    with LOCK, _connect() as conn:
        row = conn.execute('SELECT broker, verdict, verdict_at, note, priority FROM extras WHERE broker = ?', (broker,)).fetchone()
        return dict(row) if row else None


def set_verdict(broker, verdict, note=None):
    with LOCK, _connect() as conn:
        row = conn.execute('SELECT note FROM extras WHERE broker = ?', (broker,)).fetchone()
        kept_note = row['note'] if row and note is None else note
        conn.execute('INSERT INTO extras (broker, verdict, verdict_at, note) VALUES (?,?,?,?) '
                     'ON CONFLICT(broker) DO UPDATE SET verdict=excluded.verdict, verdict_at=excluded.verdict_at, note=excluded.note',
                     (broker, verdict, time.time() if verdict else None, kept_note))


def set_note(broker, note):
    with LOCK, _connect() as conn:
        conn.execute('INSERT INTO extras (broker, note) VALUES (?,?) '
                     'ON CONFLICT(broker) DO UPDATE SET note=excluded.note', (broker, note))


def add_snapshot(broker, kind, path, url=None, ref=None, note=None):
    with LOCK, _connect() as conn:
        cur = conn.execute('INSERT INTO snapshots (ts, broker, ref, kind, path, url, note) VALUES (?,?,?,?,?,?,?)',
                           (time.time(), broker, ref, kind, path, url, note))
        return cur.lastrowid


def snapshots(broker=None):
    with LOCK, _connect() as conn:
        if broker:
            rows = conn.execute('SELECT * FROM snapshots WHERE broker = ? ORDER BY id DESC', (broker,)).fetchall()
        else:
            rows = conn.execute('SELECT * FROM snapshots ORDER BY id DESC LIMIT 200').fetchall()
        return [dict(r) for r in rows]


def proof_pairs():
    """Before/after screenshot pairs: an exposure shot ('before') and a later
    proof shot ('after') of the same broker."""
    with LOCK, _connect() as conn:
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


def add_scan(checked, found, blocked, note=''):
    with LOCK, _connect() as conn:
        conn.execute('INSERT INTO scans (ts, checked, found, blocked, note) VALUES (?,?,?,?,?)',
                     (time.time(), checked, found, blocked, note))


def last_scan():
    with LOCK, _connect() as conn:
        row = conn.execute('SELECT * FROM scans ORDER BY id DESC LIMIT 1').fetchone()
        return dict(row) if row else None
