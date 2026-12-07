# dealbrew

> **Disclosure:** dealbrew is not from GitHub or Unifyr, and neither company endorses or supports it. It is a personal project from sumojava, used to make the partner side of deal registration easier. If partners had an open MCP server, or a CRM connection such as Crossbeam feeding the portal, this tool would be redundant.

dealbrew is a GitHub Copilot skill for GitHub services partners. It reads your deals from a CSV export, HubSpot, or Salesforce, picks out the ones that belong to GitHub, and fills the Services deal registration form in the GitHub partner portal (Unifyr, `https://portal.github.partners/`) in a browser, using Playwright. It fills the form and stops; you click Save as Draft or Submit Deal yourself.

## What it does

1. **Reads deals** from one of three sources:
   - **CSV:** export a report from your CRM and drop the file into the Copilot app. dealbrew cleans it (blank rows, duplicates, missing IDs, stray spaces, amount and date formats) and shows you what it changed.
   - **Salesforce or HubSpot:** a connection that only reads, using a token you set in your own shell.
   - **One deal from a link:** paste a Salesforce Opportunity link or a HubSpot deal link.
2. **Filters to your milestone:** the CRM stage or stages that mean a deal is ready to register. You choose this for your own process.
3. **Flags GitHub deals:** each deal is marked `register`, `review`, or `skip`, with a reason (see below).
4. **Previews every Unifyr form field** for each deal, and blocks a deal that is missing a required value.
5. **Looks up each customer account** in the portal, in one batch that only reads, and shows which deals match an existing GitHub account and which need a new account request.
6. **Fills the form** in a browser window where you have signed in yourself, then hands the final click to you. dealbrew confirms the result in your deal list and records it in a local ledger.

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

## Prefer not to connect your CRM?

You do not have to connect your CRM to GitHub Copilot or any other AI tool. Build a report in your own CRM, export it as a CSV, and give dealbrew only that file. dealbrew never connects to your CRM, and you control exactly which deals it sees.

Filter the report on:

1. **Your milestone:** the stage or stages that mean a deal is ready to register.
2. **Vendor is GitHub,** if your CRM tracks vendor.
3. **A date range,** such as deals that reached the milestone since your last run.

dealbrew still runs its own milestone and GitHub checks on the file as a second pass.

## How it decides which deals go to GitHub

Most partners sell for several vendors, so dealbrew checks each deal in this order (configurable in `github_filter` in `config.json`):

1. **Vendor field:** if your CRM has a vendor field and it says GitHub, the deal is `register`. Any other vendor is `skip`.
2. **GitHub terms:** if the vendor is blank and the deal name, description, or products mention terms specific to GitHub (GitHub, GHAS, GHEC, GitHub Copilot, GitHub Actions, Advanced Security, Enterprise Cloud), the deal is `review`. You decide.
3. **Otherwise** the deal is `skip`.

A bare "Copilot" or "Actions" alone does not count, so "Microsoft 365 Copilot" is not flagged. If every deal in your source is a GitHub deal, set `github_filter.enabled` to `false`.

## How it finds the customer account

If the customer's account is already in GitHub's CRM, the portal's account search finds it, but the search matches the saved name exactly as typed and capitalization is unreliable. Before filling any form, dealbrew runs a batch lookup that only reads for every deal, trying in order: the company name, the name in UPPERCASE, the name without legal suffixes (Inc, LLC, Ltd, GmbH, Corp), that in UPPERCASE, the name without punctuation, that in UPPERCASE, its first two words, then the website domain. It shows one table: deals with an existing account, deals where you pick one of several candidates, and deals that need a new account. For those, it fills the portal's Request New Account form from your CRM's account fields (address, city, country, industry, head count, website); GitHub then sees the account as pending. Search results are real GitHub customer accounts; dealbrew shows only each deal's candidates and saves only the one you chose.

## Safety

- **You sign in.** dealbrew never asks for, types, or stores passwords, MFA codes, cookies, or session tokens. CRM tokens come only from environment variables.
- **Dry run first.** Nothing is filled until you approve the preview of every form field.
- **You click the final button.** The default `submit_mode` is `handoff`: dealbrew fills the form and stops, and you click Save as Draft or Submit Deal. A submitted deal goes straight to GitHub's live registration queue. Optional modes: `draft` and `submit` (dealbrew clicks after you confirm each deal) and `cancel` (fill, then Cancel; for demos and tests). A Request New Account submission also goes to GitHub and follows the same rule.
- **CRM access only reads.** dealbrew never changes CRM records.
- **Local files stay local.** Config, ledger, and run files live in `~/.dealbrew/`, never in a repository.

## Setup by source

The first run walks you through setup. In short:

| Source | What you need |
|--------|---------------|
| CSV | Nothing. Export a report with one row per deal and drop it in the chat. |
| Salesforce | The Salesforce CLI (`sf`). Sign in with `sf org login web`, then export `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN` in the shell Copilot uses. |
| HubSpot | A HubSpot service key with read scopes for deals, companies, and contacts, exported as `HUBSPOT_ACCESS_TOKEN`. |

`SKILL.md` has the exact commands and API calls for each.

## Optional helper scripts and test data

The rest of `.github/skills/dealbrew/` is optional. `SKILL.md` does not need it.

- `scripts/`: Python 3.9+ helpers that do the same steps from the command line (`extract_deals.py`, `clean_csv.py`, `form_map.py`, `ledger.py`, `setup_check.py`). They use the full config format in `config.example.json`.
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
