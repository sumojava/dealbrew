import copy
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import extract_deals as ed  # noqa: E402
import form_map as fm  # noqa: E402

# A made-up form used only to exercise the tool. It is not the real Unifyr form.
FAKE_FORM = [
    {"label": "Customer Name", "required": True, "control": "text"},
    {"label": "Expected Close", "required": True, "control": "date"},
    {"label": "Deal Size", "required": True, "control": "number"},
    {"label": "Region", "required": True, "control": "select", "options": ["NA", "EMEA", "APAC"]},
    {"label": "Program", "required": True, "control": "select", "options": ["Services", "Resale"]},
    {"label": "Notes", "required": False, "control": "textarea"},
]


def load_example():
    with open(os.path.join(SKILL, "config.example.json"), encoding="utf-8") as fh:
        return json.load(fh)


def uncaptured():
    cfg = load_example()
    cfg["portal"]["form"] = {"captured": False, "captured_on": "", "fields": []}
    return cfg


def services_deal(**kw):
    deal = {"source_id": "X1", "deal_name": "Contoso Beans - GHAS rollout", "customer_company": "Contoso Beans",
            "customer_contact_email": "Pat.Lee@Contoso-Beans.example.com", "customer_contact_title": "CISO",
            "customer_contact_first_name": "Pat", "customer_contact_last_name": "Lee", "amount": 120000,
            "currency": "USD", "close_date": "2027-01-31", "description": "Code scanning rollout and training",
            "products": "", "partner_rep_email": "alex.rivera@partner.example.com", "seats": "250"}
    deal.update(kw)
    return deal


class FormMapTests(unittest.TestCase):
    def test_template_is_not_ready_until_captured(self):
        rows, errors, _ = fm.check(uncaptured(), "csv")
        self.assertEqual(rows, [])
        self.assertIn("not been captured", errors[0])

    def test_capture_check_fill_and_diff(self):
        cfg = uncaptured()
        cfg, removed = fm.capture(cfg, FAKE_FORM, today="2026-12-04")
        self.assertEqual(removed, [])
        _, errors, _ = fm.check(cfg, "csv")
        self.assertEqual(len(errors), 5)  # five required fields with no source or default

        mapping = {
            "Customer Name": {"source": "customer_company"},
            "Expected Close": {"source": "close_date", "transform": "date:%m/%d/%Y"},
            "Deal Size": {"source": "amount", "transform": "integer"},
            "Region": {"source": "customer_country", "value_map": {"United States": "NA", "Canada": "NA"}},
            "Program": {"default": "Services"},
            "Notes": {"source": "description"},
        }
        for f in cfg["portal"]["form"]["fields"]:
            f.update(mapping[f["label"]])
        rows, errors, _ = fm.check(cfg, "csv")
        self.assertEqual(errors, [])
        self.assertEqual(rows[0]["crm_field"], "company")
        self.assertIn("| Program | yes | - | (default) | default 'Services' |", fm.render(rows))

        with tempfile.TemporaryDirectory() as tmp:
            cfg["ledger_path"] = os.path.join(tmp, "ledger.json")
            cfg["milestone"] = {}
            deals = ed.run(cfg, "csv", os.path.join(SKILL, "deals.example.csv"), all_stages=True)["ready"]
        filled = {d["source_id"]: d for d in fm.fill(cfg, deals)}
        d1001 = {v["label"]: v["value"] for v in filled["D-1001"]["fields"]}
        self.assertEqual(d1001, {"Customer Name": "Example Corp", "Expected Close": "03/31/2027",
                                 "Deal Size": "45000", "Region": "NA", "Program": "Services",
                                 "Notes": "Copilot enablement workshops"})
        self.assertEqual(filled["D-1001"]["problems"], [])

        bad = fm.fill(cfg, [{**deals[0], "customer_country": "Atlantis", "customer_company": ""}])[0]
        self.assertTrue(any("required but empty" in p for p in bad["problems"]))
        self.assertTrue(any('"Atlantis" is not an option' in p for p in bad["problems"]))

        # Re-capture keeps the mapping; a changed form is reported, not guessed.
        self.assertEqual(fm.diff(cfg, FAKE_FORM), [])
        changed = FAKE_FORM[:3] + [{"label": "Territory", "required": True, "control": "select"}] + FAKE_FORM[4:]
        self.assertEqual(sorted(fm.diff(cfg, changed)), ['added: "Territory"', 'removed: "Region"'])
        cfg, removed = fm.capture(cfg, changed)
        self.assertEqual(removed, ["Region"])
        self.assertEqual(cfg["portal"]["form"]["fields"][0]["source"], "customer_company")

    def test_value_map_must_use_captured_options(self):
        cfg, _ = fm.capture(load_example(), FAKE_FORM)
        for f in cfg["portal"]["form"]["fields"]:
            f["default"] = "x" if f["control"] != "select" else f["options"][0]
        cfg["portal"]["form"]["fields"][3]["value_map"] = {"Germany": "Europe"}
        _, errors, _ = fm.check(cfg, "csv")
        self.assertEqual(errors, ['"Region": [\'Europe\'] not among the captured options'])

    def test_extra_crm_fields_pass_through(self):
        fmap = {"customer_company": "Account.Name", "industry": "Industry__c"}
        deal = ed.normalize({"Id": "1", "Account.Name": "Acme", "Industry__c": " Retail "}, fmap,
                            "salesforce", "Id", {})
        self.assertEqual(deal["industry"], "Retail")


class ServicesFormTests(unittest.TestCase):
    """The captured partner Services form shipped in config.example.json."""

    def setUp(self):
        self.cfg = load_example()

    def values(self, deal):
        result = fm.fill(self.cfg, [deal])[0]
        return {v["label"]: v["value"] for v in result["fields"]}, result["problems"]

    def test_example_config_is_ready(self):
        rows, errors, _ = fm.check(self.cfg, "csv")
        self.assertEqual(errors, [])
        self.assertEqual(len(rows), 17 + len(self.cfg["portal"]["new_account_form"]["fields"]))

    def test_every_field_filled(self):
        v, problems = self.values(services_deal())
        self.assertEqual(problems, [])
        self.assertEqual(v["Customer Contact Email"], "pat.lee@contoso-beans.example.com")
        self.assertEqual(v["Agreement End Date"], "01/31/2028")
        self.assertEqual(v["Estimated PO Close Date"], "Jan 31, 2027")
        self.assertEqual(v["Customer Contact Title"], "Chief Information Security Officer")
        self.assertEqual(v["GitHub Product(s)"], ["GitHub Advanced Security"])
        self.assertEqual(v["GitHub Services"], ["Enablement/ Training", "Implementation (Adoption/Deploy)"])
        self.assertEqual(v["Who's Invoice Paper will this be delivered on? (Service Motion)"], "Service on Partner Paper")
        self.assertEqual(v["Did you use white-label offerings materials to support this deal?"], "No")
        self.assertEqual(v["# of Seats this services engagement will influence"], "250")

    def test_keyword_maps(self):
        v, _ = self.values(services_deal(deal_name="Microsoft 365 Copilot rollout", description=""))
        self.assertNotIn("GitHub Copilot", v["GitHub Product(s)"])
        v, _ = self.values(services_deal(deal_name="GitHub Advanced Security for Azure DevOps pilot", description=""))
        self.assertEqual(v["GitHub Product(s)"], ["GitHub Advanced Security for Azure DevOps"])
        self.assertEqual(v["GitHub Services"], ["POC/ Pilot"])

    def test_problems_block_the_deal(self):
        _, problems = self.values(services_deal(currency="EUR", customer_contact_email=""))
        self.assertTrue(any("currency is EUR" in p for p in problems))
        self.assertTrue(any("Customer Contact Email" in p for p in problems))

    def test_seats_are_optional(self):
        v, problems = self.values(services_deal(seats=""))
        self.assertEqual(v["# of Seats this services engagement will influence"], "")
        self.assertFalse(any("# of Seats" in p for p in problems))
        cfg = copy.deepcopy(self.cfg)
        cfg["field_maps"]["csv"].pop("seats", None)
        _, errors, _ = fm.check(cfg, "csv")
        self.assertFalse(any("# of Seats" in e for e in errors))

    def test_preview_lists_every_field(self):
        text = fm.render_preview(fm.fill(self.cfg, [services_deal()]))
        for f in self.cfg["portal"]["form"]["fields"]:
            self.assertIn(f["label"], text)
        self.assertIn("select the portal user whose option contains this", text)
        self.assertIn("Ready to fill.", text)

    def test_date_formats(self):
        self.assertEqual(fm.format_date("2027-04-05", "MMM d, yyyy"), "Apr 5, 2027")
        self.assertEqual(fm.format_date("2028-04-05", "MM/dd/yyyy"), "04/05/2028")
        self.assertEqual(fm.format_date("2028-04-05", "%Y/%m/%d"), "2028/04/05")

    def test_portal_constraints(self):
        _, problems = self.values(services_deal(customer_contact_title="Lead"))
        self.assertTrue(any("Customer Contact Title" in p and "5 to 100" in p for p in problems))
        v, problems = self.values(services_deal(customer_contact_title="VP Eng"))
        self.assertEqual((v["Customer Contact Title"], problems), ("VP Eng", []))
        _, problems = self.values(services_deal(deal_name="x" * 256))
        self.assertTrue(any("Deal Name" in p for p in problems))
        self.assertEqual(fm.constraint_problems("v", "120000.5", {"pattern": "^[0-9]+(\\.[0-9]{1,2})?$"}), [])
        self.assertTrue(fm.constraint_problems("v", "1,200", {"pattern": "^[0-9]+(\\.[0-9]{1,2})?$"}))

    def test_account_search_terms(self):
        self.assertEqual(fm.account_search_terms("Contoso Beans, Inc.", "https://www.contoso-beans.example/"),
                         ["Contoso Beans, Inc.", "CONTOSO BEANS, INC.", "Contoso Beans", "CONTOSO BEANS",
                          "contoso-beans.example"])
        # A variant name is rescued by the suffix-stripped UPPERCASE term, before the punctuation-free terms.
        terms = fm.account_search_terms("Fable & Pine Roasters, LLC", "")
        self.assertEqual(terms[:4], ["Fable & Pine Roasters, LLC", "FABLE & PINE ROASTERS, LLC",
                                     "Fable & Pine Roasters", "FABLE & PINE ROASTERS"])
        self.assertEqual(terms[4:], ["Fable Pine Roasters", "FABLE PINE ROASTERS", "Fable Pine"])
        self.assertEqual(fm.account_search_terms("NORTHWIND", "northwind.example"), ["NORTHWIND", "northwind.example"])
        result = fm.fill(self.cfg, [services_deal(customer_domain="contoso-beans.example")])[0]
        acct = next(v for v in result["fields"] if v["label"] == "Customer Account")
        self.assertEqual(acct["search_terms"], ["Contoso Beans", "CONTOSO BEANS", "contoso-beans.example"])

    def test_missing_account_fields_do_not_block_the_preview(self):
        deal = services_deal(customer_address="", customer_city="", customer_country="",
                             customer_industry="", customer_headcount="")
        item = fm.fill(self.cfg, [deal])[0]
        self.assertEqual(item["problems"], [])
        self.assertTrue(item["new_account"]["problems"])
        preview = fm.render_preview([item])
        self.assertIn("Ready to fill.", preview)
        self.assertNotIn("Blocked:", preview)
        self.assertIn("Needed only if a new account is requested", preview)

    def test_account_gaps_matter_only_for_new_accounts(self):
        item = fm.fill(self.cfg, [services_deal(customer_city="")])[0]
        self.assertEqual(fm.new_account_problems(item, "existing"), [])
        self.assertEqual(fm.new_account_problems(item, "pick-one"), [])
        flagged = fm.new_account_problems(item, "new account")
        self.assertTrue(any('"City"' in p for p in flagged))

    def test_new_account_values(self):
        deal = services_deal(customer_domain="contoso-beans.example", customer_address="1 Example Street",
                             customer_city="Seattle", customer_country="United States",
                             customer_industry="Technology", customer_headcount="1,250")
        acct = fm.fill(self.cfg, [deal])[0]["new_account"]
        v = {f["label"]: f["value"] for f in acct["fields"]}
        self.assertEqual(acct["problems"], [])
        self.assertEqual((v["Industry"], v["Head Count"], v["Business Website"]),
                         ("Software & Internet", "1250", "contoso-beans.example"))
        acct = fm.fill(self.cfg, [services_deal(customer_industry="Spacefaring")])[0]["new_account"]
        self.assertTrue(any("Spacefaring" in p for p in acct["problems"]))
        self.assertTrue(any("Address" in p and "required" in p for p in acct["problems"]))

    def test_portal_user_options_are_never_saved_or_diffed(self):
        captured = [{k: f.get(k) for k in fm.CAPTURED_KEYS} for f in self.cfg["portal"]["form"]["fields"]]
        captured[0]["options"] = ["Sam Example (sam@partner.example.com)"]
        self.assertEqual(fm.diff(self.cfg, captured), [])
        cfg, removed = fm.capture(self.cfg, captured)
        self.assertEqual(removed, [])
        self.assertEqual(cfg["portal"]["form"]["fields"][0]["options"], [])
        self.assertEqual(cfg["portal"]["form"]["fields"][0]["match"], "option_contains")


if __name__ == "__main__":
    unittest.main()
