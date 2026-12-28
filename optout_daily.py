#!/usr/bin/env python3
"""OptOutHQ daily routine - chase overdue requests, top up the draft queue.

Hermes no_agent cron script. Runs the engine directly (no HTTP server, no LLM),
writes an activity event so the dashboard shows the run, and prints a short
summary ONLY when it did something: empty stdout means a silent run.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if not (ROOT / 'engine.py').exists():        # a wrapper that runs this file's text has its own path
    ROOT = Path.home() / 'optout-hq'
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import engine  # noqa: E402
import people  # noqa: E402
import store   # noqa: E402

DRAFT_TARGET = 5   # letters kept waiting to send
# Only these kinds are drafted without you asking, in this order: they publish
# people's details. Writing to marketing and advertising companies gives them your
# name and email, so that stays your choice on the Removals page.
SCOPE = ('people-search', 'public-records')


def main():
    profile = engine.profile()
    if not profile:
        return 0                      # no profile yet: nothing to do
    if not engine.consent_given():
        return 0                      # warning not accepted yet: leave it alone

    engine.refresh_drafts()
    lines = []

    chased = engine.chase()
    if chased['reminders']:
        lines.append(f"{chased['reminders']} reminder letter(s) drafted for overdue brokers")
    if chased['complaint_count']:
        lines.append(f"{chased['complaint_count']} request(s) are at the complaint stage")

    kinds = {b['key']: b['type'] for b in engine.catalogue()}
    waiting = sum(1 for r in engine.requests().values()
                  if r.get('state') == 'draft' and not r.get('form') and kinds.get(r['broker']) in SCOPE)
    made = []
    for kind in SCOPE:
        need = DRAFT_TARGET - waiting - len(made)
        if need <= 0:
            break
        try:
            made += engine.draft_letters(limit=need, kind=kind)
        except Exception as problem:      # engine refusals are plain words, keep them short
            lines.append('drafting stopped: ' + str(problem).splitlines()[0][:160])
            break
    if made:
        lines.append(f"{len(made)} new letter(s) drafted")

    if lines:
        summary = '; '.join(lines)
        store.add_event('daily', 'Daily routine: ' + summary)
        print('OptOutHQ daily: ' + summary + '.')
    return 0


if __name__ == '__main__':
    with people.acting_as(people.active()):     # one person for the whole run
        sys.exit(main())
