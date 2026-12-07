import csv
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
EXAMPLES = os.path.join(SKILL, "examples")
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import clean_csv  # noqa: E402
import extract_deals as ed  # noqa: E402
import setup_check  # noqa: E402


def load(name):
    return ed.load_config(os.path.join(EXAMPLES, name))


def clean_messy():
    with open(os.path.join(EXAMPLES, "messy_crm_export.csv"), newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    return clean_csv.clean(rows[1:], rows[0], "Opportunity ID")


class RecordLinkTests(unittest.TestCase):
    def test_salesforce_links(self):
        for link in ("https://x.lightning.force.com/lightning/r/Opportunity/006000000000001AAA/view",
                     "https://x.my.salesforce.com/006000000000001"):
            source, rec, _ = ed.parse_record_link(link)
            self.assertEqual(source, "salesforce")
            self.assertTrue(rec.startswith("006"))

    def test_hubspot_links(self):
        for link in ("https://app.hubspot.com/contacts/1234/record/0-3/987",
                     "https://app-na2.hubspot.com/contacts/1234/deal/987/"):
            self.assertEqual(ed.parse_record_link(link), ("hubspot", "987", "1234"))

    def test_rejects_non_deal_links(self):
        for link in ("https://app.hubspot.com/contacts/1234/record/0-2/987",
                     "https://x.lightning.force.com/lightning/r/Account/001000000000001AAA/view",
                     "deal reg this"):
            with self.assertRaises(ValueError):
                ed.parse_record_link(link)

    def test_record_mode_queries_one_record(self):
        sf = load("config.salesforce.json")
        sf["_record_id"] = "006000000000001AAA"
        self.assertIn("WHERE Id = '006000000000001AAA'", ed.build_soql(sf))
        hs = load("config.hubspot.json")
        hs["_record_id"] = "987"
        self.assertEqual(ed.build_hubspot_filters(hs),
                         [{"propertyName": "hs_object_id", "operator": "EQ", "value": "987"}])


class ParsingTests(unittest.TestCase):
    def test_amounts(self):
        for raw, want in (("$45,000", 45000), ("USD 45,000.00", 45000), ("45k", 45000), ("1.2M", 1200000)):
            self.assertEqual(float(ed._normalize_amount(raw)), want, raw)
        self.assertEqual(ed._normalize_amount("TBD"), "TBD")

    def test_dates(self):
        for raw in ("2027-03-31", "03/31/2027", "Mar 31, 2027"):
            self.assertEqual(ed._normalize_date(raw), "2027-03-31", raw)


class MessyCsvTests(unittest.TestCase):
    def test_clean_report(self):
        _, out, report = clean_messy()
        self.assertEqual((report["rows_in"], report["blank_rows"], report["exact_duplicates"], report["rows_out"]),
                         (10, 1, 1, 7))
        self.assertEqual(len(report["duplicate_ids"]), 1)
        self.assertEqual(len(report["generated_ids"]), 1)
        self.assertTrue(all(r["Contact Email"] == r["Contact Email"].lower() for r in out))

    def test_end_to_end_with_example_config(self):
        header, out, _ = clean_messy()
        cfg = load("config.csv.json")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "clean.csv")
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=header)
                writer.writeheader()
                writer.writerows(out)
            cfg["ledger_path"] = os.path.join(tmp, "ledger.json")
            result = ed.run(cfg, "csv", csv_path=path)
        flags = {d["source_id"]: d["github_flag"] for d in result["ready"]}
        self.assertEqual(flags, {"OPP-2001": "register", "OPP-2002": "review"})
        self.assertEqual(len(result["skipped"]), 3)
        first = next(d for d in result["ready"] if d["source_id"] == "OPP-2001")
        self.assertEqual((first["amount"], first["close_date"]), (145000.0, "2027-03-31"))
        self.assertNotIn("/", first["customer_domain"])


class ExampleConfigTests(unittest.TestCase):
    def test_examples_load_and_report_status(self):
        for name, source in (("config.csv.json", "csv"), ("config.hubspot.json", "hubspot"),
                             ("config.salesforce.json", "salesforce")):
            cfg = load(name)
            self.assertEqual(cfg["source"], source)
            ed.require_milestone(cfg)
            status = setup_check.status(cfg, env={})
            done = {s["step"]: s["done"] for s in status["steps"]}
            self.assertTrue(done["crm_fields"], name)
            self.assertTrue(done["unifyr_form"], name)
            self.assertEqual(done["connection"], source == "csv", name)
            self.assertEqual(status["complete"], source == "csv", name)


if __name__ == "__main__":
    unittest.main()
