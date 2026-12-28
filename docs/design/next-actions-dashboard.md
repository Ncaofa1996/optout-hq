# Design: a dashboard that says what to do next

*28 December 2026. Written for the people and agents who review this change.*

**In one paragraph.** The dashboard used to answer "what are my numbers?". It now
answers "what should I do now?". The server gives every broker one next step, or
a plain reason why there is none. The dashboard groups those steps in a fixed
order, and the broker panel shows the same step with one main button. The numbers
are still there, lower on the page.

Contents: [problem](#the-problem) · [rules](#the-rules-this-design-follows) ·
[the screens](#the-screens) · [every step](#every-status-and-its-step) ·
[the order](#why-this-order) · [decisions](#decisions-and-what-was-rejected) ·
[safety](#what-must-stay-true) · [tests](#how-it-was-checked) ·
[limits](#known-limits) · [review guide](#how-to-review-this)

## The problem

All of this was seen on `main` at `1ee834e`, with invented people.

| What was wrong | Evidence |
| --- | --- |
| Nothing said what to do first | The first screen held 7 number cards, 9 pipeline rows and an activity chart. Its one filled button was always "New removals", even with three letters written and unsent |
| The broker panel offered everything at once | For a written letter it showed about a dozen actions of similar weight. "Mark sent" was there, but no way to send the letter |
| Some waiting work was invisible | A request can become a form after a letter bounces or a reminder is due. The engine calls that state `form`. The app did not know it and showed "Not started" |
| Phones scrolled sideways | At 390 px the dashboard was 451 px wide, and most of the menu was out of sight |
| Privacy page links were broken for some brokers | Records such as `privatereports.com;` were used as links without `https://`, so they pointed back into the app |
| An error renamed the button | After a failed action, a button's text became its code name, such as `run-scan` |

![The dashboard before](images/dashboard-before.png)

## The rules this design follows

1. **One question per screen.** The dashboard's question is "what now?".
2. **One filled button in view.** If two things look most important, neither is.
3. **Say why.** Every step has a sentence with its reason, and "nothing to do" has
   one too.
4. **One source of truth.** `steps.py` decides. The browser only draws it, so the
   dashboard and the panel cannot disagree.
5. **Never offer a button that cannot work.** The engine will not write a second
   first letter to a broker for 180 days. A listing that comes back therefore leads
   to the broker's own page, not to "Write the letter".
6. **The app prepares, the person acts.** No step sends, submits or decides.
7. **Keep separate results separate.** No single score. A mixed score would add
   sites nobody searched to sites somebody did.

## The screens

### Dashboard

![The dashboard after](images/dashboard-after.png)

- Groups of steps, most pressing first. One is open at a time, and the first one
  opens by itself. Each shows up to four brokers and "See all".
- "Results so far" has five separate counts. Each opens the matching list.
- "All numbers and history" folds away the pipeline, activity, categories and Optery
  history. Nothing was removed except the "Sites tracked" card, whose number is now
  in the sentence above the results, and the "Drafts & forms" card, which is now the
  "ready" group.
- With nothing to do, it says so and gives the date of the next reply that is due.

### Broker panel

![The broker panel](images/broker-panel.png)

The step comes first, with the whole letter under it. The main button moves along
with the work: **Open in Gmail**, then **I sent it**. "I sent it" is always
available, because somebody may have sent the letter earlier, and it still asks for
confirmation.

### Phone

![Before, after, and the panel at 390 px](images/phone.png)

*Left: before. Middle: after. Right: the panel.* The menu wraps instead of hiding.
Buttons are at least 44 px high. Table rows become cards with the column name beside
each value, on every page.

## Every status and its step

"Group" is where it appears on the dashboard. A dash means it does not appear there.

| Status | Group | Main button | Why |
| --- | --- | --- | --- |
| Any, with a follow-up written | followup | Open in Gmail | The broker has not seen it yet |
| In progress, past its deadline | overdue | Write overdue reminders | The engine writes one per overdue broker |
| Draft ready | ready | Open in Gmail | It is written and only needs sending |
| Form ready | ready | Open their form | You solve the CAPTCHA and submit |
| Reappeared or still listed, after a request | listed | Open their privacy page | See rule 5 |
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

Two more groups concern no single broker:

- **scan** appears only until something has been scanned or marked.
- **batch** offers up to five new letters, only to people-search companies, and only
  when no written letter or form is waiting.

## Why this order

| Place | Group | Reason |
| --- | --- | --- |
| 1, 2 | followup, overdue | They have dates. Waiting makes the case weaker |
| 3 | ready | Finish what is started. It is the shortest step to a real request |
| 4 | listed | Strangers can see these today |
| 5 | review | It may turn into a listing |
| 6 | check | Usually good news, so it can wait behind possible bad news |
| 7 | stuck | It needs thought and may have no solution |
| 8, 9 | scan, batch | New work comes after open work |

"Stuck" was third in the first draft. That was wrong: a refusal can stay unsolved for
months, and it would have held the top of the page all that time.

## Decisions, and what was rejected

| Decision | Alternative | Why not |
| --- | --- | --- |
| Rules in Python, in one file without side effects | Rules in `app.js` | The project has no JavaScript test setup, and two screens would need the same rules |
| `overview()` returns the groups | A new `/api/next` | The page already loads the overview. A second request could disagree with it |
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
- [ ] No letter is written before the sharing notice is accepted.
- [ ] `/api/start` writes to the requested broker only, and never twice.
- [ ] Step links and privacy links use only `https` addresses. A `javascript:` address in a broker
      record becomes no link.
- [ ] `vendor/` is unchanged.

## How it was checked

**Automated:** 92 tests pass, 15 of them new, in `tests/test_next_actions.py`. They cover
every status, the order, exact targeting, the notice, the hidden `form` state, the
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

| Measure | Before | After |
| --- | --- | --- |
| Dashboard width on a 390 px phone | 451 px | 390 px |
| Dashboard height on a 390 px phone | 1,937 px | 1,772 px |
| Contrast of grey text on the page (4.5 is the WCAG AA minimum) | 4.48 | 5.71 |
| Time to calculate the overview, about 1,000 brokers | 18 ms | 24 ms |

**Not checked:** Safari and Firefox, a real phone, a screen reader, live broker
sites, and the owner's own data.

## Known limits

1. **Unsolvable items stay in the list.** There is no "remind me later". A refusal
   stays until you record a different answer or skip the broker. A snooze needs a saved date, so it
   belongs with the recheck schedule on the roadmap.
2. **"Check" appears as soon as a broker claims removal.** The plan says to look after
   two weeks. The app does not store the date of the claim yet.
3. **Reminders are written for all overdue brokers at once.** The engine works that
   way, and the text says so.
4. **Older browsers may keep several groups open,** if they do not support `name` on
   `<details>`. More than one filled button is then visible.
5. **The Removals page keeps its layout.** Only its links, phone layout and button
   weight changed.
6. **There are no automated browser tests.** They would need a package or a larger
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

1. Is "ready" before "listed" the right order?
2. Should "stuck" leave the list after some time, and what should bring it back?
3. Is five letters a good batch size?
4. Is any sentence in `steps.py` unclear, or does one promise more than the app knows?
5. Does any status in the table lead to a step that cannot be finished?

When you report a problem, please give the status, the data that triggers it, what
you saw and what you expected. Say whether you ran it or only read the code.
