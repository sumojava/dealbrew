import io
import json
import os
import sys
import tempfile
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import extract_deals as ed  # noqa: E402
import ledger  # noqa: E402


def load_example():
    with open(os.path.join(SKILL, "config.example.json"), encoding="utf-8") as fh:
        return json.load(fh)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """Returns queued JSON payloads and records each request."""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.requests = []

    def __call__(self, req):
        body = json.loads(req.data.decode()) if req.data else None
        self.requests.append((req.get_method(), req.full_url, body))
        return FakeResponse(json.dumps(self.payloads.pop(0)).encode())


class CsvTests(unittest.TestCase):
    def test_milestone_filter_validation_and_ledger(self):
        cfg = load_example()
        csv_path = os.path.join(SKILL, "deals.example.csv")
        with tempfile.TemporaryDirectory() as tmp:
            cfg["ledger_path"] = os.path.join(tmp, "ledger.json")
            result = ed.run(cfg, "csv", csv_path)
            # D-1002 is at Discovery, so it is filtered out by the milestone.
            self.assertEqual([(d["source_id"], d["github_flag"]) for d in result["ready"]],
                             [("D-1001", "register"), ("D-1004", "review")])
            self.assertEqual(result["ready"][0]["amount"], 45000)
            self.assertEqual(result["ready"][0]["deal_type"], "Services")
            reasons = {d["source_id"]: d["skip_reason"] for d in result["skipped"]}
            self.assertIn("missing amount", reasons["D-1003"])
            self.assertIn("vendor is Microsoft", reasons["D-1005"])
            self.assertIn("no GitHub terms", reasons["D-1006"])

            ledger.record(cfg["ledger_path"], "csv:D-1001", "submitted", "REF-1")
            again = ed.run(cfg, "csv", csv_path)
            self.assertEqual([d["source_id"] for d in again["ready"]], ["D-1004"])
            self.assertIn("already registered (submitted)", again["skipped"][0]["skip_reason"])

    def test_unset_milestone_stops_unless_all_stages(self):
        cfg = load_example()
        csv_path = os.path.join(SKILL, "deals.example.csv")
        with tempfile.TemporaryDirectory() as tmp:
            cfg["ledger_path"] = os.path.join(tmp, "ledger.json")
            for milestone in (None, {}, {"field": "stage", "values": []}):
                cfg["milestone"] = milestone
                with self.assertRaises(ed.MilestoneNotSet):
                    ed.run(cfg, "csv", csv_path)
            result = ed.run(cfg, "csv", csv_path, all_stages=True)
            self.assertIn("D-1002", [d["source_id"] for d in result["ready"] + result["skipped"]])

    def test_github_classification(self):
        def flag(vendor="", name="", description="", products="", **rules):
            cfg = {"github_filter": rules} if rules else {}
            deal = {"vendor": vendor, "deal_name": name, "description": description, "products": products}
            return ed.classify(deal, cfg)[0]

        self.assertEqual(flag("GitHub", "Anything"), "register")
        self.assertEqual(flag("github"), "register")
        self.assertEqual(flag("AWS", "GitHub Actions on EKS"), "skip")  # vendor decides
        self.assertEqual(flag("Microsoft", "Azure DevOps to GitHub migration"), "skip")
        self.assertEqual(flag("", "Azure DevOps to GitHub migration"), "review")
        self.assertEqual(flag("", "Code security", "GHAS rollout"), "review")
        self.assertEqual(flag("", "Microsoft 365 Copilot rollout"), "skip")
        self.assertEqual(flag("", "Copilot pilot", "CI/CD Actions workflows"), "skip")
        self.assertEqual(flag("", "GitHubber offsite"), "skip")
        self.assertEqual(flag("", "Security uplift", products="Advanced Security"), "review")
        self.assertEqual(flag("", "Tenant setup", "Enterprise Cloud onboarding"), "review")
        self.assertEqual(flag("", "CI/CD", products="GitHub Actions; GitHub Copilot"), "review")
        self.assertEqual(flag("", "Pilot", products="Copilot; Actions"), "skip")
        self.assertIn("GitHub Copilot", ed.classify({"products": "GitHub Copilot seats"}, {})[1])
        self.assertEqual(flag("AWS", enabled=False), "register")

    def test_domain_inferred_from_email(self):
        deal = ed.normalize({"e": "a@Foo.Example.com"}, {"customer_contact_email": "e"}, "csv", "id", {})
        self.assertEqual(deal["customer_domain"], "foo.example.com")


class HubSpotTests(unittest.TestCase):
    def test_pagination_milestone_and_company(self):
        cfg = load_example()
        cfg["milestone"] = {"field": "dealstage", "values": ["123456"]}
        cfg["github_filter"] = {"enabled": False}  # vendor rules are tested separately
        cfg["ledger_path"] = None
        opener = FakeOpener([
            {"results": [{"id": "1", "properties": {"dealname": "A", "amount": "100", "closedate": "2027-01-31T00:00:00Z"}}],
             "paging": {"next": {"after": "1"}}},
            {"results": [{"id": "2", "properties": {"dealname": "B", "amount": "200", "closedate": "2027-02-28T00:00:00Z"}}]},
            {"results": [{"from": {"id": "1"}, "to": [{"toObjectId": 901}]},
                         {"from": {"id": "2"}, "to": [{"toObjectId": 902}]}]},
            {"results": [{"id": "901", "properties": {"name": "Acme", "domain": "acme.example"}},
                         {"id": "902", "properties": {"name": "Globex", "domain": "globex.example"}}]},
            {"results": [{"from": {"id": "1"}, "to": [{"toObjectId": 701}]}]},
            {"results": [{"id": "701", "properties": {"firstname": "Pat", "lastname": "Lee",
                                                      "email": "pat@acme.example.com", "jobtitle": "CTO"}}]},
        ])
        os.environ["HUBSPOT_ACCESS_TOKEN"] = "test-token"
        try:
            result = ed.run(cfg, "hubspot", opener=opener)
        finally:
            del os.environ["HUBSPOT_ACCESS_TOKEN"]
        first = opener.requests[0]
        self.assertTrue(first[1].endswith("/crm/objects/2026-09/deals/search"))
        self.assertEqual(first[2]["filterGroups"][0]["filters"][0],
                         {"propertyName": "dealstage", "operator": "IN", "values": ["123456"]})
        self.assertNotIn("company.name", first[2]["properties"])
        self.assertEqual(opener.requests[1][2]["after"], "1")
        self.assertTrue(opener.requests[2][1].endswith("/crm/associations/2026-09/deals/companies/batch/read"))
        self.assertEqual([(d["deal_name"], d["customer_company"], d["close_date"]) for d in result["ready"]],
                         [("A", "Acme", "2027-01-31"), ("B", "Globex", "2027-02-28")])
        self.assertTrue(opener.requests[4][1].endswith("/crm/associations/2026-09/deals/contacts/batch/read"))
        self.assertEqual(opener.requests[5][2]["properties"], ["email", "firstname", "jobtitle", "lastname"])
        a, b = result["ready"]
        self.assertEqual((a["customer_contact_first_name"], a["customer_contact_title"]), ("Pat", "CTO"))
        self.assertEqual(b["customer_contact_email"], "")


class SalesforceTests(unittest.TestCase):
    def test_soql_escaping(self):
        cfg = load_example()
        cfg["milestone"] = {"field": "StageName", "values": ["Closed Won", "O'Brien"]}
        cfg["salesforce"]["extra_where"] = "Type = 'New Business'"
        soql = ed.build_soql(cfg)
        self.assertIn("FROM Opportunity WHERE StageName IN ('Closed Won', 'O\\'Brien')", soql)
        self.assertTrue(soql.endswith("AND (Type = 'New Business')"))
        self.assertIn("Account.Name", soql)
        self.assertIn("(SELECT Contact.Email, Contact.FirstName, Contact.LastName, Contact.Title "
                      "FROM OpportunityContactRoles ORDER BY IsPrimary DESC, CreatedDate LIMIT 1)", soql)
        self.assertNotIn("PrimaryContact.", soql)

    def test_pagination_and_flatten(self):
        cfg = load_example()
        cfg["milestone"] = {"field": "StageName", "values": ["Closed Won"]}
        cfg["github_filter"] = {"enabled": False}
        cfg["ledger_path"] = None
        rec = {"attributes": {"type": "Opportunity"}, "Id": "006A", "Name": "Deal A", "Amount": 5000.0,
               "CloseDate": "2027-03-01", "Account": {"attributes": {}, "Name": "Initech", "Website": "https://www.initech.example/about"},
               "OpportunityContactRoles": {"totalSize": 1, "done": True, "records": [
                   {"attributes": {}, "Contact": {"attributes": {}, "FirstName": "Pat", "Title": "CTO"}}]}}
        opener = FakeOpener([
            {"done": False, "nextRecordsUrl": "/services/data/v60.0/query/01g-2000", "records": [rec]},
            {"done": True, "records": [dict(rec, Id="006B", Name="Deal B")]},
        ])
        os.environ.update({"SF_ACCESS_TOKEN": "t", "SF_INSTANCE_URL": "https://example.my.salesforce.com"})
        try:
            result = ed.run(cfg, "salesforce", opener=opener)
        finally:
            for key in ("SF_ACCESS_TOKEN", "SF_INSTANCE_URL"):
                del os.environ[key]
        self.assertIn("StageName IN ('Closed Won')", urllib.parse.unquote(opener.requests[0][1]))
        self.assertEqual(opener.requests[1][1], "https://example.my.salesforce.com/services/data/v60.0/query/01g-2000")
        self.assertEqual([(d["source_id"], d["customer_company"], d["amount"]) for d in result["ready"]],
                         [("006A", "Initech", 5000), ("006B", "Initech", 5000)])
        self.assertEqual(result["ready"][0]["customer_domain"], "initech.example")
        self.assertEqual((result["ready"][0]["customer_contact_first_name"],
                          result["ready"][0]["customer_contact_title"]), ("Pat", "CTO"))


class CliErrorTests(unittest.TestCase):
    def test_auth_failure_exits_with_clear_message(self):
        import urllib.error
        from unittest import mock

        err = urllib.error.HTTPError("https://api.example", 401, "Unauthorized", {}, io.BytesIO(b'{"message":"expired"}'))
        with mock.patch.object(ed, "load_config", return_value={"source": "hubspot"}), \
                mock.patch.object(ed, "run", side_effect=err):
            with self.assertRaises(SystemExit) as ctx:
                ed.main(["--config", "unused.json"])
        self.assertIn("CRM API error 401", str(ctx.exception.code))
        self.assertIn("token", str(ctx.exception.code))


if __name__ == "__main__":
    unittest.main()
