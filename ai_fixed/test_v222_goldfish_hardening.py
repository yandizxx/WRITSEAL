"""Unit tests for WRITSEAL v2.22.0 Goldfish Blind-Review Hardening (Option A + 7 Blockers)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import ai_detector
from ai_fixed import flat_sketch_classifier as fsc
from benchmarks import literary_blindtest_v2 as lb2
from benchmarks import train_public_l15 as tpl


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestV222GoldfishHardening(unittest.TestCase):
    def test_01_v33_pure_paired_model_unified_scoring_and_zero_blindtest_fp(self) -> None:
        mdl = fsc.load_model()
        self.assertEqual(mdl.get("status"), "public_multi_model_trained_v3_4")
        ng = mdl.get("ngram_model") or {}
        self.assertEqual(float(ng.get("stylo_blend", -1.0)), 0.0)
        self.assertEqual(float(ng.get("psych_wrap_boost", -1.0)), 0.0)
        zte = mdl.get("zero_touch_evaluation") or {}
        bt = zte.get("sealed_blindtest_zero_touch") or {}
        self.assertEqual(bt.get("layer15_human_fp"), 0)
        self.assertEqual((zte.get("webnovel_heldout_test") or {}).get("fp"), 0)
        self.assertLessEqual((zte.get("public_test_csv_dedup") or {}).get("fpr", 1.0), 0.005)
        self.assertEqual((((zte.get("public_test_csv_dedup") or {}).get("per_source") or {}).get("human:thucnews") or {}).get("flagged"), 0)

    def test_02_short_text_returns_elevated_threshold_and_zero_falsy_fusion_preserved(self) -> None:
        res_short = fsc.score_flat_sketch("短文本。")
        self.assertEqual(res_short["band"], "insufficient_length")
        self.assertIn("elevated_threshold", res_short)
        self.assertIn("scoring_architecture", res_short)
        # Verify _fuse_layers preserves explicit 0.0 rather than swallowing it as falsy
        fused_zero = ai_detector._fuse_layers(
            30.0, 2.0, 0.0, False, None, False, l15_threshold=0.97, l15_elevated=0.79
        )
        fused_none = ai_detector._fuse_layers(
            30.0, 2.0, None, False, None, False, l15_threshold=0.97, l15_elevated=0.79
        )
        self.assertIn("layer1_5_statistical", fused_zero["active_layers"])
        self.assertNotIn("layer1_5_statistical", fused_none["active_layers"])

    def test_03_paired_loader_groups_same_human_passage_and_raises_on_missing_file(self) -> None:
        with self.assertRaises(FileNotFoundError):
            tpl.load_paired_detectrlx_rich(Path("/nonexistent/does_not_exist.jsonl"), set())

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "multi_llm_same_human.jsonl"
            rows = []
            # 10 distinct human passages, each rewritten by 2 different LLMs -> must stay in same split!
            for idx in range(10):
                ht = f"第{idx}节，石阶湿滑，老掌柜拎着煤油灯走下地窖，木门吱呀一声合上，屋檐滴水不断。" * 3
                for mod in ("deepseek-v3", "gpt-4o"):
                    at = f"第{idx}节（{mod}），夜色温柔地包裹着宁静的古镇，宛如一幅缓缓展开的水墨画卷，令人沉思。" * 3
                    rows.append(json.dumps({
                        "human_written_text": ht, "llm_generated_text": at,
                        "domain": "Novel", "model": mod, "split": "train",
                    }, ensure_ascii=False))
            p.write_text("\n".join(rows) + "\n", encoding="utf-8")
            tr, val, _ = tpl.load_paired_detectrlx_rich(p, set(), val_ratio=0.2, seed=42)
            tr_h = {tpl._norm_hash(t) for t, l, _, _ in tr if l == 0}
            val_h = {tpl._norm_hash(t) for t, l, _, _ in val if l == 0}
            self.assertEqual(len(tr_h & val_h), 0, "Same human passage leaked across train/val!")

    def test_04_csv_formula_injection_sanitized_and_adjudicate_hardened(self) -> None:
        self.assertEqual(lb2.sanitize_csv_cell("=CMD('calc')"), "'=CMD('calc')")
        self.assertEqual(lb2.sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(lb2.sanitize_csv_cell("@SUM(A1)"), "'@SUM(A1)")
        self.assertEqual(lb2.sanitize_csv_cell("正常中文文本"), "正常中文文本")

        # Degenerate pe == 1.0 must NOT report kappa == 1.0 or pass gate
        deg = lb2.compute_cohens_kappa(["human", "human", "human"], ["human", "human", "human"])
        self.assertTrue(deg["degenerate_pe_one"])
        self.assertIsNone(deg["kappa"])

        # Double-unsure must route to pending_arbitration, never resolved
        adj = lb2.adjudicate_annotations(
            {"c1": "unsure", "c2": "human", "c3": "ai"},
            {"c1": "unsure", "c2": "human", "c3": "ai"},
            valid_case_ids={"c1", "c2", "c3"},
        )
        self.assertIn("c1", adj["double_unsure_routed_to_arbitration"])
        self.assertIn("c1", adj["pending_arbitration_ids"])
        self.assertNotIn("c1", adj["resolved_labels"])

        # Unknown case_id rejected
        with self.assertRaises(ValueError):
            lb2.adjudicate_annotations({"unknown_id": "human"}, {"unknown_id": "human"}, valid_case_ids={"c1"})

    def test_05_blindtest_v2_canonical_mapping_and_disk_verified_seal(self) -> None:
        man_path = REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"
        man = json.loads(man_path.read_text(encoding="utf-8"))
        vres = lb2.verify_manifest_seal(man, REPO_ROOT)
        self.assertTrue(vres["scaffold_seal_valid"])
        self.assertFalse(vres["ready_for_benchmark_gate"])
        self.assertEqual(vres["disk_mismatches"], [])
        self.assertEqual(vres["disk_files_verified"], 110)

        # Verify classical works like Hongloumeng are NOT mislabeled as modern_literature
        by_src = {c.get("source_ref"): c for c in man["cases"] if c.get("source_ref")}
        self.assertEqual(by_src["blindtest/human/h01_hongloumeng.txt"]["category"], "historical")
        self.assertEqual(by_src["blindtest/human/h01_hongloumeng.txt"]["author_id"], "author_caoxueqin")
        self.assertEqual(by_src["blindtest/human/h11_guxiang.txt"]["category"], "modern_literature")
        self.assertEqual(by_src["blindtest/human/h11_guxiang.txt"]["author_id"], "author_luxun")


    def test_06_v222_leak_free_source_bias_audit_artifact(self) -> None:
        audit_p = REPO_ROOT / "benchmarks" / "source_bias_audit_v222.json"
        self.assertTrue(audit_p.is_file(), "source_bias_audit_v222.json must exist")
        rep = json.loads(audit_p.read_text(encoding="utf-8"))
        self.assertEqual(rep["source_label_correlation_train"]["cramers_v"], 0.0)
        self.assertEqual(rep["source_label_correlation_train"]["nmi"], 0.0)
        self.assertEqual(rep["blindtest_author_work_overlap"]["blindtest_exact_sha256_overlap_in_train"], 0)
        self.assertEqual(rep["train_test_duplication_audit"]["exact_sha256_train_test_overlap"], 0)
        lomo = rep["domain_shift_evaluation"]["lomo_unseen_model_families"]
        self.assertGreater(lomo["unseen_gpt_family"]["excluded_train_rows"], 1000)
        loso = rep["domain_shift_evaluation"]["loso_unseen_domains_and_external_genres"]
        self.assertGreater(loso["unseen_domain_Novel"]["excluded_train_rows"], 1000)
        self.assertLessEqual(loso["unseen_domain_Novel"]["unseen_fpr"], 0.01)
        self.assertEqual(loso["unseen_external_thucnews"]["fp"], 0)
        self.assertEqual(loso["unseen_external_webnovel"]["fp"], 0)

    def test_07_tamper_resistance_path_traversal_and_placeholder_slot_guards(self) -> None:
        man_path = REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"
        man = json.loads(man_path.read_text(encoding="utf-8"))

        # 1. Nulling source_ref on a populated case MUST break seal and fail disk check
        tampered = json.loads(json.dumps(man))
        tampered["cases"][0]["source_ref"] = None
        v_tamp = lb2.verify_manifest_seal(tampered, REPO_ROOT)
        self.assertFalse(v_tamp["ok"])
        self.assertFalse(v_tamp["seal_match"])
        self.assertTrue(any("missing_source_ref" in m for m in v_tamp["disk_mismatches"]))

        # 2. Path traversal in source_ref MUST be rejected
        with self.assertRaises(ValueError):
            lb2._safe_repo_path(REPO_ROOT, "../etc/passwd")
        with self.assertRaises(ValueError):
            lb2._safe_repo_path(REPO_ROOT, "/etc/passwd")

        # 3. Leading-space and newline CWE-1236 payloads MUST be sanitized
        self.assertEqual(lb2.sanitize_csv_cell(" =1+1"), "' =1+1")
        self.assertEqual(lb2.sanitize_csv_cell("\n=CMD('x')"), "'\n=CMD('x')")

        # 4. Adjudicating an unpopulated placeholder slot MUST be rejected
        placeholder_id = next(c["case_id"] for c in man["cases"] if c["status"] == "awaiting_external_collection")
        with self.assertRaises(ValueError):
            lb2.apply_adjudication_to_manifest(
                json.loads(json.dumps(man)),
                {"resolved_labels": {placeholder_id: "human"}, "cohens_kappa": {"kappa": 0.9}},
            )

        # 5. Atomic ingest_wave2_cases + apply_adjudication_to_manifest roundtrip on a temp repo
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            (td_p / "wave2").mkdir()
            sample_f = td_p / "wave2" / "w2_01.txt"
            sample_f.write_text("雨后的青石巷子里飘来焦糖味，老陈把铁皮桶放回屋檐下，数了数剩下的零钱，转身锁紧了木门。", encoding="utf-8")
            w2_jsonl = td_p / "w2.jsonl"
            w2_jsonl.write_text(json.dumps({
                "case_id": placeholder_id,
                "source_ref": "wave2/w2_01.txt",
                "author_id": "author_wave2_test",
                "work_id": "work_wave2_test",
            }, ensure_ascii=False) + "\n", encoding="utf-8")
            m_copy = json.loads(json.dumps(man))
            # Point existing populated cases out of test scope by testing ingest + apply directly
            ing = lb2.ingest_wave2_cases(m_copy, w2_jsonl, repo_root=td_p)
            self.assertEqual(ing["filled"], 1)
            applied = lb2.apply_adjudication_to_manifest(
                m_copy,
                {"resolved_labels": {placeholder_id: "human"}, "cohens_kappa": {"kappa": 0.88}, "gate_passed": False},
            )
            self.assertEqual(applied["updated"], 1)
            self.assertEqual(applied["human_verified"], 1)

    def test_08_meta_artifact_boilerplate_sanitization_and_vocab_clean(self) -> None:
        raw_ai = "石阶湿滑，老掌柜拎着灯笼走下地窖。（完）注：本文共计1985字，符合2000字左右的篇幅要求。"
        cleaned_ai = tpl.sanitize_training_boilerplate(raw_ai)
        self.assertNotIn("1985字", cleaned_ai)
        self.assertNotIn("注：", cleaned_ai)
        self.assertIn("老掌柜拎着灯笼", cleaned_ai)

        raw_hu = "新华社北京10月17日电 作者：王琳 来源：网络 记者：李明 街口的老茶馆清晨五点就烧开了第一壶水。"
        cleaned_hu = tpl.sanitize_training_boilerplate(raw_hu)
        self.assertNotIn("新华社", cleaned_hu)
        self.assertNotIn("作者：", cleaned_hu)
        self.assertIn("老茶馆清晨五点", cleaned_hu)

        mdl = fsc.load_model()
        weights = (mdl.get("ngram_model") or {}).get("weights") or {}
        leaked = [ng for ng in weights if tpl._is_meta_artifact_ngram(ng)]
        self.assertEqual(leaked, [], f"Meta-artifact n-grams leaked into model weights: {leaked[:10]}")

        abl_p = REPO_ROOT / "benchmarks" / "meta_artifact_ablation_v222.json"
        self.assertTrue(abl_p.is_file(), "meta_artifact_ablation_v222.json must exist")
        abl = json.loads(abl_p.read_text(encoding="utf-8"))
        after = abl["after_meta_cleaned_v33_shipped"]
        self.assertGreater(after["pruned_meta_artifacts"], 0)
        self.assertEqual(after["anxforever_ood_human_fp"], 0)
        self.assertEqual(after["webnovel_heldout_fp"], 0)
        self.assertEqual(after["blindtest_human_fp"], 0)


    def test_09_jsd_sparse_equivalence_and_hotspot_fast_path(self) -> None:
        from collections import Counter
        import math
        from ai_fixed import style_profile

        def ref_jsd(c1: Counter, c2: Counter) -> float:
            vocab = set(c1.keys()) | set(c2.keys())
            t1, t2 = float(sum(c1.values())), float(sum(c2.values()))
            if not vocab or t1 == 0.0 or t2 == 0.0:
                return 0.0
            kl1 = kl2 = 0.0
            for tok in vocab:
                p, q = c1.get(tok, 0) / t1, c2.get(tok, 0) / t2
                m = 0.5 * (p + q)
                if p > 0.0:
                    kl1 += p * math.log2(p / m)
                if q > 0.0:
                    kl2 += q * math.log2(q / m)
            return 0.5 * (kl1 + kl2)

        for a, b in (
            (Counter({"甲": 4, "乙": 1}), Counter({"乙": 3, "丙": 2})),
            (Counter({"风": 5}), Counter({"雨": 5})),
            (Counter({"山": 2, "水": 3}), Counter({"山": 2, "水": 3})),
        ):
            self.assertAlmostEqual(style_profile._js_divergence(a, b), ref_jsd(a, b), places=12)

        # Verify pure-ngram fast path in scan_paragraph_hotspots matches full score_flat_sketch
        short_para = "综上所述，本研究旨在系统性地探讨人工智能与算法推荐带来的结构性影响，令人深思。"
        mdl = fsc.load_model()
        # Sub-min_chars chunk must be skipped just like score_flat_sketch
        self.assertEqual(fsc.scan_paragraph_hotspots(short_para, model=mdl, min_para_chars=20), [])

        long_ai_para = (
            "综上所述，本研究旨在系统性地探讨人工智能与算法推荐在数字时代带来的结构性影响，"
            "此外，通过多维度的实证分析与案例对比，我们可以清晰地看到这一趋势正在深刻重塑当代社会生态，"
            "不仅为内容生产带来了前所未有的效率提升，同时也对创作者的审美判断提出了全新的挑战与思考。"
        )
        hotspots = fsc.scan_paragraph_hotspots(long_ai_para, model=mdl, min_para_chars=80)
        self.assertTrue(hotspots, "Expected hotspot on >=80-char AI paragraph")
        full = fsc.score_flat_sketch(long_ai_para, model=mdl)
        self.assertEqual(hotspots[0]["probability"], full["probability"])
        self.assertEqual(hotspots[0]["band"], full["band"])
        self.assertEqual(hotspots[0]["triggered"], full["triggered"])


    def test_10_five_benchmarks_unseen50_and_graded_kappa(self) -> None:
        from benchmarks import graded_blind_review as gbr
        from benchmarks import run_five_benchmarks as r5
        from benchmarks import unseen_longform_blind50 as ulb50

        u50 = ulb50.verify_saved_report()
        self.assertTrue(u50["ok"], f"Unseen50 report failed: {u50}")
        self.assertGreaterEqual(u50["unseen_human_cases"], 50)
        self.assertEqual(u50["l15_human_fpr"], 0.0)

        proto_v = gbr.verify_protocol()
        self.assertTrue(proto_v["ok"])
        self.assertFalse(proto_v["human_blind_review_completed"])

        # Quadratic weighted kappa & Spearman checks
        kw_same = gbr.compute_quadratic_weighted_kappa(["A+", "A", "B", "C"], ["A+", "A", "B", "C"])
        self.assertEqual(kw_same["kappa_w"], 1.0)
        kw_adj = gbr.compute_quadratic_weighted_kappa(["A+", "A", "B", "C"], ["A+", "B", "B", "C"])
        self.assertGreater(kw_adj["kappa_w"], 0.8)
        self.assertEqual(kw_adj["adjacent_agreement"], 1.0)
        self.assertEqual(gbr.sanitize_csv_cell(" =HYPERLINK()"), "' =HYPERLINK()")
        self.assertEqual(gbr.spearman_rank_correlation([3.0, 2.0, 1.0, 0.0], [3.0, 2.0, 1.0, 0.0]), 1.0)

        # Suites 4-5 audits-only gate (avoids redundant subprocesses inside unittest)
        rep5 = r5.run_five_benchmarks(audits_only=True)
        self.assertTrue(rep5["ok"], f"Five benchmarks audits gate failed: {rep5}")
        self.assertEqual(rep5["passed_suites"], 2)

    def test_11_style_fsc_and_narrative_state_goldfish_fixes(self) -> None:
        from ai_fixed import style_profile, narrative_state
        # Zero-probability entries in _js_divergence_probs must not raise ValueError/ZeroDivisionError
        js1 = style_profile._js_divergence_probs({"a": 0.0, "b": 1.0}, {"a": 0.5, "b": 0.5})
        self.assertTrue(0.0 <= js1 <= 1.0)
        js2 = style_profile._js_divergence_probs({"a": 0.0, "b": 1.0}, {"a": 0.0, "b": 1.0})
        self.assertEqual(js2, 0.0)
        prof = style_profile.extract_style_profile(["张三说：“今天下雨了。”李四点点头，转身推开铁门。"])
        self.assertIn("avg_sentence_len", prof)
        self.assertGreater(prof["avg_sentence_len"], 0.0)
        # load_model shallow-copy isolation
        m1 = fsc.load_model()
        orig_thr = m1["threshold"]
        m1["threshold"] = 0.01
        self.assertEqual(fsc.load_model()["threshold"], orig_thr)
        # narrative_state: prefix-overlapping longest match, alias-safe deceased target, ASCII quote, filtered matcher
        self.assertEqual(narrative_state._nearest_left_char("林青青死了", ["林青", "林青青"], 3, {}), "林青青")
        m_dead = narrative_state.CHAR_DECEASED_RE.search("妻子的朋友青哥死了")
        self.assertIsNotNone(m_dead)
        self.assertEqual(
            narrative_state._resolve_deceased_target("妻子的朋友青哥死了", ["林青"], m_dead, {"青哥": "林青"}, None),
            "林青",
        )
        in_q, _ = narrative_state._is_inside_open_quote('他说："没死"，外面安静。', '他说："没死"', 4)
        self.assertTrue(in_q)
        _, tok = narrative_state._compile_mention_matcher(("旧码头",), (("青哥", "林青"),))
        self.assertNotIn("青哥", tok)

    def test_12_cli_validation_and_true_blind_csv_export(self) -> None:
        import csv as _csv
        from ai_fixed import model_reliability, benchmark_v2, pipeline, brief_compiler
        from benchmarks import graded_blind_review as gbr
        # model_reliability: reject bool cost & non-dict models
        with self.assertRaises(ValueError):
            model_reliability._finite_nonneg(True, "cost_usd")
        with self.assertRaises(ValueError):
            model_reliability._require_models_dict({"models": ["bad"]})
        # pipeline: top_k < 1 rejected
        with self.assertRaises(ValueError):
            pipeline.run_pipeline_check(".", top_k=0)
        # benchmark_v2: invalid unreliable_chapters & duplicate filenames caught by validate_dataset
        bad_case = {
            "schema_version": "2.0",
            "case_id": "bad_01",
            "split": "dev",
            "genre": "suspense",
            "difficulty_tags": ["negated_action"],
            "provenance": {"origin": "starter_seed_synthetic", "license": "MIT", "human_verified": False},
            "unreliable_chapters": "1,2",
            "chapters": [{"file": "ch01.txt", "text": "a"}, {"file": "ch01.txt", "text": "b"}],
            "annotations": {"annotator_a": {"expected_advisory_types": []}, "annotator_b": {"expected_advisory_types": []}, "gold": {"expected_advisory_types": []}},
        }
        val = benchmark_v2.validate_dataset([bad_case])
        self.assertFalse(val["schema_ok"])
        # graded_blind_review: export_blind_csv must use opaque shuffled BLIND_xxx ids (no _hu_/_ai_ leak)
        proto = json.loads((REPO_ROOT / "benchmarks" / "graded_blind_review_protocol.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "blind.csv"
            key_p = Path(td) / "blind.key.json"
            n = gbr.export_blind_csv(proto, csv_p, seed=42, key_out=key_p)
            self.assertEqual(n, len(proto["cases"]))
            txt = csv_p.read_text(encoding="utf-8-sig")
            self.assertIn("BLIND_001", txt)
            self.assertNotIn("unseen_hu_", txt)
            self.assertNotIn("unseen_ai_", txt)
            r1 = Path(td) / "r1.csv"
            r2 = Path(td) / "r2.csv"
            for rp in (r1, r2):
                with csv_p.open("r", encoding="utf-8-sig", newline="") as fin, rp.open("w", encoding="utf-8-sig", newline="") as fout:
                    rdr = list(_csv.reader(fin))
                    wtr = _csv.writer(fout)
                    wtr.writerow(rdr[0])
                    for idx_r, row in enumerate(rdr[1:]):
                        row[2] = "A+" if idx_r % 2 == 0 else "B"
                        wtr.writerow(row)
                    wtr.writerow(["", "", "", ""])
            sc = gbr.score_human_blind_csvs(proto, r1, r2, key_path=key_p)
            self.assertTrue(sc["ok"])
            self.assertEqual(sc["quadratic_weighted_kappa"]["kappa_w"], 1.0)
        # brief_compiler: missing_prior_chapters gap field & empty-prior rejection
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "ch01.txt").write_text("   \n\t  ", encoding="utf-8")
            with self.assertRaises(ValueError):
                brief_compiler.compile_prewrite_brief(td, next_chapter=2)
            (Path(td) / "ch01.txt").write_text("陈明走进旧码头，放下铁箱。", encoding="utf-8")
            br = brief_compiler.compile_prewrite_brief(td, next_chapter=5)
            self.assertEqual(br["missing_prior_chapters"], 3)



class TestV222Round2GoldfishFixes(unittest.TestCase):
    def test_r2_01_narrative_state_destroyed_item_transfer_and_suffix_span_and_quotes(self) -> None:
        from ai_fixed import narrative_state as ns

        # Blocker 3: transferring a destroyed item must raise item_used_after_destroyed, not silently resurrect
        item_states: dict = {}
        advisories: list = []
        ns._update_item_states(
            1, "ch01.txt", "林默把青铜钥匙砸碎了。", False, {}, ["林默", "周明"], ["青铜钥匙"], item_states, advisories
        )
        self.assertEqual(item_states["青铜钥匙"]["current_state"], "destroyed")
        ns._update_item_states(
            2, "ch02.txt", "林默把青铜钥匙交给了周明。", False, {}, ["林默", "周明"], ["青铜钥匙"], item_states, advisories
        )
        self.assertEqual(item_states["青铜钥匙"]["current_state"], "destroyed")
        self.assertTrue(any(a["type"] == "item_used_after_destroyed" for a in advisories))

        # Blocker 4: suffix overlap ("小雨" vs "林小雨") and empty alias "" must not hang
        who, s0, s1 = ns._nearest_left_char_span(
            "林小雨死了", ["小雨", "林小雨"], 3, {"": "小雨"}
        )
        self.assertEqual(who, "林小雨")
        self.assertEqual((s0, s1), (0, 3))
        who_empty, _, _ = ns._nearest_left_char_span("的死了", ["林小雨"], 1, {"": "林小雨"})
        self.assertIsNone(who_empty)

        # Major 1: closed quote in local_prefix and ASCII quote parity
        in_q, _ = ns._is_inside_open_quote("“你别走，他会死”，林默死了。", "他会死”，林默死了", 6, clause_offset=5)
        self.assertFalse(in_q)
        in_ascii, _ = ns._is_inside_open_quote('"hello, world" 林默死了', 'world" 林默死了', 7, clause_offset=8)
        self.assertFalse(in_ascii)

    def test_r2_02_flat_sketch_immutability_and_hotspot_edge_cases(self) -> None:
        mdl = fsc.load_model()
        with self.assertRaises(TypeError):
            mdl["ngram_model"]["weights"]["__mutated__"] = 99.0  # type: ignore[index]
        self.assertEqual(fsc.scan_paragraph_hotspots("正文" * 60, max_hotspots=0), [])
        self.assertEqual(fsc.scan_paragraph_hotspots("正文" * 60, max_hotspots=-1), [])
        # min_para_chars < min_chars should still chunk up to min_chars instead of dropping all windows
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad_list.json"
            bad.write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                fsc.load_model(bad)

    def test_r2_03_model_reliability_strict_models_dict_and_non_falsy_tokens(self) -> None:
        from ai_fixed import model_reliability as mr

        bad_rec = [{"case_id": "c1", "gold_verdict": "PASS", "models": ["not-a-dict"]}]
        with self.assertRaises(ValueError):
            mr._discover_models(bad_rec)
        with self.assertRaises(ValueError):
            mr._evaluate_ensemble_rule("majority_vote", ["m1"], bad_rec)
        with self.assertRaises(ValueError):
            mr.compute_conditional_error_matrix(["m1", "m2"], bad_rec)
        with self.assertRaises(ValueError):
            mr.detect_model_conflicts_and_uncertainty(["m1"], bad_rec, {})
        bool_tok = [{"case_id": "c1", "gold_verdict": "PASS", "models": {"m1": {"verdict": "PASS", "input_tokens": False}}}]
        with self.assertRaises(ValueError):
            mr.evaluate_single_model("m1", bool_tok)
        with self.assertRaises(ValueError):
            mr._compute_run_cost("m1", {"input_tokens": 1e308, "output_tokens": 0}, {"m1": {"input_per_1m": 1e308, "output_per_1m": 0.0}})

    def test_r2_04_brief_compiler_empty_ch1_and_pipeline_partial_intentional_shift(self) -> None:
        from ai_fixed import brief_compiler, pipeline, style_profile

        with tempfile.TemporaryDirectory() as td:
            brief = brief_compiler.compile_prewrite_brief(td, next_chapter=1)
            self.assertEqual(brief["next_chapter"], 1)
            self.assertEqual(brief["included_chapters"], 0)

        # Partial intentional_style_shift chapter must be excluded from joined_text baseline comparison
        base_txt = "雨点砸在瓦片上。门轴吱呀一声开了。他把灯盏搁在案头，转身望向院墙。" * 8
        shift_txt = "<!-- writseal: intentional_style_shift -->\n啊！哦！天哪！真是太不可思议了！" * 8
        with tempfile.TemporaryDirectory() as td:
            prof_p = Path(td) / "author_profile.json"
            prof_p.write_text(
                json.dumps(style_profile.extract_style_profile(base_txt), ensure_ascii=False),
                encoding="utf-8",
            )
            blk_with, _ = pipeline._build_style_profile_block(
                [("ch01.txt", base_txt), ("ch02.txt", shift_txt)],
                shift_txt,
                author_profile=str(prof_p),
            )
            blk_pure, _ = pipeline._build_style_profile_block(
                [("ch01.txt", base_txt)],
                base_txt,
                author_profile=str(prof_p),
            )
        self.assertEqual(blk_with["intentional_shift_chapters"], ["ch02.txt"])
        bc_with = {k: v for k, v in blk_with["baseline_comparison"].items() if k != "intentional_shift_chapters"}
        bc_pure = {k: v for k, v in blk_pure["baseline_comparison"].items() if k != "intentional_shift_chapters"}
        self.assertEqual(bc_with, bc_pure)

    def test_r2_05_benchmark_v2_null_byte_and_strict_bool_annotations(self) -> None:
        from ai_fixed import benchmark_v2 as bv2

        self.assertFalse(bv2._is_safe_chapter_filename("ch01\x00.txt"))
        errs, kp, _ = bv2._validate_annotations(
            "c1",
            {
                "expected_entities": [],
                "forbidden_entities": [],
                "expected_advisory_types": [],
                "forbidden_advisory_types": [],
                "annotator_a_positive": "false",
                "annotator_b_positive": True,
            },
        )
        self.assertIsNone(kp)
        self.assertTrue(any("must be booleans" in e for e in errs))

    def test_r2_06_train_footer_regex_unseen50_keys_graded_seal_and_five_benchmarks(self) -> None:
        from unittest import mock
        from benchmarks import graded_blind_review as gbr
        from benchmarks import run_five_benchmarks as rfb
        from benchmarks import unseen_longform_blind50 as ulb50

        # Blocker 5: prose "下注：三千两白银" must NOT be truncated; line-start "注：..." MUST be stripped
        prose = "赌坊里人声鼎沸，他推过筹码，沉声道下注：三千两白银押大。"
        self.assertEqual(tpl.sanitize_training_boilerplate(prose), prose)
        with_footer = "故事正文在这里结束。\n（完）注：全文约500字，已润色。"
        self.assertEqual(tpl.sanitize_training_boilerplate(with_footer), "故事正文在这里结束。")

        # Blocker 1: _collect_detectrlx_non_test_hashes must hash human_written_text
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "paired.jsonl"
            p.write_text(
                json.dumps({"split": "train", "human_written_text": "人类正文样本", "llm_generated_text": "模型正文样本"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            hs = ulb50._collect_detectrlx_non_test_hashes(p)
            self.assertIn(ulb50._norm_hash("人类正文样本"), hs)
            self.assertIn(ulb50._norm_hash("模型正文样本"), hs)

            # Major 7: graded_blind_review seal detects human_double_blind_status tampering & strict key lookup
            proto = json.loads((REPO_ROOT / "benchmarks" / "graded_blind_review_protocol.json").read_text(encoding="utf-8"))
            proto["human_double_blind_status"]["human_blind_review_completed"] = True
            tampered_p = Path(td) / "tampered_proto.json"
            tampered_p.write_text(json.dumps(proto, ensure_ascii=False), encoding="utf-8")
            self.assertFalse(gbr.verify_protocol(tampered_p)["ok"])

            csv_a = Path(td) / "a.csv"
            key_p = Path(td) / "k.json"
            key_p.write_text(json.dumps({"blind_to_case_id": {"BLIND_001": "unseen_hu_long_001"}}), encoding="utf-8")
            csv_a.write_text("blind_id,text_sha256,reviewer_grade_Aplus_A_B_C,reviewer_notes\nunseen_hu_long_001,abc,A+,\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                gbr.score_human_blind_csvs(proto, csv_a, csv_a, key_path=key_p)

        # Major 8: _run_cmd catches OSError & Suite 4 verifies model threshold sync
        with mock.patch("benchmarks.run_five_benchmarks.subprocess.run", side_effect=OSError("spawn failed")):
            res = rfb._run_cmd(["dummy.py"])
            self.assertFalse(res["ok"])
            self.assertEqual(res["returncode"], -1)
        s4 = rfb._verify_suite4_audits()
        self.assertTrue(s4["ok"])
        self.assertTrue(s4["audit_threshold_synced"])


class TestV2221OptionAHardening(unittest.TestCase):
    def test_v2221_01_symlink_dotdot_bypass_and_discover_chapters_symlink_dir(self) -> None:
        from ai_fixed import chapter_discovery as cd

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            real_sub = root / "real_sub"
            real_sub.mkdir()
            (real_sub / "ch01.txt").write_text("第一章正文", encoding="utf-8")
            link_sub = root / "link_sub"
            try:
                link_sub.symlink_to(real_sub, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"symlink unsupported: {exc}")
            # Lexical `..` through a symlinked parent must be rejected BEFORE collapsing `..`
            bypass = link_sub / ".." / "real_sub" / "ch01.txt"
            with self.assertRaises(ValueError):
                cd.ensure_no_symlink_in_path(bypass)
            # discover_chapters must reject a symlinked chapters_dir itself
            with self.assertRaises(ValueError):
                cd.discover_chapters(str(link_sub))

    def test_v2221_02_brief_compiler_core_rule_count_and_unresolved_clues(self) -> None:
        from ai_fixed import brief_compiler

        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "ch01.txt").write_text(
                "第一章 雨夜\n林默把青铜钥匙藏进旧木箱，心里暗暗立下约定，将来必回旧码头查清真相。",
                encoding="utf-8",
            )
            br = brief_compiler.compile_prewrite_brief(td, next_chapter=2)
            self.assertEqual(br["style_lock"]["core_rule_count"], 22)
            # Verify _collect_memory_highlights honors status != "paid_off" and cue_sentence
            highlights = brief_compiler._collect_memory_highlights(
                {
                    "foreshadowing": [
                        {"status": "paid_off", "cue_sentence": "已回收伏笔"},
                        {"status": "open", "cue_sentence": "未回收的青铜钥匙伏笔"},
                    ]
                }
            )
            self.assertEqual(len(highlights["unresolved_memory_cues"]), 1)
            self.assertIn("青铜钥匙", highlights["unresolved_memory_cues"][0]["cue"])

    def test_v2221_03_windows_cp1252_utf8_stdio_cli_no_crash(self) -> None:
        import os
        import subprocess
        import sys
        import sys

        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "cp1252"
        env["PYTHONUTF8"] = "0"
        with tempfile.TemporaryDirectory() as td:
            draft = Path(td) / "ch01.txt"
            draft.write_text("雨点敲在窗棂上，他把旧茶碗搁在木桌边，没有说话。", encoding="utf-8")
            for cmd in (
                [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--file", str(draft)],
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", td],
            ):
                proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, timeout=30)
                self.assertEqual(proc.returncode, 0, f"{cmd} failed: {proc.stderr.decode('utf-8', 'replace')}")

    def test_v2221_04_release_audit_dotenv_detection_and_strict_zip_prefix(self) -> None:
        import zipfile
        from ai_fixed import release_audit as ra

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".env").write_text("API_KEY=secret123\n", encoding="utf-8")
            (root / ".env.local").write_text("TOKEN=abc\n", encoding="utf-8")
            report = ra.audit_source_tree(root)
            self.assertFalse(report["ok"])
            self.assertGreaterEqual(len(report["secret_files"]), 2)

            # Strict ZIP prefix check: unprefixed entry must fail into extra
            zpath = root / "bad.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("README.md", "hi")
            (root / "README.md").write_text("hi", encoding="utf-8")
            vrep = ra.verify_release_zip(root, zpath, prefix="WRITSEAL")
            self.assertFalse(vrep["ok"])
            self.assertIn("README.md", vrep["extra_in_zip"])

    def test_v2221_05_flat_sketch_nan_json_immutable_features_and_rare_char_padding(self) -> None:
        mdl = fsc.load_model()
        self.assertIsInstance(mdl["feature_names"], tuple)
        with tempfile.TemporaryDirectory() as td:
            nan_p = Path(td) / "nan_model.json"
            nan_p.write_text('{"threshold": NaN, "feature_names": [], "weights": {}}', encoding="utf-8")
            with self.assertRaises(ValueError):
                fsc.load_model(nan_p)
        # Adversarial rare-char padding + single high-weight bigram must not falsely trigger
        adv = "龘" * 82 + "确保提醒"
        res = fsc.score_flat_sketch(adv, model=mdl)
        self.assertFalse(res["triggered"])
        self.assertLess(res["probability"], float(mdl["threshold"]))

    def test_v2221_06_suite4_audit_model_sha_synced(self) -> None:
        from benchmarks import run_five_benchmarks as rfb

        s4 = rfb._verify_suite4_audits()
        self.assertTrue(s4["ok"])
        self.assertTrue(s4["audit_threshold_synced"])
        self.assertTrue(s4["audit_model_sha_synced"])

    def test_v2231_01_pd_author_baselines_and_literary_guard(self) -> None:
        from ai_fixed import style_profile

        bl = style_profile.load_pd_author_baselines()
        self.assertIn("鲁迅", bl["chinese_pd_authors"])
        self.assertGreaterEqual(len(bl["foreign_pd_authors_original_rhythm"]), 11)
        self.assertGreaterEqual(len(bl["copyrighted_authors_excluded"]), 8)
        for item in bl["copyrighted_authors_excluded"]:
            self.assertEqual(item["status"], "excluded_in_copyright")

        guard = json.loads((REPO_ROOT / "benchmarks" / "pd_literary_guard_v2231.json").read_text(encoding="utf-8"))
        s = guard["summary"]
        self.assertEqual(s["works_count"], 16)
        self.assertEqual(s["blindtest_overlap_count"], 0)
        self.assertEqual(s["train_overlap_count"], 0)
        self.assertEqual(s["layer1_review_count"], 0)
        self.assertEqual(s["layer15_fp_count"], 0)


class TestV2240SingleSourceAuthorRegistry(unittest.TestCase):
    def test_v2240_01_author_check_live_pass_and_cli_strict(self) -> None:
        import subprocess, sys
        from ai_fixed import author_registry_check as arc, config_loader, outline_recommender as orc

        rep = arc.run_author_check(check_examples=False)
        self.assertTrue(rep["ok"], f"author-check failed: {rep['errors']}")
        self.assertGreaterEqual(rep["author_count"], 20)
        self.assertGreaterEqual(rep["public_domain_count"], 12)
        self.assertGreaterEqual(rep["in_copyright_count"], 8)

        cfg = config_loader.load_authors_config()
        self.assertEqual(set(orc.AUTHOR_TRAITS.keys()), set(cfg["author_profiles"].keys()))
        self.assertEqual(set(orc.AUTHOR_EXEMPTIONS.keys()), set(cfg["author_profiles"].keys()))

        proc = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "author-check", "--json", "--strict"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        cli_rep = json.loads(proc.stdout)
        self.assertTrue(cli_rep["ok"])

    def test_v2240_02_author_check_blocks_missing_exemption_and_copyright_violation(self) -> None:
        import copy
        from ai_fixed import author_registry_check as arc, config_loader, sepia_lint

        cfg = config_loader.load_authors_config()
        # Missing exemption key must be caught
        bad_cfg = copy.deepcopy(cfg)
        bad_cfg["author_exemptions"].pop("鲁迅")
        rep_missing = arc.run_author_check(authors_cfg=bad_cfg)
        self.assertFalse(rep_missing["ok"])
        self.assertTrue(any("author_exemptions" in e for e in rep_missing["errors"]))

        # Copyrighted author with pd_original corpus_mode must be blocked
        bad_cp = copy.deepcopy(cfg)
        bad_cp["author_metadata"]["金庸"]["corpus_mode"] = "pd_original"
        rep_cp = arc.run_author_check(authors_cfg=bad_cp)
        self.assertFalse(rep_cp["ok"])
        self.assertTrue(any("technique_only" in e for e in rep_cp["errors"]))

        # Dynamic --style error message must reflect registered author count
        with self.assertRaises(ValueError) as ctx:
            sepia_lint.resolve_style_guidance("__nonexistent_author__")
        self.assertIn(f"{len(cfg['author_profiles'])} 位内置作家名", str(ctx.exception))



class TestV2241CaoXueqinTemplateOnboarding(unittest.TestCase):
    """v2.24.1: Verify Cao Xueqin end-to-end onboarding (SSOT, PD corpus, 6D baseline, outline routing)."""

    def test_cao_xueqin_registered_and_author_check_green(self) -> None:
        from ai_fixed import author_registry_check, config_loader

        cfg = config_loader.load_authors_config()
        self.assertIn("曹雪芹", cfg["author_profiles"])
        self.assertEqual(cfg["author_metadata"]["曹雪芹"]["copyright_status"], "public_domain")
        self.assertEqual(cfg["author_metadata"]["曹雪芹"]["corpus_mode"], "pd_original")
        rep = author_registry_check.run_author_check(check_examples=True)
        self.assertTrue(rep["ok"], f"author-check failed: {rep['errors']}")
        self.assertGreaterEqual(rep["author_count"], 21)
        self.assertGreaterEqual(rep["public_domain_count"], 13)

    def test_cao_xueqin_6d_baseline_and_guyan_outline_routing(self) -> None:
        from ai_fixed import outline_recommender, style_profile

        pd = style_profile.load_pd_author_baselines()
        self.assertIn("曹雪芹", pd["chinese_pd_authors"])
        cao = pd["chinese_pd_authors"]["曹雪芹"]
        self.assertGreater(cao["cjk_chars"], 20000)
        self.assertGreater(cao["style_profile_6d"]["dialogue_ratio"], 0.35)

        out = outline_recommender.analyze_outline(
            "古言宅斗长篇，侯府世家嫡庶之争，大观园式家族群像宴饮，丫鬟与主子暗流涌动，多线交错，慢热伏笔。"
        )
        top_names = [a["author"] for a in out["top_authors"]]
        self.assertEqual(top_names[0], "曹雪芹")
        self.assertIn("古言", out["feature_summary"])


class TestV2250Batch1CommercialGapAuthors(unittest.TestCase):
    """v2.25.0: Verify Batch 1 (5 commercial-gap authors) SSOT registration, copyright compliance, and routing."""

    def test_batch1_26_authors_and_copyright_policy(self) -> None:
        from ai_fixed import author_registry_check, config_loader

        cfg = config_loader.load_authors_config()
        for nm, expected_cp, expected_mode in [
            ("张爱玲", "in_copyright", "technique_only"),
            ("老舍", "in_copyright", "technique_only"),
            ("爱伦·坡", "public_domain", "pd_original"),
            ("阿加莎·克里斯蒂", "in_copyright", "technique_only"),
            ("太宰治", "public_domain", "technique_only"),
        ]:
            self.assertIn(nm, cfg["author_profiles"])
            self.assertEqual(cfg["author_metadata"][nm]["copyright_status"], expected_cp)
            self.assertEqual(cfg["author_metadata"][nm]["corpus_mode"], expected_mode)

        rep = author_registry_check.run_author_check(check_examples=True)
        self.assertTrue(rep["ok"], f"author-check failed: {rep['errors']}")
        self.assertGreaterEqual(rep["author_count"], 26)
        self.assertGreaterEqual(rep["public_domain_count"], 15)
        self.assertGreaterEqual(rep["in_copyright_count"], 11)

    def test_romance_and_horror_outline_routing(self) -> None:
        from ai_fixed import outline_recommender

        out_romance = outline_recommender.analyze_outline(
            "都市言情中篇，旗袍洋房里的相亲与婚约试探，男女表面暧昧实则各自打着小算盘，冷峻颓废留白。"
        )
        self.assertIn("言情", out_romance["feature_summary"])
        top_r = [a["author"] for a in out_romance["top_authors"]]
        self.assertIn("张爱玲", top_r)

        out_horror = outline_recommender.analyze_outline(
            "哥特恐怖短篇，地下室半夜传来持续不断的心跳声与阁楼怪响，主角陷入发疯般的偏执心理压迫。"
        )
        self.assertIn("恐怖", out_horror["feature_summary"])
        top_h = [a["author"] for a in out_horror["top_authors"]]
        self.assertEqual(top_h[0], "爱伦·坡")


class TestV2260Batch2StructureAndGenreAuthors(unittest.TestCase):
    """v2.26.0: Verify Batch 2 (6 structure/genre-depth authors) -> 32 authors total."""

    def test_batch2_32_authors_and_xiao_hong_6d_baseline(self) -> None:
        from ai_fixed import author_registry_check, config_loader, style_profile

        cfg = config_loader.load_authors_config()
        for nm, cp, mode in [
            ("芥川龙之介", "public_domain", "pd_original"),
            ("雷蒙德·钱德勒", "in_copyright", "technique_only"),
            ("古龙", "in_copyright", "technique_only"),
            ("雷·布拉德伯里", "in_copyright", "technique_only"),
            ("伊塔洛·卡尔维诺", "in_copyright", "technique_only"),
            ("萧红", "public_domain", "pd_original"),
        ]:
            self.assertIn(nm, cfg["author_profiles"])
            self.assertEqual(cfg["author_metadata"][nm]["copyright_status"], cp)
            self.assertEqual(cfg["author_metadata"][nm]["corpus_mode"], mode)

        rep = author_registry_check.run_author_check(check_examples=True)
        self.assertTrue(rep["ok"], f"author-check failed: {rep['errors']}")
        self.assertGreaterEqual(rep["author_count"], 32)
        self.assertGreaterEqual(rep["public_domain_count"], 17)
        self.assertGreaterEqual(rep["in_copyright_count"], 15)

        pd = style_profile.load_pd_author_baselines()
        self.assertIn("萧红", pd["chinese_pd_authors"])
        self.assertGreater(pd["chinese_pd_authors"]["萧红"]["style_profile_6d"]["sensory_density"], 0.10)


class TestV2270Batch3AndRoutingCalibration(unittest.TestCase):
    """v2.27.0: Verify 36-author finale (Batch 3) + 3 routing calibration fixes."""

    def test_batch3_36_authors_woolf_exemption_and_qian_redline(self) -> None:
        from ai_fixed import author_registry_check, config_loader

        cfg = config_loader.load_authors_config()
        for nm, cp, mode in [
            ("菲茨杰拉德", "public_domain", "pd_original"),
            ("弗吉尼亚·伍尔夫", "public_domain", "pd_original"),
            ("王小波", "in_copyright", "technique_only"),
            ("钱钟书", "in_copyright", "technique_only"),
        ]:
            self.assertIn(nm, cfg["author_profiles"])
            self.assertEqual(cfg["author_metadata"][nm]["copyright_status"], cp)
            self.assertEqual(cfg["author_metadata"][nm]["corpus_mode"], mode)

        self.assertIn("长句", cfg["author_exemptions"]["弗吉尼亚·伍尔夫"]["exempt_layer"])
        self.assertIn("禁无结构炫学", cfg["author_traits"]["钱钟书"]["ban"])

        rep = author_registry_check.run_author_check(check_examples=True)
        self.assertTrue(rep["ok"], f"author-check failed: {rep['errors']}")
        self.assertEqual(rep["author_count"], 36)
        self.assertEqual(rep["public_domain_count"], 19)
        self.assertEqual(rep["in_copyright_count"], 17)
        self.assertEqual(rep["shipped_pd_corpus_count"], 17)
        self.assertEqual(rep["technique_only_count"], 19)

    def test_routing_calibration_fixes_all_three_overlaps(self) -> None:
        from ai_fixed import outline_recommender

        r_rom = outline_recommender.analyze_outline(
            "都市言情中篇，旗袍洋房里的相亲与婚约试探，男女表面暧昧实则各自打着小算盘，冷峻颓废留白。"
        )
        self.assertEqual(r_rom["top_authors"][0]["author"], "张爱玲")

        r_mys = outline_recommender.analyze_outline(
            "悬疑推理中篇，暴风雪封闭庄园发生密室命案，五名继承人在客厅轮番盘问，各自藏着秘密与假口供，多线对话驱动。"
        )
        self.assertEqual(r_mys["top_authors"][0]["author"], "阿加莎·克里斯蒂")

        r_hb = outline_recommender.analyze_outline(
            "都市悬疑中篇，落魄私家侦探在雨夜查一起富豪失踪黑幕，保镖、支票与街头冷幽默交锋，对话驱动快节奏。"
        )
        self.assertEqual(r_hb["top_authors"][0]["author"], "雷蒙德·钱德勒")

        r_fam = outline_recommender.analyze_outline(
            "家庭温情短篇，年夜饭桌上父亲与兄妹围绕老家屋檐与家常菜达成含蓄体恤，温润散淡日常留白。"
        )
        self.assertNotEqual(r_fam["top_authors"][0]["author"], "曹雪芹")


class TestV2280BlindEvalSuite(unittest.TestCase):
    """v2.28.0: Verify anonymous blind-pack & 6-axis human blind-score CLI suite."""

    def test_blind_pack_anonymity_and_blind_score_math(self) -> None:
        import sys
        import csv
        import json
        import subprocess
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            csv_p = td_p / "sheet.csv"
            md_p = td_p / "packet.md"
            key_p = td_p / "key.json"
            r1_p = td_p / "r1.csv"
            r2_p = td_p / "r2.csv"

            p1 = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.pipeline", "blind-pack",
                    "--use-builtin-demo",
                    "--out-csv", str(csv_p),
                    "--out-md", str(md_p),
                    "--key-out", str(key_p),
                    "--seed", "42",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p1.returncode, 0, p1.stderr)
            md_txt = md_p.read_text(encoding="utf-8")
            self.assertNotIn("writseal", md_txt.lower())
            self.assertNotIn("llm_baseline", md_txt.lower())

            key = json.loads(key_p.read_text(encoding="utf-8"))
            self.assertEqual(key["sample_count"], 10)

            with csv_p.open("r", encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            # Populate two synthetic test reviewer CSVs in temp dir only (never committed)
            for rev_path in (r1_p, r2_p):
                with rev_path.open("w", encoding="utf-8", newline="") as wf:
                    w = csv.DictWriter(wf, fieldnames=list(rows[0].keys()))
                    w.writeheader()
                    for row in rows:
                        sys_nm = key["mapping"][row["sample_id"]]["system"]
                        val = "5" if "writseal" in sys_nm else "2"
                        for d in ("literary_quality", "consistency", "naturalness_zh", "style_control", "defect_detection", "engineering_stability"):
                            row[d] = val
                        w.writerow(row)

            p2 = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.pipeline", "blind-score",
                    "--key", str(key_p),
                    "--scores", str(r1_p), str(r2_p),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            rep = json.loads(p2.stdout)
            self.assertTrue(rep["human_blind_review_completed"])
            self.assertEqual(rep["reviewers_submitted"], 2)
            self.assertEqual(rep["inter_rater_kappa_w"], 1.0)
            self.assertEqual(rep["pairwise_win_tie_loss"]["writseal_v2280"]["llm_baseline"]["win"], 5)

    def test_blind_eval_edge_cases_3_reviewers_duplicates_and_cwe1236(self) -> None:
        import csv
        import tempfile
        from pathlib import Path
        from ai_fixed import blind_eval

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            # Empty tasks and duplicate task_id must fail fast
            with self.assertRaises(ValueError):
                blind_eval.generate_blind_pack([], out_csv=td_p / "e.csv", out_md=None, key_out=td_p / "ek.json")
            dup_tasks = [
                {"task_id": "T1", "genre": "g", "prompt": "p", "candidates": {"a": "x", "b": "y"}},
                {"task_id": "T1", "genre": "g", "prompt": "p2", "candidates": {"a": "x2", "b": "y2"}},
            ]
            with self.assertRaises(ValueError):
                blind_eval.generate_blind_pack(dup_tasks, out_csv=td_p / "d.csv", out_md=None, key_out=td_p / "dk.json")

            # CWE-1236 formula neutralization
            self.assertEqual(blind_eval._sanitize_csv_cell("=CMD()"), "'=CMD()")
            self.assertEqual(blind_eval._sanitize_csv_cell(" +1"), "' +1")
            self.assertEqual(blind_eval._sanitize_csv_cell("@SUM"), "'@SUM")

            # 3 reviewers with disagreement -> Light's kappa < 1.0; out-of-range & duplicate sample_id rejected
            tasks = blind_eval.build_builtin_demo_tasks()
            out_csv = td_p / "b.csv"
            key_p = td_p / "k.json"
            blind_eval.generate_blind_pack(tasks, out_csv=out_csv, out_md=None, key_out=key_p, seed=7)
            with out_csv.open("r", encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))

            def write_rev(path: Path, scores_fn) -> None:
                with path.open("w", encoding="utf-8", newline="") as wf:
                    w = csv.DictWriter(wf, fieldnames=list(rows[0].keys()))
                    w.writeheader()
                    for idx, row in enumerate(rows):
                        r = dict(row)
                        val = str(scores_fn(idx))
                        for d in blind_eval.SCORE_DIMS:
                            r[d] = val
                        w.writerow(r)

            r1, r2, r3, bad_range, bad_dup = (
                td_p / "r1.csv", td_p / "r2.csv", td_p / "r3.csv", td_p / "bad_range.csv", td_p / "bad_dup.csv"
            )
            write_rev(r1, lambda i: 5 if i % 2 == 0 else 2)
            write_rev(r2, lambda i: 5 if i % 2 == 0 else 2)
            write_rev(r3, lambda i: 3)  # 3rd reviewer disagrees -> Light's kappa must drop below 1.0
            rep = blind_eval.score_blind_submissions(key_p, [r1, r2, r3])
            self.assertEqual(rep["reviewers_submitted"], 3)
            self.assertIsNotNone(rep["inter_rater_kappa_w"])
            self.assertLess(rep["inter_rater_kappa_w"], 1.0)

            write_rev(bad_range, lambda i: 6)
            with self.assertRaises(ValueError):
                blind_eval.score_blind_submissions(key_p, [bad_range])

            with bad_dup.open("w", encoding="utf-8", newline="") as wf:
                w = csv.DictWriter(wf, fieldnames=list(rows[0].keys()))
                w.writeheader()
                for row in rows + [rows[0]]:
                    r = dict(row)
                    for d in blind_eval.SCORE_DIMS:
                        r[d] = "4"
                    w.writerow(r)
            with self.assertRaises(ValueError):
                blind_eval.score_blind_submissions(key_p, [bad_dup])


class TestV2290Longform30ChBenchmark(unittest.TestCase):
    """v2.29.0: Verify 30-chapter cross-chapter conflict-injection benchmark & sliding-window baseline."""

    def test_30ch_clean_zero_fp_and_injected_beats_sliding_window(self) -> None:
        import json
        import subprocess
        import sys

        proc = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "longform-bench", "--check-gate"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        rep = json.loads(proc.stdout)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["clean_30ch"]["chapter_count"], 30)
        self.assertEqual(rep["clean_30ch"]["total_alerts"], 0)
        self.assertEqual(rep["clean_30ch"]["fpr_per_chapter"], 0.0)
        self.assertEqual(rep["injected_30ch"]["writseal_full_book"]["recall"], 1.0)
        self.assertLess(rep["injected_30ch"]["sliding_window_baseline"]["recall"], 1.0)
        self.assertGreater(rep["injected_30ch"]["recall_advantage"], 0.5)


class TestV300ArchitectureConsolidation(unittest.TestCase):
    """v3.0.0: Verify unified Novel State Core & unified Quality Report CLI schema."""

    def test_novel_state_core_and_unified_quality_report(self) -> None:
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        from ai_fixed import longform_conflict_bench, novel_state_core, quality_report

        clean_ch = longform_conflict_bench.build_clean_30ch_corpus()
        u_clean = novel_state_core.audit_chapters_unified(clean_ch[:3], include_v1_state=True)
        self.assertEqual(u_clean["schema_version"], "3.0")
        self.assertEqual(u_clean["total_continuity_alerts"], 0)
        self.assertIn("legacy_state_summary", u_clean)

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            draft_p = td_p / "ch01.txt"
            draft_p.write_text(
                "第1章：2024年5月1日，风吹过青石阶，沈砚推开旧木门，门环轻响了一声。",
                encoding="utf-8",
            )
            rep = quality_report.build_unified_quality_report(chapters_dir=td_p, style="鲁迅")
            self.assertEqual(rep["schema_version"], "writseal.quality_report.v3")
            for k in ("deterministic_errors", "continuity_issues", "style_deviations", "ai_risk_advisory", "review_adjudication"):
                self.assertIn(k, rep)
            self.assertTrue(rep["ai_risk_advisory"]["advisory_only"])
            self.assertFalse(rep["ai_risk_advisory"]["blocking"])
            self.assertEqual(rep["style_deviations"]["style"], "鲁迅")

            proc = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "quality-report", "--input", str(draft_p), "--style", "鲁迅"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            cli_rep = json.loads(proc.stdout)
            self.assertEqual(cli_rep["schema_version"], "writseal.quality_report.v3")


    def test_v303_quality_report_gate_strict_and_errors(self) -> None:
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        from ai_fixed import quality_report

        cliche_unit = Path("examples/00_orig_107.txt").read_text(encoding="utf-8")
        long_cliche = "\n".join([cliche_unit] * 5)
        clean_long = "沈砚推开旧木门，门环轻响了一声。" * 35

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            (td_p / "ch01_clean.txt").write_text(clean_long, encoding="utf-8")
            (td_p / "ch02_clean.txt").write_text(clean_long, encoding="utf-8")
            (td_p / "ch03_cliche.txt").write_text(long_cliche, encoding="utf-8")

            # Per-chapter scoring catches ch03 without dilution
            rep = quality_report.build_unified_quality_report(chapters_dir=td_p)
            self.assertFalse(rep["gate_passed"])
            self.assertEqual(rep["deterministic_errors"]["review_files"], 1)
            self.assertEqual(rep["deterministic_errors"]["verdict"], "建议人工复核")
            self.assertIsNotNone(rep["deterministic_errors"]["score"])
            self.assertGreater(rep["deterministic_errors"]["score"], 0.0)

            # Default remind-only returns 0; --strict returns 1
            p_default = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "quality-report", "--chapters-dir", str(td_p), "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p_default.returncode, 0, p_default.stderr)
            p_strict = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "quality-report", "--chapters-dir", str(td_p), "--strict"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p_strict.returncode, 1, p_strict.stderr)

            # Malformed / missing / invalid --style / 0-byte -> exit 2 (no traceback)
            empty_f = td_p / "empty.txt"
            empty_f.write_text("", encoding="utf-8")
            for cmd_args in (
                ["--input", str(empty_f)],
                ["--chapters-dir", str(td_p / "missing_dir")],
                ["--input", str(td_p / "ch01_clean.txt"), "--style", "不存在作家"],
            ):
                p_err = subprocess.run(
                    [sys.executable, "-B", "-m", "ai_fixed.pipeline", "quality-report", *cmd_args],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(p_err.returncode, 2, p_err.stderr + p_err.stdout)
                self.assertNotIn("Traceback", p_err.stderr)

if __name__ == "__main__":
    unittest.main()
