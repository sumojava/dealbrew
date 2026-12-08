---
name: dealbrew
description: "Partner-side deal registration in GitHub's Unifyr partner portal (portal.github.partners). Pulls deals that reached a partner-chosen milestone from a CSV export, HubSpot, or Salesforce, flags which ones belong to GitHub, shows a dry-run preview of every Unifyr form field, looks up each customer account, then uses the Playwright MCP browser tools to fill the Services deal registration form and, after one batch confirmation, submit each deal completely (no drafts). USE FOR: dealbrew, register partner deals with GitHub in Unifyr, bulk deal registration from a CSV, register HubSpot or Salesforce deals at a milestone, register one deal from a pasted CRM link, first-time setup of Unifyr deal registration. DO NOT USE FOR: GitHub-side review or approval of registered deals, editing CRM records, bypassing portal login or access controls."
license: MIT
---

# dealbrew: register GitHub deals in Unifyr

> **Disclosure:** dealbrew is not from GitHub or Unifyr, and neither company endorses or supports it. It is a personal project from sumojava, used to make the partner side of deal registration easier. If partners had an open MCP server, or a CRM connection such as Crossbeam feeding the portal, this tool would be redundant.

This skill registers a partner's GitHub services deals in GitHub's partner portal. It reads deals from a CSV, HubSpot, or Salesforce, keeps the ones at the partner's milestone that belong to GitHub, shows every form value for review, fills the Services deal form in a browser, and after the partner confirms the batch once, submits each deal completely. It never saves drafts.

This file is self-contained. Everything you need is below: the procedure first, then reference sections (form spec, account search, CRM endpoints, CSV rules, config, ledger). Optional helper scripts exist in the source repository (see "Optional helper scripts"), but nothing here requires them.

## Safety rules (always apply)

1. **Credentials.** Never ask for, type, read, print, log, or save passwords, MFA codes, cookies, session tokens, or API tokens. The partner signs in to the portal themselves in the browser window. Each of your shell commands runs in a fresh shell, so a variable the partner exports in their own Terminal never reaches you. Read the CRM credential inside every command that needs it: the HubSpot key from the macOS Keychain (see "HubSpot"), Salesforce through the `sf` CLI's saved login (see "Salesforce"). Pass the key straight to curl as `$HUBSPOT_ACCESS_TOKEN`; never echo it, and never ask for it in chat. If the partner pastes a token, key, or password into the chat anyway, do not use, repeat, or store it. Tell them the chat history now holds it, so they should revoke it and create a new one, then store the new HubSpot key with the Keychain command in "HubSpot" or sign in to Salesforce again with `sf org login web --alias <alias>`. If Keychain still has no key, stop and show the storage command, as usual.
2. **Submit only after one batch confirmation.** By default (`submit_mode: submit`) you submit deals completely; you never save drafts. Every Submit goes straight into GitHub's live deal-registration queue, and "Updates & Notes" syncs to GitHub's CRM. Before clicking any Submit Deal or Request New Account Submit button, show the Step 4 preview and the Step 5 account table and get the partner's explicit yes to "Submit these N deals to GitHub?" for exactly that batch in this conversation. If anything changes after that yes (a validation message, a portal error, a form difference, or a value you had to change), stop and ask again for that deal. Never click Save as Draft.
3. **Read-only CRM.** Only send GET requests and HubSpot search POSTs. Never create, update, or delete CRM records.
4. **Local files only.** Keep config, ledger, and run files under `~/.dealbrew/`. Never write them into a git repository or any folder inside one.
5. **Customer data from GitHub.** Account search results in the portal are real GitHub customer records. Show the partner only the candidates for the deal at hand. Never write them to files, the ledger, logs, or saved screenshots. Store only the account the partner chose.
6. **Stop on access problems.** If the portal shows a CAPTCHA, an access-denied message, or a sign-in error, stop and ask the partner to contact their GitHub partner manager. Do not retry in a loop or work around it.
7. **Never guess.** If a value is missing, unreadable, or ambiguous, ask the partner or mark the deal blocked. Do not invent contact details, amounts, dates, or accounts.

## Submit modes

Set `submit_mode` in the config. Default `submit`. There is no draft mode: saving drafts only adds a second pass, so dealbrew submits each deal completely.

| Mode | What you do after filling a form |
|------|----------------------------------|
| `submit` (default) | After the partner says yes once to "Submit these N deals to GitHub?" for the selected batch, fill each form, click the Request New Account Submit when the deal needs a new account, then click Submit Deal. Stop and ask on any validation message, portal error, or form difference. |
| `handoff` (optional) | Stop and tell the partner the form is ready. They review it and click Submit Deal (or Cancel). Then you confirm the result in the deal list and record it. |
| `cancel` (optional, demos and tests) | Fill, show the values, then click Cancel. Nothing is saved; record nothing. Never click any Submit button in this mode. |

## Procedure

### Step 0: Start

1. Read `~/.dealbrew/config.json`. If it is missing or any required key is empty (`source`, `milestone.field`, `milestone.values`, `field_maps`), run onboarding (Step 1). If the partner asks to redo setup, run onboarding again and change only what they ask.
2. Create `~/.dealbrew/` and `~/.dealbrew/runs/` if missing. For each run, use a folder `~/.dealbrew/runs/<YYYY-MM-DD-HHMM>/` for working files (extracted deals, form values). Do not keep raw CRM exports longer than the run needs.
3. Check that the Playwright MCP browser tools are available (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_type`, `browser_select_option`, `browser_fill_form`, `browser_press_key`, `browser_wait_for`, `browser_evaluate`). Hosts prefix them with the MCP server name, for example `playwright-browser_navigate`; use whatever prefix your server has. If they are missing, see "Playwright MCP prerequisite".

### Step 1: Onboarding interview (first run)

Ask one question at a time. After each answer, write it into `~/.dealbrew/config.json` (format in "Config file") and read it back to the partner.

1. **Where do deals come from?** CSV export, HubSpot, or Salesforce. Sets `source`.
   Recommend CSV as the starting path for most partners: no credentials, dealbrew never connects to the CRM, and the partner controls which deals it sees. They save one CRM report filtered on their milestone stages, vendor = GitHub (if tracked), and a date range, include the CRM record ID, and export it weekly; overlap is safe because the ledger skips registered deals. Offer the column list in "CSV handling". A direct CRM connection is an upgrade for automation. dealbrew's own milestone and GitHub checks still run as a second pass.
2. **Field mapping.** Show the table in "Deal fields and CRM mapping" with the defaults for their source. For a CSV, read the header row of their file and propose a column for each field. Ask about anything their CRM lacks, especially contact title and a vendor field. Do not ask for a seats field; seats are optional for Services deals. Ask how to set Agreement End Date: a CRM field, or close date plus N months (suggest 12).
3. **Milestone.** "Which CRM field and which stage or stages mean a deal is ready to register with GitHub?" Do not choose for them. For HubSpot, look up the stage IDs for the labels they name (see "HubSpot").
4. **Which deals are GitHub deals?** A vendor field and its GitHub value, product names in the deal, or "every deal is GitHub". See "GitHub deal rules".
5. **Per-partner defaults.** Confirm white-label (default No), incentive or campaign (default None), and Service Motion (default "Service on Partner Paper").
6. **Ingest method.**

   | Option | How it works |
   |--------|--------------|
   | (a) CSV | Export a report from the CRM and drop or attach it in the chat. You clean it (see "CSV handling"). No credentials. |
   | (b) HubSpot or Salesforce | Read the CRM directly, read-only. HubSpot: the partner stores a service key in the macOS Keychain once (see "HubSpot"). Salesforce: the partner signs in once with `sf org login web`; ask for the alias and save it as `salesforce.target_org` (see "Salesforce"). They can also paste one deal's link. |
   | (c) Slack, headless | **Planned, not built.** A channel where the partner pastes a CRM link and says "deal reg this". Tell them it is not available yet. |

7. **Submit mode.** Explain the modes. Keep `submit` (one batch confirmation, then dealbrew submits each deal completely) unless they want to click Submit Deal themselves (`handoff`) or are testing (`cancel`).
8. Finish with a dry run (Steps 2 to 4). Nothing is filled or saved during onboarding.

### Step 2: Get the deals

- **CSV:** clean the file per "CSV handling", show the cleanup report, then map columns with `field_maps.csv`.
- **HubSpot or Salesforce:** query deals at the milestone per "HubSpot" or "Salesforce".
- **Pasted link:** parse it per "Pasted CRM links" and fetch that one record. Do not filter by milestone; instead tell the partner the deal's stage and whether it is at the milestone, and ask before continuing if it is not.

Normalize each deal into the fields in "Deal fields and CRM mapping". Save the result to the run folder as `deals.json`.

### Step 3: Filter and validate

For each deal, in this order:

1. **Ledger:** if `<source>:<source_id>` is in `~/.dealbrew/ledger.json` with status `submitted`, `draft` (older runs only), or `duplicate_in_portal`, skip it ("already registered"). If the status is `failed` or `skipped_by_user`, ask before trying again.
2. **GitHub flag:** apply "GitHub deal rules" to get `register`, `review`, or `skip` with a reason.
3. **Validation:** required deal fields present (`deal_name`, `customer_company`, `amount`, `close_date`), amount numeric, currency USD (or blank, treated as USD), dates readable, emails valid.

Show two tables: ready deals (deal name, company, amount, close date, flag, reason) and skipped deals with reasons. Ask which ready deals to register. Ask about each `review` deal on its own.

### Step 4: Dry-run preview

For each selected deal, build the value for every Unifyr field using "Services form" and "Value rules". Show one table per deal with all 17 fields:

| Unifyr field | Value | Note |
|---|---|---|

Notes include: "from CRM field X", "default", "expanded from CTO; confirm", "keywords: GHAS, migration; confirm", "chosen in portal" (Partner Sales Rep and Customer Account), or the reason a value is blocked. End each table with "Ready to fill." or "Blocked: <reasons>". Ask the partner to confirm GitHub Product(s) and GitHub Services. Blocked deals stay out until the partner fixes the data or the mapping. Missing Request New Account values (address, city, country, industry, head count, website) never block a deal here: list them under the table as "needed only if a new account is requested", because the account lookup in Step 5 may find an existing account. Save confirmed values to the run folder as `form_values.json`.

### Step 5: Open the portal and look up accounts

1. `browser_navigate` to `https://portal.github.partners/` in a headed browser. Take a snapshot. If it shows "Approved GitHub Services & Channel partner?" with Email Address and Password, say: "Please sign in in the browser window and tell me when you see the portal home page." Wait.
2. Open the Services form: click "Deal Registration", then "Register a Services deal". After sign-in, the hash route `https://portal.github.partners/#/deals/new?dealTypeId=8a9982098623b8c301862b004f6400e7` also works.
3. **Check the form.** Snapshot it and compare every label, required marker, control type, and option list with "Services form". If anything differs, stop, show the differences, and ask the partner how to map the changed fields. Partner Sales Rep and Customer Account options are partner-specific; do not compare them.
4. **Batch account lookup (read-only).** In this one form, for each ready deal, run the "Account search ladder" and classify the deal:
   - **existing**: a row's company name equals the deal's company (case-insensitive, also after removing legal suffixes and punctuation). Preselect it; the partner confirms.
   - **pick-one**: rows were found but none equals the name, or several do. The partner picks one or says "none fits".
   - **new account**: no rows after every term, or the partner said "none fits". The deal will use Request New Account.

   Show one batch table before filling anything: deal, company, term that matched, class, and for existing or pick-one only that deal's candidates. Record only the partner's choice per deal (the exact row text and the search term that found it) in `form_values.json`. Then click Cancel on this form. Nothing has been saved.
5. **New account details.** Only for deals classified as new account, check every Request New Account field (see "Request New Account") for a missing or invalid value. Ask the partner in chat for each one; never guess. A deal still missing a value stays out of the batch, with the reason. Existing and pick-one deals never need these fields.
6. **Batch confirmation (`submit` mode).** List the selected deals and which of them will also send a Request New Account, then ask once: "Submit these N deals to GitHub?" Continue to Step 6 only on an explicit yes. On no, offer `handoff` or stop.

### Step 6: Fill each form

For each deal, one at a time:

1. Open a fresh Services form (Step 5.2).
2. Fill the fields in page order using `form_values.json` and the control recipes in "Services form":
   - Partner Sales Rep: select the option containing the deal's `partner_rep_email`. If none does, ask which user to pick.
   - Customer Account: search the recorded term (see "Reliable search recipe") and select the recorded row. If it no longer appears, ask. For a new account, follow "Request New Account".
   - Dates: type the formatted value one character at a time (`browser_type` with `slowly: true`), then press Escape.
   - Checkboxes: tick each confirmed option. Leave preselected values that already match.
   - # of Seats: fill only when the deal has a `seats` value. Otherwise leave it blank (see "Value rules").
3. Check validation: look for visible messages (for example "Please enter a valid email address" or "Please enter a value between 5 and 100 characters") and inputs with an `ng-invalid` class. If any appear, do not submit; show them to the partner and fix only with their approval.
4. Snapshot the form and show the partner the filled values.
5. Finish according to `submit_mode`:
   - `submit`: if the form is clean and matches the confirmed preview, click Submit Deal. If anything differs, stop and ask about this deal.
   - `handoff`: say "The form for <deal> is filled. Please review it in the browser and click Submit Deal (or Cancel). Tell me when you are done." Wait.
   - `cancel`: click Cancel.

### Step 7: Confirm and record

1. After you (or the partner, in `handoff`) click Submit Deal, take a snapshot. Capture any confirmation message or deal ID.
2. Open "Browse all your Deals" (`https://portal.github.partners/#/deals/`). Find the deal by its Deal Name and read its status and ID. Read only that deal's row.
3. Write the ledger entry (see "Ledger"): `submitted` if submitted, `skipped_by_user` if the partner cancelled or skipped, `duplicate_in_portal` if the portal says it already exists, `failed` if the portal rejected it. If the deal is not in the list and there was no confirmation, ask the partner what happened before recording.
4. Move to the next deal.

After the last deal, show a summary table (deal, result, portal reference). Tell the partner that GitHub reviews submitted registrations.

---

# Reference

## Portal facts

- Partner portal: `https://portal.github.partners/`. Sign-in page heading: "Approved GitHub Services & Channel partner?", fields Email Address and Password. After sign-in, hash routes such as `/#/deals/` load directly.
- "Deal Registration" menu:
  - "Register a Licenses deal" (`dealTypeId=8a99832f85033eb20185119eeb71025d`). The page says "Direct reselling agreement required" and "If you are selling via CSP, registration is not required". **Not supported by this skill; its form has not been captured.**
  - "Register a Services deal" (`dealTypeId=8a9982098623b8c301862b004f6400e7`). **Supported.**
  - "Register Metered Opportunity". **Coming Soon; unavailable.**
  - "Browse all your Deals" (`/#/deals/`).
- Services form buttons: Cancel, Save as Draft, Submit Deal. dealbrew never clicks Save as Draft. Cancel returns to `/#/deals` and saves nothing.
- No public API for creating deal registrations is known. Use the form.

## Services form

Page "Register a New Deal" > "Deal Details". Fields in page order; * = required. Use labels and options exactly as written, including odd spacing.

| # | Unifyr field | Control and rules | Value source |
|---|---|---|---|
| 1 | Partner Sales Rep * | select; options are the partner's portal users as "Name (email)"; first user preselected | option containing `partner_rep_email`; ask if none |
| 2 | Customer Account * | searchable select "Search GitHub Account Database (SFDC)" with a "Request New Account" link | "Account search ladder"; fallback "Request New Account" |
| 3 | Customer Contact Email * | text, up to 255. Help: "GitHub will not contact the customer directly without the partner's approval and involvement" | `customer_contact_email`. The portal rejects some reserved test domains such as a bare `.example` ending |
| 4 | Customer Contact Title * | text, 5 to 100 characters | `customer_contact_title`; expand short titles (Value rules) |
| 5 | Customer Contact First Name * | text. Help: "Contact information is a mandatory requirement in GitHub's CRM system." | `customer_contact_first_name` |
| 6 | Customer Contact Last Name * | text | `customer_contact_last_name` |
| 7 | Deal Name * | text, up to 255 | `deal_name` |
| 8 | Did you use white-label offerings materials to support this deal? * | radio: Yes / No | default No |
| 9 | Is this deal associated with an GitHub or Microsoft incentive, campaign, GTM program? * | select: Please Select... / None (preselected) / GitHub - Corporate Sprint / GitHub - MDF / GSI Roadshow / MSFT - AIP/AAP / MSFT - ECIF | default None |
| 10 | Estimated Services Value (USD) * | number: digits, at most 2 decimals, no commas or symbols | `amount`, whole dollars, for example `120000` |
| 11 | Estimated PO Close Date * | date text with calendar button; format `MMM d, yyyy` (Apr 15, 2027); past dates accepted | `close_date` |
| 12 | Agreement End Date * | date text with button; format `MM/dd/yyyy` (04/15/2028) | mapped field, or `close_date` + N months |
| 13 | Updates & Notes | text, optional. Help: "Any changes here will reflect back in GitHub's CRM" | `description`, or blank |
| 14 | GitHub Product(s) * | checkboxes: GitHub Actions / GitHub Advanced Security / GitHub Advanced Security for Azure DevOps / GitHub Copilot / GitHub Enterprise Server / GitHub Enterprise Cloud / GitHub Enterprise-Managed User (EMU) | product keywords; partner confirms |
| 15 | GitHub Services * | checkboxes: Consulting Services/ Assessment / Enablement/ Training / Implementation (Adoption/Deploy) / Hackathons/ Workshops / Managed/ Hosted Services / Migration Services / POC/ Pilot / Workflow Consultation | service keywords; partner confirms |
| 16 | Who's Invoice Paper will this be delivered on? (Service Motion) * | select: Please Select... / Service on Partner Paper (preselected) / Service on GH Paper | default Service on Partner Paper |
| 17 | # of Seats this services engagement will influence * | text with a range check (limits not captured) | `seats`, plain integer, optional: fill only when mapped, otherwise leave blank (Value rules) |

Control recipes that worked on the live form:

- **Dates:** each input has a `data-date-format` attribute; the two fields use different formats (above). Click the input, type the formatted value one character at a time, then press Escape to close the picker.
- **Value:** type digits only, such as `120000`.
- **Selects already showing the right default:** leave them.
- **Radio and checkboxes:** click the exact option label.
- **Validation:** besides the asterisks, the form enforces lengths and patterns shown above; an invalid input gets the class `ng-invalid`.

## Value rules

- **Contact title expansion** (only when the title is shorter than 5 characters): CEO Chief Executive Officer; CTO Chief Technology Officer; CIO Chief Information Officer; CISO Chief Information Security Officer; CFO Chief Financial Officer; COO Chief Operating Officer; SVP Senior Vice President; EVP Executive Vice President; VP Vice President; Dir Director. Mark it "expanded; confirm".
- **Seats:** optional for Services deals. Fill "# of Seats" only with a mapped plain integer; otherwise leave it blank and do not block the deal. The field showed a required marker in the Dec 7 capture, so if the portal rejects a blank value, ask the partner for that deal's number. Never invent one.
- **Amount:** must be USD. Block a deal with another currency.
- **Agreement End Date:** the mapped field, else `close_date` plus `agreement_end_offset_months` (default 12), same day of month (clamped to the month's last day).
- **Keywords** (whole word or phrase, case-insensitive) in `deal_name`, `description`, and `products`:
  - GitHub Product(s): "advanced security for azure devops", "ghazdo" > GitHub Advanced Security for Azure DevOps; "ghas", "advanced security", "code scanning", "secret scanning" > GitHub Advanced Security; "github copilot", "copilot business", "copilot enterprise" > GitHub Copilot; "github actions" > GitHub Actions; "ghes", "enterprise server" > GitHub Enterprise Server; "ghec", "enterprise cloud" > GitHub Enterprise Cloud; "emu", "managed user", "managed users" > GitHub Enterprise-Managed User (EMU). Bare "Copilot" does not count (Microsoft 365 Copilot is a Microsoft product).
  - GitHub Services: "migration" > Migration Services; "enablement", "training" > Enablement/ Training; "assessment", "consulting" > Consulting Services/ Assessment; "implementation", "rollout", "deployment", "adoption", "onboarding" > Implementation (Adoption/Deploy); "hackathon", "workshop", "workshops" > Hackathons/ Workshops; "managed service", "managed services", "hosted" > Managed/ Hosted Services; "poc", "pilot", "proof of concept" > POC/ Pilot; "workflow", "modernization" > Workflow Consultation.
  - If no keyword matches a required checkbox group, ask the partner to choose.
- Partners can add their own keywords or value maps in the config (`keyword_map_extra`, `value_map_extra`).

## Account search ladder

The Customer Account search matches a substring of the saved account name, exactly as typed, and capitalization behaves inconsistently (an UPPERCASE query can find what a mixed-case one does not). Long names with legal suffixes often miss. So try these terms in order, skipping duplicates, and stop at the first term that returns rows:

1. the company name as in the CRM
2. the name in UPPERCASE
3. the name without trailing legal suffixes (Inc, Incorporated, LLC, Ltd, Limited, GmbH, Corp, Corporation, Co, and similar) and without punctuation except `&` and `-`
4. step 3 in UPPERCASE
5. step 3 with all punctuation removed
6. step 5 in UPPERCASE
7. the first two words of step 5 (only when the name has more than two words; skip "The", "A", "An")
8. the website domain without scheme or `www.`, for example `contoso.example`

If a term returns 0 rows, retry it once before moving on (the dropdown can return stale or empty rows). If the rows that come back do not fit, the partner can say "none fits" and you continue down the ladder.

Example for "Fable & Pine Roasters, LLC": `Fable & Pine Roasters, LLC`, `FABLE & PINE ROASTERS, LLC`, `Fable & Pine Roasters`, `FABLE & PINE ROASTERS`, `Fable Pine Roasters`, `FABLE PINE ROASTERS`, `Fable Pine`, then the domain.

### Reliable search recipe

Customer Account is a ui-select inside `#accountUiSelect`. Clicking "Select box activate" only focuses a hidden input that keeps just the first typed character. This sequence worked every time:

1. Press Escape.
2. Click `#accountUiSelect .ui-select-toggle`.
3. Wait until `input.ui-select-search` is visible. Clear it.
4. Type the term key by key (about 90 ms between keys).
5. Read the input's value; if it does not equal the term, clear and retype.
6. Poll the count of visible `.ui-select-choices-row` items until it stays the same for a couple of seconds (about 4 to 8 seconds in total). Each row shows a company name plus an address or domain.
7. To select, click the row whose text the partner chose.

## Request New Account

Use only when no account fits. These fields are needed only for deals classified as new account; Step 5 asks the partner for any missing value before the batch confirmation. The "Request New Account" link opens a modal, `form[name="accountForm"]`, with buttons Close and Submit. Its Submit sends an account request to GitHub (shown on GitHub's side as Account Pending), so it follows safety rule 2: in `submit` mode click it only for deals the batch confirmation listed as needing a new account; in `handoff` mode the partner clicks it; in `cancel` mode click Close.

| Field | Control | Value source |
|---|---|---|
| GitHub Account Executive | text, optional | leave blank |
| Company Name * | text, up to 255 | `customer_company` |
| Address * | text, up to 255 | `customer_address` |
| City * | text, up to 255 | `customer_city` |
| Country * | searchable select | `customer_country` |
| Industry * | select | `customer_industry` through the Industry map |
| Head Count * | number, up to 6 digits | `customer_headcount`, integer |
| Business Website * | text, up to 255 | `customer_domain` |

**Country:** a ui-select that renders only 25 rows until you type. "United States" is listed first. Names are ISO-style English ("Åland Islands", "Antigua and Barbuda"). Map common forms first (US, USA, United States of America > United States; UK, Great Britain > United Kingdom), type it, and select only an exact match; otherwise ask.

**Industry options, exactly:** Please Select... / Agriculture & Mining / Business Services / Computer & Electronics / Consumer Services / Education / Energy & Utilities / Financial Services / Food & Beverage / Government / Healthcare / Manufacturing / Media & Entertainment / Not for Profit / Other / Real State & Construction / Retail / Software & Internet / Telecommunications / Transportation & Storage / Travel; Recreation; and Leisure / Wholesale & Distribution.

**Industry map** (CRM value, case-insensitive > option). Salesforce standard values: Agriculture > Agriculture & Mining; Apparel, Retail > Retail; Banking, Finance, Insurance > Financial Services; Biotechnology, Healthcare > Healthcare; Chemicals, Machinery, Manufacturing > Manufacturing; Communications, Telecommunications > Telecommunications; Construction > Real State & Construction; Consulting, Engineering > Business Services; Education > Education; Electronics > Computer & Electronics; Energy, Environmental, Utilities > Energy & Utilities; Entertainment, Media > Media & Entertainment; Food & Beverage > Food & Beverage; Government > Government; Hospitality, Recreation > Travel; Recreation; and Leisure; Not For Profit > Not for Profit; Shipping, Transportation > Transportation & Storage; Technology > Software & Internet; Other > Other. HubSpot values: AIRLINES_AVIATION, LOGISTICS_AND_SUPPLY_CHAIN > Transportation & Storage; HOSPITALITY, LEISURE_TRAVEL_TOURISM > Travel; Recreation; and Leisure; RETAIL > Retail; COMPUTER_SOFTWARE, INFORMATION_TECHNOLOGY_AND_SERVICES, INTERNET > Software & Internet; FOOD_BEVERAGES, FOOD_PRODUCTION, RESTAURANTS > Food & Beverage; FINANCIAL_SERVICES, BANKING, INSURANCE > Financial Services; HOSPITAL_HEALTH_CARE > Healthcare; HIGHER_EDUCATION, EDUCATION_MANAGEMENT > Education; GOVERNMENT_ADMINISTRATION > Government; TELECOMMUNICATIONS > Telecommunications; MACHINERY > Manufacturing; CONSUMER_SERVICES > Consumer Services; MANAGEMENT_CONSULTING > Business Services. An unmapped value: ask the partner and offer to save the answer in `value_map_extra`.

## GitHub deal rules

A partner CRM holds deals for many vendors. Flag each deal:

1. **Vendor field mapped and set:** value in `github_vendor_values` (default "GitHub", case-insensitive) > `register`. Any other vendor (for example AWS or Microsoft) > `skip`.
2. **Vendor blank or not mapped:** a GitHub term as a whole word or phrase in `deal_name`, `description`, or `products` > `review`. Default terms: GitHub Copilot, GitHub Actions, GitHub Advanced Security, GitHub Enterprise Cloud, GitHub, GHAS, GHEC, GHES, Advanced Security, Enterprise Cloud. Bare "Copilot" and bare "Actions" do not count.
3. **Otherwise** > `skip` ("no GitHub terms").
4. If the partner said every deal is GitHub (`github_filter.enabled: false`), every deal is `register`.

`review` deals are registered only after the partner approves each one.

## Deal fields and CRM mapping

Normalized fields, with default CRM sources. Partners change these in `field_maps`.

| Field | CSV column | HubSpot | Salesforce |
|---|---|---|---|
| deal_name * | deal_name | deal `dealname` | `Name` |
| customer_company * | company | company `name` | `Account.Name` |
| customer_domain | domain | company `domain` | `Account.Website` |
| amount * | amount | deal `amount` | `Amount` |
| currency | currency | deal `deal_currency_code` | (org currency) |
| close_date * | close_date | deal `closedate` | `CloseDate` |
| stage (milestone) | stage | deal `dealstage` (stage ID) | `StageName` |
| description | description | deal `description` | `Description` |
| products | products | (map if present) | (map if present) |
| vendor | vendor | custom deal property, if any | custom field, if any (for example `Vendor__c`) |
| partner_rep_name / partner_rep_email | partner_rep_name / partner_rep_email | deal owner (map if needed) | `Owner.Name` / `Owner.Email` |
| customer_contact_first_name / _last_name / _email / _title | contact_first_name, contact_last_name, contact_email, contact_title | contact `firstname`, `lastname`, `email`, `jobtitle` | primary contact role `Contact.FirstName`, `LastName`, `Email`, `Title` |
| seats (optional) | seats (optional) | custom deal property, if any | custom field, if any (for example `Seats__c`) |
| agreement_end_date | (optional) | (optional) | (optional) |
| customer_address / _city / _country | address, city, country | company `address`, `city`, `country` | `Account.BillingStreet`, `BillingCity`, `BillingCountry` |
| customer_industry / customer_headcount | industry, employees | company `industry`, `numberofemployees` | `Account.Industry`, `NumberOfEmployees` |

\* required on the deal. Contact fields are needed by Unifyr (seats are optional); a deal missing them is blocked in the preview, not guessed, until the partner supplies the values in chat or fixes the source. The account fields (address, city, country, industry, employees, domain) are needed only for Request New Account: they never block the preview, and Step 5 asks for any that are missing only when the deal is classified as new account.

## HubSpot

**Auth.** The partner creates a HubSpot service key (Development > Keys > Service keys; some accounts show it under Settings > Integrations > Service Keys) with read scopes `crm.objects.deals.read`, `crm.objects.companies.read`, `crm.objects.contacts.read`. Legacy private-app tokens also work.

On a Mac, the partner stores the key once, in their own Terminal (not through you). The command prompts for the key, so it stays out of shell history; `-U` replaces an earlier key:

```bash
security add-generic-password -U -a "$USER" -s dealbrew-hubspot -w
```

Start **every** HubSpot command with this line, in the same command as the curl call. An already exported `HUBSPOT_ACCESS_TOKEN` wins, for hosts that pass one through:

```bash
HUBSPOT_ACCESS_TOKEN="${HUBSPOT_ACCESS_TOKEN:-$(security find-generic-password -s dealbrew-hubspot -w 2>/dev/null)}"
```

If it comes back empty (test with `[ -n "$HUBSPOT_ACCESS_TOKEN" ]`, which prints nothing), stop and show the partner the storage command above. Never ask for the key in chat. Without a Keychain (Windows or Linux), the partner exports `HUBSPOT_ACCESS_TOKEN` before starting Copilot CLI from that same terminal, or uses a CSV.

**Check the target** (read-only, after the key line above): `curl -s -H "Authorization: Bearer $HUBSPOT_ACCESS_TOKEN" https://api.hubapi.com/account-info/v3/details`. Confirm the portal with the partner before reading deals.

**Stage IDs** (milestone values are IDs, not labels): `GET https://api.hubapi.com/crm/v3/pipelines/deals`.

**Deals at the milestone** (search is read-only even though it is a POST; page with `after` from `paging.next.after`):

```bash
HUBSPOT_ACCESS_TOKEN="${HUBSPOT_ACCESS_TOKEN:-$(security find-generic-password -s dealbrew-hubspot -w 2>/dev/null)}"
curl -s -X POST https://api.hubapi.com/crm/objects/2026-09/deals/search \
  -H "Authorization: Bearer $HUBSPOT_ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"filterGroups":[{"filters":[{"propertyName":"dealstage","operator":"IN","values":["<stage id>"]}]}],
       "properties":["dealname","amount","closedate","dealstage","description","deal_currency_code"],
       "limit":100}'
```

Add any mapped deal properties (vendor, seats) to `properties`. If the date-versioned path is not available in an account, the long-standing `/crm/v3/objects/deals/search` takes the same body.

**Associated company and contact** (first association wins):

```bash
HUBSPOT_ACCESS_TOKEN="${HUBSPOT_ACCESS_TOKEN:-$(security find-generic-password -s dealbrew-hubspot -w 2>/dev/null)}"
curl -s -X POST https://api.hubapi.com/crm/associations/2026-09/deals/companies/batch/read \
  -H "Authorization: Bearer $HUBSPOT_ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"inputs":[{"id":"<deal id>"}]}'
curl -s -X POST https://api.hubapi.com/crm/objects/2026-09/companies/search \
  -H "Authorization: Bearer $HUBSPOT_ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"filterGroups":[{"filters":[{"propertyName":"hs_object_id","operator":"IN","values":["<company id>"]}]}],
       "properties":["name","domain","address","city","country","industry","numberofemployees"],"limit":100}'
```

Use `deals/contacts` and `contacts/search` with `firstname`, `lastname`, `email`, `jobtitle` the same way. The association result's target ID is `to[0].toObjectId`.

**One deal by ID:** `GET https://api.hubapi.com/crm/v3/objects/deals/<id>?properties=dealname,amount,closedate,dealstage,description`.

## Salesforce

**Auth.** A user with read access to Opportunity, Account, Contact, and OpportunityContactRole, and the Salesforce CLI (`sf`). The partner signs in once, in their own Terminal or when you run it (a browser window opens):

```bash
sf org login web --alias <alias>
```

Save the alias as `salesforce.target_org`. Every query then runs through the CLI, which uses its saved login and refreshes the access token itself, so no token ever appears in a command.

**Check the target** (prints only the username and org URL; never print the full output, which includes the access token):

```bash
sf org display --target-org <alias> --json | grep -E '"(username|instanceUrl)"'
```

Confirm it with the partner. Never point this at an org whose data they are not allowed to share with GitHub.

**Deals at the milestone:**

```sql
SELECT Id, Name, Amount, CloseDate, StageName, Description, Owner.Name, Owner.Email,
       Account.Name, Account.Website, Account.BillingStreet, Account.BillingCity,
       Account.BillingCountry, Account.Industry, Account.NumberOfEmployees,
       (SELECT Contact.FirstName, Contact.LastName, Contact.Email, Contact.Title
        FROM OpportunityContactRoles ORDER BY IsPrimary DESC, CreatedDate LIMIT 1)
FROM Opportunity WHERE StageName IN ('<stage>', '<stage>')
```

```bash
sf data query --target-org <alias> --json --query "<SOQL on one line>"
```

Records are in `result.records`; the contact is in `OpportunityContactRoles.records[0].Contact` (absent when the deal has no contact role). The CLI fetches every page itself; above 10,000 records, narrow the milestone or date range.

Add mapped custom fields (for example `Vendor__c`, `Seats__c`). For one record (a pasted link), use the same query with `WHERE Id = '<id>'`. If the CLI reports an expired or missing login, the partner reruns `sf org login web --alias <alias>`.

## Pasted CRM links

- Salesforce Opportunity: `.../lightning/r/Opportunity/<id>/view` or a classic `https://<domain>/<id>` where the ID starts with `006` (15 or 18 characters).
- HubSpot deal: `app.hubspot.com/contacts/<portal>/record/0-3/<id>` or `.../deal/<id>`. If the config has `hubspot.portal_id`, refuse a link from another portal.
- Anything else (account, company, report links): ask for the deal's link.

## CSV handling

When the partner drops or attaches a CSV:

1. Remove a byte-order mark. Trim every cell and header. Drop blank rows and exact duplicate rows.
2. Use the `id` column, or the ID column the partner names (for example Opportunity ID or Record ID). Keep the first row for a repeated ID. For rows with no ID, make a stable one from a SHA-256 hash of the deal name and company (`h-<first 10 hex>`), so a weekly export that changes other columns still matches the ledger. Recommend adding the CRM record ID instead.
3. Lowercase email columns.
4. Amounts: accept `$45,000`, `USD 45,000.00`, `45k`, `1.2M`. Anything else (for example `TBD`) is skipped with a reason.
5. Dates: accept ISO, `MM/DD/YYYY`, `Mar 31, 2027`, `31 Mar 2027`, and similar. Ask if a date could be read two ways.
6. Domains: reduce a website URL to the bare domain.
7. Show a cleanup report (rows in, rows out, what was removed, missing required values) before the deal table.

### Template columns

If the header row uses these names, no mapping is needed (the partner can download `deals_template.csv` from the dealbrew repo, or build the header from this list):

`id,deal_name,company,domain,amount,currency,close_date,stage,vendor,description,products,partner_rep_name,partner_rep_email,contact_first_name,contact_last_name,contact_email,contact_title,seats,agreement_end_date,address,city,country,industry,employees`

- Required for every deal: `deal_name`, `company`, `amount`, `close_date`, and the four `contact_*` columns. `id` is strongly recommended (ledger matching).
- Used for checks and choices: `stage`, `vendor`, `description`, `products`, `domain`, `partner_rep_email`.
- Optional: `currency` (blank means USD), `partner_rep_name`, `agreement_end_date`, `seats` (Services deals do not need it).
- Only for Request New Account: `address`, `city`, `country`, `industry`, `employees`.

Report recipes to suggest: Salesforce report type "Opportunities with Contact Roles", exported from Reports > Export > Details Only > .csv. HubSpot deals saved view, exported from view settings > Sharing > Export; that export carries only associated company and contact names and IDs, so ask for missing contact fields per deal.

## Config file

`~/.dealbrew/config.json`. Example (fictional values):

```json
{
  "source": "salesforce",
  "milestone": {"field": "StageName", "values": ["Negotiation", "Closed Won"]},
  "field_maps": {
    "salesforce": {"vendor": "Vendor__c", "seats": "Seats__c"}
  },
  "github_filter": {"enabled": true, "github_vendor_values": ["GitHub"]},
  "agreement_end_offset_months": 12,
  "defaults": {
    "white_label": "No",
    "incentive": "None",
    "service_motion": "Service on Partner Paper"
  },
  "keyword_map_extra": {},
  "value_map_extra": {},
  "hubspot": {"portal_id": ""},
  "salesforce": {"target_org": "<alias>"},
  "submit_mode": "submit"
}
```

`field_maps.<source>` lists only fields that differ from the defaults in "Deal fields and CRM mapping". For CSV, map every column by name. Never put tokens in this file.

## Ledger

`~/.dealbrew/ledger.json`: one entry per deal, keyed `<source>:<source_id>`:

```json
{"salesforce:<opportunity id>": {"status": "submitted", "portal_ref": "<deal ID or confirmation text>",
  "deal_name": "<deal name>", "recorded_at": "2027-01-15T18:04:00Z"}}
```

Statuses: `submitted`, `failed`, `skipped_by_user`, `duplicate_in_portal`. Ledgers from older versions may also hold `draft`; treat it like `submitted` when skipping. Do not store account search results in it.

## Playwright MCP prerequisite

The skill drives the portal through the Playwright MCP server in a headed browser. A config that starts it with `npx -y @playwright/mcp@latest` checks the npm registry on every start. When npx is slow, startup can pass the Copilot app's 60 second limit and fail with "MCP lifecycle negotiation did not complete within 60000 ms" (seen on one machine at 74 to 83 seconds; under a second after a global install). Fix:

```bash
npm install -g @playwright/mcp
command -v playwright-mcp
```

Then set the Playwright MCP server's command to that `playwright-mcp` path instead of `npx`.

## Errors

| Symptom | Action |
|---------|--------|
| HubSpot key is empty | Stop. Show the partner the `security add-generic-password` command from "HubSpot"; never ask for the key in chat |
| HubSpot 401 | The stored key is wrong, revoked, or missing scopes; the partner stores a new one with the same command |
| Salesforce login expired or not found | The partner runs `sf org login web --alias <alias>`, then retry |
| No deals returned | Check the milestone values; HubSpot stages are IDs, not labels |
| Sign-in fails, CAPTCHA, or access denied | Stop (safety rule 6) |
| Playwright MCP fails to start with "MCP lifecycle negotiation did not complete within 60000 ms" | See "Playwright MCP prerequisite" |
| A form label or option differs from "Services form" | Stop and re-map with the partner (Step 5.3) |
| Account search returns nothing for a known customer | Re-run the "Reliable search recipe"; continue down the ladder; then Request New Account |
| Preview "Blocked" | Fix the CRM value or the mapping, then rebuild the preview |
| Portal says the deal already exists | Record `duplicate_in_portal` and move on |

## Status and limits

- Services form: captured from a partner view and verified with a fill-then-Cancel test (nothing saved). Not captured: the full Country list and the seats range.
- Licenses deals: not supported (form not captured). Metered: Coming Soon in the portal.
- Slack ingest: planned, not built.
- Deal-registration API: none known; the form is the supported path.

## Optional helper scripts

The source repository (`sumojava/dealbrew`, folder `.github/skills/dealbrew/`) also contains Python helpers that do the same steps from the command line: `extract_deals.py` (CSV, HubSpot, Salesforce, milestone, GitHub flag), `clean_csv.py`, `form_map.py` (preview, account search terms, form values), `ledger.py`, and `setup_check.py`, plus example configs and test data. They are optional. This file does not depend on them, and they use their own full config format (`config.example.json` in that repository).
