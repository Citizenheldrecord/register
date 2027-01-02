import copy, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import earlier_evidence as e


class EarlierEvidenceTests(unittest.TestCase):
    def test_current_notes_and_pages(self):
        notes = e.collect(ROOT, "2027-01-01")
        self.assertIn("C1/O1", notes)
        self.assertIn("25 June 2024", notes["C1/O1"]["note"])
        self.assertIn("C1-C20261025", notes["C1/O1"]["note"])
        self.assertIn("CORRIDOR-FIN-2027", notes["C1/O1"]["note"])
        for page in e.PAGES:
            with self.subTest(page=page):
                old = (ROOT / page).read_text(encoding="utf-8")
                new = e.apply(page, old, notes)
                self.assertEqual(e.apply(page, new, notes), new)

    def test_corrected_pass_removes_note(self):
        original = e.read
        def changed(path):
            rows = copy.deepcopy(original(path))
            if Path(path).name == "entries.csv":
                for r in rows:
                    if r["id"] == "C1/O1-SCORED-20270101":
                        r["status"] = "SCORED 1 Jan 2027: FAILED"
            return rows
        e.read = changed
        try:
            self.assertNotIn("C1/O1", e.collect(ROOT, "2027-01-01"))
        finally:
            e.read = original

    def test_missing_evidence_stops_build(self):
        original = e.read
        def changed(path):
            rows = copy.deepcopy(original(path))
            if Path(path).name == "entries.csv":
                for r in rows:
                    if r["id"] == "C1/O1-SCORED-20270101":
                        r["measure"] = "PASS: different evidence"
            return rows
        e.read = changed
        try:
            with self.assertRaises(e.rc.Fail):
                e.collect(ROOT, "2027-01-01")
        finally:
            e.read = original


if __name__ == "__main__":
    unittest.main()
