# Helper scripts: config mapping, seed data, and smoke tests

Optional. `SKILL.md` does not need anything in this folder or in `scripts/`. These notes are for partners who run the Python helpers (`../scripts/`) with the full config format in `../config.example.json`. Commands run from `.github/skills/dealbrew/`.

## Form map keys (`portal.form.fields` in the full config)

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


## Smoke-test a CRM connection

Before the first real run, confirm you are pointed at the intended test account and that the extractor can read it. Both checks are read-only.

1. Confirm the target:
   - Salesforce: sign in once with `sf org login web --alias <alias>`, then run `sf org display --target-org <alias> --json | python3 -c 'import json,sys;r=json.load(sys.stdin)["result"];print(r["username"], r["instanceUrl"])'`. This prints only the username and instance URL, never the token. Developer Edition orgs use a `*.develop.my.salesforce.com` domain. Stop if it is a production or sandbox org you did not intend to use.
   - HubSpot: store the key once with `security add-generic-password -U -a "$USER" -s dealbrew-hubspot -w` (it prompts, so the key stays out of shell history), then run `HUBSPOT_ACCESS_TOKEN="${HUBSPOT_ACCESS_TOKEN:-$(security find-generic-password -s dealbrew-hubspot -w 2>/dev/null)}"; curl -s -H "Authorization: Bearer $HUBSPOT_ACCESS_TOKEN" https://api.hubapi.com/account-info/v3/details`. Check that `portalId` matches your test account. Without Keychain, export `HUBSPOT_ACCESS_TOKEN` in your terminal instead.
2. Create one or two fake deals in the test account at your milestone stage (for HubSpot, with an associated company), or load the optional seed data below.
3. Run the extractor and check the counts. The helper scripts read credentials from environment variables, so set them in the same terminal first (they last only for that terminal session):
   ```bash
   # Salesforce
   export SF_INSTANCE_URL=$(sf org display --target-org <alias> --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["result"]["instanceUrl"])')
   export SF_ACCESS_TOKEN=$(sf org auth show-access-token --target-org <alias> --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["result"]["accessToken"])')
   # HubSpot
   export HUBSPOT_ACCESS_TOKEN=$(security find-generic-password -s dealbrew-hubspot -w)

   python3 scripts/extract_deals.py --config config.json --source salesforce --out out/smoke.json
   python3 -c 'import json;d=json.load(open("out/smoke.json"));import collections;print(collections.Counter(x["github_flag"] for x in d["ready"]),len(d["skipped"]),"skipped")'
   ```
   Use `--source hubspot` for HubSpot. A 401 means the token is missing or expired: for Salesforce, rerun `sf org login web --alias <alias>` and the exports above; for HubSpot, store the key again.

## Optional seed data (test accounts only)

This folder holds 26 fictional companies, each with one services deal and an amount from $20,000 to $700,000. `test-data/deal_plan.json` sets each deal's vendor, area, and close date for both CRMs: 5 AWS, 5 Microsoft, and 9 GitHub deals, plus 7 with a blank vendor (4 that mention GitHub terms and 3 that do not, such as a bare "Copilot Enablement"). Some close dates are in the past, and two open deals are overdue. The deals use one universal SaaS stage set in both CRMs: Discovery (10%), Qualification (20%), Technical Validation (40%), Proposal (60%), Negotiation (80%), Closed Won (100%), and Closed Lost (0%), spread across every stage so any milestone has records on both sides (a deal's `stage` in `deal_plan.json` overrides the rotation). Every record's description starts with `SEED TEST DATA` so it is easy to find and delete. Never load these into a production org or portal.

- Salesforce (Developer Edition org). First deploy the stage picklist and the `Vendor__c` field, and grant field access:
  ```bash
  (cd test-data/salesforce/metadata && sf project deploy start --target-org partner-org --source-dir force-app)
  sf org assign permset --target-org partner-org --name Unifyr_Seed_Data
  ```
  Then import the records in one transaction that creates all or nothing:
  ```bash
  sf data import tree --target-org partner-org --plan test-data/salesforce/plan.json
  ```
  Map `"vendor": "Vendor__c"` in `field_maps.salesforce`. With the demo milestone `{"field": "StageName", "values": ["Negotiation", "Closed Won"]}`, expect 7 register, 1 review, and 4 skipped (2 AWS, 2 Microsoft).
- HubSpot (test portal; the seed script needs a service key with `crm.objects.companies.write` and `crm.objects.deals.write`, plus `crm.schemas.deals.write` if the script should set up the pipeline stages). Dry run first, then apply:
  ```bash
  python3 test-data/hubspot/seed_hubspot.py
  python3 test-data/hubspot/seed_hubspot.py --apply
  ```
  The script makes the default deal pipeline's stages match the list above, matched by label: it adds missing stages and removes others (HubSpot refuses to remove a stage that deals still use). Without `crm.schemas.deals.write` it stops and lists the stages to create by hand. It prints the generated stage IDs; put the Negotiation and Closed Won IDs in `milestone.values`. The script also creates a `vendor` deal property (needs `crm.schemas.deals.write`); map `"vendor": "vendor"` in `field_maps.hubspot`. Expect the same counts as Salesforce. Reruns update records in place instead of creating duplicates.

