# Endpoint reference for partner deal registration

This page lists the endpoints you can use to build your own deal-registration integration. Each endpoint is labeled by how much you can rely on it.

| Label | Meaning |
|-------|---------|
| **Documented** | Public, vendor-supported API. Safe to build on. |
| **UI-observed (private)** | Seen in the Unifyr web app's own network traffic. Not documented, no contract, can change or be blocked at any time. Do not build production integrations on these. |
| **Unknown** | Not established. Do not guess. |

## 1. Source systems (Documented)

### HubSpot

Auth: service key (`pat-...`) in `Authorization: Bearer <token>`. Scopes: `crm.objects.deals.read`, `crm.objects.companies.read`, and `crm.objects.contacts.read` if you map contact fields. Existing legacy private-app tokens work the same way. See [service keys](https://developers.hubspot.com/docs/apps/developer-platform/build-apps/authentication/account-service-keys).

| Purpose | Method and path | Notes |
|---------|-----------------|-------|
| Find deals at a milestone | `POST https://api.hubapi.com/crm/objects/2026-09/deals/search` | Body: `{"filterGroups":[{"filters":[{"propertyName":"dealstage","operator":"IN","values":["<stage id>"]}]}],"properties":[...],"limit":100,"after":"<cursor>"}`. Page with `paging.next.after`. |
| Deal to company links | `POST https://api.hubapi.com/crm/associations/2026-09/deals/companies/batch/read` | Body: `{"inputs":[{"id":"<deal id>"}]}` |
| Company details | `POST https://api.hubapi.com/crm/objects/2026-09/companies/search` | Filter `hs_object_id` `IN` the company IDs; properties `name`, `domain`, `country`. |
| Deal contact | `POST https://api.hubapi.com/crm/associations/2026-09/deals/contacts/batch/read`, then `POST .../crm/objects/2026-09/contacts/search` | Same pattern as companies; properties such as `firstname`, `lastname`, `email`, `jobtitle`. |
| Stage IDs for a pipeline | `GET https://api.hubapi.com/crm/v3/pipelines/deals` | Stage IDs are what `dealstage` filters need. |
| Add or remove a pipeline stage (seed script only) | `POST https://api.hubapi.com/crm/v3/pipelines/deals/{pipelineId}/stages`, `DELETE .../stages/{stageId}` | Needs `crm.schemas.deals.write`; reading pipelines works with `crm.objects.deals.read`. Deal stages need `metadata.probability` (0.0 to 1.0). |

Docs: [CRM search](https://developers.hubspot.com/docs/api-reference/search/guide), [Associations](https://developers.hubspot.com/docs/api-reference/crm-associations-v4/guide), [Pipelines](https://developers.hubspot.com/docs/api-reference/crm-pipelines-v3/guide).

Search returns up to 200 records per page and up to 10,000 results per query. Requests are rate limited.

### Salesforce

Auth: OAuth access token in `Authorization: Bearer <token>`, against your instance URL (for example from `sf org display`).

| Purpose | Method and path | Notes |
|---------|-----------------|-------|
| Find opportunities at a milestone | `GET {instance}/services/data/v60.0/query?q=<SOQL>` | Example SOQL: `SELECT Id, Name, Amount, CloseDate, Account.Name, Account.Website FROM Opportunity WHERE StageName IN ('Closed Won')`. If `done` is false, `GET {instance}{nextRecordsUrl}` for the next page. |
| Primary contact | Subquery in the same SOQL | `(SELECT Contact.FirstName, Contact.LastName, Contact.Email, Contact.Title FROM OpportunityContactRoles ORDER BY IsPrimary DESC, CreatedDate LIMIT 1)` |
| Field names on your org | `GET {instance}/services/data/v60.0/sobjects/Opportunity/describe` | Use to find custom fields for the milestone or deal type. |

Docs: [REST API query](https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/resources_query.htm), [SOQL](https://developer.salesforce.com/docs/atlas.en-us.soql_sosl.meta/soql_sosl/sforce_api_calls_soql.htm).

The reference implementation for all source calls is `scripts/extract_deals.py`.

## 2. Unifyr partner portal

Partners use `https://portal.github.partners/` and sign in with email and password in the browser.

### Portal pages: UI-observed

Observed in a partner view of the portal on 2026-12-04. These are browser pages, not an API. After sign-in, these hash routes load directly.

| Page | Route | Status |
|------|-------|--------|
| Register a Services deal | `/#/deals/new?dealTypeId=8a9982098623b8c301862b004f6400e7` | Form captured; see `portal.form` in `config.example.json` |
| Register a Licenses deal | `/#/deals/new?dealTypeId=8a99832f85033eb20185119eeb71025d` | Form not captured. The page states "Direct reselling agreement required" and "If you are selling via CSP, registration is not required" |
| Register Metered Opportunity | none | Coming Soon |
| Browse all your Deals | `/#/deals/` | List of the partner's deals |

The Services form has Cancel, Save as Draft, and Submit Deal buttons. Submit Deal sends the deal to GitHub's live deal-registration queue, and "Updates & Notes" syncs to GitHub's CRM.

### Deal creation API: Unknown

No public Unifyr API for creating deal registrations has been found, and the request the form sends on Submit has not been observed. No endpoint, payload, or auth scheme is documented here, because none has been confirmed.

Until one is confirmed, register deals through the portal UI (the Playwright skill in `SKILL.md`). If you need a system-to-system integration, ask your GitHub partner manager to request official API access, a bulk import option, or webhooks from Unifyr. Do not copy browser cookies or session tokens into scripts.

## 3. Normalized deal record

All sources are converted to this shape before portal entry. It is this skill's own format, not a Unifyr schema.

```json
{
  "source": "hubspot",
  "source_id": "1234567890",
  "deal_name": "Example Corp - GitHub Copilot rollout",
  "customer_company": "Example Corp",
  "customer_domain": "example.com",
  "customer_contact_first_name": "Pat",
  "customer_contact_last_name": "Doe",
  "customer_contact_email": "pat.doe@example.com",
  "customer_contact_title": "VP Engineering",
  "customer_country": "United States",
  "amount": 45000,
  "currency": "USD",
  "close_date": "2027-03-31",
  "deal_type": "Services",
  "description": "Copilot enablement workshops",
  "partner_rep_name": "Alex Partner",
  "partner_rep_email": "alex@partner.example.com",
  "seats": 250
}
```

## 4. Building your own integration

1. Pull deals from your CRM with the documented endpoints above, filtered by your agreed milestone.
2. Normalize to the record shape above and keep a ledger keyed by `<source>:<source_id>` so each deal registers once.
3. Submit through the portal UI until Unifyr provides a supported creation API.
4. Never automate around portal login, MFA, CAPTCHA, or access-denied responses.
