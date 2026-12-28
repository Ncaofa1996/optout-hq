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
| Dashboard that shows your next actions | In review, in its own pull request |
| First 15 sites, checked by hand | Next |
| Everything under "Later" | Not started |

## Next

1. **Next-actions dashboard.** It answers "what should I do now?" and gives each
   broker one main button. Tables fit on a phone.
   *Done when:* every status leads to one clear step or says why there is none.
2. **First-batch checklist.** The 15 sites in the master plan, each with its
   route, its verification type and the date somebody last checked it. Sites that
   refuse Ohio residents are labeled.
   *Done when:* all 15 routes have a checked date.
3. **Practice mode and pause.** A clear banner, invented people only, and one
   switch that stops the daily job and the scans.
   *Done when:* a test proves that practice mode opens no broker page.

## Later, in this order

4. **Listing records.** Save the exact link and what it shows, then recheck that
   link instead of a search page.
5. **Recheck schedule.** Two weeks after a broker says it is done, monthly for
   three months, then every four months.
6. **Complaint packet.** One PDF with letters, dates and screenshots. You file it.
7. **Export and delete a person,** including screenshots and backups.
8. **Form helper.** A visible browser that fills in the form and stops before
   submit.
9. **Mailbox reading** with the engine's `inbox` command, once pasted replies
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
