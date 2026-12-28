# Roadmap

*Updated 28 December 2026.* The reasoning behind this list is in the
[master plan](docs/master-plan.md). Finished work is in the
[changelog](CHANGELOG.md). There are no dates here on purpose: the order matters,
because each item relies on the ones before it.

## Where things stand

| Stage | Status |
| --- | --- |
| Correct results and a safe local app (fixes 1 to 20) | Done |
| Redirects, sent letters and assistant limits | Done |
| Dashboard that answers three questions, within three clicks | Done |
| Look yourself up, and Optery report import | Done. The lookups themselves are yours to make |
| First 15 sites: the checklist | Done. The checks themselves are yours to make |
| Practice mode and pause | Next |
| Everything under "Later" | Not started |

## Next

1. **Practice mode and pause.** A clear banner, invented people only, and one
   switch that stops the daily job and the scans.
   *Done when:* a test proves that practice mode opens no broker page.

## Later, in this order

2. **Listing records.** Save the exact link and what it shows, then recheck that
   link instead of a search page. This also covers the sites on the First 15 page that
   are not on the broker list, so that a removal there can be verified too.
3. **Recheck schedule.** Two weeks after a broker says it is done, monthly for
   three months, then every four months. It also brings "remind me later" for
   requests that cannot move now, and a follow-up date for the First 15 sites.
4. **Complaint packet.** One PDF with letters, dates and screenshots, and where to
   complain. You file it.
5. **Export and delete a person,** including screenshots and backups.
6. **Form helper.** A visible browser that fills in the form and stops before
   submit.
7. **Mailbox reading** with the engine's `inbox` command, once pasted replies
   work well.

## Not planned

These are limits, not gaps. A pull request that adds one should be declined.

- CAPTCHA solvers, stealth plug-ins or rotating proxies
- Automatic form submission
- Automatic email sending. If it is ever added, the approval gate in SOP 3.3 of
  the master plan comes first
- Opening links from broker email
- Letting a scan or an AI assistant decide that a listing is gone
- A single "privacy score", which would mix sites nobody searched with sites
  somebody did

## Decisions for the owner

- [ ] Choose a license for this repo's own code
- [ ] Review the terms and credits for the third-party lists in `data_sources/`
- [ ] Require the tests to pass before merging to `main` (branch settings)
- [ ] Will this ever serve other people? The answer changes the data licenses and
      the legal work

## Rules for contributors, people and agents

- One topic per pull request, aimed at `main`
- Invented people only. Never open the real `data/` folder
- Do not edit `vendor/`. Update it as a whole and record the commit in
  `vendor/UPSTREAM.md`
- Write the failing test first, and keep the app free of packages and build steps
- When a pull request is merged, update this file and the changelog
