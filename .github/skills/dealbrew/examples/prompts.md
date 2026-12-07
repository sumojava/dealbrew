# Example prompts

Copy any of these into the GitHub Copilot app with this skill available. Replace the parts in angle brackets.

## Set up (first run)

```
Set up Unifyr deal registration.
```

The skill interviews you one question at a time: where your deals come from, which CRM fields map to which deal fields, which stage means a deal is ready to register, and how to spot GitHub deals. It writes `config.json` and ends with a dry run. Ask `Rerun Unifyr deal registration setup` to change your answers later.

## Register deals from a CSV export

```
Register my GitHub deals from this CSV.
```

Attach or drop the export into the chat. The skill cleans it (trims cells, removes blank and duplicate rows, fills missing record IDs), normalizes amounts, dates, and domains, and shows a preview with each deal flagged register, review, or skip before anything goes to the portal. Try it with `examples/messy_crm_export.csv` and `examples/config.csv.json`.

## Check a CRM for deals at a stage

```
Check Salesforce for deals at <stage> and register the GitHub ones.
```

```
Check HubSpot for deals at <stage> and show me which ones should go to GitHub.
```

Reads the CRM (read-only), filters to your milestone stage, and shows the dry-run table.

## Register one deal from a link

```
Register this deal: <Salesforce Opportunity link or HubSpot deal link>
```

Reads only that record, shows its stage and whether it is at your milestone, flags it for GitHub, and fills the form after you confirm.

## Slack (planned, not built)

A headless version where you paste a CRM link or write "deal reg this" in a Slack channel is planned. It would reuse the single-deal flow above. It is not available yet.
