#!/usr/bin/env python3
"""Unit tests for WRITSEAL 200+ blind crowdsourcing & semi-automated annotation pipeline (v2.8.0)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import annotation_pipeline, benchmark_v2, pipeline

ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = ROOT / "benchmarks" / "semantic_v2" / "starter_seed.jsonl"


def _write_sample_work(root: Path, name: str, ch_texts: list) -> Path:
    wdir = root / name
    wdir.mkdir(parents=True, exist_ok=True)
    for idx, txt in enumerate(ch_texts, 1):
        (wdir / f"ch{idx:02d}.txt").write_text(txt, encoding="utf-8")
    return wdir


class TestAnnotationPipeline(unittest.TestCase):
    def test_01_ingest_enforces_author_work_split_isolation_and_dedup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="writseal_ann_ing_") as td:
            tmp = Path(td)
            w1 = _write_sample_work(
                tmp,
                "work1",
                [
                    "老将军魏征在冬夜病逝，门生韩墨在灵堂前守灵三日，城中风雪交加，众人皆言朝局将变。" * 6,
                    "次年春，门生韩墨入朝为官，回忆起老将军魏征当年的嘱托，心中百感交集。" * 6,
                ],
            )
            tasks_file = tmp / "tasks.jsonl"
            res = annotation_pipeline.ingest_chapters(
                input_dir=str(w1),
                out_path=str(tasks_file),
                work_id="hist_alpha",
                author_id="author_a",
                genre="historical_political",
                split="dev_set",
                origin="author_contributed",
                license_name="CC-BY-4.0",
                min_chars=50,
            )
            self.assertEqual(res["ingested_cases"], 1)
            self.assertEqual(res["total_tasks"], 1)

            # Re-ingesting the same chapters into same split skips duplicate windows cleanly
            res_dup = annotation_pipeline.ingest_chapters(
                input_dir=str(w1),
                out_path=str(tasks_file),
                work_id="hist_alpha",
                author_id="author_a",
                genre="historical_political",
                split="dev_set",
                origin="author_contributed",
                license_name="CC-BY-4.0",
                min_chars=50,
            )
            self.assertEqual(res_dup["ingested_cases"], 0)
            self.assertEqual(res_dup["skipped_duplicate_windows"], 1)

            # Same author_id attempting to enter sealed_holdout MUST be rejected!
            w2 = _write_sample_work(
                tmp,
                "work2",
                [
                    "剑修楚河在断魂崖前停步，回望云海翻涌，手中长剑微鸣。" * 6,
                    "同门谢安赶到山门，两人并肩而立，商议应对北境妖潮之策。" * 6,
                ],
            )
            with self.assertRaises(ValueError):
                annotation_pipeline.ingest_chapters(
                    input_dir=str(w2),
                    out_path=str(tasks_file),
                    work_id="xianxia_beta",
                    author_id="author_a",
                    genre="xianxia",
                    split="sealed_holdout",
                    origin="author_contributed",
                    license_name="CC-BY-4.0",
                    min_chars=50,
                )

            # Synthetic origin MUST be rejected by ingest
            with self.assertRaises(ValueError):
                annotation_pipeline.ingest_chapters(
                    input_dir=str(w2),
                    out_path=str(tasks_file),
                    work_id="xianxia_beta",
                    author_id="author_b",
                    genre="xianxia",
                    split="sealed_holdout",
                    origin="starter_seed_synthetic",
                    license_name="MIT",
                    min_chars=50,
                )

    def test_02_dispatch_strips_hints_and_rejects_same_annotator(self) -> None:
        with tempfile.TemporaryDirectory(prefix="writseal_ann_dis_") as td:
            tmp = Path(td)
            w1 = _write_sample_work(
                tmp,
                "w1",
                [
                    "舰长宋凛特意瞒着导航员白露，将反应堆密钥锁在副舱的暗格中，夜色深沉。" * 5,
                    "轨道跃迁前，白露忽然说道：“我知道反应堆密钥藏在副舱。”众人皆惊。" * 5,
                ],
            )
            tasks_file = tmp / "tasks.jsonl"
            annotation_pipeline.ingest_chapters(
                input_dir=str(w1), out_path=str(tasks_file), work_id="scifi_1",
                author_id="auth_scifi", genre="scifi_cyber", split="dev_set",
                origin="cc_licensed", license_name="CC-BY-4.0", min_chars=50,
            )
            with self.assertRaises(ValueError):
                annotation_pipeline.dispatch_blind_packets(str(tasks_file), str(tmp / "pk"), "ed1", "ed1")

            out = annotation_pipeline.dispatch_blind_packets(str(tasks_file), str(tmp / "pk"), "ed_a", "ed_b")
            pa = [json.loads(l) for l in Path(out["packet_a"]).read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(len(pa), 1)
            self.assertNotIn("suggested_tags", pa[0])
            self.assertIsNone(pa[0]["positive"])
            self.assertTrue(Path(out["guide"]).is_file())

    def test_03_adjudicate_consensus_disagreement_and_third_editor_gate(self) -> None:
        with tempfile.TemporaryDirectory(prefix="writseal_ann_adj_") as td:
            tmp = Path(td)
            w1 = _write_sample_work(
                tmp,
                "w1",
                [
                    "舰长宋凛特意瞒着导航员白露，把反应堆密钥藏在副舱的暗格里。" * 5,
                    "跃迁前，白露忽然说道：“我知道反应堆密钥藏在副舱。”" * 5,
                    "沈清与顾衡在青云峰立誓结盟，二人并肩抵御妖潮，约定守望相助。" * 5,
                    "次月，沈清与顾衡在山门前并未反目，依然联手守城，众弟子安然无恙。" * 5,
                ],
            )
            tasks_file = tmp / "tasks.jsonl"
            annotation_pipeline.ingest_chapters(
                input_dir=str(w1), out_path=str(tasks_file), work_id="mix_1",
                author_id="auth_mix", genre="scifi_cyber", split="dev_set",
                origin="author_contributed", license_name="CC-BY-4.0", window_size=2, stride=2, min_chars=50,
            )
            pk = annotation_pipeline.dispatch_blind_packets(str(tasks_file), str(tmp / "pk"), "ann_a", "ann_b")
            pa_path, pb_path = Path(pk["packet_a"]), Path(pk["packet_b"])
            pa = [json.loads(l) for l in pa_path.read_text(encoding="utf-8").splitlines() if l.strip()]
            pb = [json.loads(l) for l in pb_path.read_text(encoding="utf-8").splitlines() if l.strip()]

            # Case 0: both agree (positive=True)
            for p in (pa[0], pb[0]):
                p["positive"] = True
                p["difficulty_tags"] = ["knowledge_boundary_leak"]
                p["expected_entities"] = [{"id": "宋凛", "type": "character"}, {"id": "白露", "type": "character"}]
                p["expected_advisory_types"] = ["knowledge_boundary_leak"]

            # Case 1: disagree (ann_a=False, ann_b=True)
            pa[1]["positive"] = False
            pa[1]["difficulty_tags"] = ["hard_negative_clean"]
            pa[1]["expected_entities"] = [{"id": "沈清", "type": "character"}, {"id": "顾衡", "type": "character"}]
            pa[1]["expected_advisory_types"] = []

            pb[1]["positive"] = True
            pb[1]["difficulty_tags"] = ["relationship_reversal"]
            pb[1]["expected_entities"] = [{"id": "沈清", "type": "character"}, {"id": "顾衡", "type": "character"}]
            pb[1]["expected_advisory_types"] = ["relationship_jump"]

            pa_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in pa) + "\n", encoding="utf-8")
            pb_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in pb) + "\n", encoding="utf-8")

            ds_out = tmp / "dataset.jsonl"
            dis_out = tmp / "disagreements.jsonl"
            res1 = annotation_pipeline.adjudicate_packets(
                str(tasks_file), str(pa_path), str(pb_path), str(ds_out), disagreements_out=str(dis_out)
            )
            self.assertTrue(res1["schema_ok"])
            self.assertEqual(res1["agreed_cases"], 1)
            self.assertEqual(res1["unresolved_disagreements"], 1)
            self.assertEqual(res1["human_verified_cases"], 1)

            # Third editor resolves disagreement; reusing ann_a as adjudicator MUST fail!
            dis = [json.loads(l) for l in dis_out.read_text(encoding="utf-8").splitlines() if l.strip()]
            dis[0]["adjudicator_id"] = "ann_a"
            bad_adj = tmp / "bad_adj.jsonl"
            bad_adj.write_text(json.dumps(dis[0], ensure_ascii=False) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                annotation_pipeline.adjudicate_packets(
                    str(tasks_file), str(pa_path), str(pb_path), str(ds_out), adjudications_path=str(bad_adj)
                )

            dis[0]["adjudicator_id"] = "senior_editor_c"
            dis[0]["expected_entities"] = [{"id": "沈清", "type": "character"}, {"id": "顾衡", "type": "character"}]
            dis[0]["expected_advisory_types"] = []
            dis[0]["difficulty_tags"] = ["hard_negative_clean"]
            good_adj = tmp / "good_adj.jsonl"
            good_adj.write_text(json.dumps(dis[0], ensure_ascii=False) + "\n", encoding="utf-8")
            res2 = annotation_pipeline.adjudicate_packets(
                str(tasks_file), str(pa_path), str(pb_path), str(ds_out), adjudications_path=str(good_adj)
            )
            self.assertTrue(res2["schema_ok"])
            self.assertEqual(res2["adjudicated_cases"], 1)
            self.assertEqual(res2["unresolved_disagreements"], 0)
            self.assertEqual(res2["human_verified_cases"], 2)

            # Merged dataset passes benchmark_v2.validate_dataset cleanly
            val = benchmark_v2.validate_dataset(benchmark_v2.load_dataset(str(ds_out)))
            self.assertTrue(val["schema_ok"])
            self.assertEqual(val["human_verified_real_cases"], 2)

    def test_04_progress_cli_on_starter_seed_and_crowdsourcing_docs_exist(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = pipeline.main(["annotate", "progress", "--dataset", str(SEED_PATH), "--json"])
        self.assertEqual(rc, 0)
        rep = json.loads(buf.getvalue())
        self.assertEqual(rep["total"]["done"], 10)
        self.assertEqual(rep["total"]["remaining"], 190)
        self.assertEqual(rep["human_verified_real"]["done"], 0)
        self.assertFalse(rep["v3_quota_ready"])
        self.assertTrue((ROOT / "benchmarks" / "semantic_v2" / "CROWDSOURCING_GUIDE.md").is_file())
        self.assertTrue((ROOT / ".github" / "ISSUE_TEMPLATE" / "benchmark_case_submission.yml").is_file())


if __name__ == "__main__":
    unittest.main()
