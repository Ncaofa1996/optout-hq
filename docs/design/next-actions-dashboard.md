# Design: a dashboard that answers three questions

*28 December 2026. Written for the people and agents who review this change.*

**In one paragraph.** The dashboard answers three questions, in this order: *What
needs my attention? What was completed? What is next?* No information is more than
three clicks away. Both rules come from the owner. The server gives every broker one
next step, or a plain reason why there is none, and the broker panel shows that same
step with one main button.

Contents: [problem](#the-problem) · [rules](#the-rules-this-design-follows) ·
[the screens](#the-screens) · [three clicks](#three-clicks-measured) ·
[every step](#every-status-and-its-step) · [the order](#why-this-order) · [decisions](#decisions-and-what-was-rejected) ·
[safety](#what-must-stay-true) · [tests](#how-it-was-checked) ·
[limits](#known-limits) · [review guide](#how-to-review-this)

## The problem

All of this was seen on `main` at `1ee834e`, with invented people.

| What was wrong | Evidence |
| --- | --- |
| Nothing said what to do first | The first screen held 7 number cards, 9 pipeline rows and an activity chart. Its one filled button was always "New removals", even with three letters written and unsent |
| The broker panel offered everything at once | For a written letter it showed about a dozen actions of similar weight. "Mark sent" was there, but no way to send the letter |
| Some waiting work was invisible | A request can become a form after a letter bounces or a reminder is due. The engine calls that state `form`. The app did not know it and showed "Not started" |
| Some information was far away or out of reach | Lists had only Previous and Next, so the last broker took 22 clicks. The history showed 8 entries, a broker's request history was never shown at all, and three comparison lists stopped at 120, 150 and 300 entries |
| Phones scrolled sideways | At 390 px the dashboard was 451 px wide, and most of the menu was out of sight |
| Privacy page links were broken for some brokers | Records such as `privatereports.com;` were used as links without `https://`, so they pointed back into the app |
| An error renamed the button | After a failed action, a button's text became its code name, such as `run-scan` |

![The dashboard before](images/dashboard-before.png)

## The rules this design follows

1. **Three questions, always in the same place.** Each has its own heading, and a strip
   at the top answers all three in one line each, before any scrolling. A broker is in
   "attention" or in "next", never in both.
2. **Three clicks at most.** Nothing is cut off without a page to turn to.
3. **One filled button in view.** If two things look most important, neither is.
4. **Say why.** Every step has a sentence with its reason, and "nothing to do" has
   one too.
5. **One source of truth.** `steps.py` decides. The browser only draws it, so the
   dashboard and the panel cannot disagree.
6. **Never offer a button that cannot work.** The engine will not write a second
   first letter to a broker for 180 days. A listing that comes back therefore leads
   to the broker's own page, not to "Write the letter".
7. **The app prepares, the person acts.** No step sends, submits or decides.
8. **Keep separate results separate.** No single score. A mixed score would add
   sites nobody searched to sites somebody did.

## The screens

### Dashboard

![The dashboard after](images/dashboard-after.png)

| Question | What answers it | What stays out |
| --- | --- | --- |
| **What needs my attention?** | Groups of steps for you, most pressing first. One is open at a time. Each shows up to four brokers and "See all" | Anything where it is the broker's turn |
| **What was completed?** | Requests sent and four kinds of result, each opening its list. Then the last five finished steps, by name | Written letters. They are prepared, not completed |
| **What is next?** | Replies you wait for, by date. Then new work to start | Overdue replies. They move up to "attention" |

"All numbers" folds away the pipeline, activity chart, categories and Optery history.
"Find a broker" searches from the dashboard.

A new history page lists every recorded event. Entries now name the broker ("You sent a
request to ...") instead of a code or a count. Entries from before this change keep
their old wording.

### Broker panel

![The broker panel](images/broker-panel.png)

The step comes first, with the whole letter under it. The main button moves along
with the work: **Open in Gmail**, then **I sent it**. "I sent it" is always
available, because somebody may have sent the letter earlier. It asks for confirmation
with the broker's name, and says that opening a letter or form does not count.

Below the step come two quieter levels: **Record what happened** (what you saw, their
reply) with outlined buttons, and **Details and proof** (record, letter, pictures, history,
note, skip) with plain text buttons. The panel's name and Close button stay in view.

### Phone

![Before, after, and the panel at 390 px](images/phone.png)

*Left: before. Middle: after. Right: the panel.* The menu wraps instead of hiding.
Buttons are at least 44 px high. Table rows become cards with the column name beside
each value, on every page.

## Three clicks, measured

**What counts:** from the dashboard, for the selected person. Unfolding a section, opening
a menu and choosing from it each count as a click. Typing and scrolling do not. Pages on
other websites are outside the app.

A script clicked through these paths in real Chrome, with 1,022 brokers and over 4,000
history entries.

| Information | Path | Clicks |
| --- | --- | --- |
| The answer to each question | On the dashboard | 0 |
| Another group of steps | Unfold it | 1 |
| A letter waiting to be sent | Read and send | 1 |
| The list behind a result | Its card | 1 |
| Your profile, all letters, proof pairs, all numbers | One link or button | 1 |
| The broker behind a result, with its sent letter, log and pictures | Card, Open | 2 |
| Each comparison list, in full | Broker Directory, unfold | 2 |
| **The last broker on the last page** | Exposure Report, page number, Open | 3 |
| **The oldest history entry** | Full history, page menu, page | 3 |

The same script turned every page and found all 1,022 brokers.

What had to change for this:

- Page numbers replace Previous and Next. Above 30 pages they become a menu.
- Nothing in the broker panel is folded, not even the least used parts. The sent letter was a fourth click before.
- The limits on the history and comparison lists are gone, and the request history now reaches the page.

## Every status and its step

"Group" is where it appears on the dashboard. A dash means it does not appear there.

| Status | Group | Main button | Why |
| --- | --- | --- | --- |
| Any, with a follow-up written | followup | Open in Gmail | The broker has not seen it yet |
| In progress, past its deadline | overdue | Write overdue reminders | The engine writes one per overdue broker |
| Draft ready | ready | Open in Gmail | It is written and only needs sending |
| Form ready | ready | Open their form | You solve the CAPTCHA and submit |
| Reappeared or still listed, after a request | listed | Open their privacy page | See rule 6 |
| Exposed, or reappeared without a request | listed | Write the letter, or the form sheet | You know the listing is there |
| Exposed, reported by an assistant | listed | Open the search page | A person looks before anything is written |
| Needs review | review | Open the search page | A scan hint is not a result |
| Broker says removed, with a public listing | check | Open the search page, or their site | Only a look can verify it |
| Refused, bounced, ID demanded, form broken | stuck | Open their privacy page | It needs another route |
| In progress, reminded and late again | stuck | Paste their reply | A second reminder would do nothing |
| In progress, on time | - | None | Waiting, with the date |
| Broker says removed, no public listing | - | None | Nothing to look at. It stays their word |
| Verified, no record, clear, opt-out only, skipped | - | None | Finished, or your own choice |
| Not started | - | Open the search page, or write | Offered in the panel, never pushed |

Where a broker has no usable web address, the panel explains the situation and shows
no link. Before the sharing notice is accepted, "Write the letter" becomes "Read the
sharing notice".

Two kinds of new work concern no single broker. They appear under "What is next?":

- **scan** appears only until something has been scanned or marked.
- **batch** offers up to five new letters, only to people-search companies. While written
  letters or forms are waiting it has no button, and says to send those first.

## Why this order

Inside "What needs my attention?":

| Place | Group | Reason |
| --- | --- | --- |
| 1, 2 | followup, overdue | They have dates. Waiting makes the case weaker |
| 3 | ready | Finish what is started. It is the shortest step to a real request |
| 4 | listed | Strangers can see these today |
| 5 | review | It may turn into a listing |
| 6 | check | Usually good news, so it can wait behind possible bad news |
| 7 | stuck | It needs thought and may have no solution |

"Stuck" was third in the first draft. That was wrong: a refusal can stay unsolved for
months, and it would have held the top of the page all that time.

## Decisions, and what was rejected

| Decision | Alternative | Why not |
| --- | --- | --- |
| Three sections on one page | Three tabs | Tabs hide two of the answers and add a click |
| A strip with three short answers | Only the sections | On a phone the second and third answer would be far down the page |
| "Attention" before "completed" | Results first, as a reward | Open work has a cost when it is missed. This is also the order the owner gave |
| Page numbers | Endless scrolling | The end of an endless list cannot be reached in three clicks |
| Rules in Python, in one file without side effects | Rules in `app.js` | The project has no JavaScript test setup, and two screens would need the same rules |
| `overview()` returns all three answers | A new `/api/next` | The page already loads the overview. A second request could disagree with it |
| A new `POST /api/start` for one exact broker | Reusing `/api/letters` with a name filter | That filter matches part of a name, so it could write to a different company |
| Dashboard buttons open the panel | Sending straight from the dashboard | You should read a letter before you send it. It costs one click |
| Native `<details>` for the groups | A scripted accordion | Keyboard and screen reader support come with it. `name` keeps one open |
| Fixed order | Sorting by a calculated priority | A fixed order can be explained and tested. A score cannot be argued with |
| Four brokers per group | All of them | "Listed" could hold dozens. The count shows the total |
| Folding the statistics away | Deleting them | They are useful, just not first |
| Keeping page names in the menu | Renaming them | It would mix a naming debate into this change |
| No design library or build step | A component framework | The app runs from a clone with nothing to install |

### Smaller choices worth knowing

- **Dates and "ready" work beat visibility.** A reviewer could reasonably put "listed"
  first. The argument against it: a found listing becomes a letter, and an unsent
  letter helps nobody.
- **The page remembers which group is open** unless it is the first. That way new,
  more pressing work can still take the first place.
- **"What you opened" is remembered only until the page reloads.** It changes which
  button is filled. It is not evidence that anything was sent.
- **During a scan only the progress bar is redrawn.** The whole page used to be
  rebuilt every 1.5 seconds, which moved the keyboard focus and closed what was open.
- **Links to brokers are upgraded to `https`,** because you may type your details
  there. A site without `https` will not open.

## What must stay true

Please check these first. A change that breaks one should not be merged.

- [ ] The app still sends nothing and submits nothing.
- [ ] "Sent" still needs named letters and a confirmed number
      (`/api/sent` is unchanged).
- [ ] Only a person's look after a request gives "Verified gone".
- [ ] The assistant (MCP) gets no new tool. `/api/start` is for the browser and
      sits behind the same token and origin checks as other changes.
- [ ] No letter or form sheet is prepared from the browser before the sharing notice is
      accepted. The server checks it, not only the page.
- [ ] `/api/start` writes to the requested broker only, and never twice.
- [ ] Step links and privacy links use only `https` addresses. They need a public host name, no user
      name and no unusual port. `https://broker.com@other.site` becomes no link.
- [ ] `vendor/` is unchanged.

## How it was checked

**Automated:** 112 tests pass, 35 of them new, in `tests/test_next_actions.py` and
`tests/test_review_cases.py`. They cover
every status, the order, that no broker is in two answers, that no list is cut short, exact targeting, the notice, the hidden `form` state, the
path from overdue to reminder to silence, and unsafe links.

**By hand-written script in real Chrome 159, on Linux, with invented people.** This
script is not part of the repo:

- One filled button in view for each group that had data (ready, listed, review,
  check and stuck).
- Open a letter in Gmail (stubbed), cancel the confirmation, then confirm it.
- Write a letter for one listing, record a verdict, open a filtered list.
- Keyboard only: open the panel, stay inside it, close with Escape, return to the
  same button.
- A failed action keeps the button's text. A running scan does not rebuild the page.
- No sideways scrolling at 1200, 390 and 320 px on all four pages.
- Phone emulation with touch at 390, 320 and 664 px (sideways), with a broker name of over
  100 letters and a very long email address: nothing overflows, every button in the panel
  is at least 43 px high, Close stays in reach, and the page behind does not scroll.

| Measure | Before | After |
| --- | --- | --- |
| Most clicks to reach a broker | 22 | 3 |
| Dashboard width on a 390 px phone | 451 px | 390 px |
| Dashboard height on a 390 px phone | 1,937 px | 3,528 px |
| Contrast of grey text on the page (4.5 is the WCAG AA minimum) | 4.48 | 5.71 |
| Time to calculate the overview, about 1,000 brokers | 18 ms | 26 ms |

The page is longer than before, because it now holds three answers and the names behind
them. The strip at the top is there so that nobody has to scroll to get the short version.

**Not checked:** Safari and Firefox, a real phone, a screen reader, live broker
sites, and the owner's own data.

## Changes after the first review

A reviewer's findings were each tested against the code.

| Finding | Result |
| --- | --- |
| Test statuses in combination | **Right, and it found a real bug.** After 180 days the engine allows a new letter to the same broker. The app kept showing the old request and hid the new letter. The current request is now the last one written. All five suggested combinations have tests |
| Check links properly | **Right.** `https://spokeo.com@evil.example` was accepted. No broker on the shipped list lost its link through the stricter check. The comparison lists use it too |
| Same notice for letters and forms | **Right.** A form shares the same details, so `/api/forms` and `/api/start` now require it, and the notice mentions forms |
| Say clearly that opening a form is not submitting it | **Mostly right.** A confirmation with the broker's name existed, but it said "send" for forms. Forms now have their own wording, and the history says "submitted the form" |
| Three visual levels in the panel | **Adopted without folding.** The filled button was already the only one, but the rest had no order. Folding "advanced" would add a click and break the three-click rule |
| Test on a phone | **Partly possible.** Long names did stretch the page to 892 px; fixed. A real phone and Safari are still untested |
| All four CI jobs green | **Right.** The Mac jobs never started: GitHub cancelled them in the queue. Every push ran the tests twice, which doubled the wait. A branch is now tested once, through its pull request |

Two more problems turned up on the way. A skipped broker's reminder was still offered on
the Removals page. The request history in the broker panel was always empty, because the
server did not send it.

## Known limits

1. **Unsolvable items stay in the list.** There is no "remind me later". A refusal
   stays until you record a different answer or skip the broker. A snooze needs a saved date, so it
   belongs with the recheck schedule on the roadmap.
2. **"Check" appears as soon as a broker claims removal.** The plan says to look after
   two weeks. The app does not store the date of the claim yet.
3. **The notice guards what the app prepares.** The engine's own command line has its own rules.
4. **Reminders are written for all overdue brokers at once.** The engine works that
   way, and the text says so.
5. **Older browsers may keep several groups open,** if they do not support `name` on
   `<details>`. More than one filled button is then visible.
6. **The Removals page keeps its layout.** Only its links, phone layout and button
   weight changed.
7. **Complaint routes are still only counted.** When a broker ignores a reminder, the engine
   can name where to complain, but the app shows only how many such cases there are. That
   text belongs to the complaint packet on the roadmap.
8. **Another person's data takes extra clicks,** because you switch person first.
9. **There are no automated browser tests.** They would need a package or a larger
   test helper. That is a separate decision.

## How to review this

Read in this order: `steps.py`, `tests/test_next_actions.py`, then `app.py` and
`engine.py`, and `static/` last.

To see it with invented data, use a temporary folder so your own data stays out of it:

```sh
OPTOUT_HQ_DATA="$(mktemp -d)" python3 app.py --port 9001
```

Create an invented person with an `example.com` address, accept the notice, and draft
a few letters. Do not send them.

**Questions where another opinion would help**

1. Does each section answer its question without explanation?
2. Can you find information that takes more than three clicks?
3. Is "ready" before "listed" the right order?
4. Should "stuck" leave the list after some time, and what should bring it back?
5. Is five letters a good batch size?
6. Is any sentence in `steps.py` unclear, or does one promise more than the app knows?
7. Does any status in the table lead to a step that cannot be finished?

When you report a problem, please give the status, the data that triggers it, what
you saw and what you expected. Say whether you ran it or only read the code.
