# Test record: the first 15 sites

*28 December 2026.* This is the evidence behind "Project test" on the First 15 page.

**How it was done.** Claude, an AI assistant, opened each address once or twice in a cloud
browser. No name or other detail was entered, no box was ticked, no CAPTCHA was attempted and
nothing was submitted. The table entries were written from the text of each page.

**What it proves.** Only what was visible at that moment. No opt-out was completed, so no
site is proven to work. A site that turned this browser away may work in yours.

**What is missing.** No screenshots were kept with the project. To check an entry, open the
address yourself. The next test should keep a screenshot of each page, with nothing entered,
and replace the date and every entry together. The app marks this test as old after 120 days.

| Category | Meaning |
| --- | --- |
| `form` | The form was visible. It was not filled in. |
| `first` | Only the first step was visible. The steps after it were not tested. |
| `left_out` | The form was visible, but it leaves out some states. |
| `refused` | The site turned the test browser away. Your own browser may work. |
| `not_opened` | The test browser is not able to open this site. Your own browser may work. |

"Addresses" come from Optery's open directory (CC BY-NC-SA 4.0) and the engine's broker list,
unless an entry says otherwise.

<a id="peopleconnect"></a>
### 1. PeopleConnect

- **Address:** https://suppression.peopleconnect.us/login
- **Category:** `first`
- **Page title or answer:** "PeopleConnect - Suppression Center"
- **What was visible:** Email address, agreement to the terms
- **Observation:** It asked for an email address.

<a id="spokeo"></a>
### 2. Spokeo

- **Address:** https://www.spokeo.com/optout
- **Category:** `refused`
- **Page title or answer:** None. The browser showed "Access to www.spokeo.com was denied"
- **Observation:** Access denied (HTTP 403).
- **Source:** What to expect: https://easyoptouts.com/guides/how-to-remove-yourself-from-spokeo

<a id="thatsthem"></a>
### 3. ThatsThem

- **Address:** https://thatsthem.com/optout
- **Category:** `form`
- **Page title or answer:** "Optout | ThatsThem"
- **What was visible:** Full name, street address, city, state, ZIP code, email, phone. All required
- **Observation:** It lists every state, and says requests take about 72 hours.

<a id="whitepages"></a>
### 4. Whitepages

- **Address:** https://www.whitepages.com/suppression-requests
- **Category:** `not_opened`
- **Page title or answer:** None. The test environment blocks this site
- **Source:** What to expect: https://easyoptouts.com/guides/how-to-remove-yourself-from-whitepages

<a id="beenverified"></a>
### 5. BeenVerified

- **Address:** https://www.beenverified.com/svc/optout/search/comprehensive_optouts
- **Category:** `not_opened`
- **Page title or answer:** None. The test environment blocks this site

<a id="mylife"></a>
### 6. MyLife

- **Address:** https://www.mylife.com/privacyrequest
- **Category:** `form`
- **Page title or answer:** "MyLife Opt-Out Form"
- **What was visible:** State, name, city, ZIP code, email check, birth year, CAPTCHA. Optional: middle initial, other names, listing address
- **Observation:** It lists every state.
- **Source:** The remark about other states is on the form page itself

<a id="checkpeople"></a>
### 7. CheckPeople

- **Address:** https://checkpeople.com/opt-out
- **Category:** `first`
- **Page title or answer:** "Opt-Out (Remove My Information) | CheckPeople.com"
- **What was visible:** Email address, agreement to the terms
- **Observation:** It asked for an email address. Whether the emailed link works is not known.
- **Source:** The report that the form was broken in October 2026: https://easyoptouts.com/guides/how-to-remove-yourself-from-checkpeople. The address comes from the link on https://checkpeople.com/privacy-rights

<a id="ohioresident"></a>
### 8. Ohio Resident Database

- **Address:** https://www.ohioresidentdatabase.com/opt-out
- **Category:** `refused`
- **Page title or answer:** "Just a moment..." (Cloudflare)
- **Observation:** A security check did not let the test browser through.

<a id="infotracer"></a>
### 9. InfoTracer

- **Address:** https://infotracer.com/optout/
- **Category:** `refused`
- **Page title or answer:** None. "Sorry this page was requested too many times."
- **Observation:** It answered that the page was requested too many times.

<a id="veripages"></a>
### 10. Veripages

- **Address:** https://veripages.com/inner/control-privacy
- **Category:** `first`
- **Page title or answer:** "Veripages Privacy Control: How to Control And Remove Your Personal Information"
- **What was visible:** A button, "Start removal process". The next page, https://veripages.com/inner/removal-service, showed a security check
- **Observation:** The form behind the first page turned the test browser away.

<a id="spyfly"></a>
### 11. SpyFly

- **Address:** https://www.spyfly.com/help-center/privacy-requests
- **Category:** `refused`
- **Page title or answer:** "Just a moment..." (Cloudflare)
- **Observation:** A security check did not let the test browser through.

<a id="nuwber"></a>
### 12. Nuwber

- **Address:** https://nuwber.com/removal/link
- **Category:** `refused`
- **Page title or answer:** "Attention Required! | Cloudflare"
- **Observation:** It answered "you have been blocked".
- **Source:** The address comes from current opt-out guides, for example https://www.recordinglaw.com/us-laws/data-privacy-laws/data-broker-opt-out/nuwber-opt-out/

<a id="openpeoplesearch"></a>
### 13. OpenPeopleSearch

- **Address:** https://openpeoplesearch.com/Consumer
- **Category:** `first`
- **Page title or answer:** "Remove My Info | Open People Search"
- **What was visible:** A button, "Start". The next page, https://openpeoplesearch.com/Consumer/State, asks for the state
- **Observation:** It says it accepts every state, and its list includes Ohio.

<a id="gladiknow"></a>
### 14. GladIKnow

- **Address:** https://gladiknow.com/opt-out
- **Category:** `left_out`
- **Page title or answer:** "Data Privacy Center - Glad I Know"
- **What was visible:** First name, last name, city, state
- **Observation:** It offers 19 states. Ohio is not one of them.
- **States offered:** CA CO CT DE IN IA KY MD MN MT NE NH NJ OR RI TN TX UT VA

<a id="acxiom"></a>
### 15. Acxiom

- **Address:** https://www.acxiom.com/optout/
- **Category:** `form`
- **Page title or answer:** "Opt Out Requests - Acxiom"
- **What was visible:** What to opt out (addresses, phones, emails), who is opting out, name
- **Observation:** It says it accepts requests nationwide.

## Sites reported to refuse some states

The app warns about these for people in states without a privacy law. **The project did not test
this.** The source is https://easyoptouts.com/sites, read on 27 December 2026.

- FastPeopleSearch, USPhoneBook and Advanced Background Checks
- TruePeopleSearch
- FamilyTreeNow
- PeopleFinders
- Spy Dialer
