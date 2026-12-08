# dealbrew

> **Disclosure:** dealbrew is not from GitHub or Unifyr, and neither company endorses or supports it. It is a personal project from sumojava, used to make the partner side of deal registration easier. If partners had an open MCP server, or a CRM connection such as Crossbeam feeding the portal, this tool would be redundant.

dealbrew is a GitHub Copilot skill for GitHub services partners. It reads your deals from a CSV export, HubSpot, or Salesforce, picks out the ones that belong to GitHub, and fills the Services deal registration form in the GitHub partner portal (Unifyr, `https://portal.github.partners/`) in a browser, using Playwright. After you confirm the batch once, it submits each deal completely. It never saves drafts, so there is no second pass.

## What it does

A run, step by step:

1. **Setup interview (first run only).** One question at a time: where your deals live, how your fields map, which stage is your milestone, how to spot GitHub deals, your form defaults, and the submit mode. Answers go to `~/.dealbrew/config.json`. It ends with a dry run; nothing is filled or saved during setup.
2. **Gets the deals** from one of four places:
   - **CSV:** export a report from your CRM and drop the file into the Copilot app. dealbrew cleans it (blank rows, duplicates, missing IDs, stray spaces, amount and date formats) and shows you what it changed.
   - **Salesforce or HubSpot:** a connection that only reads. On a Mac, your HubSpot key stays in your Keychain and dealbrew reads it inside each command; Salesforce uses your saved Salesforce CLI sign in.
   - **One deal from a link:** paste a Salesforce Opportunity link or a HubSpot deal link. dealbrew tells you the deal's stage and asks before continuing if it is not at your milestone.
3. **Filters to your milestone and flags GitHub deals.** Deals at your milestone stage or stages are kept. Each is marked `register`, `review`, or `skip`, with a reason (see below). Deals already in your ledger are skipped. You pick which ready deals to register and decide each `review` deal yourself.
4. **Previews every form value.** For each deal, one table shows all 17 Services form fields, the value dealbrew will use, and where it came from. A deal missing a required value is blocked until you supply it in chat or fix the source. You confirm the product and service checkboxes.
5. **You sign in to the portal.** dealbrew opens `https://portal.github.partners/` in a browser window and waits while you sign in yourself.
6. **Looks up each customer account, reading only.** In one batch, it searches the portal's account list and shows a table: deals with an existing account, deals where you pick one of several candidates, and deals that need a new account. Nothing is saved.
7. **One confirmation for the whole batch.** dealbrew asks once: "Submit these N deals to GitHub?" and lists which deals will also send a Request New Account.
8. **Fills and submits each deal.** On yes, it fills each form, checks for validation messages, and clicks Submit Deal, plus Submit on Request New Account where needed. It stops and asks if it sees any validation message, portal error, or form difference.
9. **Confirms and records.** It finds each deal in Browse all your Deals, reads its status and ID, and records the result in a local ledger (`~/.dealbrew/ledger.json`) so the deal is never registered twice. A summary table closes the run.

Optional modes, set with `submit_mode`: `handoff` (dealbrew fills each form and you click Submit Deal) and `cancel` (fill, then Cancel; for demos and tests). The default is `submit`. dealbrew never saves drafts.

## Required fields and mapping

The Services form has 17 fields. All but Updates & Notes and # of Seats must have a value. "From your data" names the CSV column, HubSpot property, and Salesforce field dealbrew reads by default.

| # | Form field | Required | Control | From your data (CSV / HubSpot / Salesforce) | How dealbrew fills it |
|---|---|---|---|---|---|
| 1 | Partner Sales Rep | Yes | Dropdown of your portal users, shown as Name (email). The first user is preselected, so it is never blank. | `partner_rep_email` / not read yet / `Owner.Email` | Picks the option containing the deal owner's email. HubSpot stores the owner as an ID that dealbrew does not read yet, so it asks which rep to pick. It also asks when no option matches. |
| 2 | Customer Account | Yes | Searchable dropdown of GitHub's account list, with a Request New Account link | `company` / company `name` / `Account.Name` | Searches variations of the company name (see below). With no match, it uses Request New Account. |
| 3 | Customer Contact Email | Yes | Text box, up to 255 characters | `contact_email` / contact `email` / `Contact.Email` | Copied. Must be a valid address. |
| 4 | Customer Contact Title | Yes | Text box, 5 to 100 characters | `contact_title` / contact `jobtitle` / `Contact.Title` | Copied. Short titles such as CTO are expanded (Chief Technology Officer) and flagged for you to confirm. |
| 5 | Customer Contact First Name | Yes | Text box | `contact_first_name` / contact `firstname` / `Contact.FirstName` | Copied. |
| 6 | Customer Contact Last Name | Yes | Text box | `contact_last_name` / contact `lastname` / `Contact.LastName` | Copied. |
| 7 | Deal Name | Yes | Text box, up to 255 characters | `deal_name` / `dealname` / `Name` | Copied. |
| 8 | White label offerings used? | Yes | Yes or No | none | Default No; you can change it at setup. |
| 9 | Incentive, campaign, or GTM program | Yes | Dropdown | none | Default None; you can change it at setup. |
| 10 | Estimated Services Value (USD) | Yes | Number: digits, up to 2 decimals | `amount` / `amount` / `Amount` | Digits only, such as `120000`. A deal in another currency is blocked. |
| 11 | Estimated PO Close Date | Yes | Date (`MMM d, yyyy`) | `close_date` / `closedate` / `CloseDate` | Typed in the portal's format. Past dates are accepted. |
| 12 | Agreement End Date | Yes | Date (`MM/dd/yyyy`) | a field you map, if any | The mapped field, or close date plus 12 months (the offset is set at setup). |
| 13 | Updates & Notes | No | Text | `description` / `description` / `Description` | Copied, or left blank. Anything here syncs to GitHub's CRM. |
| 14 | GitHub Product(s) | Yes | Checkboxes | keywords in the deal name, description, and products | Ticked from keywords such as GHAS or GitHub Copilot; you confirm in the preview. |
| 15 | GitHub Services | Yes | Checkboxes | keywords in the deal name, description, and products | Ticked from keywords such as migration or training; you confirm in the preview. |
| 16 | Service Motion (whose invoice paper) | Yes | Dropdown | none | Default Service on Partner Paper. |
| 17 | # of Seats | No | Number | `seats` / a custom property / a custom field | Optional for Services deals. Filled only when you have a value; otherwise left blank. If the portal ever rejects a blank value, dealbrew asks you for the number and never makes one up. |

**Customer contact.** The contact is four text boxes, not a dropdown, and the form notes that GitHub's CRM requires contact information. dealbrew takes the contact from the CSV contact columns, the first contact associated with the HubSpot deal, or the primary contact role on the Salesforce Opportunity. A deal missing any contact value waits in the preview until you supply it.

**New account requests.** When no existing account fits, dealbrew fills the Request New Account form from the account's address, city, country, industry, employee count, and website (`address`, `city`, `country`, `industry`, `employees`, `domain` in a CSV; the company record in HubSpot; the Account billing address, industry, and employee count in Salesforce). These values matter only when a new account is needed, so missing ones never hold a deal back in the preview. After the account search, dealbrew asks you for any that are still missing, only for deals that need a new account, before the batch confirmation. Deals that match an existing account never need them.

**Mapping.** Setup proposes the default sources above for your CRM and asks about anything missing, such as contact title or a vendor field. CSV files that use the [template](.github/skills/dealbrew/deals_template.csv) column names need no mapping. Custom fields, such as a vendor or seats property, go in `field_maps` in `~/.dealbrew/config.json`.

## Install

dealbrew is one file: [`SKILL.md`](.github/skills/dealbrew/SKILL.md). It holds the whole procedure, the captured portal form, the CRM API calls, and the safety rules, so it works on its own without anything else from this repo.

You need GitHub Copilot with agent skills (the GitHub Copilot app, Copilot CLI, or agent mode in VS Code) and the [Playwright MCP server](https://github.com/microsoft/playwright-mcp). Python is not required.

Put `SKILL.md` in your personal skills folder, `~/.copilot/skills/dealbrew/` ([GitHub docs](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills), [VS Code docs](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference)):

```bash
mkdir -p ~/.copilot/skills/dealbrew
curl -fsSL https://raw.githubusercontent.com/sumojava/dealbrew/main/.github/skills/dealbrew/SKILL.md \
  -o ~/.copilot/skills/dealbrew/SKILL.md
```

Or download `SKILL.md` from GitHub and save it to that folder by hand. Start a new Copilot session afterwards so it loads the skill. To update, run the same command again.

dealbrew keeps its own config and ledger in `~/.dealbrew/`, outside any repository.

If the Playwright MCP server times out on startup, see "Playwright MCP prerequisite" in `SKILL.md`.

## Quick start

Copy one of these into the Copilot app:

```
Set up dealbrew.
```

```
Register my GitHub deals from this CSV.
```

```
Check Salesforce for deals at <stage> and register the GitHub ones.
```

```
Register this deal: <Salesforce Opportunity link or HubSpot deal link>
```

The first run is a short interview, one question at a time: where your deals live, how your fields map, which stage is your milestone, and how to spot GitHub deals. It ends with a dry run. More prompts: [examples/prompts.md](.github/skills/dealbrew/examples/prompts.md).

## Recommended: start with a CSV export

For most partners, the easiest way to start is a CSV. It needs no credentials, dealbrew never connects to your CRM, and you control exactly which deals it sees. You do not have to connect your CRM to GitHub Copilot or any other AI tool. Connecting Salesforce or HubSpot directly is an upgrade for later, when you want dealbrew to find new deals on its own.

1. **Use the template.** [deals_template.csv](.github/skills/dealbrew/deals_template.csv) has every column dealbrew reads, with one fictional example row. If your export uses these column names, dealbrew needs no mapping. If not, it proposes a mapping from your header row and you confirm it.
2. **Build one saved report in your CRM** (recipes below), filtered on:
   1. **Your milestone:** the stage or stages that mean a deal is ready to register.
   2. **Vendor is GitHub,** if your CRM tracks vendor.
   3. **A date range,** such as close dates in the last 30 days and the next 12 months.
3. **Export it weekly and drop the file in the chat.** Overlap between weeks is safe: dealbrew keeps a local ledger of every deal it registered and skips those, keyed on the record ID column. Always include the record ID.

dealbrew still runs its own milestone and GitHub checks on the file as a second pass.

### CSV columns

| Column | Needed for |
|--------|-----------|
| id | Skipping deals already registered. Use the CRM record ID. |
| deal_name, company, amount, close_date | Every deal (required) |
| contact_first_name, contact_last_name, contact_email, contact_title | Every deal (the portal requires a customer contact) |
| seats | Optional. Services deals do not need it; dealbrew fills the field only when you have a value |
| partner_rep_email | Picking you as Partner Sales Rep; otherwise dealbrew asks |
| domain | Account search, and new account requests |
| stage, vendor | dealbrew's milestone and GitHub checks |
| description, products | Choosing GitHub products and services; dealbrew asks if they are blank |
| currency, partner_rep_name, agreement_end_date | Optional. Amounts must be USD. Agreement end date defaults to close date plus 12 months. |
| address, city, country, industry, employees | Only deals whose customer is not yet in GitHub's account list (Request New Account) |

### Salesforce report recipe

1. Create a report with the **Opportunities with Contact Roles** report type, so each row carries the customer contact.
2. Add columns: Opportunity ID, Opportunity Name, Account Name, Amount, Close Date, Stage, contact First Name, Last Name, Email, and Title, plus your vendor and seats fields if you have them. For new account requests also add the account Website, billing address fields, Industry, and Employees if your report type offers them; blank columns are fine, and dealbrew asks only when a deal needs a new account request.
3. Filter on Stage (your milestone), your vendor field equal to GitHub, and a Close Date range. If deals have several contact roles, filter to the primary one; dealbrew keeps the first row for a repeated ID either way.
4. Save it. Each week, open Reports, click the menu next to the report, choose **Export**, then **Details Only** and the .csv format. See Salesforce Help, [Export a Report](https://help.salesforce.com/s/articleView?id=sf.reports_export.htm&language=en_US&type=5).

### HubSpot report recipe

1. In Deals, create a saved view filtered on Deal stage (your milestone), your vendor property equal to GitHub, and a Close date range.
2. Add columns: Record ID, Deal name, Amount, Close date, Deal stage, plus your vendor property, and seats if you track them.
3. Each week, open the view, click the view settings icon, and under Sharing choose **Export**, with the CSV format. See HubSpot, [Export your records](https://knowledge.hubspot.com/import-and-export/export-records).

A deals export includes only the names and IDs of associated companies and contacts, not their email, title, or address. dealbrew flags each deal missing contact details in the preview, and you can supply them in the chat. If your HubSpot plan includes the [custom report builder](https://knowledge.hubspot.com/reports/create-reports-with-the-custom-report-builder), a report with Deals, Companies, and Contacts as data sources can carry those fields in one file instead. Rename the columns to the template names, or let dealbrew map them.

## How it decides which deals go to GitHub

Most partners sell for several vendors, so dealbrew checks each deal in this order (configurable in `github_filter` in `config.json`):

1. **Vendor field:** if your CRM has a vendor field and it says GitHub, the deal is `register`. Any other vendor is `skip`.
2. **GitHub terms:** if the vendor is blank and the deal name, description, or products mention terms specific to GitHub (GitHub, GHAS, GHEC, GitHub Copilot, GitHub Actions, Advanced Security, Enterprise Cloud), the deal is `review`. You decide.
3. **Otherwise** the deal is `skip`.

A bare "Copilot" or "Actions" alone does not count, so "Microsoft 365 Copilot" is not flagged. If every deal in your source is a GitHub deal, set `github_filter.enabled` to `false`.

## How it finds the customer account

If the customer's account is already in GitHub's CRM, the portal's account search finds it, but the search matches the saved name exactly as typed and capitalization is unreliable. Before filling any form, dealbrew runs a batch lookup that only reads for every deal, trying in order: the company name, the name in UPPERCASE, the name without legal suffixes (Inc, LLC, Ltd, GmbH, Corp), that in UPPERCASE, the name without punctuation, that in UPPERCASE, its first two words, then the website domain. It shows one table: deals with an existing account, deals where you pick one of several candidates, and deals that need a new account. For those, it fills the portal's Request New Account form from your CRM's account fields (address, city, country, industry, head count, website); GitHub then sees the account as pending. Search results are real GitHub customer accounts; dealbrew shows only each deal's candidates and saves only the one you chose.

## Safety

- **You sign in.** dealbrew never asks for, types, or stores passwords, MFA codes, cookies, or session tokens. CRM keys never pass through the chat: the HubSpot key is read from your Keychain inside each command, and Salesforce queries run through the Salesforce CLI with the sign in you saved. Never paste a key, token, or password into the chat, because the chat history keeps it. If one gets pasted, revoke it and store a new one in Keychain (or sign in to Salesforce again).
- **Dry run first.** Nothing is filled until you approve the preview of every form field.
- **One confirmation, then full submission.** The default `submit_mode` is `submit`. After the preview and the account table, dealbrew asks once: "Submit these N deals to GitHub?" On yes, it fills each form and clicks Submit Deal, plus the Request New Account Submit for deals that need a new account. A submitted deal goes straight to GitHub's live registration queue. dealbrew stops and asks if it sees any validation message, portal error, or form difference. It never saves drafts. Optional modes: `handoff` (dealbrew fills the form and you click Submit Deal) and `cancel` (fill, then Cancel; for demos and tests).
- **CRM access only reads.** dealbrew never changes CRM records.
- **Local files stay local.** Config, ledger, and run files live in `~/.dealbrew/`, never in a repository.

## Setup by source

The first run walks you through setup. In short:

| Source | What you need |
|--------|---------------|
| CSV (recommended) | Nothing. Export a report with one row per deal, ideally using the [template](.github/skills/dealbrew/deals_template.csv) columns, and drop it in the chat. |
| Salesforce | The Salesforce CLI (`sf`). Sign in once with `sf org login web --alias <alias>` and give dealbrew the alias. Queries run through the CLI, which renews your access token itself. If the sign in expires, run the same command again. |
| HubSpot | A HubSpot service key with read scopes for deals, companies, and contacts. On a Mac, store it once in Terminal with `security add-generic-password -U -a "$USER" -s dealbrew-hubspot -w` (it prompts for the key, so the key stays out of your shell history). On Windows or Linux, export `HUBSPOT_ACCESS_TOKEN` before starting Copilot CLI from that terminal, or use a CSV. |

`SKILL.md` has the exact commands and API calls for each.

## Optional helper scripts and test data

The rest of `.github/skills/dealbrew/` is optional. `SKILL.md` does not need it.

- `scripts/`: Python 3.9+ helpers that do the same steps from the command line (`extract_deals.py`, `clean_csv.py`, `form_map.py`, `ledger.py`, `setup_check.py`). They use the full config format in `config.example.json`. Because you run them from your own terminal, they read `HUBSPOT_ACCESS_TOKEN`, or `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN`, from your environment (for example `export SF_ACCESS_TOKEN=$(sf org auth show-access-token --target-org <alias> --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["result"]["accessToken"])')`).
- `examples/`: a deliberately messy CRM export, example configs for CSV, HubSpot, and Salesforce, and prompts you can copy.
- `test-data/`: fictional seed data (26 companies, each with one services deal, contact, and account address) for a Salesforce Developer Edition org or a HubSpot test account. 7 are GitHub deals at the demo milestone (Negotiation or Closed Won), mixed with AWS, Microsoft, and deals with no vendor. To demo the path that finds an existing account, rename one or two seeded test accounts in your own CRM to a test account that already exists in your portal; the rest go to Request New Account. Never load seed data into a production org.
- `API.md`: endpoint notes for building your own integration.

## Planned: Slack

A headless option is planned, where you paste a CRM link or write "deal reg this" in a Slack channel. It would reuse the flow for one deal. It is not built yet.

## API reference

To build your own integration, see [API.md](.github/skills/dealbrew/API.md). It separates documented CRM APIs, what Unifyr advertises, what has been verified, and what is still unknown.

Unifyr advertises a partner REST API, partner CRM connectors for HubSpot and Salesforce, and an MCP server (Agent Connect). If your partner program enables any of these for you, they are the official paths; ask your GitHub partner manager. These are paid features of the vendor's Unifyr plan, so partners cannot enable them on their own. dealbrew is a community bridge to the portal UI and works on any plan, because it uses only the portal pages partners already have.

## Tests (helper scripts)

```bash
cd .github/skills/dealbrew
python3 -m unittest discover -s tests
```

## License

[MIT](LICENSE)
