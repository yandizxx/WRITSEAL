import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_fixed import draft_loop, style_contract
from benchmarks import style_coverage_bench

ROOT = Path(__file__).resolve().parent.parent

LAOSHE_SAMPLE = (
    "红砖楼黑了灯。电闸啪地一响。楼道全暗。\n"
    "“咱甭糊弄。”林诚把36240元单子拍在301室核算科桌上，“敢情这账谁签的？”\n"
    "“得嘞，您讲究体面。”沈砚哼了一声，“明早科里要箱子。咱没辙。”\n"
    "“甭废话。”林诚拒绝签字，起身反锁铁柜，“横竖这字我今天不签。”\n"
    "“嘿，您还真较真。”沈砚啧了一声，拉过木凳坐下，“成，咱一块儿核对旧凭证。”\n"
    "走廊尽头啪嗒响了两声敲门声，门缝塞进半张红章字条。\n"
) * 3

ZHANG_SAMPLE = (
    "盛夏停电的红砖楼里，301室核算科玻璃桌面映着惨白应急灯光，一叠泛黄的36240元单据压在搪瓷茶碗下，如同剥落的旧油漆。\n"
    "沈砚穿着洗得发白的灰布袖口，手指摩挲着铁皮档案柜的铜扣子，淡淡说要立刻封箱交差，目光却好似掠过窗帘缝隙外的月光与暗红砖墙。\n"
    "林诚把蓝布袖口卷起半寸，拒绝签字，顺手反锁铁皮档案柜，镜子般的玻璃板上只剩一团昏黄影子。\n"
    "沈砚没再争，决定留下来把两本副账摊在樟木桌上逐页核对。楼道尽头忽然传来敲门声，门缝底下滑进半张盖着红章的泛黄字条。\n"
) * 3

CHEKHOV_SAMPLE = (
    "晚上八点，老厂区红砖楼停了电。301室核算科的窗子开着半扇，风把桌角那张36240元设备报销单吹得翘起一角。\n"
    "林诚点亮应急灯，用铅笔在副厂长签字栏下面画了条短线，又把两本副账对齐放回手边。\n"
    "沈砚推门进来，把帆布包挂在椅背上，提出把账箱今晚封存。林诚拒绝签字，起身反锁了靠墙的档案柜。\n"
    "沈砚擦了擦眼镜片，决定留下来一起逐页核对旧凭证。走廊尽头响起三下敲门声，门缝底下塞进半张盖着红章的字条。\n"
) * 3

LUXUN_SAMPLE = (
    "红砖楼停了电。黑漆漆的。\n"
    "301室核算科的桌上摊着一张36240元的设备报销单，副厂长签字栏空着，出库日期却比入账晚了两天，倒也奇特，未尝不令人冷笑。\n"
    "沈砚推门进来，岂料急着要封箱交差。林诚看着他，拒绝签字，反手锁上了档案柜。罢了。\n"
    "沈砚站了片刻，终于决定留下来核对旧凭证。走廊尽头响起敲门声，门缝底下滑进半张盖着红章的字条。\n"
) * 3

GULONG_SAMPLE = (
    "夜深。停电。红砖楼漆黑。\n"
    "灯亮了。301室核算科。\n"
    "桌上只有一张36240元单据。“你不签？”沈砚问。“不签！”林诚拒绝签字。\n"
    "他转身。反锁档案柜。铁锁脆响。“你想怎样？”“留下来查！”沈砚决定留下核对。\n"
    "门外忽响敲门声！一张红章字条滑进门缝。\n"
) * 4

BAD_AI_CAUSAL_SAMPLE = (
    "因为红砖楼停电了，所以林诚在301室核算科感到非常愤怒和焦虑。其实他之所以拒绝签字，是因为36240元报销单缺签字。他终于明白了这就是人生。\n"
    "于是沈砚也感到很委屈和无奈，原来大家都逃不过命运总是如此的安排。最后沈砚决定留下来核对，林诚心中涌起一股暖流。门外传来敲门声与字条。\n"
) * 3


class TestStyleContractAndCoverage(unittest.TestCase):
    def test_01_all_36_masters_covered_and_zero_source_text(self):
        cfg = json.loads((ROOT / "ai_fixed" / "data" / "authors_config.json").read_text(encoding="utf-8"))
        expected = set(cfg["author_profiles"].keys())
        contracts = style_contract.load_style_contracts()
        self.assertEqual(len(contracts), 36)
        self.assertEqual(set(contracts.keys()), expected)
        for name, spec in contracts.items():
            self.assertFalse(spec["source_text_stored"], name)
            self.assertTrue(spec["prompt_rules"].get("rhythm_skeleton"), name)
            self.assertGreaterEqual(len(spec["mechanism_targets"]), 4, name)
            self.assertGreaterEqual(len(spec["anti_style_traps"]), 3, name)

    def test_02_16d_mechanism_probes_positive_and_negative(self):
        laoshe_v = style_contract.extract_mechanism_12d(LAOSHE_SAMPLE)["vector_16d"]
        zhang_v = style_contract.extract_mechanism_12d(ZHANG_SAMPLE)["vector_16d"]
        luxun_v = style_contract.extract_mechanism_12d(LUXUN_SAMPLE)["vector_16d"]
        gulong_v = style_contract.extract_mechanism_12d(GULONG_SAMPLE)["vector_16d"]
        bad_v = style_contract.extract_mechanism_12d(BAD_AI_CAUSAL_SAMPLE)["vector_16d"]

        self.assertGreater(laoshe_v["colloquial_marker_per_1k"], 8.0)
        self.assertGreater(zhang_v["material_color_anchor_per_1k"], 10.0)
        self.assertGreater(zhang_v["metaphor_simile_per_1k"], 3.0)
        self.assertGreater(luxun_v["classical_archaic_per_1k"], 4.0)
        self.assertGreater(gulong_v["exclam_question_per_1k"], 8.0)
        self.assertGreater(gulong_v["short_burst_ratio"], 0.30)
        self.assertGreater(bad_v["causal_connector_per_1k"], 10.0)
        self.assertGreater(bad_v["emotion_label_per_1k"], 10.0)

    def test_03_contract_audit_and_high_pressure_anti_generic_collapse(self):
        for author, sample in [
            ("老舍", LAOSHE_SAMPLE),
            ("张爱玲", ZHANG_SAMPLE),
            ("契诃夫", CHEKHOV_SAMPLE),
            ("鲁迅", LUXUN_SAMPLE),
            ("古龙", GULONG_SAMPLE),
        ]:
            rep = style_contract.audit_style_contract(sample, author, pressure="high")
            self.assertTrue(rep["contract_found"])
            self.assertGreaterEqual(rep["compliance_rate"], 0.75, f"Low compliance for {author}: {rep}")

        # High-pressure mode catches generic AI collapse + emits paragraph-anchored directives
        bad_rep = style_contract.audit_style_contract(BAD_AI_CAUSAL_SAMPLE, "契诃夫", pressure="high")
        self.assertFalse(bad_rep["passed"])
        codes = {v["code"] for v in bad_rep["violations"]}
        self.assertIn("STYLE_CONTRACT_CAUSAL_CONNECTOR_PER_1K_HIGH", codes)
        self.assertIn("STYLE_CONTRACT_EMOTION_LABEL_PER_1K_HIGH", codes)
        self.assertIn("STYLE_ANTI_PATTERN", codes)
        self.assertIn("STYLE_GENERIC_COLLAPSE", codes)
        directives_blob = "\n".join(v["rewrite_directive"] for v in bad_rep["violations"])
        self.assertIn("第 1", directives_blob)

        # High-pressure prompt injects rhythm skeleton + quantitative targets + blacklist
        hp = style_contract.compile_author_contract_prompt("古龙", pressure="high")
        self.assertIn("强压文风硬契约：古龙", hp)
        self.assertIn("句法骨架：", hp)
        self.assertIn("硬数值红线：", hp)
        self.assertIn("零容忍假仿写黑名单：", hp)

    def test_04_draft_loop_normal_remind_vs_high_pressure_auto_enforce(self):
        outline = json.loads((ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json").read_text(encoding="utf-8"))
        spec = dict(outline["chapters"][0])
        spec["canonical_facts"] = outline["canonical_facts"]
        spec["target_cjk_min"] = 250
        spec["target_cjk_max"] = 1200

        # Normal mode without enforce_style stays remind-only
        a_remind = draft_loop.audit_draft_against_spec(BAD_AI_CAUSAL_SAMPLE, spec, author="契诃夫", style_pressure="normal", enforce_style=False)
        self.assertIn("style_contract_report", a_remind)
        self.assertFalse(any(g["code"].startswith("STYLE_") for g in a_remind["blocking_gaps"]))

        # High-pressure mode auto-enforces without needing --enforce-style
        prompts_seen = []

        def _gen(prompt: str, r_idx: int) -> str:
            prompts_seen.append(prompt)
            return BAD_AI_CAUSAL_SAMPLE if r_idx == 1 else GULONG_SAMPLE

        res = draft_loop.run_draft_loop(spec, author="古龙", style_pressure="high", max_rounds=3, generator_fn=_gen)
        self.assertTrue(res["passed"], f"Expected high-pressure convergence, got {res['history']}")
        self.assertEqual(res["rounds_executed"], 2)
        self.assertIn("强压文风硬契约：古龙", prompts_seen[0])
        self.assertIn("STYLE_GENERIC_COLLAPSE", prompts_seen[1])

    def test_05_style_coverage_bench_separability_and_cli_36_authors(self):
        outline = json.loads((ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json").read_text(encoding="utf-8"))
        for ch in outline["chapters"]:
            ch["target_cjk_min"] = 250
            ch["target_cjk_max"] = 1200
        sample_map = {
            "老舍": LAOSHE_SAMPLE,
            "张爱玲": ZHANG_SAMPLE,
            "契诃夫": CHEKHOV_SAMPLE,
            "鲁迅": LUXUN_SAMPLE,
            "古龙": GULONG_SAMPLE,
        }
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            report = style_coverage_bench.run_style_coverage_bench(
                outline,
                td_p,
                chapter_id="ch01",
                authors=["老舍", "张爱玲", "契诃夫", "鲁迅", "古龙"],
                style_pressure="high",
                generator_fn_factory=lambda a: (lambda _p, _r, text=sample_map[a]: text),
            )
            self.assertGreaterEqual(report["mean_compliance_rate"], 0.85)
            self.assertGreater(report["cross_style_separability"]["mean_pairwise_12d_distance"], 0.5)
            self.assertGreaterEqual(report["blind_attribution_top1"], 0.80, f"Blind attribution too low: {report}")

            r_list = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-contract", "--list-authors"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_list.returncode, 0, r_list.stderr)
            self.assertEqual(json.loads(r_list.stdout)["count"], 36)


    def test_06_trained_16d_style_calibrator_model_loaded_and_discriminates(self):
        m = style_contract.load_calibrator_model()
        self.assertIsNotNone(m)
        self.assertLessEqual(m["cv_5fold"]["human_fpr"], 0.025)
        bad_v = style_contract.extract_mechanism_12d(BAD_AI_CAUSAL_SAMPLE)["vector_16d"]
        chekhov_v = style_contract.extract_mechanism_12d(CHEKHOV_SAMPLE)["vector_16d"]
        p_bad = style_contract.predict_generic_ai_prob(bad_v, m)
        p_good = style_contract.predict_generic_ai_prob(chekhov_v, m)
        self.assertIsNotNone(p_bad)
        self.assertIsNotNone(p_good)
        self.assertGreater(p_bad, p_good)


    def test_07_evidence_tiers_and_default_16d_style_route(self):
        tiers = style_contract.load_style_contracts()
        counts = {"A": 0, "B": 0, "C": 0}
        for name, c in tiers.items():
            t = c.get("evidence_tier")
            self.assertIn(t, ("A", "B", "C"), f"Missing evidence_tier for {name}")
            counts[t] += 1
        self.assertEqual(counts, {"A": 5, "B": 31, "C": 0})
        r_list = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-contract", "--list-authors"],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_list.returncode, 0, r_list.stderr)
        payload = json.loads(r_list.stdout)
        self.assertEqual(payload["evidence_tier_counts"], {"A": 5, "B": 31, "C": 0})
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "sample.txt"
            f.write_text(CHEKHOV_SAMPLE, encoding="utf-8")
            r_route = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-route", "--file", str(f), "--top-n", "3", "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_route.returncode, 0, r_route.stderr)
            routed = json.loads(r_route.stdout)
            self.assertEqual(routed["method"], "contract_16d_distance_and_compliance")
            self.assertEqual(routed["candidate_pool_size"], 36)
            self.assertEqual(len(routed["top_matches"]), 3)


    def test_08_goldfish_blocker_regressions(self):
        # 1. All 3 A-tier PD originals must pass their own high-pressure contracts
        for author, rel in [("鲁迅", "corpus/10_lu_xun"), ("曹雪芹", "corpus/21_cao_xueqin"), ("萧红", "corpus/32_xiao_hong")]:
            txts = [p.read_text(encoding="utf-8", errors="ignore") for p in sorted((ROOT / rel).glob("*.txt"))]
            rep = style_contract.audit_style_contract("\n\n".join(txts), author, pressure="high")
            self.assertTrue(rep["passed"], f"A-tier PD author {author} failed own contract: {rep['violations']}")
            self.assertTrue(rep.get("calibrator_advisory_only"))

        # 2. style-route default text output (no --json) and --mode fingerprint6 must not crash
        sample_p = ROOT / "examples" / "ab_eval" / "00_raw_ai.txt"
        r_txt = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-route", "--file", str(sample_p)],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_txt.returncode, 0, r_txt.stderr)
        self.assertIn("16D CONTRACT ROUTE", r_txt.stdout)

        r_fp6 = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-route", "--file", str(sample_p), "--mode", "fingerprint6", "--json"],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_fp6.returncode, 0, r_fp6.stderr)
        self.assertEqual(json.loads(r_fp6.stdout)["method"], "fingerprint_6d_euclidean")

        # 3. style-contract unknown author & missing file must exit 2
        r_unk = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-contract", "--author", "不存在的作家", "--file", str(sample_p)],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_unk.returncode, 2)
        r_miss = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-contract", "--author", "鲁迅", "--file", "/tmp/writseal_no_such_file_999.txt"],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_miss.returncode, 2)

        # 4. 鲁迅 built-in PD 6D baseline must be non-zero without corpus fallback
        pd_data = json.loads((ROOT / "ai_fixed" / "data" / "pd_author_style_baselines.json").read_text(encoding="utf-8"))
        lx6 = pd_data["chinese_pd_authors"]["鲁迅"]["style_profile_6d"]
        self.assertGreater(lx6["avg_sentence_len"], 0.0)
        self.assertGreater(lx6["sentence_length_cv"], 0.0)


    def test_09_business_features_domain_classifier_and_thresholds(self):
        import hashlib
        # 1. Lexicon-backed 3 business features + false-positive regex guards
        lex = style_contract.load_business_domain_lexicon()
        self.assertIn("business_features", lex)
        self.assertIn("domain_classifier", lex)
        biz_human = "2024年第三季度，腾讯控股在上海发布财报，云服务营收同比增长18.5%至120亿元，华南地区客户回款周期缩短至30天。"
        biz_ai = "面对市场机遇，公司持续优化战略布局，全面赋能生态闭环，进一步提升核心竞争力，推动业务实现显著增长与高质量发展。"
        f_hu = style_contract.extract_business_features(biz_human)
        f_ai = style_contract.extract_business_features(biz_ai)
        self.assertGreater(f_hu["business_numeric_per_1k"], 0.0)
        self.assertGreater(f_hu["business_entity_anchor_per_1k"], 0.0)
        self.assertEqual(f_hu["business_hollow_buzz_per_1k"], 0.0)
        self.assertGreater(f_ai["business_hollow_buzz_per_1k"], 20.0)

        # Everyday nouns / colloquial counts must not trigger business numeric or entity anchors
        everyday = "一天走了三万步，一家人十成把握，两座山间红苹果落满地，黑蚂蚁爬过晒小米的竹席，可是银行门关了，城东边的那家老旧汽车也熄火了。"
        f_ev = style_contract.extract_business_features(everyday)
        self.assertEqual(f_ev["business_numeric_per_1k"], 0.0, f"Unexpected numeric hit: {f_ev}")
        self.assertEqual(f_ev["business_entity_anchor_per_1k"], 0.0, f"Unexpected entity hit: {f_ev}")

        # 2. Domain classifier: Traditional Chinese, non-double-counting substring, ASCII case-insensitivity, tie fallback
        d_biz = style_contract.classify_text_domain(biz_human)
        self.assertEqual(d_biz["domain"], "business")
        self.assertTrue(d_biz["confident"])
        self.assertFalse(d_biz["domain_fallback"])

        d_trad = style_contract.classify_text_domain("可口可樂公司宣佈以24億美元收購匯源果汁，涉及股權重組與財報披露。")
        self.assertEqual(d_trad["domain"], "business")
        self.assertFalse(d_trad["domain_fallback"])

        # "净利润" must count as 1 unique match, not 3 (净利润/净利/利润)
        d_sub = style_contract.classify_text_domain("他只提了一句净利润，其余都在讲家常琐事。")
        self.assertEqual(d_sub["business_hits"], 1)
        self.assertTrue(d_sub["domain_fallback"])

        # ASCII case-insensitive with word boundaries (ipo/kpi match; android does not match roi)
        d_ascii = style_contract.classify_text_domain("团队正在筹备 ipo 路演并复核季度 kpi 达成情况。")
        self.assertEqual(d_ascii["domain"], "business")
        d_android = style_contract.classify_text_domain("他拿出一部 android 手机在雨中拍照。")
        self.assertEqual(d_android["business_hits"], 0)

        d_wn = style_contract.classify_text_domain("他盘膝吞下丹药，引动灵气冲破筑基境界，宗门长老微微颔首。")
        self.assertEqual(d_wn["domain"], "webnovel")
        self.assertFalse(d_wn["domain_fallback"])

        # Exact tie between business and webnovel hits must fall back to global threshold
        d_tie = style_contract.classify_text_domain("宗门长老正在核对季度财报与营收，同时分发丹药。")
        self.assertEqual(d_tie["domain"], "other")
        self.assertTrue(d_tie["domain_fallback"])

        # 3. Domain-conditioned threshold selection & model_sha256_16 integrity
        m = style_contract.load_calibrator_model()
        self.assertIsNotNone(m)
        self.assertEqual(m["threshold"], 0.57)
        self.assertEqual(m["domain_thresholds"]["other"], 0.57)
        self.assertEqual(m["domain_thresholds"]["webnovel"], 0.57)
        self.assertGreater(m["domain_thresholds"]["business"], 0.57)
        m_copy = {k: v for k, v in m.items() if k != "model_sha256_16"}
        expected_sha = hashlib.sha256((json.dumps(m_copy, ensure_ascii=False, indent=2) + "\n").encode("utf-8")).hexdigest()[:16]
        self.assertEqual(m["model_sha256_16"], expected_sha)

        sel_biz = style_contract.select_calibrator_threshold(biz_human, m)
        sel_amb = style_contract.select_calibrator_threshold("昨夜下了大雨，他推开木门走进巷子，想起去年签的那份合同。", m)
        self.assertEqual(sel_biz["threshold"], m["domain_thresholds"]["business"])
        self.assertEqual(sel_amb["threshold"], 0.57)
        self.assertEqual(sel_amb["threshold_source"], "global_fallback")

        # 4. audit_style_contract & CLI text output expose domain-conditioned advisory calibrator
        rep = style_contract.audit_style_contract(biz_human, "契诃夫", pressure="normal")
        self.assertIn("calibrator_threshold_source", rep)
        self.assertIn("calibrator_advisory_flagged", rep)
        self.assertEqual(rep["calibrator_domain"], "business")
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "biz.txt"
            fp.write_text(biz_human, encoding="utf-8")
            r_cli = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-contract", "--author", "契诃夫", "--file", str(fp)],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_cli.returncode, 0, r_cli.stderr)
            self.assertIn("域条件校准参考", r_cli.stdout)
            self.assertIn("domain_business", r_cli.stdout)

        # 5. Feature-only business corpus lives outside ai_fixed/data (excluded from MIT wheel) with zero overlap
        self.assertFalse((ROOT / "ai_fixed" / "data" / "business_calibrator_features.json").exists())
        bf = json.loads((ROOT / "benchmarks" / "data" / "business_calibrator_features.json").read_text(encoding="utf-8"))
        self.assertFalse(bf["source_text_stored"])
        self.assertTrue(bf["ood_55_guard_excluded"])
        # OOD 55 was used for L2 selection and must be downgraded from zero_touch to touched_dev_guard
        self.assertFalse(m["ood_human_guard_eval"]["zero_touch_test"])
        self.assertEqual(m["ood_human_guard_eval"]["split_role"], "touched_dev_guard")
        self.assertTrue(m["new_business_holdout_eval"]["zero_touch_test"])
        self.assertEqual(m["new_business_holdout_eval"]["split_role"], "zero_touch_validation")
        self.assertGreaterEqual(len(bf["train_human_business"]), 20)
        self.assertGreaterEqual(len(bf["train_ai_business"]), 20)
        self.assertGreaterEqual(len(bf["holdout_human_business"]), 10)
        self.assertGreaterEqual(len(bf["holdout_ai_business"]), 10)
        tr_ids = {x["pageid"] for x in bf["train_human_business"]}
        ho_ids = {x["pageid"] for x in bf["holdout_human_business"]}
        self.assertEqual(len(tr_ids & ho_ids), 0)


    def test_10_b_tier_deepening_subtiers_confusables_directives_and_separability(self):
        contracts = style_contract.load_style_contracts()
        subtiers = {}
        for name, spec in contracts.items():
            st = spec.get("evidence_subtier")
            subtiers[st] = subtiers.get(st, 0) + 1
            self.assertGreaterEqual(len(spec.get("confusable_neighbors") or []), 1, name)
            self.assertTrue(spec.get("differentiation_rule"), name)
            self.assertGreaterEqual(len(spec.get("directive_templates") or {}), 2, name)
            self.assertFalse(spec.get("source_text_stored"), name)
            if st in ("B1_foreign_pd_structural", "A2_pd_translation"):
                base = spec.get("source_pd_structural_baseline") or {}
                self.assertIn(base.get("source_lang"), ("en", "ja"), name)
                self.assertGreater(base.get("sentence_count", 0), 5, name)
                self.assertGreater(base.get("sentence_length_cv", 0.0), 0.0, name)
            else:
                self.assertNotIn("source_pd_structural_baseline", spec, name)
        self.assertEqual(subtiers, {
            "A_cn_pd_calibrated": 3,
            "A2_pd_translation": 2,
            "B1_foreign_pd_structural": 12,
            "B2_copyright_technique_only": 19,
        })
        # High-pressure prompt injects confusable-neighbor differentiation rule
        hp_camus = style_contract.compile_author_contract_prompt("加缪", pressure="high")
        self.assertIn("近亲防串味红线", hp_camus)
        self.assertIn("契诃夫", hp_camus)
        # B-tier pairwise 16D centroid separability: zero <0.15 collisions among B-tier authors
        b_names = sorted(k for k, v in contracts.items() if v.get("evidence_tier") == "B")
        centroids = {a: style_contract.contract_target_centroid(a) for a in b_names}
        min_b_dist = min(
            style_contract.compute_12d_distance(centroids[a], centroids[b])
            for i, a in enumerate(b_names) for b in b_names[i + 1:]
        )
        self.assertGreaterEqual(min_b_dist, 0.15, f"B-tier centroid collision detected: {min_b_dist}")


    def test_11_history_nonfiction_domain_classification_v3(self):
        hist_txt = "据史载，该朝代于年号初年颁布诏书，总督与太守按奏折条陈推进变法，后世史官编年考证并刻于碑刻实录。"
        cls = style_contract.classify_text_domain(hist_txt)
        self.assertEqual(cls["domain"], "history_nonfiction")
        self.assertTrue(cls["confident"])
        self.assertFalse(cls["domain_fallback"])
        self.assertGreaterEqual(cls["history_hits"], 2)


    def test_12_a2_pd_translation_calibration_integrity(self):
        contracts = style_contract.load_style_contracts()
        a2_authors = sorted(k for k, v in contracts.items() if v.get("evidence_subtier") == "A2_pd_translation")
        self.assertEqual(a2_authors, ["王尔德", "芥川龙之介"])
        for author in a2_authors:
            spec = contracts[author]
            self.assertEqual(spec["evidence_tier"], "A", author)
            cal = spec.get("pd_translation_calibration") or {}
            self.assertGreaterEqual(cal.get("total_cjk_chars", 0), 2500, author)
            sources = cal.get("sources") or []
            self.assertGreaterEqual(len(sources), 1, author)
            texts = []
            for src in sources:
                self.assertLessEqual(src["translator_death_year"], 1955, f"Non-PD translator for {author}: {src}")
                p = ROOT / src["path"]
                self.assertTrue(p.exists(), f"Missing PD translation corpus file: {p}")
                texts.append(p.read_text(encoding="utf-8").strip())
            combined = "\n\n".join(texts)
            audit = style_contract.audit_style_contract(combined, author)
            mech_viols = [v for v in audit["violations"] if v["code"] != "STYLE_ANTI_PATTERN"]
            self.assertEqual(mech_viols, [], f"{author} PD translation failed mechanism targets: {mech_viols}")

if __name__ == "__main__":
    unittest.main()
