# dealbrew

dealbrew is a GitHub Copilot skill for GitHub services partners. It reads your deals from a CSV export, HubSpot, or Salesforce, picks out the ones that belong to GitHub, and fills the Services deal registration form in the GitHub partner portal (Unifyr, `https://portal.github.partners/`) in a browser, using Playwright. You review every deal before anything is saved, and you confirm each one before it is submitted.

This is a community tool, not an official GitHub or Unifyr product.

## What it does

1. **Reads deals** from one of three sources:
   - **CSV:** export a report from your CRM and drop the file into the Copilot app. dealbrew cleans it (blank rows, duplicates, missing IDs, stray spaces, amount and date formats) and shows you what it changed.
   - **Salesforce or HubSpot:** a read-only connection using a token you set in your own shell.
   - **One deal from a link:** paste a Salesforce Opportunity link or a HubSpot deal link.
2. **Filters to your milestone:** the CRM stage or stages that mean a deal is ready to register. You choose this for your own process.
3. **Flags GitHub deals:** each deal is marked `register`, `review`, or `skip`, with a reason (see below).
4. **Previews every Unifyr form field** for each deal, and blocks a deal that is missing a required value.
5. **Fills the form** in a browser window where you have signed in yourself. Deals are saved as drafts unless you change that setting.

## Install

You need the [GitHub Copilot app](https://github.com/features/copilot) (or Copilot CLI), Python 3.9 or later, and the [Playwright MCP server](https://github.com/microsoft/playwright-mcp).

Either:

- Clone this repo and open it in the Copilot app. The skill is in `.github/skills/dealbrew/`, so it is picked up automatically, or
- Copy `.github/skills/dealbrew/` to `~/.copilot/skills/dealbrew/` to use it from any folder.

If the Playwright MCP server times out on startup, see "Prerequisite: Playwright MCP startup" in [SKILL.md](.github/skills/dealbrew/SKILL.md).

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

## How it decides which deals go to GitHub

Most partners sell for several vendors, so dealbrew checks each deal in this order (configurable in `github_filter` in `config.json`):

1. **Vendor field:** if your CRM has a vendor field and it says GitHub, the deal is `register`. Any other vendor is `skip`.
2. **GitHub terms:** if the vendor is blank and the deal name, description, or products mention GitHub-specific terms (GitHub, GHAS, GHEC, GitHub Copilot, GitHub Actions, Advanced Security, Enterprise Cloud), the deal is `review`. You decide.
3. **Otherwise** the deal is `skip`.

A bare "Copilot" or "Actions" alone does not count, so "Microsoft 365 Copilot" is not flagged. If every deal in your source is a GitHub deal, set `github_filter.enabled` to `false`.

## How it finds the customer account

If the customer's account is already in GitHub's CRM, the portal's account search finds it. Account names are not always saved the same way, so dealbrew searches the company name, then the name without legal suffixes (Inc, LLC, Ltd, GmbH, Corp) and punctuation, then the website domain. It shows you the candidates for that deal and selects one only after you confirm. If none fits, it fills the portal's Request New Account form from your CRM's account fields (address, city, country, industry, head count, website) and asks before sending the request. Search results are real GitHub customer accounts; dealbrew never logs or saves them.

## Safety

- **You sign in.** dealbrew never asks for, types, or stores passwords, MFA codes, cookies, or session tokens.
- **Dry run first.** Nothing is filled until you approve the preview.
- **Save as Draft by default.** `portal.submit_mode` is `draft` unless you change it. In `submit` mode, dealbrew asks you to confirm each deal before it clicks Submit Deal, because a submitted deal goes straight to GitHub's live registration queue. A Request New Account submission also goes to GitHub, so it gets the same per-deal confirmation.
- **Read-only CRM access.** dealbrew never changes CRM records.
- **Local files stay local.** `config.json`, `.env`, `out/`, and the ledger are git-ignored because they can contain customer names.

## Setup by source

Full steps are in [SKILL.md](.github/skills/dealbrew/SKILL.md) under "Setup". In short:

| Source | What you need |
|--------|---------------|
| CSV | Nothing. Export a report with one row per deal. See `examples/messy_crm_export.csv` and `examples/config.csv.json`. |
| Salesforce | The Salesforce CLI (`sf`). Sign in with `sf org login web`, then export `SF_INSTANCE_URL` and `SF_ACCESS_TOKEN` in your shell. See `examples/config.salesforce.json`. |
| HubSpot | A HubSpot service key with read scopes for deals, companies, and contacts, exported as `HUBSPOT_ACCESS_TOKEN`. See `examples/config.hubspot.json`. |

Then map your CRM fields to the Unifyr Services form. The example configs include a reference mapping for every Services form field.

Optional fictional seed data for a Salesforce Developer Edition org or a HubSpot test account is in `test-data/`.

## Planned: Slack

A headless option is planned, where you paste a CRM link or write "deal reg this" in a Slack channel. It would reuse the single-deal flow. It is not built yet.

## API reference

To build your own integration, see [API.md](.github/skills/dealbrew/API.md). It separates documented CRM APIs from portal behavior that was only observed in the UI. No public Unifyr API for creating deal registrations is known.

## Tests

```bash
cd .github/skills/dealbrew
python3 -m unittest discover -s tests
```

## License

[MIT](LICENSE)
