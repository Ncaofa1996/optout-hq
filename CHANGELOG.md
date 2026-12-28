# Changelog

Notable changes, newest first. The project has no version numbers yet, so entries
are grouped by the date they reached `main`. What comes next is in the
[roadmap](ROADMAP.md).

## 28 December 2026

### Safety ([#4](https://github.com/Ncaofa1996/optout-hq/pull/4))

- The app's Chrome reaches the web only through `guard.py`, which checks every
  connection a page makes and refuses private addresses and unusual ports.
- A page that ends up on a site outside the broker's record is stopped, and no
  picture is kept.
- "Mark all as sent" is gone. You tick the letters you sent and confirm how many.
- An AI assistant can no longer mark letters as sent. Its verdicts are labeled as
  its own, cannot replace yours and never count as "Verified gone".

**Changed behavior:** the app's Chrome ignores a system-wide web proxy. A broker
page that redirects to a sister company's domain is stopped, so open it yourself.

### Documentation

- Added the master plan, this changelog and the roadmap.

## 27 December 2026

### Quality ([#2](https://github.com/Ncaofa1996/optout-hq/pull/2), reached `main` through [#3](https://github.com/Ncaofa1996/optout-hq/pull/3))

Added

- Tests that run on every push, on Linux and macOS.
- A copy of each person's database before its format changes.
- The status "Opt-out only, deletion unconfirmed".

Changed

- The daily job drafts only to people-search and public-records companies.
- Progress counts sent requests, not drafts. Claimed and verified are separate.
- The engine copy moved from `7109b86` to `dad729b`.
- Screenshots are taken only of public pages on the broker's own site.

Fixed

- Pictures of blocked pages are no longer used as "before" proof.
- A person with an invalid email is no longer half-created.
- The `data` folder can be read only by your own account.
- Coverage comparisons refresh when you switch person or add a broker.
- Evening activity appears on the right day.
- The daily job works from any folder.

### Correct results and local access ([#1](https://github.com/Ncaofa1996/optout-hq/pull/1))

Fixed

- A fresh clone works: the engine's broker lists are included, and the dashboard
  loads without private Optery reports.
- A scan gives hints only. It never decides that you are listed or gone, and never
  replaces what you recorded.
- Scans and requests stay with the person they started for.
- "Broker says removed" and "Verified gone" are separate.
- Letters for states without a privacy law, such as Ohio, no longer cite one.

Security

- The server answers only to this computer and rejects changes from other websites.
- Only you can accept the sharing warning, in the browser.

## 26 December 2026

- First version: dashboard, broker list, letters, form sheets, reminders, reply
  reading, screenshots, printable report and MCP tools, built on the
  [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers) engine.
- A separate folder for each person.
