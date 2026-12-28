# OptOutHQ

A local dashboard for removing yourself from data brokers, built around the
`gary23w/f-ck_data_brokers` engine (MIT). It drafts the legal requests, keeps
the per-broker state, and shows you where every site stands.

Run it:

    ./run.sh                 # http://127.0.0.1:8787
    python3 app.py --port 9000
    python3 -m unittest      # tests: invented people, no network, no email

Standard library only: no pip install, no build step, no CDN.

More: [master plan](docs/master-plan.md), [roadmap](ROADMAP.md), [changelog](CHANGELOG.md).

## Chat with it via MCP

`mcp_server.py` is a Model Context Protocol server over stdio (stdlib only). It
exposes the app's tools to any MCP client — Hermes, Claude Desktop, Codex — so
you can drive removals in a conversation instead of the browser. Register it:

```bash
hermes mcp add optouthq -- python3 ~/optout-hq/mcp_server.py
# other clients: add the same command as a stdio MCP server in their config
```

The sharing notice before the first letters and forms can only be accepted by you, on
the Removals page. An assistant cannot draft until you have.

Tools: `optout_status`, `optout_profile`, `optout_people`,
`optout_person`, `optout_person_switch`, `optout_brokers`, `optout_broker`,
`optout_draft_letters`, `optout_letters`, `optout_reply`,
`optout_chase`, `optout_followups`, `optout_verdict`, `optout_scan`,
`optout_coverage`, `optout_gaps`, `optout_add_gap`, `optout_report`.

## Multiple people

Each person has an isolated folder under `data/people/<slug>/` (their own engine
state, SQLite and screenshots) and a registry in `data/people.json` remembering
who is active. The header's **+ Person** adds someone and the dropdown switches
between them; `POST /api/person` and `POST /api/person/switch` do the same over
the API. The daily cron currently acts on the *active* person only.

Each request, scan and daily run stays with the person it started for, even if
you switch while it is running.

## Who can use the app

The server answers only to `127.0.0.1` and `localhost`. Changes must come from
the app's own page, as JSON, with a token that is new at every start, so other
websites open in your browser cannot use it. A script that posts to the API has
to read the token from the page. To open the app under a private name, such as a
Tailscale one, start it with `--allow-host that-name`.

## Version control

Git repository at `github.com/Ncaofa1996/optout-hq` (public). `data/` and
`data_sources/optery_reports/` are gitignored — personal info, requests,
replies and screenshots never leave this Mac.

## Your data: back up, restore, upgrade

Everything personal is in `data/`, readable only by your account. With the app
stopped, copy that folder to back it up, and copy it back to restore it.

When an update changes the saved format, the app first copies each person's
database beside it as `app.before-upgrade-<date>.db`. To go back, stop the app,
switch to the older version and rename that copy to `app.db`. Delete old copies
when you no longer need them: they hold the same personal history.

## Layout

| File | What it does |
| --- | --- |
| `app.py` | HTTP server + JSON API + printable report |
| `engine.py` | Bridge to the vendored engine (its exception type becomes `EngineError`) |
| `store.py` | SQLite (`data/app.db`): events, verdicts, proof snapshots, scan runs |
| `shots.py` | Opens a page once in headless Chrome: screenshot, text, final address |
| `guard.py` | The only way out for that Chrome: public addresses, ports 80 and 443 |
| `search_urls.py` | Best-effort people-search URL templates (assisted check) |
| `coverage.py` | Compares your list with EasyOptOuts and Optery's public directory |
| `static/` | Single-page UI (HTML/CSS/JS, hash routing) |
| `vendor/fuck_data_brokers/` | Unmodified upstream engine, LICENSE kept (commit in `vendor/UPSTREAM.md`) |
| `first_batch.py` | The first 15 sites, and which ones leave out your state |
| `steps.py` | The next step for every broker, and the dashboard's answers |
| `lookup.py` | Look yourself up: which sites still need an answer, and what the answers add up to |
| `optery_report.py`, `pdf_text.py` | Read an Optery Exposure Report and match its sites to the broker list |
| `docs/` | The master plan, the design of the dashboard and the test record of the first 15 sites |
| `tests/` | Tests for the safety rules; `OPTOUT_HQ_DATA` points them at a temporary folder |
| `data_sources/` | Captured third-party lists (EasyOptOuts sites, Optery directory) |
| `data/` | Runtime: `fdb_home/` engine state, `app.db`, `shots/` |

## What it does

- **Dashboard**: what needs my attention, what was completed, and what is next. No
  information is more than three clicks away.
- **Look yourself up**: the first step. It takes the 25 people-search sites with a search
  page one at a time. You open the page in your own browser, answer any human check there,
  and say if you are listed. "I'm listed" puts the company on your removal list. A company
  that runs several sites counts as clear only when all of them are. You can also add what an
  Optery Exposure Report found (see below).
- **First 15**: the sites where strangers are most likely to find you, with your own dated
  check of each. You open the pages; the app fills in and submits nothing.
- **Profile**: name, email, city, state, place (which privacy law the letters cite).
  The place is worked out from the state. Where the engine has no law to quote,
  such as Ohio, `engine.py` gives its "Another US state" letter wording that rests
  on the broker's own privacy policy instead of a state law that may not exist.
- **Exposure Report**: every broker in your region's list with a status and proof.
- **Removals**: draft email letters and form sheets with the engine, copy them,
  mark them sent; the engine starts its reply clock on each one.
- **Exposure check (assisted)**: a best-effort search link per people-search
  brand, a headless screenshot, and a hint ("name seen on the page"). Hints are
  marked **Needs review** and never count as a result: only you set found, not
  found or reappeared, and a later scan never changes what you set.
- **Broker Directory**: search the list, see how each site takes an opt-out.
- **Progress Report**: printable page at `/api/report`.

## What it does not do

- It does not send email. Letters are drafted and marked sent; sending is the
  engine's own `send`/`inbox` path with your mailbox configured.
- It does not scan people-search sites reliably. Those sites are Cloudflare-gated
  or change their URLs; the check is assisted, never advertised as automated.
- It does not take an assistant's word. Only you can mark a letter as sent or a
  removal as verified, in the browser. The app asks you to confirm how many
  letters you sent.
- A sent letter is not a deletion. **Broker says removed** is their claim (engine
  `done`). **Verified gone** means you looked after the request and it was not
  there. **Still listed** means you looked and it was. "No record" is what they
  said they hold.
- An opt-out without a deletion is shown as **Opt-out only, deletion unconfirmed**.

## Daily routine

`optout_daily.py` (versioned) runs on a Hermes cron (`optout-hq-daily`, 08:00
daily, `no_agent`, job `4d3cab834cf8`): it chases overdue requests with the
engine and keeps 5 people-search or public-records letters ready. It never
drafts to marketing or advertising companies by itself, because a letter gives
them your name and email; do that from the Removals page if you want it. It
prints a one-line summary only when it did something, so a quiet day delivers
nothing. It talks to the engine directly, so the web server does not need to be
running, and it finds the app from its own folder.

Hermes `no_agent` scripts must live inside `~/.hermes/scripts`, so
`~/.hermes/scripts/optout_daily.py` is a one-line wrapper that runs the tracked
copy. Edit `~/optout-hq/optout_daily.py`, never the wrapper.

Run it by hand:

```bash
python3 ~/optout-hq/optout_daily.py
hermes cron run 4d3cab834cf8
```

## Proof pairs

Every broker drawer has **Capture "before" shot** and **Capture "after" shot**.
The exposure scan writes `before` shots automatically; the `after` shot is the
receipt you take once the broker says the record is gone. `GET /api/proofs`
pairs the latest before that precedes the latest after for each broker, the
Exposure Report shows them side by side with the number of days between them,
and `/api/report` prints the same pairs.

If the page was a Cloudflare wall, the picture is kept as `blocked` and never
used in a pair, because a screenshot of a block page proves nothing. Screenshots
are only taken of public pages on the broker's own site. A page that redirects
to your computer, your home network or an unrelated site is stopped, and no
picture is kept.

## Coverage comparison

- DeleteMe (joindeleteme.com/sites-we-remove-from, captured 2026-12-26): page
  says 969 brokers, 957 domains parsed into `data_sources/deleteme_domains.json`.
  132 of them (13.8%) are in the engine's list; 825 are DeleteMe-only; the
  engine has 1,190 domains DeleteMe does not list. DeleteMe's list includes
  consumer accounts (airbnb.com) as well as brokers, and lists parent
  companies' brands under one operator (AdvancedBackgroundChecks and
  FastPeopleSearch are both "Mississippi Tornado Alley, LLC").
- **Optery's open directory** (github.com/optery/optery-data-brokers-directory,
  `data/data-brokers.json`, captured 2026-12-26): 942 brokers, 794 with a privacy
  email, 514 with an opt-out URL, typed (People Search, Marketing, B2B Lead
  Generation, ...). 492 are already in the engine's list; 450 are not, and 322
  of those carry an email a request can go to. `gap.gaps()` builds that
  worklist; the "Coverage gaps" card in Broker Directory lists it and an **Add**
  button saves the broker through `roster.add_broker` (key `me-xxxx`), after
  which it drafts and tracks like any other. `POST /api/gaps/add` does the same.
- **Optery's dishonorable list** (help.optery.com, captured 2026-12-26): 20
  brokers they call dishonorable ("Not covered by Optery"). Two are in this
  app's list - Intelius and TruthFinder - and both are people-search sites that
  already appear in the July exposure report.
- **Frontline Privacy** (frontlineprivacy.com/data-brokers) is a JS-rendered
  page: its HTML carries only 6 domain-shaped tokens, so there is nothing to
  compare without a browser. **Offlist** (offlist.me/search?category=brokers) is
  a JS app with no static list either.
- Incogni advertises 420+ data brokers but publishes no enumerable list
  (`/data-brokers` redirects to a blog guide covering 85+), so it is cited for
  scale and not compared domain by domain.
- EasyOptOuts (easyoptouts.com/sites, captured 2026-12-26): 226 domains listed;
  76 also in this list (33.6%); 150 only theirs (mostly state court-records and
  arrest sites); 1,246 extra domains in this list.
- Optery's public directory (optery.com/data-brokers, captured 2026-12-26): 954
  profiles; 248 match by company name (26%); 706 only theirs; 870 extra in ours.
  Name matching is approximate.

## Optery account and reports

**In the app:** open *Look yourself up*, then *Add results from an Optery report*, and choose
the Exposure Report (PDF) or paste its text. `optery_report.py` looks for lines that are
exactly the name or address of a broker on the list, shows them, and adds only the ones you
leave ticked. A name that fits several companies is never guessed: you pick one or leave it out.
Before anything is added you confirm whose report it is, and the server refuses it otherwise.
If the report does not name the selected person, the page says so clearly. The confirmation is
kept in the history. The file is read on this computer and is not kept. `pdf_text.py` reads the PDF
with the standard library. It cannot read a protected PDF, or one that holds only pictures.

**Older reports, prepared by hand:**

The paid Optery dashboard (app.optery.com) sits behind a reCAPTCHA that fails in
headless automation ("Unable to validate captcha"). Logging in requires a real
browser window. The public directory above needs no login.

Three Optery PDFs are parsed into `data_sources/optery_reports/parsed.json`
(source text beside it, from `pdftotext -layout`):

| Report | Date | What it says |
| --- | --- | --- |
| Progress update email | 2026-07-20 | 403 covered, 81 removed, 279 not found, 24 pending, 19 in progress |
| Removal report | 2026-05 | 366 removed/not found, 11 screenshot pairs; 11 brokers itemized |
| Exposure report | 2026-07-30 | 15 matched profiles still exposed (Core 4, Extended 4, Ultimate 7) |

The dashboard shows that history and an **Import into tracking** button
(`POST /api/optery/apply`): exposed items become `found` verdicts, the May
removals become `clear`, each with the report date in the note. Nothing is imported unless you press it. A verdict you set
yourself is kept. Without the private reports folder, the card is not shown. Names that do
not match a broker in the list are shown as unmatched rather than guessed.

## Attribution

Engine: https://github.com/gary23w/f-ck_data_brokers (MIT, see
`vendor/fuck_data_brokers/LICENSE`).
