import json
import tempfile
import unittest
from pathlib import Path

from bountyseeker.cli import main
from bountyseeker.core import (Program, Store, filter_programs, ranked,
                               scope_checklist, score_program,
                               shortlist_markdown, slugify)


def sample():
    return [
        Program(name="Wide Paid", platform="HackerOne", program_type="paid",
                scope_type="wildcard", safe_harbor="yes", response_days=3,
                min_payout_usd=50),
        Program(name="Practice VDP", platform="self-hosted", program_type="vdp",
                scope_type="web", safe_harbor="yes", response_days=5,
                policy_read=True, status="policy-read"),
        Program(name="Slow Mobile", platform="Bugcrowd", program_type="paid",
                scope_type="mobile", safe_harbor="unknown", response_days=30,
                min_payout_usd=100),
    ]


class TestScoring(unittest.TestCase):
    def test_wide_paid_score(self):
        score, fired = score_program(sample()[0])
        self.assertEqual(score, 75)
        self.assertEqual(fired, ["BS-001", "BS-002", "BS-003", "BS-004"])

    def test_vdp_practice_score(self):
        score, fired = score_program(sample()[1])
        self.assertEqual(score, 60)
        self.assertIn("BS-005", fired)
        self.assertIn("BS-006", fired)

    def test_ranked_order(self):
        names = [p.name for p in ranked(sample())]
        self.assertEqual(names, ["Wide Paid", "Practice VDP", "Slow Mobile"])

    def test_slugify(self):
        self.assertEqual(slugify("Acme Corp. VDP!"), "acme-corp-vdp")


class TestStore(unittest.TestCase):
    def test_add_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "db.json"
            store = Store(path)
            store.add(sample()[0])
            store.save()
            again = Store(path)
            self.assertEqual(len(again.programs), 1)
            self.assertEqual(again.programs[0].id, "wide-paid")

    def test_duplicate_id_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "db.json")
            store.add(sample()[0])
            with self.assertRaises(ValueError):
                store.add(sample()[0])

    def test_import_json_and_csv_dedupes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "in.json").write_text(json.dumps({"programs": [
                {"name": "Imported One", "program_type": "paid",
                 "scope_type": "wildcard", "safe_harbor": "yes"}]}))
            (d / "in.csv").write_text(
                "name,platform,program_type,scope_type,safe_harbor,response_days,"
                "min_payout_usd,status,policy_read\n"
                "Imported Two,HackerOne,paid,web,yes,2,$50,watching,yes\n")
            store = Store(d / "db.json")
            self.assertEqual(store.import_file(d / "in.json"), 1)
            self.assertEqual(store.import_file(d / "in.json"), 0)  # dedupe
            self.assertEqual(store.import_file(d / "in.csv"), 1)
            two = store.get("imported-two")
            self.assertEqual(two.min_payout_usd, 50.0)
            self.assertTrue(two.policy_read)

    def test_invalid_values_rejected(self):
        with self.assertRaises(ValueError):
            Program(name="X", program_type="free-money")
        with self.assertRaises(ValueError):
            Program(name="X", status="hacking")


class TestFiltersAndReports(unittest.TestCase):
    def test_filters(self):
        rows = filter_programs(sample(), program_type="paid", safe_harbor="yes")
        self.assertEqual([p.name for p in rows], ["Wide Paid"])
        rows = filter_programs(sample(), max_response_days=7)
        self.assertEqual(len(rows), 2)
        rows = filter_programs(sample(), query="bugcrowd")
        self.assertEqual([p.name for p in rows], ["Slow Mobile"])
        rows = filter_programs(sample(), min_payout=75)
        self.assertEqual([p.name for p in rows], ["Slow Mobile"])

    def test_shortlist_and_checklist(self):
        md = shortlist_markdown(sample(), limit=2)
        self.assertIn("Wide Paid", md)
        self.assertIn("Authorized use only", md)
        self.assertNotIn("Slow Mobile", md)
        check = scope_checklist(sample()[0])
        self.assertIn("do not test", check)


class TestCli(unittest.TestCase):
    def test_cli_flow(self):
        with tempfile.TemporaryDirectory() as d:
            db = str(Path(d) / "db.json")
            self.assertEqual(main(["--db", db, "add", "--name", "CLI Program",
                                   "--type", "paid", "--scope", "wildcard",
                                   "--safe-harbor", "yes", "--min-payout", "50"]), 0)
            self.assertEqual(main(["--db", db, "rank"]), 0)
            self.assertEqual(main(["--db", db, "update", "cli-program",
                                   "--policy-read"]), 0)
            store = Store(db)
            self.assertEqual(store.get("cli-program").status, "policy-read")
            out = str(Path(d) / "shortlist.md")
            self.assertEqual(main(["--db", db, "export", "--out", out]), 0)
            self.assertIn("CLI Program", Path(out).read_text())
            self.assertEqual(main(["--db", db, "checklist", "cli-program"]), 0)
            self.assertEqual(main(["--db", db, "checklist", "missing"]), 1)


if __name__ == "__main__":
    unittest.main()
