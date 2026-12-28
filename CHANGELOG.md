# Changelog

Notable changes, newest first. The project has no version numbers yet, so entries
are grouped by the date they reached `main`. What comes next is in the
[roadmap](ROADMAP.md).

## 28 December 2026

### Look yourself up, and Optery reports

- A new **Look yourself up** page comes before any request. It shows one people-search site at a
  time: open it in your own browser, then choose "I'm listed", "Not listed" or "Couldn't tell".
  Sites that turned the automatic scan away come first. Every answer can be changed.
- "I'm listed" puts the company on the removal list. Nothing is sent. A company with several sites
  is clear only when every one of its sites is.
- **Add results from an Optery report** reads an Exposure Report (PDF or pasted text), shows which
  companies it names, and adds the ones you leave ticked. The report is not kept. What you saw
  yourself is never replaced.
- Nothing is added until you confirm that the report is about the person selected now. The server
  checks this too, and only accepts companies from a report it has just read for that person.
- A name that fits several companies (RecordsFinder, for one) is shown with the choices and left
  out until you pick. The older import from `data_sources/optery_reports/` used to take the first
  one it found. It now leaves such names unmatched.
- Fixed: saving a profile used to import the reports in `data_sources/optery_reports/` by itself,
  whoever was selected. With two people, one person's results could land on the other's list. Now
  it happens only when you press the button, and the app asks whose reports they are.
- Each person's database gets a new table. The app saves a copy of the database first.

### First 15 sites

- A new **First 15** page lists the sites where strangers are most likely to find you: where
  to ask, what each one wants, and what you found, with the date. A check counts for 120 days.
- Results say exactly one thing each. A page that opens is not a request, and a submitted
  request waits for a confirmation. After 14 days without news, the
  site comes back up. The app says that silence is not a failure, and lets you record that it is
  not clear. It never suggests sending a second request before you have checked.
- Each site has a note of up to 500 characters. It saves by itself, and only for the person it
  was written for.
- Made for a phone: one large button, full-width choices, a progress bar that stays in view,
  and details that unfold. What a site asks for, and every warning, is always visible.
- With more than one person, the header no longer breaks.
- Every page was opened by the project, with no name entered and nothing submitted. The
  [test record](docs/first-15-test.md) shows what was seen, how far the test got and the sources.
  Eight opened. Five turned the test browser away, and two could not be opened from it.
- **GladIKnow does not offer Ohio in its form.** The app warns about that, and about seven sites
  that are reported to turn away people in states without a privacy law.
- Each person's database gets a new table. The app saves a copy of the database first.

### Profiles without a city

Found by running an invented Ohio resident through the whole app.

- The scan asks for your city first. Without one, most search pages find nothing, which can
  look like good news. Letters still work without a city.
- Search links leave out a missing city or state instead of searching for ", Ohio".
- The TruePeopleSearch and FastPeopleSearch search links work again. The stricter link
  check in #6 had removed them.
- Saving a new profile shows the right number of sites, and no stray comma.

### Dashboard ([#6](https://github.com/Ncaofa1996/optout-hq/pull/6))

The reasoning is in the [design document](docs/design/next-actions-dashboard.md).

Added

- Three answers on the dashboard: what needs my attention, what was completed and what is
  next. `steps.py` gives every broker one next step, or says why there is none.
- One main button in the broker panel, with everything else in quieter levels below it.
- A full history page, page numbers and a broker search. No information is more than three
  clicks away.

Changed

- The sharing notice now also comes before form sheets, not only before letters.
- Confirmations name the broker and say that opening a letter or form does not count.
- Pages fit a phone. Tables become cards.
- A pull request is tested once per change instead of twice.

Fixed

- A new letter to a broker you wrote to long ago was hidden behind the old request.
- Forms that became the way on after a bounced letter showed as "Not started".
- The request history in the broker panel was always empty.
- A skipped broker's reminder was still offered for sending.
- Some privacy links were broken, and an error could replace a button's text.

Security

- A link such as `https://broker.com@other.site` is no longer accepted.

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
