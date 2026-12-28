"""Adapter over the vendored f*ck_data_brokers engine.

The engine is an unmodified copy of https://github.com/gary23w/f-ck_data_brokers
(MIT) under vendor/fuck_data_brokers. Its state file lives in the active
person's folder (data/people/<slug>/fdb_home). Everything here is a thin,
JSON-friendly layer: the app never rewrites the engine, it only drives it
through its own public functions.
"""

import contextlib
import json
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'vendor'))

import people  # noqa: E402

DATA = people.DATA
DATA.mkdir(parents=True, exist_ok=True)

from fuck_data_brokers import (  # noqa: E402
    clock, coverage, kinds, laws, mailsettings, person, records, replies, roster, storage, tracker,
)

LOCK = threading.RLock()


def _enter():
    """Point the engine at the active person's home. The engine reads FDB_HOME
    from the environment on every storage call (it does not cache it), so this
    is enough to switch people without reloading anything."""
    slug = people.active()
    home = people.person_home(slug) if slug else (DATA / 'scratch')
    home.mkdir(parents=True, exist_ok=True)
    os.environ['FDB_HOME'] = str(home)


# The engine's letter for "Another US state" cites "the privacy law of my state of
# residence". Several states, Ohio among them, have no such law, so that would be
# untrue. This wording holds in every state: it rests on the broker's own privacy
# policy and names no state law. The vendored files stay as they are.
laws.LAW_NAME['us_other'] = 'Personal information deletion and opt-out request'
laws.LAW_TEXT['us_other'] = (
    'Under your own privacy policy and any privacy law that applies to me, I request that you delete the personal '
    'information you hold about me, stop publishing it, and opt me out of its sale and of targeted advertising and '
    'profiling. Please confirm the action taken or state the specific reason any part of this request is declined.')
laws.REGULATOR['us_other'] = (
    'your state attorney general',
    'Your state attorney general takes consumer complaints. Where the state has no privacy law, describe how the '
    'company broke its own published privacy policy. Search for your state attorney general\'s consumer complaint form.')


@contextlib.contextmanager
def _home(write=False):
    """Hold the engine on one person's folder for a whole operation. FDB_HOME is
    one variable for every thread, so it is set only while the lock is held."""
    with LOCK:
        _enter()
        if write:
            with storage.one_at_a_time():
                yield
        else:
            yield


class EngineError(Exception):
    """A refusal the engine gave in plain words (shown to the person as-is)."""


def _call(fn, *args, **kwargs):
    from fuck_data_brokers import errors
    try:
        return fn(*args, **kwargs)
    except errors.Oops as problem:
        raise EngineError(str(problem)) from None


def load():
    with _home():
        return storage.load()


def save(state):
    with _home():
        storage.save(state)


def _offline_brokers(state):
    """Fallback when no registry is reachable: the list shipped inside the package."""
    from fuck_data_brokers import registry
    shipped = json.loads(registry.BUNDLED_LIST.read_text(encoding='utf-8'))
    found = registry.usable(shipped.get('brokers') or {})
    roster.take(state, found)
    state['lists'] = registry.shipped()


def _ensure_brokers(state):
    if state.get('brokers'):
        return
    try:
        roster.load_brokers(state)
    except Exception:
        _offline_brokers(state)
        if not state.get('brokers'):
            raise EngineError('Could not build the broker list. Check the connection and try again.')


# --- profile ---------------------------------------------------------------

def profile():
    with _home():
        return storage.load().get('profile')


def resolve_place(place, region, country='United States'):
    """The engine's setup location. "auto" (or nothing) works it out from the state:
    its own law where the engine knows one, otherwise "Another US state", which is
    also what makes the engine include brokers that only cover US states."""
    if place and place != 'auto':
        return place
    if coverage.country_names().get(coverage.plain(country or 'United States')) != 'US':
        raise EngineError('Choose where this person lives: the state is only used for the United States.')
    own = coverage.STATES.get(coverage.state_code(region or ''))
    return own if own in laws.US_PLACES else 'us_other'


def refresh_drafts():
    """Write letters that have not gone out again, so they carry the current details and wording."""
    with _home(write=True):
        state = storage.load()
        if not state.get('profile'):
            return 0
        done = tracker.redraft(state)
        if done:
            storage.save(state)
        return len(done)


def check_profile(name, email, city, region, country, place, email2=''):
    """Refuse details the engine would refuse, before anything is saved."""
    trial = {'profile': None, 'brokers': {}, 'requests': {}}
    _call(person.set_profile, trial, name, email, city, region, country, place, email2 or '')


def create_person(name, email, city='', region='', country='', place='', email2=''):
    """Add a person and set up their folder, or leave everything as it was."""
    country = country or 'United States'
    place = resolve_place(place, region, country)
    details = (name, email, city, region, country, place, email2)
    check_profile(*details)
    before = people.active()
    slug = people.add(*details)
    try:
        return slug, set_profile(*details)
    except Exception:
        people.forget(slug, before)
        raise


def set_profile(name, email, city, region, country, place, email2=''):
    place = resolve_place(place, region, country)
    with _home(write=True):
        state = storage.load()
        _call(person.set_profile, state, name, email, city, region, country, place, email2 or '')
        _ensure_brokers(state)
        tracker.redraft(state)      # letters not sent yet carry the new details and law
        storage.save(state)
        saved = state['profile']
        people.update(people.active(), **{k: saved.get(k, '') for k in ('name', 'email', 'city', 'region', 'country', 'place', 'email2')})
        return saved


# --- consent ---------------------------------------------------------------

def consent_given():
    with _home():
        return bool(storage.load().get('letters_warning_accepted'))


def give_consent():
    with _home(write=True):
        state = storage.load()
        tracker.accept_letters_warning(state)
        storage.save(state)


# --- catalogue -------------------------------------------------------------

def catalogue():
    """Every broker in the person's list with the engine's own type and ways in."""
    with _home():
        state = storage.load()
        out = []
        for key, broker in state.get('brokers', {}).items():
            out.append({
                'key': key,
                'name': broker.get('name', key),
                'website': broker.get('website', ''),
                'rights_url': broker.get('rights_url', ''),
                'email': broker.get('email', ''),
                'type': kinds.kind(key, broker),
                'ways': kinds.optout(key, broker),
                'business': bool(broker.get('business')),
                'skipped': broker.get('left_out') or key in set(state.get('skip', ())),
            })
        return out


# --- requests --------------------------------------------------------------

def requests():
    """Latest request per broker, with the engine's own state words."""
    with _home():
        state = storage.load()
        words = tracker.request_states(state)
        out = {}
        for ref, request in state.get('requests', {}).items():
            key = request.get('broker')
            item = {
                'ref': ref,
                'broker': key,
                'state': request.get('state', ''),
                'words': words.get(ref, request.get('state', '')),
                'subject': request.get('subject', ''),
                'body': request.get('body', ''),
                'sent_at': request.get('sent_at') or 0,
                'due_at': request.get('due_at') or 0,
                'via': request.get('via', ''),
                'form': records.form_waiting(request),
                'reminded': request.get('reminded') or 0,
                'log': request.get('log', []),
                'answers': len(request.get('answers', []) or []),
            }
            out[key] = item         # they are kept in the order they were written, so the last one is the current one
        return out


def draft_letters(limit=20, kind='', match=''):
    with _home(write=True):
        state = storage.load()
        _ensure_brokers(state)
        made = _call(tracker.prepare, state, int(limit), match or '', confirm=lambda: True, kind=kind or '')
        storage.save(state)
        return [{'ref': r['ref'], 'broker': r['broker'],
                 'name': state['brokers'][r['broker']]['name']} for r in made]


def draft_forms(limit=10, kind='', match=''):
    with _home(write=True):
        state = storage.load()
        _ensure_brokers(state)
        made = tracker.prepare_forms(state, int(limit), match or '', False, kind or '')
        # forms live as draft requests with via=form
        storage.save(state)
        return [{'ref': r['ref'], 'broker': r['broker'],
                 'name': state['brokers'][r['broker']]['name']} for r in made]


def start_request(key):
    """Write the letter, or the form sheet, for exactly this broker. Returns None when the engine has neither."""
    with _home(write=True):
        state = storage.load()
        _ensure_brokers(state)
        broker = state['brokers'].get(key)
        if not broker:
            raise EngineError('unknown broker')
        # the full name lets the engine write to classes it leaves out of batches; the key keeps it to this one
        made = _call(tracker.prepare, state, 1, broker['name'], not broker.get('email'), confirm=lambda: True, keys=[key])
        storage.save(state)
        return {'ref': made[0]['ref'], 'broker': key, 'name': broker['name']} if made else None


def mark_sent(refs):
    with _home(write=True):
        state = storage.load()
        refs = list(refs or [])
        done = _call(tracker.record_sent, state, refs)
        storage.save(state)
        return done


def followups():
    """Queued follow-up mail (reminders, notices) that is not a first letter."""
    with _home():
        state = storage.load()
        out = []
        for item in records.unsent(state):
            key = state['requests'][item['ref']]['broker']
            if item['label'] == 'request' or key in state.get('skip', ()):
                continue
            out.append({'ref': item['ref'], 'key': key, 'label': item['label'], 'to': item['to'], 'broker': item['broker'],
                        'subject': item['subject'], 'body': item['body'],
                        'name': item['ref'] + ':' + item['label']})
        return out


def chase():
    """Draft reminders for brokers that went quiet, and list where to complain."""
    with _home(write=True):
        state = storage.load()
        out = _call(tracker.chase, state)
        storage.save(state)
        return {'reminders': len(out['reminders']), 'complaints': out['complaints'][:20],
                'complaint_count': len(out['complaints'])}


def read_reply(ref, text):
    """Hand a broker's reply to the engine: it reads it, updates the request and
    drafts any answer it owes. Returns what it read plus the answer, if any."""
    with _home(write=True):
        state = storage.load()
        out = _call(replies.read_reply, state, ref, text)
        storage.save(state)
        return {k: out.get(k) for k in ('ref', 'broker', 'kind', 'meaning', 'answer', 'their_ref')}


def set_outcome(ref, outcome):
    """Record what the broker said, by hand: done, no_record or refused."""
    with _home(write=True):
        state = storage.load()
        request = state['requests'].get(ref)
        if not request:
            raise EngineError('No request with reference ' + str(ref))
        if outcome not in ('done', 'no_record', 'refused'):
            raise EngineError('outcome must be done, no_record or refused')
        words = {'done': 'Marked deleted by hand (broker said so).',
                 'no_record': 'Marked: they hold nothing (by hand).',
                 'refused': 'Marked refused (by hand).'}[outcome]
        request['state'] = outcome
        records.log(request, words)
        try:
            records.clear_mail(state, lambda item: item['ref'] == ref, sent=False)
        except Exception:
            pass
        storage.save(state)
        return request['state']


def add_broker(name, email, website=''):
    """Add one broker no list carries: saved in the state as key me-xxxx."""
    with _home(write=True):
        state = storage.load()
        _ensure_brokers(state)
        key = _call(roster.add_broker, state, name, email, website)
        storage.save(state)
        return key


def skip_broker(text, undo=False):
    with _home(write=True):
        state = storage.load()
        done = _call(roster.skip_brokers, state, text, undo)
        storage.save(state)
        return done


def mail_configured():
    with _home():
        try:
            return bool(mailsettings.load())
        except Exception:
            return False


def now():
    return clock.now()
