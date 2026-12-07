---
name: dealbrew
description: "Partner-side deal registration in the Unifyr (formerly ZiftOne) GitHub Partner Portal. Pulls deals that reached a configurable business milestone from a CSV, HubSpot, or Salesforce, normalizes and validates them, then uses Playwright to fill the portal's Services deal registration form, with a dry-run preview of every form field and per-deal human confirmation before each save or submit. USE FOR: dealbrew, register partner deals in Unifyr, bulk deal registration from CSV, register HubSpot or Salesforce deals at a milestone, register one deal from a pasted CRM link, first-time setup of Unifyr deal registration. DO NOT USE FOR: GitHub-side review or approval of registered deals, editing CRM records, bypassing portal login or access controls."
---

# dealbrew: GitHub deal registration in Unifyr (partner side)

Register deals with GitHub through the Unifyr partner portal. The skill pulls deals that reached your chosen milestone from a CSV, HubSpot, or Salesforce. It checks each deal, then fills the portal form in a browser. You review every deal and confirm it before anything is submitted.

For direct API integration, see [API.md](API.md).

## Status of this skill

| Area | Status |
|------|--------|
| CSV, HubSpot, and Salesforce extraction | Implemented and unit tested with mocked HTTP. Smoke tested read-only against a Salesforce Developer Edition org and a HubSpot test portal loaded with the seed data. |
| Milestone filter | **Required, set by each partner** (`milestone.field` + `milestone.values`). There is no single milestone for every partner: you choose the CRM stage or stages that mean a deal is ready to register. Check your partner program's registration rules when you choose. The extractor stops if the milestone is not set. |
| Portal login | Done by the partner in the browser. The agent never types, reads, or stores credentials. |
| Partner portal | `https://portal.github.partners/`. The login page heading is "Approved GitHub Services & Channel partner?" with Email Address and Password fields. After sign-in, the hash routes (for example `/#/deals/`) load directly. |
| Services deal form | **Captured** from a partner view on 2026-12-04 (Deal Registration > Register a Services deal). All 17 fields, required flags, and options are in `config.example.json` `portal.form`, with reference mappings for CSV, HubSpot, and Salesforce in `examples/`. A fill-then-Cancel test on the live form (nothing saved) confirmed the date formats, the value and checkbox handling, and each field's validation rules, and captured the "Request New Account" modal. Still not captured: the Country options in that modal, and the seats range check. |
| Licenses deal form | **Unverified, not supported.** The menu entry "Register a Licenses deal" exists and states "Direct reselling agreement required" and "If you are selling via CSP, registration is not required". Its form has not been captured. |
| Metered opportunities | **Unavailable.** The menu shows "Register Metered Opportunity" as Coming Soon. |
| First-run onboarding | Implemented as an interview (below). `scripts/setup_check.py` reports which steps are done. |
| Ingest: CSV drop, CRM connection, pasted CRM link | Implemented. CSV cleanup in `scripts/clean_csv.py`; single-record links via `extract_deals.py --record`. |
| Ingest: headless Slack | **Planned, not built.** |
| Unifyr deal-creation API | **None known.** See [API.md](API.md). |

## Safety rules (always apply)

1. Never ask for, type, log, or save passwords, MFA codes, cookies, or session tokens. The partner signs in themselves in the open browser window.
2. Use the partner portal at `https://portal.github.partners/` only. Do not use any other Unifyr URL.
3. If the portal shows a CAPTCHA, an access-denied message, or a sign-in error, stop and ask the partner to contact their GitHub partner manager. Do not retry in a loop or try to work around it.
4. Dry run by default. Fill a form only after the partner approves the preview. Every Submit goes straight into GitHub's live deal-registration queue, and "Updates & Notes" syncs to GitHub's CRM. Click "Submit Deal" only after the partner confirms that specific deal. `portal.submit_mode` defaults to `draft`, which clicks "Save as Draft" instead so the partner can review the saved deal in the portal and submit it there; use it for at least the first runs.
5. Never modify CRM data. CRM access is read-only.
6. Keep `config.json`, `.env`, `out/`, and the ledger out of version control. They can contain customer names.

## Setup

1. Copy `config.example.json` to `config.json` and edit:
   - `source`: `csv`, `hubspot`, or `salesforce`.
   - `milestone` (required): the CRM field and the stage value or values that mean a deal is ready to register with GitHub. You choose this for your own CRM and sales process; check your partner program's registration rules. The values in `config.example.json` are only there for the demo data, so replace them. If the milestone is missing or empty, the extractor stops with an error instead of reading every deal.
   - `field_maps.<source>`: which source field feeds each normalized field. Optional fields you do not map stay empty. For example, map `vendor` (which vendor the deal is for) only if your CRM has such a field; the seed data uses `Vendor__c` in Salesforce and `vendor` in HubSpot. See "Which deals go to GitHub" below.
   - `github_filter`: rules that flag which deals belong to GitHub. Set `enabled` to `false` if every deal in your source is a GitHub deal.
   - `defaults`: values used when a source field is empty (for example `deal_type`).
   - `portal.form`: your CRM-to-Unifyr field map. It already holds the captured Services form; Setup step 3 explains how to adjust the mapping.
   - `portal.submit_mode`: `draft` (default, clicks "Save as Draft") or `submit` (clicks "Submit Deal").
2. Set credentials as environment variables in your own shell (never in the config file). Per-source instructions follow.
3. Review the CRM-to-Unifyr field map; see "Setup step 3" below.
4. Install the Playwright MCP server locally (see "Playwright MCP prerequisite").

### Playwright MCP prerequisite

The skill drives the portal through the Playwright MCP server. A config that starts it with `npx -y @playwright/mcp@latest` checks the npm registry on every start. When npx is slow, startup can run past the Copilot app's 60 second limit and fail with "MCP lifecycle negotiation did not complete within 60000 ms". On one machine each start took 74 to 83 seconds this way; after a global install it started in under a second. To avoid it:

```bash
npm install -g @playwright/mcp
command -v playwright-mcp
```

Then set the Playwright MCP server's command to the installed `playwright-mcp` binary (the path printed above) instead of `npx`.

Credentials by source:

### CSV

No credentials. Export a CSV with one row per deal and a unique `id` column. See `deals.example.csv`. Milestone format: `{"field": "stage", "values": ["<your stage>"]}`, using your CSV's stage column.

### HubSpot

1. In HubSpot, create a service key: Development > Keys > Service keys > Create service key (some accounts show it under Settings > Integrations > Service Keys). Select only the read scopes `crm.objects.deals.read`, `crm.objects.companies.read`, and `crm.objects.contacts.read` (contacts supply the Unifyr customer contact fields), then use Show > Copy. The key is a `pat-...` Bearer token. HubSpot stopped allowing new legacy private apps in late 2026 ([changelog](https://developers.hubspot.com/changelog/legacy-private-app-creation-sunset), [service keys](https://developers.hubspot.com/docs/apps/developer-platform/build-apps/authentication/account-service-keys)).
   Existing legacy private-app tokens still work the same way.
2. Load the token into your shell without echoing it or saving it to shell history:
   ```bash
   read -rs HUBSPOT_ACCESS_TOKEN && export HUBSPOT_ACCESS_TOKEN
   ```
3. `milestone.field` is usually `dealstage`. HubSpot stage values are internal IDs, not labels. Look them up in Settings > Objects > Deals > Pipelines, or with `GET https://api.hubapi.com/crm/v3/pipelines/deals`. Example: `{"field": "dealstage", "values": ["<stage id>"]}`. Pick the stage that matches your own registration milestone.
4. Company name, domain, and country come from each deal's first associated company (`hubspot.associate_company`, default on). Contact fields mapped as `contact.<property>` (for example `contact.email`, `contact.jobtitle`) come from the deal's first associated contact.

A free HubSpot CRM account works for testing. Use test data only.

### Salesforce

1. Get an access token and instance URL for a user with read access to Opportunity, Account, Contact, and OpportunityContactRole. The simplest local option is the Salesforce CLI:
   ```bash
   sf org login web --alias partner-org
   ```
   Then export the values without printing the token. Recent Salesforce CLI versions redact the token in `sf org display`, so read it with `sf org auth show-access-token`:
   ```bash
   export SF_INSTANCE_URL=$(sf org display --target-org partner-org --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["result"]["instanceUrl"])')
   export SF_ACCESS_TOKEN=$(sf org auth show-access-token --target-org partner-org --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["result"]["accessToken"])')
   ```
   A connected app with OAuth also works; set the same two variables.
2. Milestone format: `{"field": "StageName", "values": ["<your stage>"]}`, using the stage or stages that mean ready to register in your org. Add more conditions with `salesforce.extra_where` (a SOQL fragment, for example `Type = 'New Business'`).
3. Fields on related records use dotted names, for example `Account.Name`. `PrimaryContact.<field>` (for example `PrimaryContact.Email`) reads the Contact on the Opportunity's primary contact role, or its first contact role if none is primary.

A Salesforce Developer Edition org works for testing. Do not point this at an org that holds data you are not authorized to share with GitHub.

### Which deals go to GitHub

A partner's CRM usually holds deals for many vendors. Before anything reaches the portal, the extractor gives each deal a flag and a reason, using `github_filter` in `config.json`:

1. **Vendor field set:** if the mapped `vendor` value is in `github_vendor_values` (default `["GitHub"]`, case-insensitive), the flag is `register`. Any other vendor value, for example AWS or Microsoft, is `skip`.
2. **Vendor blank or not mapped:** if a whole word or phrase from `github_terms` appears in any of `text_fields`, the flag is `review`. Default terms: `GitHub Copilot`, `GitHub Actions`, `GitHub Advanced Security`, `GitHub Enterprise Cloud`, `GitHub`, `GHAS`, `GHEC`, `GHES`, `Advanced Security`, and `Enterprise Cloud`. Default fields: `deal_name`, `description`, and `products` (map `products` to your CRM's product or line-item field, or a CSV `products` column, if you have one). These deals are never registered automatically; the partner confirms each one.
3. **Otherwise:** `skip`, with the reason "no GitHub terms".

Terms match whole words or phrases only, so bare "Copilot" (Microsoft 365 Copilot is a Microsoft product) and bare "Actions" do not count; "GitHub Copilot" and "GitHub Actions" do. "Advanced Security" and "Enterprise Cloud" can appear in other vendors' deals, which is why a match only ever means `review`. A GitHub deal that names another vendor, such as "Azure DevOps to GitHub migration", still matches "GitHub" and goes to review. The most reliable fix for ambiguous deals is a vendor field in your CRM.

Only `register` deals, plus `review` deals the partner approves, go to Phase 4. `skip` deals appear in `skipped` with the reason.

### Setup step 3: Map your CRM fields to the Unifyr form

Every partner's CRM is different, so each partner keeps their own map from CRM fields to Unifyr form fields in `portal.form`. The map has two layers: `field_maps.<source>` turns CRM fields into normalized fields (above), and `portal.form.fields` turns normalized fields into Unifyr form fields. The Unifyr side comes from the live form, never from guesses.

The Services form ("Register a New Deal" > "Deal Details") is already captured in `config.example.json`. Fields in page order, * = required:

| Unifyr field | Control | Reference mapping |
|---|---|---|
| Partner Sales Rep * | select of your portal users, shown as "Name (email)" | `partner_rep_email`; selects the option containing that email, asks if none does |
| Customer Account * | searchable select ("Search GitHub Account Database (SFDC)") | `customer_company`, then the name without legal suffixes, then `customer_domain`; the partner confirms a candidate. Fallback: "Request New Account" (see below) |
| Customer Contact Email * | text, up to 255 characters | `customer_contact_email`. The portal rejects some reserved test domains, such as a bare `.example` ending; test data uses `name@company.example.com` |
| Customer Contact Title * | text, 5 to 100 characters | `customer_contact_title`; short titles such as CTO or CISO are expanded (`expand`) and shown for the partner to confirm |
| Customer Contact First Name * | text | `customer_contact_first_name` |
| Customer Contact Last Name * | text | `customer_contact_last_name` |
| Deal Name * | text, up to 255 characters | `deal_name` |
| Did you use white-label offerings materials to support this deal? * | radio Yes / No | default `No` |
| Is this deal associated with an GitHub or Microsoft incentive, campaign, GTM program? * | select | default `None` |
| Estimated Services Value (USD) * | number: digits, at most 2 decimals, no commas or symbols | `amount`, whole dollars; a non-USD deal is blocked |
| Estimated PO Close Date * | date, format `MMM d, yyyy` (Apr 15, 2027); past dates allowed | `close_date` |
| Agreement End Date * | date, format `MM/dd/yyyy` (04/15/2028) | `close_date` + `offset_months` (12 in the examples), or map your own field |
| Updates & Notes | text, optional; syncs to GitHub's CRM | `description` |
| GitHub Product(s) * | checkboxes | keywords in deal name, description, and products |
| GitHub Services * | checkboxes | keywords in deal name, description, and products |
| Who's Invoice Paper will this be delivered on? (Service Motion) * | select | default `Service on Partner Paper` |
| # of Seats this services engagement will influence * | text with a range check (limits unknown) | `seats`, plain integer |

**Request New Account.** If the account search finds nothing that fits, the Customer Account field's "Request New Account" link opens a modal (`form[name="accountForm"]`), saved as `portal.new_account_form`:

| Field | Control | Reference mapping |
|---|---|---|
| GitHub Account Executive | text, optional | left blank |
| Company Name * | text, up to 255 | `customer_company` |
| Address * | text, up to 255 | `customer_address` (Salesforce `Account.BillingStreet`, HubSpot `company.address`) |
| City * | text, up to 255 | `customer_city` (`Account.BillingCity`, `company.city`) |
| Country * | searchable select (options not captured) | `customer_country`; select only an exact match, else ask |
| Industry * | select | `customer_industry` (`Account.Industry`, `company.industry`) through `value_map` to the exact options below |
| Head Count * | number, up to 6 digits | `customer_headcount` (`Account.NumberOfEmployees`, `company.numberofemployees`) |
| Business Website * | text, up to 255 | `customer_domain` |

Industry options, exactly as the portal shows them: Agriculture & Mining, Business Services, Computer & Electronics, Consumer Services, Education, Energy & Utilities, Financial Services, Food & Beverage, Government, Healthcare, Manufacturing, Media & Entertainment, Not for Profit, Other, Real State & Construction, Retail, Software & Internet, Telecommunications, Transportation & Storage, "Travel; Recreation; and Leisure", Wholesale & Distribution. The example `value_map` covers the standard Salesforce Industry values and common HubSpot industry values; an unmapped value blocks the request until you add it. The modal's Submit sends an account request to GitHub, so it follows the same rule as Submit Deal: explicit partner confirmation for that deal, and never in a test run.

The reference CRM fields are in `examples/config.csv.json`, `examples/config.hubspot.json` (`contact.*`, `seats`), and `examples/config.salesforce.json` (`PrimaryContact.*`, `Seats__c`). Replace them with your own fields.

Mapping keys for each entry in `portal.form.fields`:

- `source`: a normalized field (see "Normalized deal fields") or an extra key you add to `field_maps.<source>`, for example `"industry": "Industry"`.
- `transform`: `date:<format>`, `integer`, `upper`, or `lower`. Date formats use the portal's `data-date-format` tokens (`yyyy`, `yy`, `MMMM`, `MMM`, `MM`, `M`, `dd`, `d`, English month names), for example `date:MMM d, yyyy`; a format containing `%` is read as strftime.
- `constraints`: the field's validation rules, captured from the DOM (`minlength`, `maxlength`, `pattern`, `min`, `max`, `date_format`). The preview blocks any value that breaks one, so the portal never has to reject it. `check` fails if a date field's `transform` does not match its captured `date_format`.
- `expand` (Customer Contact Title): abbreviations such as CTO, CISO, VP, and Dir are expanded only when the title is shorter than the portal allows. The preview marks the field "expanded from ...; confirm".
- `value_map` (dropdowns): your CRM value to the Unifyr option. Matching is case-insensitive; targets must be captured options.
- `default`: the value used when the source is empty, or the only value when a field has no CRM source (white-label, incentive, Service Motion).
- `offset_months`: add months to a date source (used for Agreement End Date).
- `multi`, `sources`, `keyword_map` (checkboxes): whole-word, case-insensitive phrases found in the listed fields select options, for example `GHAS` to "GitHub Advanced Security" and `migration` to "Migration Services". Bare "Copilot" is not mapped, because Microsoft 365 Copilot is a Microsoft product. The partner confirms the selection in the preview.
- `match` (`option_contains` or `search`) and `options_from_portal`: for selects whose options are partner-specific, such as Partner Sales Rep and Customer Account. These options are read from the live form and never saved.

Check the map. This prints one table (Unifyr field, required, normalized field, your CRM field, transform or default) to review with the partner:

```bash
python3 scripts/form_map.py check --config config.json --source salesforce
```

It exits with an error if a required Unifyr field has no source and no default, a source is not mapped for your CRM, or a value map or default is not a captured option. Do not fill any form until it passes.

If GitHub changes the form, Phase 3 detects it. Re-capture it without submitting: snapshot the form into `out/unifyr_form.json` (one entry per field with `label`, `required`, `control`, and `options`), then run `python3 scripts/form_map.py capture --config config.json --captured out/unifyr_form.json --write`. Existing mappings are kept for labels that did not change.

### Smoke-test a CRM connection

Before the first real run, confirm you are pointed at the intended test account and that the extractor can read it. Both checks are read-only.

1. Confirm the target:
   - Salesforce: `echo "$SF_INSTANCE_URL"`. Developer Edition orgs use a `*.develop.my.salesforce.com` domain. Stop if it is a production or sandbox org you did not intend to use.
   - HubSpot: `curl -s -H "Authorization: Bearer $HUBSPOT_ACCESS_TOKEN" https://api.hubapi.com/account-info/v3/details`. Check that `portalId` matches your test account.
2. Create one or two fake deals in the test account at your milestone stage (for HubSpot, with an associated company), or load the optional seed data below.
3. Run the extractor and check the counts:
   ```bash
   python3 scripts/extract_deals.py --config config.json --source salesforce --out out/smoke.json
   python3 -c 'import json;d=json.load(open("out/smoke.json"));import collections;print(collections.Counter(x["github_flag"] for x in d["ready"]),len(d["skipped"]),"skipped")'
   ```
   Use `--source hubspot` for HubSpot. A 401 means the token is missing or expired.

### Optional seed data (test accounts only)

`test-data/` holds 20 fictional companies, each with one services deal and an amount from $20,000 to $700,000. `test-data/deal_plan.json` sets each deal's vendor, area, and close date for both CRMs: 5 AWS, 5 Microsoft, and 3 GitHub deals, plus 7 with a blank vendor (4 that mention GitHub terms and 3 that do not, such as a bare "Copilot Enablement"). Some close dates are in the past, and two open deals are overdue. The deals use one universal SaaS stage set in both CRMs: Discovery (10%), Qualification (20%), Technical Validation (40%), Proposal (60%), Negotiation (80%), Closed Won (100%), and Closed Lost (0%), spread across every stage so any milestone has records on both sides. Every record's description starts with `SEED TEST DATA` so it is easy to find and delete. Never load these into a production org or portal.

- Salesforce (Developer Edition org). First deploy the stage picklist and the `Vendor__c` field, and grant field access:
  ```bash
  (cd test-data/salesforce/metadata && sf project deploy start --target-org partner-org --source-dir force-app)
  sf org assign permset --target-org partner-org --name Unifyr_Seed_Data
  ```
  Then import the records in one transaction that creates all or nothing:
  ```bash
  sf data import tree --target-org partner-org --plan test-data/salesforce/plan.json
  ```
  Map `"vendor": "Vendor__c"` in `field_maps.salesforce`. With the demo milestone `{"field": "StageName", "values": ["Negotiation", "Closed Won"]}`, expect 1 register, 1 review, and 4 skipped (2 AWS, 2 Microsoft). Across all stages (`--all-stages`): 3 register, 4 review, 13 skip.
- HubSpot (test portal; the seed script needs a service key with `crm.objects.companies.write` and `crm.objects.deals.write`, plus `crm.schemas.deals.write` if the script should set up the pipeline stages). Dry run first, then apply:
  ```bash
  python3 test-data/hubspot/seed_hubspot.py
  python3 test-data/hubspot/seed_hubspot.py --apply
  ```
  The script makes the default deal pipeline's stages match the list above, matched by label: it adds missing stages and removes others (HubSpot refuses to remove a stage that deals still use). Without `crm.schemas.deals.write` it stops and lists the stages to create by hand. It prints the generated stage IDs; put the Negotiation and Closed Won IDs in `milestone.values`. The script also creates a `vendor` deal property (needs `crm.schemas.deals.write`); map `"vendor": "vendor"` in `field_maps.hubspot`. Expect the same counts as Salesforce. Reruns update records in place instead of creating duplicates.

## First run: onboarding

On every start, run:

```bash
cd .github/skills/dealbrew
python3 scripts/setup_check.py --config config.json
```

If `complete` is `true`, skip onboarding and go to the Workflow. If the partner asks to rerun setup, run onboarding again and change only the answers they want to change. Otherwise, resume at `next_step`. Ask one question at a time, write each answer into `config.json` as you go (start from a copy of `config.example.json`, or the matching file in `examples/`), and confirm it back to the partner.

**Step 1: Map your fields.**

1. Ask where their deals live (CSV export, HubSpot, or Salesforce). This sets `source` and tells you which field names to expect.
2. Show the deal fields (see "Normalized deal fields") and ask which CRM field or CSV column holds each. For a CSV, read the header row of their file and propose a mapping for them to confirm. For HubSpot or Salesforce, propose the defaults in `config.example.json` and ask about custom fields, such as a vendor field.
3. Ask which CRM field and which stage or stages mean a deal is ready to register (the milestone). Do not choose it for them.
4. Ask how to tell GitHub deals from their other vendors' deals ("Which deals go to GitHub"): a vendor field, product names, or every deal is GitHub.
5. Walk through the Unifyr field map (Setup step 3). The Services form is already captured, so propose the reference mapping for their source and ask about anything their CRM lacks: contact title, seats, and how to set Agreement End Date (a CRM field, or close date plus a number of months).

**Step 2: Choose how deals come in.**

| Option | How it works |
|--------|--------------|
| (a) CSV export | Export a report from the CRM and drop or attach the file in the Copilot app. The skill cleans it (see "Ingest: CSV drop"), then shows a preview. No credentials. |
| (b) HubSpot or Salesforce connection | The skill reads the CRM directly (read-only) for deals at the milestone. The partner sets a token in their own shell (Setup, by source). They can also paste one deal's link to register just that deal (see "Ingest: one deal from a link"). |
| (c) Slack, headless | **Planned, not built.** A Slack channel where the partner pastes a CRM link or writes "deal reg this". It would reuse the single-deal flow from (b). Tell the partner it is not available yet. |

Finish onboarding with a dry run (Phase 1). Nothing is submitted during onboarding.

Examples to start from:

| File | Use |
|------|-----|
| `examples/messy_crm_export.csv` | A deliberately messy CRM report export (blank row, duplicates, missing ID, stray spaces, mixed amount and date formats) |
| `examples/config.csv.json` | Config for that export after cleanup |
| `examples/config.hubspot.json`, `examples/config.salesforce.json` | Configs for the CRM connections, with a custom vendor field mapped |
| `examples/prompts.md` | Copy-paste prompts for the Copilot app |

### Ingest: CSV drop

When the partner drops or attaches a CSV, clean it first, then extract:

```bash
python3 scripts/clean_csv.py --in <their file> --out out/clean.csv \
  --id-column "<id column>" --require "<deal name column>" --require "<company column>"
python3 scripts/extract_deals.py --config config.json --csv out/clean.csv --out out/deals.json
```

`clean_csv.py` removes a byte-order mark, trims cells and header names, drops blank rows and exact duplicates, keeps the first row of a repeated ID, generates a stable `h-...` ID for rows without one, lowercases email columns, and prints a JSON report (rows in and out, what was removed, missing required values). Show that report before the preview. The extractor then normalizes amounts (`$45,000`, `USD 45,000.00`, `45k`, `1.2M`), dates (ISO, `MM/DD/YYYY`, `Mar 31, 2027`, and others; set `csv.date_formats` to override), and domains (a full website URL becomes the bare domain). A value it cannot read, such as an amount of `TBD`, is reported as skipped with a reason, never guessed.

Try it with the examples: `--in examples/messy_crm_export.csv --id-column "Opportunity ID"`, then `--config examples/config.csv.json`. Expected: 10 rows in, 7 out; 2 ready (1 register, 1 review), 3 skipped (2 other vendors, 1 non-numeric amount), and 2 left out by the milestone.

### Ingest: one deal from a link

When the partner pastes a Salesforce Opportunity link (`.../lightning/r/Opportunity/006.../view`, or a classic `/006...` link) or a HubSpot deal link (`app.hubspot.com/contacts/<portal>/record/0-3/<id>` or `.../deal/<id>`):

```bash
python3 scripts/extract_deals.py --config config.json --record "<link>" --out out/deals.json
```

The source comes from the link. If `hubspot.portal_id` is set, a HubSpot link from another portal is refused. The milestone is not applied to a single record; instead the output shows the deal's `stage` and `at_milestone`. If the deal is not at the milestone, say so and ask before continuing. The GitHub flag, ledger check, field validation, and form map still apply, and the rest of the Workflow is unchanged. `not_found: true` means the ID does not exist or the token cannot see it.

## Workflow

### Phase 1: Extract and validate

Before the first dry run, read `milestone` in `config.json`. If it is missing, empty, or still the value copied from `config.example.json`, ask the partner which CRM field and which stage or stages mean a deal is ready to register with GitHub, write their answer into `config.json`, and confirm it back to them. Do not pick a milestone for them. For HubSpot, look up the stage IDs for the stage labels they name (see Setup).

```bash
cd .github/skills/dealbrew
python3 scripts/extract_deals.py --config config.json --out out/deals.json
```

Output: `{"ready": [...], "skipped": [...]}`. Deals are skipped when a required field is missing, an email is invalid, the amount is not numeric, the deal is already in the ledger, or the GitHub filter flags it `skip`. Ready deals carry `github_flag` (`register` or `review`) and `github_reason`.

Show the partner a table of ready deals (deal name, company, amount, close date, flag, reason) and the skipped deals with reasons. Ask which ready deals to register; ask about each `review` deal individually. Proceed only with the deals they select.

Then run `python3 scripts/form_map.py check --config config.json`. If it reports any error, fix the map with the partner before going further. Once it passes, show the dry-run preview: every Unifyr field and the value it will get, for each selected deal:

```bash
python3 scripts/form_map.py preview --config config.json --deals out/deals.json
```

Each deal gets a table (Unifyr field, value, note) ending in "Ready to fill." or "Blocked: ..." with the reasons. Ask the partner to confirm the GitHub Product(s) and GitHub Services selections. Fix blocked deals in the CRM data or the map; do not guess a value. Then build the form values:

```bash
python3 scripts/form_map.py fill --config config.json --deals out/deals.json --out out/form_values.json
```

### Phase 2: Open the portal and let the partner sign in

1. `browser_navigate` to `portal.base_url` (`https://portal.github.partners/`) in a headed browser.
2. Take a snapshot. If it shows the sign-in page ("Approved GitHub Services & Channel partner?"), tell the partner: "Please sign in in the browser window. Tell me when you are on the portal home page." Wait for them.
3. If sign-in fails, or the portal shows a CAPTCHA or access-denied message, follow safety rule 3.

### Phase 3: Open the Services form and check it

1. Click "Deal Registration", then "Register a Services deal" (`portal.registration_nav_labels`). Do not use "Register a Licenses deal" (not supported by this skill) or "Register Metered Opportunity" (Coming Soon).
2. Snapshot the form and write `out/unifyr_form.json` with every field: `label` exactly as shown, `required`, `control`, and `options` for dropdowns, radios, and checkboxes. Do not select anything.
3. Check that the saved map still matches:
   ```bash
   python3 scripts/form_map.py diff --config config.json --captured out/unifyr_form.json
   ```
   Exit 0 means the form matches; continue to Phase 4. Exit 3 lists added, removed, or changed fields or options. Stop, show the list, re-capture (end of Setup step 3), and re-map the changed fields with the partner. Never guess a new mapping. Partner Sales Rep and Customer Account options are partner-specific and are not compared.

### Phase 4: Fill and save or submit, one deal at a time

For each selected deal:

1. Open a fresh Services form ("Deal Registration" > "Register a Services deal").
2. Fill each field from that deal's entry in `out/form_values.json`, by label:
   - Partner Sales Rep: select the option whose text contains the deal's rep email. If none does, ask the partner which user to pick.
   - Customer Account: if the account is in GitHub's CRM, the search finds it; account names are saved in different ways, so try each term in the entry's `search_terms` in order (company name, name without legal suffixes such as Inc, LLC, Ltd, GmbH, or Corp, then the website domain). For each term:
     1. Click "Select box activate" inside `#accountUiSelect`. Do not type yet; that only focuses a hidden input that keeps the first character.
     2. Type the term into the now-visible `input.ui-select-search`, wait about 3 seconds for the server search, then read the `.ui-select-choices-row` items (company name plus an address or domain).
     3. Show the partner the top candidates for this deal and select one only after they confirm it.
     If no term finds an account that fits, use "Request New Account": click it, fill the modal from the deal's `new_account` values, show them to the partner, and click the modal's Submit only after they confirm for this deal (Close otherwise).
     Privacy: search results are real GitHub customer accounts. Show only the candidates for the current deal. Never log, store, or write them to files, the ledger, or screenshots you keep.
   - Date fields: type the formatted value one character at a time (`browser_type` with `slowly: true`), then press Escape to close the picker. Estimated PO Close Date uses `MMM d, yyyy`; Agreement End Date uses `MM/dd/yyyy`.
   - Text and number fields: `browser_fill_form` / `browser_type`. The value field takes digits only, such as `120000`.
   - Selects and radios: `browser_select_option` / `browser_click` with the exact option. Checkboxes: tick each listed option.
   - Leave optional fields with an empty value blank. If a label is missing or an option is rejected, stop and go back to Phase 3 step 3.
3. Check validation, not only the required markers: look for any visible validation message (for example "Please enter a valid email address" or "Please enter a value between 5 and 100 characters") and any input with an `ng-invalid` class. Fix only with the partner's approval. Then snapshot the filled form and show the partner the values in a table.
4. Ask: "Save this deal as a draft?" (`submit_mode: draft`) or "Submit this deal to GitHub?" (`submit_mode: submit`). Options: Save as Draft or Submit Deal, Skip, Stop. To abandon a form, click "Cancel".
5. Click the matching button (`portal.draft_button_label` or `portal.submit_button_label`). Wait for a confirmation message or deal ID, and capture its text.
6. Record the outcome:
   ```bash
   python3 scripts/ledger.py --ledger out/ledger.json --key <source>:<source_id> \
     --status submitted --portal-ref "<confirmation text or deal ID>"
   ```
   Use `--status draft` for a saved draft, or `failed`, `skipped_by_user`, or `duplicate_in_portal` as appropriate.
7. If the portal reports a validation error, show it to the partner, fix the value only with their approval, and retry once.

### Phase 5: Summary

Show a table of submitted, saved-as-draft, skipped, and failed deals with the portal reference for each. Remind the partner to submit any drafts from "Browse all your Deals" in the portal, and that GitHub reviews submitted registrations there.

## Normalized deal fields

`deal_name`, `customer_company`, `customer_domain`, `customer_contact_first_name`, `customer_contact_last_name`, `customer_contact_email`, `customer_contact_title`, `customer_country`, `amount`, `currency`, `close_date` (YYYY-MM-DD), `deal_type`, `description`, `partner_rep_name`, `partner_rep_email`, `vendor`, `seats`, and, for Request New Account, `customer_address`, `customer_city`, `customer_industry`, `customer_headcount`, plus `source` and `source_id`.

Any other key you add to `field_maps.<source>` (for example `"industry": "Industry"`) is read from the CRM and carried on the deal under that key, so `portal.form` can use it as a `source`.

Required by default: `deal_name`, `customer_company`, `amount`, `close_date`. Unifyr's own required fields are enforced by `form_map.py` from the captured form.

## Tools

| Tool | Purpose |
|------|---------|
| `scripts/extract_deals.py` | Read CSV, HubSpot, or Salesforce; filter by milestone; normalize; validate; dedupe against the ledger |
| `scripts/form_map.py` | Check the CRM-to-Unifyr map, show the per-deal dry-run preview, detect form changes, re-capture the form, build per-deal form values |
| `scripts/ledger.py` | Record each registration outcome |
| `scripts/setup_check.py` | Report which onboarding steps are done and the next one |
| `scripts/clean_csv.py` | Clean a dropped CRM export before extraction |
| Playwright MCP browser tools (`browser_navigate`, `browser_snapshot`, `browser_fill_form`, `browser_select_option`, `browser_click`, `browser_wait_for`) | Portal navigation and form entry. Hosts prefix these with the MCP server name (for example `playwright-browser_navigate`); use whichever prefix your Playwright server has. |

## Errors

| Symptom | Action |
|---------|--------|
| `Environment variable ... is not set` | Export the token variables in your shell, then rerun |
| HubSpot or Salesforce 401 | Token expired or missing scopes. Refresh it locally (`sf org auth show-access-token`, or a new HubSpot token). Salesforce `INVALID_AUTH_HEADER` usually means a redacted token was copied from `sf org display` |
| No deals returned | Check the milestone values. HubSpot stages are IDs, not labels |
| `milestone is not set` | Set `milestone.field` and `milestone.values` in `config.json`. `--all-stages` skips the filter for testing only |
| Sign-in fails, CAPTCHA, or in-app access denied | Stop. Partner contacts their GitHub partner manager |
| Playwright MCP fails to start with "MCP lifecycle negotiation did not complete within 60000 ms" | Startup through `npx` was too slow. Install it globally and point the MCP server command at `playwright-mcp` (see "Playwright MCP prerequisite") |
| `form map is not ready` | Run `form_map.py check` and fix each error: add a source or default for each required Unifyr field |
| Preview shows a value breaking a portal rule (length, pattern, "must be 5 to 100 characters") | Fix the CRM value, or add an `expand` or `value_map` entry, then rerun the preview |
| Preview shows "Blocked" | Fill the missing CRM value (for example contact title or seats) or adjust the map; then rerun the preview |
| `form_map.py diff` exits 3, or a form label is not found | The portal form changed. Re-capture (Setup step 3) and re-map the changed fields |
| `--record` says the link is not recognized | Use a Salesforce Opportunity link or a HubSpot deal link, not an account, company, or report link |
| Portal says the deal already exists | Record `duplicate_in_portal` in the ledger and move on |

## Tests

```bash
cd .github/skills/dealbrew
python3 -m unittest discover -s tests
```
