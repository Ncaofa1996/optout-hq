# OptOut Console: Master Plan and SOPs

*Written 27 December 2026, updated 28 December 2026.*

This is the full plan the app is built from: the reasoning, the rules for each
phase and the steps to run it. What is done and what comes next is in the
[roadmap](../ROADMAP.md), and finished changes are in the
[changelog](../CHANGELOG.md). Where they disagree, the roadmap is newer.

## Summary

Build a private web app that tracks every deletion request, with two engines behind it: the GitHub script for email letters, and a browser helper you build for people-search sites. The GitHub script cannot search people-search sites, submit their forms or check that a listing is gone.

**Start from your own repo.** [optout-hq](https://github.com/Ncaofa1996/optout-hq) already has a working dashboard around the same engine. It was fixed and extended instead of built again. The first 20 fixes and the safety work are done: see the [changelog](../CHANGELOG.md).

**Scope of version 1:** your own data, in Ohio, on one machine you own, a Mac first and the Ubuntu server later. Other people can be added later, each with written consent.

**The five decisions that shape everything else**

1. **Two lanes.** Email letters go through [f-ck\_data\_brokers](https://github.com/gary23w/f-ck_data_brokers). People-search forms go through a visible browser that fills in the form and stops, so you solve the CAPTCHA and press submit.
2. **Keep “Another US state” for Ohio, with corrected letter wording.** The engine’s own text cites “the privacy law of my state of residence”, and Ohio has no such law. optout-hq replaces that sentence. “Anywhere else” also words the letter well, but it leaves out 33 relevant brokers, including Ohio Resident Database, OpenPeopleSearch and GladIKnow.
3. **“The broker says deleted” and “I checked and it is gone” are separate results.** Only the second counts as a removal.
4. **Practice mode is the default.** No real broker is contacted until Phase 6.
5. **REA is optional.** It inspects software and recordings. It does not generate an app.

**Start here if you want results this week**

- [ ] Use the [PeopleConnect suppression page](https://suppression.peopleconnect.us/login) for Intelius, TruthFinder and Instant Checkmate.
- [ ] Do the Spokeo and Whitepages forms by hand (see the first batch).
- [ ] Freeze your credit at Equifax, Experian and TransUnion.
- [ ] Consider EasyOptOuts at [$19.99 a year](https://easyoptouts.com/pricing) as a baseline to measure your app against.

## How the four plans compare

Each plan is strongest in a different place. The first research report covers verification and people-search sites. The second plan (SOP-PRIV-APP-001) covers product design. The third plan (Privacy Removal Tracker v1.1) covers safe sending and record-keeping. The fourth (OptOut Console v2.1) mostly agrees with this document and tightens the details. This document combines them, and corrects errors found by running the engine on 27 December 2026 with a made-up Ohio resident.

### Taken from the second plan

| Idea | Why it improves the build |
| --- | --- |
| A pass/fail gate after every phase | You know when to move on, and so does a coding agent |
| Preview before every campaign | You see each recipient before your name goes out |
| Reply screen with the broker’s message beside the drafted answer | Turns the slowest job into one decision per message |
| Complaint packet builder | Dates, letters and screenshots are already in the database |
| Broker email shown as plain text, remote images blocked | Tracking pixels cannot confirm that your address is live |
| Daily send limit | Protects the mailbox from spam blocks |
| Broker categories and a slide-over detail panel | Makes a long broker list usable |
| Gmail, Microsoft and Proton sign-in options | The engine already supports all three |
| PDF and CSV progress report | A lasting record of what was asked and when |

### Changed before adopting

| The second plan says | What this plan does instead |
| --- | --- |
| Mark a request “verified removed” on a broker’s notice **or** a check | Keeps them apart. A notice is a claim, a check is evidence |
| Take screenshots with a headless browser | Uses a visible browser, because CAPTCHAs need a person |
| Import the engine’s Python files directly | Allowed in one file only. optout-hq does this in engine.py, with a pinned copy and the engine’s own lock, and it works. Avoid the menu functions, which print and wait for a terminal user |
| Encrypt the database with SQLCipher | Encrypts the whole data volume, because the engine keeps its own plain `state.json` beside the database |
| Pass Phase 2 at 1,000+ brokers | Passes at 15 checked routes. Engine plus Optery already gives about 1,670 distinct domains, but size does not prove a route works |
| “Dishonorable” as a request status | Makes it a label on the broker. A request to a difficult broker can still succeed |
| React, Tauri and Capacitor | Starts with the plain web app already in optout-hq. Native wrappers wait until something needs them |

### Errors in the second plan

| Claim | What testing or the source shows |
| --- | --- |
| Point the engine at Mailpit on port 1025 | Fails with “STARTTLS extension not supported”. The engine refuses unencrypted mail, so Mailpit needs a certificate (SOP 1.2) |
| Inject test replies into Mailpit’s IMAP folder | Mailpit offers [SMTP, an API and POP3](https://cdn.jsdelivr.net/gh/axllent/mailpit@develop/README.md), with no IMAP listed. Use the `reply` command with text files |
| Mailpit and Proton Bridge both on port 1025 | They collide. Move one of them |
| Run `analyze-javascript-application` on a captured session | That command takes an app. A recording needs `inspect-web-network-capture` |
| DROP covers 1,000+ brokers | [Over 600](https://www.paloaltoonline.com/calmatters/2026/12/17/dozens-of-data-brokers-broke-californias-privacy-law/), and only Californians can use it |
| Open `http://localhost:8080` on an iPhone | On a phone, localhost is the phone itself. Use a private HTTPS address through Tailscale |
| No mention of Ohio | Ohio changes the letter wording, the reachable sites and the complaint route |

### Errors in the first report

| Claim | Correction |
| --- | --- |
| “Another US state” gives Ohio a voluntary-request letter | It cites a state privacy law Ohio does not have. optout-hq now replaces that sentence and keeps the setting, because “Anywhere else” drops 33 relevant brokers |
| FastPeopleSearch and TruePeopleSearch in the top four | EasyOptOuts reports that both [refuse people in states without privacy laws](https://easyoptouts.com/sites) |
| CheckPeople by web form | The form was [still broken in October 2026](https://easyoptouts.com/guides/how-to-remove-yourself-from-checkpeople). Phone or email instead |
| ThatsThem route unknown | [thatsthem.com/optout](https://thatsthem.com/optout). Spokeo’s registry entry lists ThatsThem as one of its sites |
| Optery license known only second-hand | Confirmed as [CC BY-NC-SA 4.0](https://github.com/optery/optery-data-brokers-directory/blob/main/LICENSE.md): credit Optery, no commercial use |
| A mail sink on port 1025 works as is | Same encryption problem as above |

### Taken from the third plan

| Idea | How it is used here |
| --- | --- |
| Every send is tied to a stored approval | SOP 3.3 compares each waiting letter with what you approved, and blocks the send if anything differs |
| Audit the engine before building on it | Done. The results are in “What the engine does when things go wrong” |
| Opt-out, deletion and “no record” are different outcomes | Each request stores its outcome separately from its status |
| Tests for interrupted and repeated sends | Added to Gate 3 |
| A pause switch | Stops all sending and schedules, while status checks still work |
| No single “privacy score” | The dashboard shows separate counts, each with its total |
| Start on one Mac | Version 1 runs on one machine. The visible browser and the app no longer need to talk across two |
| Incident steps, consent withdrawal and update rollback | Added to the operating SOPs |

### Changed or left out from the third plan

| The third plan says | What this plan does instead |
| --- | --- |
| A broker’s explicit confirmation counts as a completed deletion | It stays a claim until you recheck the listing |
| Finding your listings waits for the last phase | You search the first 15 sites by hand from the start, because those listings are what strangers see |
| Compare three ways to connect the engine | Keep the working method in optout-hq: one file calls a pinned copy of the engine |
| Two lists of 16 statuses that do not match | One list of statuses, plus a separate outcome |
| About 20 database tables | 12 tables |
| PostgreSQL, Redis, accounts and login routes for a hosted version | Left out until you decide to serve other people |
| Test sending with a local mail server | Same gap as the others: it needs a certificate |
| Verify jurisdictions before use, with no mention of Ohio | Ohio’s wording and limits are written in |

### Taken from the fourth plan

| Idea | How it is used here |
| --- | --- |
| Give every route a next check date | Added to the data model, so old routes show as stale |
| Block a second open request to the same broker unless you give a reason | Added to SOP 3.1 |
| Record which email alias each request used | Shows which broker leaked an address |
| Test mailbox reading against a local mail server with IMAP, such as GreenMail | Added to SOP 5.1. Not yet tried with the engine |
| Keep a short decision log | `docs/decisions.md`, starting with the open decisions |
| Review a data source’s license before importing it | Applied to the lists already in optout-hq |

### Changed or left out from the fourth plan

| The fourth plan says | What this plan does instead |
| --- | --- |
| Build a new FastAPI and HTMX app | Improves optout-hq, which already works without either |
| Link a Mac browser to an Ubuntu server through a private API | Runs both on one machine, so the link is not needed |
| A unique key on each delivery means retries can never send twice | The engine chooses letters from its own queue, so an app key cannot stop it. Check the queue before sending |
| Store an approval for each letter | Also covers the gap this leaves: `send` takes everything waiting, approved or not |
| `answered` means the broker acknowledged | It means you answered the broker’s excuse, so the request is still waiting |
| 16 tables | 12 tables |

## What each tool and source is for

| Source | What it gives you | Limits |
| --- | --- | --- |
| [f-ck\_data\_brokers](https://github.com/gary23w/f-ck_data_brokers) | Letters, sending, reply sorting, reminders, form sheets, a tool server for AI agents. MIT license | No listing search, no form submission, no removal check |
| [REA](https://github.com/morluto/rea) | Inspects apps, websites and saved browser recordings | Its [disclaimer](https://github.com/morluto/rea/blob/main/DISCLAIMER.md) rules out copying proprietary software and bypassing bot protection |
| [Optery directory](https://github.com/optery/optery-data-brokers-directory) | 942 brokers: 794 with an email, 511 with an opt-out link | Personal use only, with credit |
| [EasyOptOuts site list](https://easyoptouts.com/sites) | A people-search checklist: 137 direct, 15 limited by state, 74 indirect | Use as a cross-check. Its code is private |
| [Optery’s Dishonorable list](https://help.optery.com/en/article/the-dishonorable-data-broker-list-13ykn8r/) | Which brokers to expect trouble from | Help article, so record the names only |
| [Frontline Privacy](https://frontlineprivacy.com/data-brokers), [Offlist](https://www.offlist.me/search?category=brokers), [DeleteMe](https://joindeleteme.com/sites-we-remove-from/) | Ideas for categories, and gaps to check | No reuse terms found. Do not copy their guides |

### What the engine does for an Ohio resident

| Test | Result |
| --- | --- |
| Built-in test suite | 591 tests passed, 2 skipped |
| Broker list loaded | 1,022 entries, 903 with an email address |
| `optout-all --preview` for Ohio | 8 emails and 17 forms |
| People-search companies on the list | About 65, written to 20 at a time |
| Details in each letter | Name, email, city, state and country |

The gap between 25 and 1,022 matters. `optout-all` picks only brokers with evidence of Ohio coverage. `letters` and `auto` can write to the whole list, which gives your name and email to companies that may never have had them. Version 1 therefore writes to people-search companies first and never runs plain `auto --send`.

### What the engine does when things go wrong

The engine handles interruptions well, but it cannot send one chosen letter. That gap is why the app needs its own approval step.

| Question | Result | What the app must do |
| --- | --- | --- |
| What if sending is killed halfway? | Killed after 2 letters, then run again. No duplicates | Retry safely, in small batches |
| What if two runs start together? | The second waited its turn. No duplicates | Run one job at a time per person |
| Can it write to a broker twice? | It refused to write a second first letter | Nothing extra |
| Can you send one chosen letter? | No. `send` takes whatever is waiting, follow-ups first, up to the limit | Check everything waiting before each send |
| Can you hold one letter back? | Yes. `skip` with its reference removes the draft and skips that broker | Offer this as “Remove” on the approval screen |
| Can the app read progress during a send? | `list` waits for the send to finish | Read `state.json`, which is replaced whole at each save |
| How are failures reported? | Exit code 1 and a plain sentence | Use the code, and show the sentence |
| Is there structured output? | Commands print text. `state.json` and the agent tool server use JSON | Never read progress from printed text |

One small risk remains. The engine records a letter just after the mail server accepts it, so a crash in that instant could repeat a single letter.

### Where REA fits

- **Good use:** debugging your own app, or listing the steps in a recording of an opt-out form that you filled in yourself.
- **Not for:** taking apart Optery’s app, replaying a broker’s hidden requests, or getting past a CAPTCHA.
- **Studying Optery:** use its public pages and your own free account, then write the feature description in your own words.

## How the system fits together

Everything about you stays on your own machines. The only things that leave are the letters you approve and the forms you submit.

```mermaid
flowchart TD
    you["You, on Mac or phone"] --> app
    subgraph own["Your machines, private network only"]
        app["Web app<br/>dashboard, queue, schedule, proof"]
        app --- store[("Encrypted volume<br/>database, screenshots,<br/>one engine folder per person")]
        app --> letters["Email lane<br/>engine writes letters,<br/>sorts replies, writes reminders"]
        app --> forms["People-search lane<br/>helper fills in the form, then stops"]
        app --> checks["Removal checks<br/>reopens the listing, saves a dated screenshot"]
    end
    letters -->|"you approve and send"| mail["Broker-only mailbox"]
    forms -->|"you solve the CAPTCHA and submit"| sites["People-search sites"]
    checks -->|"you mark it gone or relisted"| sites
```

### Stack

| Part | Choice | Why |
| --- | --- | --- |
| Server | Python’s built-in web server, already in optout-hq | It works today with nothing to install, and shares the engine’s language |
| Pages | Plain HTML, CSS and JavaScript, already in optout-hq | One codebase and no separate build step |
| Database | SQLite on the encrypted volume | One small household does not need a database server |
| Schedule | launchd on a Mac, systemd on Ubuntu | Logs and restarts are built in |
| Browser helper | Playwright, visible window, on your Mac | You need to see the form and solve the CAPTCHA |
| Private access | Tailscale with HTTPS, once you want phone access | Your phone needs a secure address to install the app |
| Passwords | The system keychain, or an environment file only you can read | Never stored in the database or in Git |

A web app also covers the iPhone and Mac question. Optery’s iOS listing says it [runs on M1 Macs or newer but is not verified for macOS](https://apps.apple.com/us/app/optery/id6503983126). Yours will open in any browser.

### Request statuses

```mermaid
stateDiagram-v2
    [*] --> NotChecked
    NotChecked: Not checked
    Found: Listing found
    NeedsYou: Needs you
    Waiting: Sent, waiting
    Says: Broker says removed
    Gone: Verified gone
    Silent: Refused or silent
    Complaint: Complaint filed
    Word: Closed on the broker's word
    Ohio: Not available in Ohio
    NotChecked --> Found
    Found --> Ready
    Ready --> NeedsYou
    Ready --> Ohio
    NeedsYou --> Waiting: you submit or approve
    Waiting --> Says
    Waiting --> Silent: deadline passed
    Silent --> Complaint
    Says --> Gone: you check the listing
    Says --> Word: no public listing
    Gone --> Relisted
    Relisted --> Ready: start again
```

Only a check of the listing ends in "Verified gone".

Email letters go through “Needs you” once, for approval. A search that finds nothing stays at “Not checked” with a new date.

| Engine status | App status | Outcome |
| --- | --- | --- |
| `draft`, `answer_waiting`, `form`, `form_followup`, `id_wall` | Needs you | None yet |
| `sent`, `acknowledged`, `answered` | Sent, waiting | None yet |
| `done` | Broker says removed | Deletion claimed |
| `suppressed` | Broker says removed | Opt-out only, deletion unconfirmed |
| `no_record` | Closed on the broker’s word | No record found |
| `refused` | Refused or silent | Refused |
| `bounced`, `form_blocked` | Needs you, to find another route | None yet |

The three outcomes are never added together. An opt-out can leave your data in place, and “no record” is not a deletion.

### Data model

| Table | Main fields |
| --- | --- |
| `person` | Name, state, engine folder, consent date and file, active |
| `identity` | Person, type (name, email, city, phone), value, share rule (never, only if the site already shows it, always) |
| `broker` | Name, domain, parent company, category, difficult flag, states refused, sources with date and license |
| `route` | Broker, type (form, email, phone, suppression page), address, verification needed, last checked, next check due, working or broken |
| `listing` | Person, broker, profile link, details shown, first seen, last seen |
| `request` | Person, broker, listing, lane, status, outcome, email alias used, engine reference, sent date, due date, next check |
| approval | Request, recipient, fingerprint of the exact text, details shared, time. Never edited |
| engine\_run | Person, command, engine version, start, end, exit code, requests changed |
| `message` | Request, direction, sender domain, plain text, engine’s label, approved answer |
| `evidence` | Request, type, file, date, file hash |
| `event` | Request, time, who acted, what changed. No personal details |
| `task` | Request, what you need to do, due date, done |

`route` is separate from `broker` because routes break often, and one broker can have a form, an email address and a phone number.

## Brokers: Ohio rules and the first batch

Ohio has [no comprehensive consumer privacy law](https://www.recordinglaw.com/us-laws/data-privacy-laws/ohio-data-privacy-laws/), so most requests rest on the broker’s own policy. This is general information, not legal advice.

| Rule | What the app does |
| --- | --- |
| No Ohio deletion right to cite | Letters rely on the broker’s privacy policy “and any privacy law that applies where I live” |
| California’s DROP is for Californians | Hidden for Ohio profiles |
| Some sites refuse Ohio residents | Status “Not available in Ohio”, rechecked twice a year |
| Credit bureaus and background-check companies follow federal credit law | Separate checklist: freezes and disputes, not deletion requests |
| A broker breaks its own published policy | Complaint to the Ohio Attorney General or the FTC |

### First batch

Work from the top. One request often covers a whole family of sites, but check each site before closing it. Routes come from the Optery directory, the engine’s broker list and EasyOptOuts’ guides. Recheck each one on the day you use it.

The app shows this list under **First 15**, from `first_batch.py`. The last column is a test on 28 December 2026: each page was opened with no name entered and nothing submitted.

| # | Broker | Route | What to expect | Test |
| --- | --- | --- | --- | --- |
| 1 | PeopleConnect: Intelius, TruthFinder, Instant Checkmate, US Search | [Page](https://suppression.peopleconnect.us/login) | Enter an email address, then follow the link they send. It hides your report when somebody searches your name. It does not delete your data. | Opened |
| 2 | Spokeo | [Page](https://www.spokeo.com/optout) | Paste the address of your listing. Expect a CAPTCHA and an emailed link, once for each listing. | Not readable from the test browser |
| 3 | ThatsThem | [Page](https://thatsthem.com/optout) | The form requires your street address, phone and email. Give only what your listing already shows. Check it even after Spokeo. | Opened |
| 4 | Whitepages | [Page](https://www.whitepages.com/suppression-requests) | Expect an automated call to your phone, once for each listing. | Not readable from the test browser |
| 5 | BeenVerified: PeopleLooker, NeighborWho, Ownerly, NumberGuru, Bumper | [Page](https://www.beenverified.com/svc/optout/search/comprehensive_optouts) | One company with several sites. Check each site afterwards. | Not readable from the test browser |
| 6 | MyLife | [Page](https://www.mylife.com/privacyrequest) | The form requires your birth year, ZIP code, an email check and a CAPTCHA. For states without a privacy law, they say they accept requests at their own discretion. | Opened |
| 7 | CheckPeople. FreePeopleSearch, Information.com, PublicRecord.com and Unmask each need their own request | [Page](https://checkpeople.com/opt-out) | Enter an email address, then follow the link they send. A guide reported this form broken in October 2026. If it fails, send the letter instead. | Opened |
| 8 | Ohio Resident Database | [Page](https://www.ohioresidentdatabase.com/opt-out) | You need the address of your listing. | Not readable from the test browser |
| 9 | InfoTracer | [Page](https://infotracer.com/optout/) | Nobody has tried this one yet. | Not readable from the test browser |
| 10 | Veripages | [Page](https://veripages.com/inner/control-privacy) | Press "Start removal process", then confirm by email. Online they remove one record. For more, write to the support address on the page. | Opened |
| 11 | SpyFly | [Page](https://www.spyfly.com/help-center/privacy-requests) | Use the form, or send the letter. | Not readable from the test browser |
| 12 | Nuwber | [Page](https://nuwber.com/removal/link) | Paste the address of your listing, or send the letter. | Not readable from the test browser |
| 13 | OpenPeopleSearch | [Page](https://openpeoplesearch.com/Consumer) | Choose your state first. They confirm the opt-out, not a deletion. | Opened |
| 14 | GladIKnow | [Page](https://gladiknow.com/opt-out) | You must choose a state, and only some are offered. Never choose a state you do not live in. | Opened. **Ohio is not offered** |
| 15 | Acxiom | [Page](https://www.acxiom.com/optout/) | Choose addresses, phones and emails, then answer the email they send. This is marketing data, so there is no public listing to check. | Opened |

**Try once by hand, expect a refusal:** FastPeopleSearch, TruePeopleSearch, FamilyTreeNow, PeopleFinders, USPhoneBook, Spy Dialer, Advanced Background Checks. If one refuses, log it and move on. Always give your real state.

**Still to research:** Radaris, PublicDataUSA, LexisNexis, Epsilon.

### Order after the first batch

1. Any site that shows you in a Google search of your name and city.
2. People-search companies on the engine’s list, by email.
3. The Ohio list from `optout-all --preview`.
4. Marketing brokers, only if you accept sharing your name and email to be suppressed.

## Build SOPs

Work through the phases in order. Do not start a phase until every box in the gate before it is ticked. Commands marked **tested** were run on 27 December 2026 on Linux with Python 3.13.

### What optout-hq already covers

As of 28 December 2026.

| Phase | Already there | Still to do |
| --- | --- | --- |
| 0. Setup | Runs on a Mac. The `data` folder is private to your account | Check disk encryption and the broker-only mailbox |
| 1. Engine | Exact copy, pinned at `dad729b`. A test checks that Ohio letters cite no state law | Run the practice sends yourself |
| 2. Registry | Broker list, plus gaps against other services | Ohio labels, checked dates, company families |
| 3. App and dashboard | Dashboard, statuses, drafts, reminders, report, tests, local web security, claimed and verified kept apart | Practice mode and pause |
| 4. People-search helper | Search links, screenshots, and scan hints that never become verdicts | The form helper |
| 5. Replies and checks | Reads pasted replies, before and after pictures | Recheck schedule, complaint packet, mailbox reading |
| 6. Go live | Drafts and manual sending | Start small, once the earlier gates pass |

### Phase 0: Safe place to work

**SOP 0.1: Prepare the machine**

1. Pick one machine for version 1. A Mac is the simplest, because the visible browser runs there too. Move to the Ubuntu server after Gate 6.
2. Turn on disk encryption: FileVault on a Mac, LUKS on Ubuntu.
3. Create `/opt/optout/data` and make it private: `chmod 700 /opt/optout/data`.
4. Install Python 3.11 or newer, Git and Mailpit.
5. Install Node.js only if you will use REA. It needs a recent 22, 24 or 26 release, which is newer than Ubuntu’s own package.
6. Add Tailscale when you want the app on your phone.

*Why:* the engine stores your details in a plain file. Encrypting the volume covers that file, the database and the screenshots together.

**SOP 0.2: Set up the mailbox**

1. Create a new mailbox used only for broker mail. Never use your main inbox.
2. Turn on two-step sign-in and create an app password.
3. List the older addresses brokers may already hold. A new mailbox alone gives a broker nothing to match.

*Option:* the engine can send through SimpleLogin with a different alias per broker. If spam arrives at one alias, you know who leaked it.

**Gate 0**

- [ ] Disk encryption is on
- [ ] The mailbox works, and its password is in a password manager
- [ ] No port on the machine is open to the internet

### Phase 1: Prove the engine with a made-up person

**SOP 1.1: Install and test (tested)**

```sh
cd /opt/optout
git clone https://github.com/gary23w/f-ck_data_brokers engine
cd engine
git checkout dad729bd6951c919203490159a049ecc1a87eac5
python3 -m unittest
python3 fuck_data_brokers.py --help
```

*Expected:* “Ran 591 tests” and “OK (skipped=2)”. Pinning the commit means an update cannot change behavior without you noticing.

**SOP 1.2: Start a practice mail server (tested)**

```sh
mkdir -p /opt/optout/data/practice && cd /opt/optout/data/practice
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout sink.key -out sink.crt -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
mailpit --smtp 127.0.0.1:1025 --listen 127.0.0.1:8025 \
  --smtp-tls-cert sink.crt --smtp-tls-key sink.key \
  --smtp-auth-accept-any
```

Get Mailpit from [its releases page](https://github.com/axllent/mailpit). If Proton Bridge runs on the same machine, use port 2025 here instead.

**SOP 1.3: Send practice letters (tested)**

```sh
cd /opt/optout/engine
mkdir -p -m 700 /opt/optout/data/people/practice
export FDB_HOME=/opt/optout/data/people/practice
export FDB_SMTP_HOST=127.0.0.1 FDB_SMTP_PORT=1025
export FDB_SMTP_SECURITY=starttls FDB_SMTP_USER=x FDB_SMTP_PASS=x
export FDB_MAIL_CA_FILE=/opt/optout/data/practice/sink.crt
python3 fuck_data_brokers.py setup
python3 fuck_data_brokers.py brokers
python3 fuck_data_brokers.py letters --type people-search
python3 fuck_data_brokers.py send --limit 2
```

1. In `setup`, enter an invented name and an `example.com` address, then choose **Anywhere else**.
2. Open `http://127.0.0.1:8025` and read the two letters.
3. Delete the practice folder when finished. The engine now believes those brokers were contacted, so never reuse it for a real person.

*If it fails:* “STARTTLS extension not supported” means Mailpit is running without its certificate.

**SOP 1.4: Preview Ohio coverage (tested)**

```sh
FDB_HOME=/opt/optout/data/people/preview python3 fuck_data_brokers.py optout-all --preview
```

Answer “Ohio” when asked. No profile or letter is saved, and nothing is sent. Use the result as a list only: `optout-all` does not run under the “Anywhere else” setting.

**Gate 1**

- [ ] All engine tests pass on your machine
- [ ] Two letters arrived in the practice mailbox and nowhere else
- [ ] The letters do not mention an Ohio privacy law
- [ ] The letters hold no street address, phone number or birth date

### Phase 2: Broker registry

**SOP 2.1: Merge the lists**

1. Clone the Optery directory and read `data/data-brokers.json`.
2. Read the engine’s `brokers.json` and `more_brokers.json` in `src/fuck_data_brokers/data/`.
3. Match on website domain first. Send near-matches on name to a review file, never merge them automatically.
4. Record the parent company, so one family appears as one group.
5. Store the source, its date and its license on every row. Keep Optery’s rows removable.
6. Skip businesses that sell work contacts unless you turn them on.

**SOP 2.2: Check the first 15 routes**

1. Open each route in the first-batch table by hand.
2. Record the fields it asks for, the verification type and today’s date.
3. Mark anything broken, and note the fallback.

**Gate 2**

- [ ] No domain appears twice
- [ ] 15 routes have a checked date
- [ ] Sites that refuse Ohio residents are labeled

### Phase 3: App core and dashboard

**SOP 3.1: Build the data layer**

1. Create the tables in the data model, with a migration tool from the first day.
2. Put the allowed status changes in one place and test every one. Block a second open request to the same broker unless you give a reason.
3. Keep `engine.py` as the only file that calls the engine. Give each person a separate `FDB_HOME`, and pass the person to every call.
4. Block `send`, `auto --send` and form submission in the adapter whenever practice mode is on.

**SOP 3.2: Build the screens**

| Screen | What it shows |
| --- | --- |
| Overview | Found, waiting, needs you, verified gone, relisted, next check date |
| Needs you | Forms, codes, links to check and replies to approve, oldest first |
| Brokers | Filters for category, route, difficulty and status, with a detail panel |
| Replies | The broker’s message as plain text beside the drafted answer |
| Proof | Before and after screenshots, and the PDF and CSV report |
| Settings | Practice mode banner, mailbox, daily send limit, list dates |

**SOP 3.3: Build the approval gate**

1. Show the recipient, subject, full letter and every detail it shares.
2. On approval, store the request reference and a fingerprint of the recipient and text.
3. Before each send, read everything waiting in the engine, including follow-ups.
4. If anything waiting has no approval, or its text has changed, send nothing and show what differs.
5. Offer “Remove”, which runs `skip` with the letter’s reference. To undo it later, use the broker’s name, not the reference.
6. After sending, read the state file again and save the result as an engine run.
7. Add a pause button that blocks sending and schedules but not status checks.

*Why the text matters:* the engine rewrites waiting letters when your details change. An approval for the old text should not cover the new one.

*When you need this:* optout-hq does not send email, so pressing send in Gmail is already your approval. Build SOP 3.3 only if you add automatic sending.

**Gate 3**

- [ ] Every screen works with invented people on a laptop and a phone-sized window
- [ ] A test proves practice mode cannot send
- [ ] One unapproved letter blocks the whole send
- [ ] Killing a send and running it again creates no duplicates
- [ ] Pause stops sending, and status still updates
- [ ] Engine statuses match the app after each sync

### Phase 4: People-search helper

**SOP 4.1: Practice on your own pages**

1. Write simple local pages: a search page, a profile, an opt-out form with a stand-in CAPTCHA, and an email-code step.
2. Add failure pages: broken form, “no records”, ID demanded, state refused.
3. Run the helper against these until it handles all of them.

**SOP 4.2: Write one recipe per broker**

1. List the steps, and the fields taken from the person’s profile.
2. Open a visible browser, fill in the fields and stop.
3. You check the page, solve the CAPTCHA and press submit.
4. Save a screenshot before and after, and ask “Did it accept the request?”
5. If the form asks for more than the site already shows about you, stop and mark it for review.

Never add CAPTCHA-solving services, stealth plug-ins or rotating proxies. If a site’s terms forbid assisted filling, fill it in by hand and only log the result.

**Gate 4**

- [ ] Five recipes pass on the local pages
- [ ] The helper always stops before submit
- [ ] Broken forms go to “Needs you” with the fallback route

### Phase 5: Replies, checks and complaints

**SOP 5.1: Handle replies**

1. Read the mailbox with the engine’s `inbox` command. It only looks.
2. Show each message as plain text with remote images blocked.
3. Flag links whose domain differs from the broker’s. A person opens them, never the app.
4. Test with saved text files through the `reply` command. Include one that removes you from a mailing list only, which must not close a deletion request. Then test mailbox reading once against a local mail server with IMAP, such as GreenMail.

**SOP 5.2: Check removals**

1. Two weeks after a broker says it is done, reopen the listing and search again.
2. Save a screenshot and mark it gone or still there.
3. For brokers with no public listing, record “Closed on the broker’s word”. Never count it as verified.
4. Recheck the first batch monthly for three months, then every four months.

**SOP 5.3: Prepare a complaint**

1. After a refusal, or no answer to a final notice, collect the letters, dates and screenshots.
2. Quote the broker’s own published promise if it broke one.
3. Export one PDF. You file it yourself.

**Gate 5**

- [ ] Test replies all land in the right place
- [ ] A relisted profile reopens its request
- [ ] A complaint packet exports with every date filled in

### Phase 6: Go live, small

1. Record your own consent in the app.
2. Add your real profile in optout-hq and leave the location on “Work it out from my state”. If you run the engine by itself, choose **Anywhere else** instead and handle the US-only brokers by hand.
3. Search the first 15 sites by hand for your name with each city you have lived in. Save the link and a screenshot of every listing. This is your “before” record, and the total for your removal rate.
4. Turn practice mode off for one person and five brokers.
5. Run for two weeks and fix what breaks.
6. Add the rest of the first batch, then people-search letters, 20 a week.

**Gate 6**

- [ ] Nothing was sent that you did not see first
- [ ] At least one removal is verified by a screenshot
- [ ] A backup has been restored on another machine

*Roll back:* turn practice mode on and stop the schedule. Sent letters cannot be recalled, which is why this phase starts with five.

## Operating SOPs

| Routine | When | Steps | Done when |
| --- | --- | --- | --- |
| Clear the queue | Two or three times a week | Do the forms, check links, approve replies, refuse ID demands with `noid` | Nothing is older than a week |
| Send letters | Weekly | Preview the batch, remove anyone you doubt, send, then sync | The app and engine agree |
| Verify removals | Weekly | Reopen the listings that are due, take screenshots, mark the result | Every due item has evidence |
| Recheck the first batch | Monthly for three months, then every four | Search again and reopen anything relisted | Next date is set |
| Update sources | Monthly | Pull the engine into a test copy, run its tests, then move the pinned commit and note the old one for rollback | Tests pass |
| Fix a broken route | When a recipe fails or mail bounces | Check the site by hand, update the route and date, tell the engine’s project if its list is wrong | Next run passes |
| Add a person | When someone asks | Signed consent, own mailbox, own `FDB_HOME`, known addresses, first scan | Consent is stored before anything is sent |
| Remove a person | On request | Stop the schedule, export their report, delete their rows, folder, screenshots and backups | A search for their name finds nothing |
| Withdraw consent | When a person changes their mind | Pause their schedule, remove waiting letters, record the date, offer an export or full removal | Nothing is waiting to send for them |
| Handle an incident | A wrong send, lost device or suspected break-in | Press pause, change the mailbox app password, list the letters and people affected, tell those people, fix the cause, restore from a checked backup if needed | The cause is written down and has a test |

## Risks, cost and open decisions

### Risks

| Risk | Protection |
| --- | --- |
| Your details reach brokers that never had them | People-search first, preview every batch, no plain `auto --send` |
| The app itself becomes a file on you | Encrypted volume, private network only, logs without personal details |
| A coding agent sends your details to its AI provider | Agents work only with invented people. Never connect one to your real folder |
| A false “deleted” | Only a screenshot check counts |
| A phishing link posing as a broker | A person checks the domain. The app never opens links |
| An engine update changes behavior | Pinned commit, with tests before every update |
| You decide to sell the app | Remove Optery’s data first, then get legal advice on acting for others |

### Build or buy

| Option | Yearly cost | Removed in the 2024 Consumer Reports test |
| --- | --- | --- |
| EasyOptOuts | $19.99 | 65% |
| Optery Ultimate | $249 (third-party price) | 68% |
| Opting out by hand | $0 | 70% |
| This app | Your time, plus any mailbox or alias fee | Not measured |

The [Consumer Reports test](https://advocacy.consumerreports.org/press_release/consumer-reports-evaluation-of-people-search-site-removal-services-finds-that-they-are-largely-ineffective/) covered 13 people-search sites over four months. Building does not win on cost. It wins on control, evidence and email requests to brokers that EasyOptOuts does not contact.

Two of the plans disagree on effort: one estimated 40 to 60 hours for a first version, the other about 10 to 17 working days in total. Neither figure is measured.

### How to measure success

- **Verified removal rate:** listings checked gone, divided by listings found, after four months. Target 65%.
- **Relisted within 90 days.**
- **Your minutes per week.** If this stays high, buy a service for the easy sites.

Show verified removals, claimed deletions, opt-outs and “no record” as separate counts, each beside its total. Avoid a single privacy score, because it would mix brokers you never searched with ones you did.

### Open decisions

- [ ] Run EasyOptOuts alongside for the first year? Recommended, as a baseline.
- [ ] When should the app move from the Mac to the server? Recommended: after Gate 6, once the weekly routine works.
- [ ] Use your local AI model to suggest reply labels? Recommended: later, once the engine’s own rules have been tested.
- [ ] Ask the engine’s project to add an Ohio option? Recommended, so `optout-all` works with accurate wording.
- [ ] Will this ever serve paying customers? The answer decides the data license and the legal work.

## Prompts for your coding agent

Give the agent this document and one prompt at a time. Use invented people only.

**Every session, first**

```text
Read the master plan. Work only on the phase I name and stop at its gate.
Use invented people only. Never read /opt/optout/data/people except the practice folder.
Practice mode stays on. Never add CAPTCHA solvers, stealth plug-ins, proxies, or code that opens links from broker email.
Show me the test results before saying a gate has passed.
```

**Phase 1**

```text
Follow SOPs 1.1 to 1.4. Create scripts/practice.sh that starts Mailpit with a certificate and sends two letters for an invented Ohio resident using the "Anywhere else" setting.
Add a check that fails if a letter contains "law of my state", a street address, a phone number or a birth date.
```

**Phase 2**

```text
Write registry/merge.py. Read the engine's brokers.json and more_brokers.json and Optery's data-brokers.json from local files.
Match by domain, write near-matches on name to review.csv, and store source, date and license per row.
Add a command that removes every Optery row. No network calls.
```

**Phase 3**

```text
Extend optout-hq using the plan's data model and status diagram. Keep its standard-library server and plain JavaScript. 
Keep engine.py as the only file that touches the engine. Pass the person to every call instead of relying on the active one.
With practice mode on, raise an error for send and auto --send unless the mail host is 127.0.0.1. Test every status change.
Build the approval gate in SOP 3.3. Test that one unapproved or changed letter blocks the whole send, and that killing and repeating a send creates no duplicates.
```

**Phase 4**

```text
Create local practice pages, including broken form, no records, ID demanded and state refused.
Build a Playwright runner that opens a visible browser, fills fields from a YAML recipe, screenshots, then stops for a person to submit.
Refuse any recipe field that the person's profile marks as never share.
```

**Phase 5**

```text
Build the reply screen, recheck schedule and complaint packet. Show broker email as plain text with remote content blocked.
Flag links whose domain differs from the broker's. Add test replies, including a mailing-list removal that must not close a deletion request.
```

**Optional, with REA**

```text
I recorded my own visit to an opt-out form as a HAR file. Run:
rea inspect-web-network-capture /absolute/session.har har --json
List only the form steps and field names, in plain words. Do not replay any request. Leave out cookies, tokens and my details.
```

A recording contains whatever you typed, and REA’s output goes to your AI provider. Record with invented details, stop before submitting, and delete the file afterward.

## Sources

The broker counts, test results and letter wording come from running the engine at commit `dad729b` and reading Optery’s directory at commit `34c5240`. Product pages were read on 27 December 2026.

- [f-ck\_data\_brokers](https://github.com/gary23w/f-ck_data_brokers), [its Ohio coverage table](https://github.com/gary23w/f-ck_data_brokers/blob/main/docs/batch-coverage.md) and [license](https://github.com/gary23w/f-ck_data_brokers/blob/main/LICENSE)
- [REA](https://github.com/morluto/rea) and [its recording guide](https://github.com/morluto/rea/blob/main/docs/guides/web/web-network-captures.md)
- [Optery directory](https://github.com/optery/optery-data-brokers-directory)
- [EasyOptOuts sites](https://easyoptouts.com/sites), [pricing](https://easyoptouts.com/pricing) and [PCWorld’s review](https://www.pcworld.com/article/3304238/easyoptouts-review.html)
- [CalMatters on DROP, 17 December 2026](https://www.paloaltoonline.com/calmatters/2026/12/17/dozens-of-data-brokers-broke-californias-privacy-law/)
- The second plan, SOP-PRIV-APP-001, supplied by the owner, and the third plan, Privacy Removal Tracker v1.1
