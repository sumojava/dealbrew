#!/usr/bin/env python3
"""Seed a HubSpot TEST portal with 20 fictional companies, each with one services deal.

Dry run by default: prints what it would create. Pass --apply to write.
Reads the token from HUBSPOT_ACCESS_TOKEN: a service key with crm.objects.companies.write and
crm.objects.deals.write, crm.objects.contacts.write (one contact per deal), and
crm.schemas.deals.write (pipeline stages and the vendor and seats deal properties). Use only on a test portal you own.
"""
import argparse
import calendar
import json
import os
import random
import sys
import urllib.error
import urllib.request

API = "https://api.hubapi.com"
TAG = "SEED TEST DATA (dealbrew). Fictional; safe to delete."

AIRPORTS = [
    ("SEA", "Seatac", "United States"), ("NRT", "Narita", "Japan"),
    ("ATL", "Hartsfield-Jackson", "United States"), ("LAX", "Los Angeles", "United States"),
    ("ORD", "O'Hare", "United States"), ("DFW", "Dallas Fort Worth", "United States"),
    ("DEN", "Denver", "United States"), ("JFK", "Kennedy", "United States"),
    ("SFO", "San Francisco", "United States"), ("BOS", "Logan", "United States"),
    ("MIA", "Miami", "United States"), ("LAS", "Harry Reid", "United States"),
    ("LHR", "Heathrow", "United Kingdom"), ("CDG", "Charles de Gaulle", "France"),
    ("DXB", "Dubai", "United Arab Emirates"), ("HND", "Haneda", "Japan"),
    ("SIN", "Changi", "Singapore"), ("ICN", "Incheon", "South Korea"),
    ("FRA", "Frankfurt", "Germany"), ("AMS", "Schiphol", "Netherlands"),
    ("YYZ", "Pearson", "Canada"), ("MAD", "Barajas", "Spain"), ("ZRH", "Zurich", "Switzerland"),
    ("SYD", "Kingsford Smith", "Australia"), ("DUB", "Dublin", "Ireland"), ("CPH", "Kastrup", "Denmark"),
]
# Universal SaaS stages shared with the Salesforce seed: (label, probability). The script matches
# stages by label and records their IDs at run time, because HubSpot generates IDs for new stages.
STAGES = [("Discovery", "0.1"), ("Qualification", "0.2"), ("Technical Validation", "0.4"),
          ("Proposal", "0.6"), ("Negotiation", "0.8"), ("Closed Won", "1.0"), ("Closed Lost", "0.0")]
# Per-deal vendor, area, summary, and close date, shared with the Salesforce seed.
PLAN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "deal_plan.json")))["deals"]
# Fictional company profile values; industry values are HubSpot's built-in industry options.
INDUSTRIES = ["AIRLINES_AVIATION", "LOGISTICS_AND_SUPPLY_CHAIN", "HOSPITALITY", "RETAIL",
              "COMPUTER_SOFTWARE", "FOOD_BEVERAGES", "LEISURE_TRAVEL_TOURISM"]
EMPLOYEES = [450, 1200, 8000, 2500, 600, 15000, 300, 950, 4200, 700]
DEAL_TO_COMPANY = 5  # HUBSPOT_DEFINED primary deal-to-company association
VENDOR_PROPERTY = {"name": "vendor", "label": "Vendor", "type": "enumeration",
                   "fieldType": "select", "groupName": "dealinformation",
                   "description": "Seed test data: which vendor the deal is for. Blank means unknown.",
                   "options": [{"label": v, "value": v, "displayOrder": n}
                               for n, v in enumerate(["GitHub", "AWS", "Microsoft"])]}
SEATS_PROPERTY = {"name": "seats", "label": "Seats", "type": "number", "fieldType": "number",
                  "groupName": "dealinformation",
                  "description": "Seed test data: seats the services engagement will influence."}


def build():
    rng = random.Random(2027)
    companies, deals, contacts = [], [], []
    for i, (code, name, country) in enumerate(AIRPORTS):
        company = f"{code} - {name}"
        plan = PLAN[i]
        stage = plan.get("stage") or STAGES[i % len(STAGES)][0]
        area, close = plan["area"], plan["close_date"]
        month = calendar.month_name[int(close[5:7])]
        companies.append({"name": company, "domain": f"{code.lower()}-airport.example",
                          "address": f"{100 + i * 10} Example Street", "city": name,
                          "country": country, "industry": INDUSTRIES[i % len(INDUSTRIES)],
                          "numberofemployees": str(EMPLOYEES[i % len(EMPLOYEES)]),
                          "description": TAG})
        deals.append({"dealname": f"{company} - Services - {close[:4]} {month} - {area}",
                      "pipeline": "default", "stage_label": stage, "closedate": close,
                      "amount": str(rng.randrange(20000, 700001, 5000)), "vendor": plan["vendor"],
                      "seats": str(plan["seats"]), "description": f"{TAG} {plan['summary']}"})
        person = plan["contact"]
        contacts.append({"firstname": person["first"], "lastname": person["last"],
                         "jobtitle": person["title"],
                         "email": f"{person['first']}.{person['last']}@{code.lower()}-airport.example.com".lower()})
    return companies, deals, contacts


def ensure_stages(token):
    """Return {label: stage_id}, creating missing stages and removing the others.

    Changing stages needs the crm.schemas.deals.write scope. Without it, create the stages
    by hand (Settings > Objects > Deals > Pipelines) and rerun; matching is by label.
    """
    base = "/crm/v3/pipelines/deals/default"
    current = {s["label"].lower(): s for s in call("GET", base, token)["stages"]}
    wanted = {label.lower() for label, _ in STAGES}
    try:
        for order, (label, prob) in enumerate(STAGES):
            meta = {"probability": prob, "isClosed": str(label.startswith("Closed")).lower()}
            body = {"label": label, "displayOrder": order, "metadata": meta}
            stage = current.get(label.lower())
            if stage is None:
                current[label.lower()] = call("POST", base + "/stages", token, body)
            elif (stage["label"], stage["displayOrder"]) != (label, order) or \
                    float(stage["metadata"].get("probability", -1)) != float(prob):
                current[label.lower()] = call("PATCH", f"{base}/stages/{stage['id']}", token, body)
        for key, stage in list(current.items()):
            if key not in wanted:
                call("DELETE", f"{base}/stages/{stage['id']}", token)
                del current[key]
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            missing = [label for label, _ in STAGES if label.lower() not in current]
            sys.exit("Editing pipeline stages needs the crm.schemas.deals.write scope. Add it to the "
                     f"service key, or create these stages in the HubSpot UI and rerun: {missing}")
        raise
    return {label: current[label.lower()]["id"] for label, _ in STAGES}


def call(method, path, token, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read() or b"{}")


def ensure_property(token, prop):
    """Create a deal property if missing. Needs crm.schemas.deals.write."""
    try:
        call("GET", f"/crm/v3/properties/deals/{prop['name']}", token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        call("POST", "/crm/v3/properties/deals", token, prop)


def ensure_vendor_property(token):
    """Create the vendor deal property if missing and drop the retired route_to_market one.

    Needs crm.schemas.deals.write.
    """
    try:
        call("GET", "/crm/v3/properties/deals/vendor", token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        call("POST", "/crm/v3/properties/deals", token, VENDOR_PROPERTY)
    try:
        call("DELETE", "/crm/v3/properties/deals/route_to_market", token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise


def existing(token, obj, prop, values):
    """Map value -> id for records that already exist, so reruns create no duplicates."""
    body = {"filterGroups": [{"filters": [{"propertyName": prop, "operator": "IN", "values": values}]}],
            "properties": [prop], "limit": 100}
    found = call("POST", f"/crm/v3/objects/{obj}/search", token, body)["results"]
    return {r["properties"][prop]: r["id"] for r in found}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="Create records (default: dry run)")
    parser.add_argument("--portal-id", help="Abort unless the token belongs to this portal ID")
    args = parser.parse_args()
    companies, deals, contacts = build()
    if not args.apply:
        for d in deals:
            print(f"{d['stage_label']:<21} {d['vendor'] or '-':<10} {d['closedate']} "
                  f"{d['amount']:>7} {d['seats']:>5}  {d['dealname']}")
        print("Dry run. Re-run with --apply to create these in your test portal.")
        return
    token = os.environ.get("HUBSPOT_ACCESS_TOKEN") or sys.exit("HUBSPOT_ACCESS_TOKEN is not set.")
    portal = call("GET", "/account-info/v3/details", token).get("portalId")
    print(f"Target portal: {portal}")
    if args.portal_id and str(portal) != args.portal_id:
        sys.exit(f"Portal {portal} does not match --portal-id {args.portal_id}; nothing written.")
    stage_ids = ensure_stages(token)
    for d in deals:
        d["dealstage"] = stage_ids[d.pop("stage_label")]
    # Match companies by domain, so a company renamed locally (for example for a demo) is updated, not duplicated.
    by_domain = existing(token, "companies", "domain", [c["domain"] for c in companies])
    company_ids = {c["name"]: by_domain[c["domain"]] for c in companies if c["domain"] in by_domain}
    new = [c for c in companies if c["name"] not in company_ids]
    if new:
        for r in call("POST", "/crm/v3/objects/companies/batch/create", token,
                      {"inputs": [{"properties": c} for c in new]})["results"]:
            company_ids[r["properties"]["name"]] = r["id"]
    old = [{"id": company_ids[c["name"]], "properties": c} for c in companies if c not in new]
    if old:
        call("POST", "/crm/v3/objects/companies/batch/update", token, {"inputs": old})
    ensure_vendor_property(token)
    ensure_property(token, SEATS_PROPERTY)
    # Match deals by their "{company} - Services - " prefix so renamed deals are updated, not duplicated.
    listed = call("GET", "/crm/v3/objects/deals?limit=100&properties=dealname", token)["results"]
    deal_ids = {}
    for c in companies:
        for r in listed:
            if (r["properties"].get("dealname") or "").startswith(c["name"] + " - Services - "):
                deal_ids[c["name"]] = r["id"]
    updates = [{"id": deal_ids[c["name"]], "properties": d}
               for c, d in zip(companies, deals) if c["name"] in deal_ids]
    if updates:
        call("POST", "/crm/v3/objects/deals/batch/update", token, {"inputs": updates})
    inputs = [{"properties": d, "associations": [{
        "to": {"id": company_ids[c["name"]]},
        "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": DEAL_TO_COMPANY}]}]}
        for c, d in zip(companies, deals) if c["name"] not in deal_ids]
    made = call("POST", "/crm/v3/objects/deals/batch/create", token,
                {"inputs": inputs})["results"] if inputs else []
    for r in made:
        name = r["properties"]["dealname"].split(" - Services - ")[0]
        deal_ids[name] = r["id"]
    # Contacts need crm.objects.contacts.write; matched by email so reruns create no duplicates.
    try:
        contact_ids = existing(token, "contacts", "email", [p["email"] for p in contacts])
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            sys.exit("Companies and deals are seeded, but contacts need the crm.objects.contacts.read and "
                     "crm.objects.contacts.write scopes. Add them to the service key and rerun.")
        raise
    new_contacts = [p for p in contacts if p["email"] not in contact_ids]
    if new_contacts:
        for r in call("POST", "/crm/v3/objects/contacts/batch/create", token,
                      {"inputs": [{"properties": p} for p in new_contacts]})["results"]:
            contact_ids[r["properties"]["email"]] = r["id"]
    for c, p in zip(companies, contacts):
        # The default association endpoint is idempotent.
        call("PUT", f"/crm/v4/objects/deals/{deal_ids[c['name']]}/associations/default/contacts/"
             f"{contact_ids[p['email']]}", token)
    print(f"Companies: {len(new)} created, {len(old)} updated in place. "
          f"Deals: {len(made)} created, {len(updates)} updated in place. "
          f"Contacts: {len(new_contacts)} created, {len(contacts) - len(new_contacts)} already existed.")
    print("Stage IDs for milestone.values:", json.dumps(stage_ids))

if __name__ == "__main__":
    main()
