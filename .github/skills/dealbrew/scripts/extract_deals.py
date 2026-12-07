#!/usr/bin/env python3
"""Extract partner deals that reached a business milestone and normalize them
for registration in the Unifyr partner portal.

Sources:
  csv         a local CSV export (no network)
  hubspot     HubSpot CRM Search API (POST /crm/objects/{version}/deals/search)
  salesforce  Salesforce REST query API (GET /services/data/vXX.X/query)

Only the Python standard library is used. Credentials are read from environment
variables named in the config; they are never written to disk or printed.

Usage:
  python3 extract_deals.py --config config.json --out out/deals.json
  python3 extract_deals.py --config config.json --source csv --csv deals.csv
  python3 extract_deals.py --config config.json --record "<Salesforce or HubSpot deal link>"
"""

import argparse
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

NORMALIZED_FIELDS = [
    "deal_name",
    "customer_company",
    "customer_domain",
    "customer_contact_first_name",
    "customer_contact_last_name",
    "customer_contact_email",
    "customer_country",
    "amount",
    "currency",
    "close_date",
    "deal_type",
    "description",
    "partner_rep_name",
    "partner_rep_email",
    "vendor",
    "products",
    "customer_address",
    "customer_city",
    "customer_industry",
    "customer_headcount",
]

# HubSpot field_maps prefixes read from the deal's associated company or contact.
ASSOCIATED_PREFIXES = ("company.", "contact.")
# Salesforce field_maps prefix read from the opportunity's primary contact role.
PRIMARY_CONTACT = "PrimaryContact."
DEFAULT_REQUIRED = ["deal_name", "customer_company", "amount", "close_date"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def field_map_for(cfg, source):
    """Per-source map (field_maps.<source>) with fallback to a shared field_map."""
    return (cfg.get("field_maps") or {}).get(source) or cfg.get("field_map") or {}


def _clean(value):
    if value is None:
        return ""
    return str(value).strip()


def _normalize_amount(raw):
    # Accepts "$45,000", "USD 45,000.00", "45000 USD", "45k", "1.2M".
    text = re.sub(r"^[A-Z]{3}\s*|\s*[A-Z]{3}$", "", _clean(raw).upper())
    text = text.replace(",", "").replace("$", "").replace(" ", "")
    if not text:
        return "" if not _clean(raw) else raw
    scale = {"K": 1000, "M": 1000000}.get(text[-1], 1)
    try:
        number = float(text[:-1] if scale > 1 else text) * scale
    except ValueError:
        return raw
    return int(number) if number.is_integer() else round(number, 2)


DATE_FORMATS = ["%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%b %d %Y", "%B %d %Y", "%d %b %Y", "%d %B %Y",
                "%d-%b-%Y", "%d-%b-%y"]


def _normalize_date(raw, formats=None):
    text = _clean(raw)
    if not text:
        return ""
    # HubSpot returns ISO datetimes; Salesforce returns YYYY-MM-DD.
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        pass
    # CSV exports: US month-first by default; set csv.date_formats for day-first exports.
    flat = text.replace(",", " ")
    flat = " ".join(flat.split())
    for fmt in formats or DATE_FORMATS:
        try:
            return datetime.strptime(flat, fmt).date().isoformat()
        except ValueError:
            continue
    return text


SF_RECORD_RE = re.compile(r"(?<![A-Za-z0-9])(006[A-Za-z0-9]{12}(?:[A-Za-z0-9]{3})?)(?![A-Za-z0-9])")
HS_RECORD_RE = re.compile(r"hubspot\.com/contacts/(\d+)/(?:record/0-3|deal)/(\d+)")


def parse_record_link(text):
    """Return (source, record_id, portal_id) from a Salesforce Opportunity or HubSpot deal link."""
    text = _clean(text)
    m = HS_RECORD_RE.search(text)
    if m:
        return "hubspot", m.group(2), m.group(1)
    if "salesforce.com" in text or "force.com" in text or not text.startswith("http"):
        m = SF_RECORD_RE.search(text)
        if m:
            return "salesforce", m.group(1), ""
    raise ValueError("Not a Salesforce Opportunity link or ID (006...) or a HubSpot deal link "
                     "(app.hubspot.com/contacts/<portal>/record/0-3/<deal id>).")


def normalize(record, field_map, source, id_field, defaults, date_formats=None):
    """Map a flat source record to the normalized deal schema."""
    deal = {"source": source, "source_id": _clean(record.get(id_field))}
    for key in NORMALIZED_FIELDS:
        src = field_map.get(key)
        value = record.get(src) if src else None
        if _clean(value) == "" and key in defaults:
            value = defaults[key]
        deal[key] = _clean(value)
    # Extra keys in field_maps carry other CRM fields through for the Unifyr form map.
    for key, src in field_map.items():
        if key not in deal and src:
            value = record.get(src)
            deal[key] = _clean(defaults[key] if _clean(value) == "" and key in defaults else value)
    deal["amount"] = _normalize_amount(deal["amount"])
    deal["close_date"] = _normalize_date(deal["close_date"], date_formats)
    # CRM website fields often hold full URLs; the portal wants a bare domain.
    domain = re.sub(r"^[a-z]+://", "", deal["customer_domain"].lower()).split("/", 1)[0]
    deal["customer_domain"] = domain[4:] if domain.startswith("www.") else domain
    if not deal["customer_domain"] and EMAIL_RE.match(deal["customer_contact_email"]):
        deal["customer_domain"] = deal["customer_contact_email"].split("@", 1)[1].lower()
    return deal


DEFAULT_GITHUB_FILTER = {
    "enabled": True,
    "github_vendor_values": ["GitHub"],
    # Matched as whole words or phrases, case-insensitive, against text_fields when the vendor is
    # blank. More specific phrases come first so the reason names them. Bare "Copilot" and "Actions"
    # are left out on purpose: Microsoft 365 Copilot is a Microsoft product.
    "github_terms": ["GitHub Copilot", "GitHub Actions", "GitHub Advanced Security",
                     "GitHub Enterprise Cloud", "GitHub", "GHAS", "GHEC", "GHES",
                     "Advanced Security", "Enterprise Cloud"],
    "text_fields": ["deal_name", "description", "products"],
}


def classify(deal, cfg):
    """Return (flag, reason): register, review, or skip. See SKILL.md "Which deals go to GitHub"."""
    rules = {**DEFAULT_GITHUB_FILTER, **(cfg.get("github_filter") or {})}
    if not rules["enabled"]:
        return "register", "GitHub filter disabled"
    vendor = deal.get("vendor", "")
    if vendor:
        if vendor.lower() in {v.lower() for v in rules["github_vendor_values"]}:
            return "register", f"vendor is {vendor}"
        return "skip", f"vendor is {vendor}, not GitHub"
    text = " ".join(str(deal.get(f, "")) for f in rules["text_fields"])
    for term in rules["github_terms"]:
        if re.search(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", text, re.IGNORECASE):
            return "review", f"vendor blank; mentions {term}"
    return "skip", "vendor blank and no GitHub terms"


def validate(deal, required):
    errors = [f"missing {k}" for k in required if deal.get(k) in ("", None)]
    for key in ("customer_contact_email", "partner_rep_email"):
        if deal.get(key) and not EMAIL_RE.match(deal[key]):
            errors.append(f"invalid {key}")
    if deal.get("amount") not in ("", None) and not isinstance(deal["amount"], (int, float)):
        errors.append("amount is not numeric")
    return errors


def milestone_match(record, milestone):
    """CSV milestone check: record[field] is one of milestone['values']."""
    field = milestone.get("field")
    values = milestone.get("values") or []
    if not field or not values:
        return True
    wanted = {_clean(v).lower() for v in values}
    return _clean(record.get(field)).lower() in wanted


# ---------- sources ----------

def read_csv(path, cfg):
    if not path:
        sys.exit("No CSV path. Pass --csv or set csv.path in the config.")
    milestone = cfg.get("milestone", {})
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    return [r for r in rows if milestone_match(r, milestone)]


def _http_json(url, token, method="GET", body=None, opener=urllib.request.urlopen):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with opener(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _require_env(name):
    value = os.environ.get(name, "")
    if not value:
        sys.exit(f"Environment variable {name} is not set.")
    return value


def build_hubspot_filters(cfg):
    if cfg.get("_record_id"):
        return [{"propertyName": "hs_object_id", "operator": "EQ", "value": cfg["_record_id"]}]
    milestone = cfg.get("milestone", {})
    filters = []
    if milestone.get("field") and milestone.get("values"):
        filters.append({"propertyName": milestone["field"], "operator": "IN", "values": milestone["values"]})
    filters += cfg["hubspot"].get("extra_filters", [])
    return filters


def read_hubspot(cfg, opener=urllib.request.urlopen):
    hs = cfg["hubspot"]
    token = _require_env(hs.get("token_env", "HUBSPOT_ACCESS_TOKEN"))
    base = hs.get("base_url", "https://api.hubapi.com").rstrip("/")
    version = hs.get("api_version", "2026-09")
    url = f"{base}/crm/objects/{version}/deals/search"
    filters = build_hubspot_filters(cfg)
    milestone_field = cfg.get("milestone", {}).get("field") or "dealstage"
    fmap = field_map_for(cfg, "hubspot")
    properties = sorted({v for v in fmap.values() if v and not v.startswith(ASSOCIATED_PREFIXES)}
                        | {milestone_field})
    rows, after = [], None
    while True:
        body = {"filterGroups": [{"filters": filters}] if filters else [],
                "properties": properties, "limit": 100}
        if after:
            body["after"] = after
        page = _http_json(url, token, "POST", body, opener)
        for result in page.get("results", []):
            row = dict(result.get("properties") or {})
            row["id"] = result.get("id")
            rows.append(row)
        after = ((page.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            break
    if hs.get("associate_company", True) and rows:
        company_props = sorted({"name", "domain"} | {v.split(".", 1)[1] for v in fmap.values()
                                                       if v and v.startswith("company.")})
        _attach_hubspot_associated(rows, "companies", "company", company_props,
                                   base, version, token, opener)
    contact_props = sorted({v.split(".", 1)[1] for v in fmap.values() if v and v.startswith("contact.")})
    if contact_props and rows:
        _attach_hubspot_associated(rows, "contacts", "contact", contact_props, base, version, token, opener)
    return rows


def _chunks(items, size=100):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _attach_hubspot_associated(rows, obj, prefix, props, base, version, token, opener):
    """Add <prefix>.<property> keys to each deal row from its first associated company or contact."""
    deal_to = {}
    assoc_url = f"{base}/crm/associations/{version}/deals/{obj}/batch/read"
    for chunk in _chunks([r["id"] for r in rows]):
        page = _http_json(assoc_url, token, "POST", {"inputs": [{"id": i} for i in chunk]}, opener)
        for result in page.get("results", []):
            targets = result.get("to") or []
            if targets:
                first = targets[0]
                deal_to[str((result.get("from") or {}).get("id"))] = str(
                    first.get("toObjectId", first.get("id")))
    found = {}
    search_url = f"{base}/crm/objects/{version}/{obj}/search"
    for chunk in _chunks(sorted(set(deal_to.values()))):
        body = {"filterGroups": [{"filters": [{"propertyName": "hs_object_id", "operator": "IN", "values": chunk}]}],
                "properties": props, "limit": 100}
        page = _http_json(search_url, token, "POST", body, opener)
        for result in page.get("results", []):
            found[str(result.get("id"))] = result.get("properties") or {}
    for row in rows:
        values = found.get(deal_to.get(str(row["id"])), {})
        for key in props:
            row[f"{prefix}.{key}"] = values.get(key)


def _soql_literal(value):
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def build_soql(cfg):
    sf = cfg["salesforce"]
    milestone = cfg.get("milestone", {})
    mapped = {v for v in field_map_for(cfg, "salesforce").values() if v}
    contact = sorted(v.split(".", 1)[1] for v in mapped if v.startswith(PRIMARY_CONTACT))
    fields = sorted({v for v in mapped if not v.startswith(PRIMARY_CONTACT)} | {"Id"}
                    | ({milestone["field"]} if milestone.get("field") else set()))
    if contact:
        # Primary contact role first, else any contact role on the opportunity.
        fields.append(f"(SELECT {', '.join('Contact.' + c for c in contact)} FROM OpportunityContactRoles "
                      "ORDER BY IsPrimary DESC, CreatedDate LIMIT 1)")
    soql = f"SELECT {', '.join(fields)} FROM {sf.get('object', 'Opportunity')}"
    if cfg.get("_record_id"):
        return f"{soql} WHERE Id = {_soql_literal(cfg['_record_id'])}"
    clauses = []
    if milestone.get("field") and milestone.get("values"):
        values = ", ".join(_soql_literal(v) for v in milestone["values"])
        clauses.append(f"{milestone['field']} IN ({values})")
    if sf.get("extra_where"):
        clauses.append(f"({sf['extra_where']})")
    if clauses:
        soql += " WHERE " + " AND ".join(clauses)
    return soql


def _flatten(record, prefix=""):
    """Turn nested relationship fields (Account.Name) into dotted keys."""
    flat = {}
    for key, value in record.items():
        if key == "attributes":
            continue
        if key == "OpportunityContactRoles":
            roles = (value or {}).get("records") or []
            if roles:
                flat.update(_flatten(roles[0].get("Contact") or {}, PRIMARY_CONTACT))
            continue
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{name}."))
        else:
            flat[name] = value
    return flat


def read_salesforce(cfg, opener=urllib.request.urlopen):
    sf = cfg["salesforce"]
    token = _require_env(sf.get("token_env", "SF_ACCESS_TOKEN"))
    instance = _require_env(sf.get("instance_url_env", "SF_INSTANCE_URL")).rstrip("/")
    version = sf.get("api_version", "v60.0")
    url = f"{instance}/services/data/{version}/query?q={urllib.parse.quote(build_soql(cfg))}"
    rows = []
    while url:
        page = _http_json(url, token, opener=opener)
        rows.extend(_flatten(r) for r in page.get("records", []))
        nxt = page.get("nextRecordsUrl")
        url = f"{instance}{nxt}" if nxt and not page.get("done", True) else None
    return rows


# ---------- main ----------

def load_ledger(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


class MilestoneNotSet(ValueError):
    pass


def require_milestone(cfg):
    """Each partner sets their own milestone; never fall back to an example or to every deal."""
    milestone = cfg.get("milestone") or {}
    if not milestone.get("field") or not milestone.get("values"):
        raise MilestoneNotSet(
            "milestone is not set. Set milestone.field and milestone.values in config.json to the "
            "CRM stage or stages that mean a deal is ready to register with GitHub. "
            "Use --all-stages only for testing.")


def run(cfg, source, csv_path=None, opener=urllib.request.urlopen, all_stages=False, record_id=None):
    if record_id:
        # A deal the partner named directly: no milestone filter, but report its stage.
        cfg = {**cfg, "_record_id": record_id}
    elif all_stages:
        cfg = {**cfg, "milestone": {}}
    else:
        require_milestone(cfg)
    if source == "csv":
        rows = read_csv(csv_path or cfg.get("csv", {}).get("path"), cfg)
        id_field = cfg.get("csv", {}).get("id_column", "id")
    elif source == "hubspot":
        rows = read_hubspot(cfg, opener)
        id_field = "id"
    elif source == "salesforce":
        rows = read_salesforce(cfg, opener)
        id_field = "Id"
    else:
        raise ValueError(f"unknown source {source}")

    required = cfg.get("required_fields", DEFAULT_REQUIRED)
    ledger = load_ledger(cfg.get("ledger_path"))
    ready, skipped = [], []
    for row in rows:
        deal = normalize(row, field_map_for(cfg, source), source, id_field, cfg.get("defaults", {}),
                         (cfg.get("csv") or {}).get("date_formats"))
        if record_id:
            milestone = cfg.get("milestone") or {}
            deal["stage"] = _clean(row.get(milestone.get("field", "")))
            deal["at_milestone"] = bool(milestone.get("values")) and deal["stage"].lower() in {
                _clean(v).lower() for v in milestone["values"]}
        key = f"{source}:{deal['source_id']}"
        if deal["source_id"] and key in ledger:
            skipped.append({**deal, "skip_reason": f"already registered ({ledger[key].get('status', 'recorded')})"})
            continue
        deal["github_flag"], deal["github_reason"] = classify(deal, cfg)
        if deal["github_flag"] == "skip":
            skipped.append({**deal, "skip_reason": f"not a GitHub deal: {deal['github_reason']}"})
            continue
        errors = validate(deal, required)
        if errors:
            skipped.append({**deal, "skip_reason": "; ".join(errors)})
        else:
            ready.append(deal)
    result = {"source": source, "milestone": cfg.get("milestone", {}), "ready": ready, "skipped": skipped}
    if record_id:
        result["record_id"] = record_id
        if not rows:
            result["not_found"] = True
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True)
    parser.add_argument("--source", choices=["csv", "hubspot", "salesforce"])
    parser.add_argument("--csv", help="CSV path (overrides config csv.path)")
    parser.add_argument("--out", help="Write normalized JSON here (default: stdout)")
    parser.add_argument("--record", help="One Salesforce Opportunity or HubSpot deal link or ID; "
                        "skips the milestone filter and reports the deal's stage")
    parser.add_argument("--all-stages", action="store_true",
                        help="Ignore the milestone and read every deal (testing only)")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    source, record_id = args.source or cfg.get("source", "csv"), None
    if args.record:
        try:
            source, record_id, portal = parse_record_link(args.record)
        except ValueError as exc:
            sys.exit(str(exc))
        expected = str((cfg.get("hubspot") or {}).get("portal_id") or "")
        if portal and expected and portal != expected:
            sys.exit(f"That HubSpot link is for portal {portal}, but config hubspot.portal_id is {expected}.")
    try:
        result = run(cfg, source, args.csv, all_stages=args.all_stages, record_id=record_id)
    except MilestoneNotSet as exc:
        sys.exit(str(exc))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        hint = " Check that the access token is set and not expired." if exc.code == 401 else ""
        sys.exit(f"CRM API error {exc.code} {exc.reason}.{hint}\n{detail}")
    except urllib.error.URLError as exc:
        sys.exit(f"Could not reach the CRM API: {exc.reason}")
    text = json.dumps(result, indent=2)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        print(text)
    flags = [d["github_flag"] for d in result["ready"]]
    print(f"ready={len(flags)} (register={flags.count('register')} review={flags.count('review')}) "
          f"skipped={len(result['skipped'])}", file=sys.stderr)


if __name__ == "__main__":
    main()
