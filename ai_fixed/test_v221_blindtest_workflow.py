"""Unit tests for WRITSEAL Literary Blindtest v2 dual-blind packet dispatch & CSV adjudication workflow."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from benchmarks import literary_blindtest_v2 as lbv2


REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"


class TestV221BlindtestWorkflow(unittest.TestCase):
    def test_01_dispatch_packets_independently_shuffled_and_zero_leakage(self) -> None:
        man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            pa, pb = lbv2.dispatch_dual_blind_packets(man, out_dir, repo_root=REPO_ROOT, seed=42)
            self.assertTrue(pa.is_file() and pb.is_file())
            self.assertTrue((out_dir / "annotator_a_sheet.csv").is_file())
            self.assertTrue((out_dir / "annotator_b_sheet.csv").is_file())
            self.assertTrue((out_dir / "arbitrator_c_template.csv").is_file())
            self.assertTrue((out_dir / f"collection_slots_remaining_{man['pending_collection_slots']}.csv").is_file())
            self.assertTrue((out_dir / "BLIND_ANNOTATION_SOP.md").is_file())

            rows_a = [json.loads(x) for x in pa.read_text(encoding="utf-8").splitlines() if x.strip()]
            rows_b = [json.loads(x) for x in pb.read_text(encoding="utf-8").splitlines() if x.strip()]
            self.assertEqual(len(rows_a), man["populated_cases"])
            self.assertEqual(len(rows_b), man["populated_cases"])
            self.assertNotEqual([r["case_id"] for r in rows_a], [r["case_id"] for r in rows_b])

            forbidden_keys = {"origin", "source_ref", "category", "author_id", "work_id"}
            for r in rows_a[:10]:
                self.assertEqual(len(forbidden_keys & set(r.keys())), 0)
                self.assertTrue(len(r["text"]) > 20)
                self.assertEqual(lbv2.norm_cjk_sha256(r["text"]), r["text_sha256"])

    def test_02_csv_adjudication_and_disagreement_export(self) -> None:
        man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            csv_a = out_dir / "a.csv"
            csv_b = out_dir / "b.csv"
            csv_c = out_dir / "c.csv"
            dis_csv = out_dir / "disagreements.csv"
            lbv2._write_csv_rows(csv_a, ["case_id", "label", "notes"], [
                {"case_id": "lbv2_001", "label": "human", "notes": "质感自然"},
                {"case_id": "lbv2_002", "label": "ai", "notes": "总结腔明显"},
                {"case_id": "lbv2_003", "label": "human", "notes": "白描克制"},
            ])
            lbv2._write_csv_rows(csv_b, ["case_id", "label", "notes"], [
                {"case_id": "lbv2_001", "label": "human", "notes": "人类叙事"},
                {"case_id": "lbv2_002", "label": "human", "notes": "不确定偏向人类"},
                {"case_id": "lbv2_003", "label": "human", "notes": "人类对话"},
            ])
            la, na = lbv2.load_annotation_file(csv_a)
            lb, nb = lbv2.load_annotation_file(csv_b)
            res1 = lbv2.adjudicate_annotations(la, lb)
            self.assertEqual(res1["pending_arbitration_ids"], ["lbv2_002"])
            lbv2.export_arbitration_disagreements(man, res1["pending_arbitration_ids"], la, na, lb, nb, dis_csv, REPO_ROOT)
            with dis_csv.open("r", encoding="utf-8-sig", newline="") as fh:
                dis_rows = list(csv.DictReader(fh))
            self.assertEqual(len(dis_rows), 1)
            self.assertEqual(dis_rows[0]["case_id"], "lbv2_002")
            self.assertTrue(len(dis_rows[0]["text"]) > 20)

            # Resolve disagreement via Arbitrator C
            lbv2._write_csv_rows(csv_c, ["case_id", "final_label", "arbitration_notes"], [
                {"case_id": "lbv2_002", "final_label": "ai", "arbitration_notes": "三段式升华收束"},
            ])
            lc, _ = lbv2.load_annotation_file(csv_c)
            res2 = lbv2.adjudicate_annotations(la, lb, lc)
            self.assertEqual(res2["pending_arbitration_count"], 0)
            self.assertEqual(res2["resolved_labels"]["lbv2_002"], "ai")


if __name__ == "__main__":
    unittest.main()
