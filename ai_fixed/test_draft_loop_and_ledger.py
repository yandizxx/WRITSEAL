import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_fixed import draft_loop, ledger_auto, structure_probe, style_fingerprint
from benchmarks import weak_model_ab_bench

ROOT = Path(__file__).resolve().parent.parent


class TestP0P1ClosedLoopLedgerAndProbes(unittest.TestCase):
    def test_01_p1_adverb_de_density_positive_and_negative(self):
        # Positive: heavy AI adverb/「地」 carpet-bombing
        heavy_adv = (
            "他缓缓地推开门，微微地皱起眉头，轻轻地放下茶杯，静静地看着窗外。"
            "她不由自主地后退半步，下意识地攥紧袖口，冷冷地开口，淡淡地笑了一声。"
            "风轻轻地吹过走廊，灯微微地晃动，他慢慢地转过身，深深地吸了口气，默默地合上笔记本。"
        ) * 5
        pos = structure_probe.scan_adverb_de_density(heavy_adv, min_chars=200)
        self.assertTrue(pos["advisory_only"])
        self.assertFalse(pos["blocking"])
        self.assertEqual(pos["status"], "ok")
        self.assertTrue(pos["advisory_triggered"], f"Expected adverb trigger, got {pos}")

        # Negative: plain concrete human action prose
        plain_human = (
            "老周把钥匙插进锁孔转了两圈，铁门吱呀一声开了。屋里没开灯，桌上放着半碗凉掉的阳春面和一张水电缴费单。"
            "他先把电闸推上去，冰箱嗡地响了一声，灶台上的铝锅里还剩半锅隔夜开水。"
            "楼下修车铺收摊了，巷口有人推着三轮车经过，车轮压过井盖哐当响了两下。"
        ) * 4
        neg = structure_probe.scan_adverb_de_density(plain_human, min_chars=200)
        self.assertEqual(neg["status"], "ok")
        self.assertFalse(neg["advisory_triggered"], f"Unexpected adverb trigger: {neg}")

    def test_02_p1_sensory_sentence_variance_positive_and_negative(self):
        # Positive: mechanical uniform sensory sprinkling (every sentence has ~2 sensory words -> very low Fano)
        uniform_sensory = "。".join([
            "白光照在冰冷铁桌上",
            "黑影落在潮湿砖墙上",
            "寒风吹过粗糙木门边",
            "灰尘飘在昏暗走廊里",
            "闷响传过干燥水泥地",
            "微光照亮泛黄旧纸页",
            "冷雨打在光滑玻璃上",
            "铁锈沾在苍白指尖上",
            "烟雾散在温暖灯光下",
            "湿气漫过坚硬石阶边",
        ] * 4) + "。"
        pos = structure_probe.scan_sensory_sentence_variance(uniform_sensory, min_chars=200)
        self.assertTrue(pos["advisory_only"])
        self.assertFalse(pos["blocking"])
        self.assertEqual(pos["status"], "ok")
        self.assertTrue(pos["advisory_triggered"], f"Expected flat sensory trigger, got {pos}")

        # Negative: bursty human prose (dense scene sentence mixed with plain dialogue/action)
        bursty_human = "。".join([
            "黑沉沉的暴雨砸在锈迹斑斑的铁皮棚顶上，冷风裹着潮湿霉味和焦糊烟气灌进昏暗过道",
            "你什么时候走",
            "明天上午九点",
            "账单核对完了没有",
            "还没，差两张单子",
            "老周把抽屉锁好放进口袋",
            "他坐在木凳上翻看花名册，一页一页核对日期和编号",
            "白炽灯管嗡嗡作响，冷光打在泛黄发潮的旧账本和粗糙红砖墙上，汗味和血腥味混在一起",
            "行，那我先回宿舍",
            "记得把门带上",
        ] * 3) + "。"
        neg = structure_probe.scan_sensory_sentence_variance(bursty_human, min_chars=200)
        self.assertEqual(neg["status"], "ok")
        self.assertFalse(neg["advisory_triggered"], f"Unexpected sensory trigger: {neg}")

    def test_03_p1_round_money_ratio_positive_and_negative(self):
        # Positive: all round numbers (5/5 = 1.0)
        all_round = "他交了五百元押金，又报销了一万元差旅费，买零件花了三百块，预支两千元，结余5000元。"
        pos = structure_probe.scan_round_money_ratio(all_round)
        self.assertTrue(pos["advisory_only"])
        self.assertFalse(pos["blocking"])
        self.assertEqual(pos["status"], "ok")
        self.assertEqual(pos["round_ratio"], 1.0)
        self.assertTrue(pos["advisory_triggered"])

        # Negative: realistic odd-change ledger
        realistic = "差旅单写着36240元，配件零头237.5元，早饭花了七块五毛，车票十三块，邮票八角。"
        neg = structure_probe.scan_round_money_ratio(realistic)
        self.assertEqual(neg["status"], "ok")
        self.assertFalse(neg["advisory_triggered"], f"Unexpected round money trigger: {neg}")

    def test_04_p1_ledger_auto_extract_conflict_and_injection(self):
        ch1 = (
            "1998年7月，红砖楼突发停电。核算科林诚在301室核对36240元设备报销单。"
            "沈砚推门进来要求立刻封箱，林诚拒绝签字并反锁档案柜。"
            "门缝里滑进一张没署名的字条，楼道尽头传来敲门声。"
        )
        facts = {
            "room_no": "301",
            "forbidden_room_nos": ["201"],
            "department": "核算科",
            "forbidden_departments": ["人事科"],
        }
        ledger = ledger_auto.extract_chapter_ledger(
            ch1, chapter_label="ch01", tracked_characters=["林诚", "沈砚"], canonical_facts=facts
        )
        self.assertIn("301室", ledger["rooms"])
        self.assertIn("核算科", ledger["departments"])
        self.assertIn("36240元", ledger["amounts"])
        self.assertGreaterEqual(ledger["character_decisions"]["林诚"], 1)
        self.assertTrue(len(ledger["open_hooks"]) >= 1)

        inj = ledger_auto.format_ledger_injection(ledger)
        self.assertIn("301", inj)
        self.assertIn("核算科", inj)

        # Conflicting draft (201室 + 人事科)
        bad_ch2 = "次日清晨，林诚走进201室，把单子交给了人事科。"
        conflicts = ledger_auto.check_draft_against_ledger(bad_ch2, ledger=ledger)
        types = {c["type"] for c in conflicts}
        self.assertIn("room_no_conflict", types)
        self.assertIn("department_conflict", types)

    def test_05_p0_draft_loop_converges_and_honest_exhaustion(self):
        outline = json.loads((ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json").read_text(encoding="utf-8"))
        spec = dict(outline["chapters"][0])
        spec["canonical_facts"] = outline["canonical_facts"]
        spec["target_cjk_min"] = 300  # scaled target for fast unit test

        # Round 1: weak bare draft (too short + wrong room 201 + wrong dept 人事科)
        weak_r1 = "红砖楼停电了。林诚在201室的人事科看单子，很快就回家睡觉了。"
        # Round 2: fixed draft after Diff-IR feedback
        good_r2 = (
            "盛夏夜里老厂区红砖楼突发停电，核算科办事员林诚点起应急灯，在301室清点季度差旅报销单。"
            "台账翻到第三本时，他发现一笔36240元的设备维护单据缺少副厂长签字，出库日期也比入账晚了两天。"
            "实习生沈砚推开铁门，执意要把账箱立刻封存交差，说科里明天一早就要汇总。"
            "林诚把单据按在玻璃板下，当场拒绝签字，并起身反锁了靠墙的铁皮档案柜。"
            "沈砚沉默片刻，决定留下来一起逐页核对旧凭证，把两本副账摊开在桌面上逐笔比对。"
            "窗外闷雷滚过，楼道尽头忽然响起一阵缓慢的敲门声，门缝底下悄悄塞进半张盖着红章的字条。"
        ) * 2

        calls = []

        def _sim_gen(prompt: str, round_idx: int) -> str:
            calls.append((round_idx, prompt))
            return weak_r1 if round_idx == 1 else good_r2

        res = draft_loop.run_draft_loop(spec, max_rounds=3, generator_fn=_sim_gen)
        self.assertTrue(res["passed"])
        self.assertFalse(res["exhausted_max_rounds"])
        self.assertEqual(res["rounds_executed"], 2)
        self.assertIn("201", calls[1][1])  # Round 2 prompt carried the exact ledger conflict diff
        self.assertIn("CHAR_DEFICIT", calls[1][1])
        self.assertIn("301室", res["updated_ledger"]["rooms"])

        # Exhaustion honesty: never fake pass when generator stays broken
        res_fail = draft_loop.run_draft_loop(spec, max_rounds=2, generator_fn=lambda _p, _r: weak_r1)
        self.assertFalse(res_fail["passed"])
        self.assertTrue(res_fail["exhausted_max_rounds"])
        self.assertEqual(res_fail["rounds_executed"], 2)

    def test_06_p0_weak_model_ab_harness_3_chapters_and_cli(self):
        outline = json.loads((ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json").read_text(encoding="utf-8"))
        # Scale target to 260 chars for fast deterministic harness test
        for ch in outline["chapters"]:
            ch["target_cjk_min"] = 260

        bare_bad = "红砖楼停电了，林诚在201室人事科草草看完账本就下班了。"
        good_map = {
            "ch01": (
                "盛夏夜里老厂区红砖楼突发停电，核算科林诚在301室发现36240元报销单缺副厂长签字。"
                "沈砚坚持封箱，林诚拒绝签字并反锁档案柜，沈砚决定留下复核。楼道忽然传来敲门声与门缝字条。"
            ) * 4,
            "ch02": (
                "次日清晨核算科早会，周科长要求把301室的36240元单据直接并账。"
                "沈砚没有附和，主动拿出出库联原始凭证，林诚拍板拦住周科长签字，两人决定午休前核查。周科长没接话，手摸向档案室钥匙。"
            ) * 4,
            "ch03": (
                "午休时两人在老仓库后门核对原始运单，301室核算科台账里除了大单外，另有一笔237块5毛配件零头被涂改。"
                "沈砚拒绝私下和解，决定把复印件塞进信封递交审计组，林诚点头拍板。门外忽然停下周科长的脚步声与敲门声。"
            ) * 4,
        }

        def _loop_gen(prompt: str, round_idx: int) -> str:
            first_line = prompt.splitlines()[0] if prompt else ''
            for cid, body in good_map.items():
                if cid in first_line:
                    return bare_bad if round_idx == 1 else body
            return bare_bad

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            report = weak_model_ab_bench.run_live_ab(
                outline,
                td_p,
                provider="deepseek",
                model="deepseek-chat",
                max_rounds=2,
                bare_gen_fn=lambda _p: bare_bad,
                loop_gen_fn=_loop_gen,
            )
            self.assertEqual(report["chapter_count"], 3)
            self.assertEqual(report["bare_pass_count"], 0)
            self.assertEqual(report["loop_pass_count"], 3)
            self.assertGreater(report["total_bare_conflicts"], 0)
            self.assertEqual(report["total_loop_conflicts"], 0)
            self.assertTrue((td_p / "ab_diff_report.md").is_file())

            # Smoke test CLI subcommands: draft-diff, draft-loop --dry-run, ledger-sync
            spec_p = td_p / "outline.json"
            spec_p.write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")
            r_diff = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "draft-diff",
                 "--draft", str(td_p / "bare" / "ch01.txt"), "--spec", str(spec_p), "--chapter-id", "ch01", "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_diff.returncode, 0, r_diff.stderr)
            self.assertFalse(json.loads(r_diff.stdout)["passed"])

            r_loop = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "draft-loop",
                 "--spec", str(spec_p), "--chapter-id", "ch01", "--dry-run", "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_loop.returncode, 0, r_loop.stderr)
            self.assertEqual(json.loads(r_loop.stdout)["mode"], "dry_run")

            r_led = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "ledger-sync",
                 "--chapter", str(td_p / "writseal_loop" / "ch01.txt"),
                 "--out-ledger", str(td_p / "sync.ledger.json"), "--print-injection"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_led.returncode, 0, r_led.stderr)
            self.assertIn("301室", r_led.stdout)

    def test_07_fuzzy_room_digits_and_conflict_precision(self):
        self.assertEqual(ledger_auto.normalize_room_digits("三〇一"), "301")
        self.assertEqual(ledger_auto.normalize_room_digits("三零一"), "301")
        self.assertEqual(ledger_auto.normalize_room_digits("叁零壹"), "301")
        self.assertEqual(ledger_auto.normalize_room_digits("二零一"), "201")

        facts = {
            "room_no": "301",
            "forbidden_room_nos": ["201"],
            "department": "核算科",
            "forbidden_departments": ["人事科"],
            "required_terms": ["301", "核算科"],
        }
        # Chinese numeral room 301 must satisfy canonical 301 without false conflict
        ok_text = "林诚在三〇一室核算科整理台账，门牌三零一室的铁牌生了锈。"
        self.assertEqual(ledger_auto.check_draft_against_ledger(ok_text, canonical_facts=facts), [])
        led = ledger_auto.extract_chapter_ledger(ok_text, chapter_label="ch01", canonical_facts=facts)
        self.assertIn("301室", led["rooms"])

        # Chinese numeral forbidden room 201 must still be caught
        bad_text = "林诚走进二〇一室，把核算科的台账放在桌上。"
        conflicts = ledger_auto.check_draft_against_ledger(bad_text, canonical_facts=facts)
        self.assertTrue(any(c["type"] == "room_no_conflict" for c in conflicts), f"Expected conflict, got {conflicts}")

    def test_08_closed_loop_interval_cap_system_leakage_and_lint_clean(self):
        outline = json.loads((ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json").read_text(encoding="utf-8"))
        spec = dict(outline["chapters"][0])
        spec["canonical_facts"] = outline["canonical_facts"]
        spec["target_cjk_min"] = 300
        spec["target_cjk_max"] = 600

        base_good = (
            "盛夏夜里老厂区红砖楼突发停电，核算科林诚在三〇一室核对36240元报销单。"
            "沈砚推门要求封箱，林诚拒绝签字并反锁档案柜，沈砚决定留下逐页复核。"
            "楼道尽头忽然传来缓慢的敲门声，门缝底下塞进半张盖章字条。"
        )
        # 1) CHAR_OVERFLOW when exceeding target_cjk_max
        too_long = base_good * 10
        audit_over = draft_loop.audit_draft_against_spec(too_long, spec)
        self.assertFalse(audit_over["passed"])
        codes_over = {d["code"] for d in audit_over["blocking_gaps"]}
        self.assertIn("CHAR_OVERFLOW", codes_over)

        # 2) Bounded expansion cap feedback on huge deficit
        spec_big = dict(spec, target_cjk_min=4500, target_cjk_max=5500)
        audit_short = draft_loop.audit_draft_against_spec(base_good, spec_big)
        deficit_diffs = [d for d in audit_short["blocking_gaps"] if d["code"] == "CHAR_DEFICIT"]
        self.assertEqual(len(deficit_diffs), 1)
        self.assertLessEqual(audit_short["metrics"]["cjk_chars"] + deficit_diffs[0]["max_recommended_add"], 5500)
        self.assertGreaterEqual(deficit_diffs[0]["max_recommended_add"], audit_short["metrics"]["char_deficit"])

        # 3) SYSTEM_LEAKAGE interception
        leaked = "=== 上一章硬账本 ===\n【结构化差值清单】\n" + (base_good * 4)
        leaks = draft_loop.detect_system_leakage(leaked)
        self.assertTrue(len(leaks) >= 1)
        audit_leak = draft_loop.audit_draft_against_spec(leaked, spec)
        self.assertFalse(audit_leak["passed"])
        self.assertIn("SYSTEM_LEAKAGE", {d["code"] for d in audit_leak["blocking_gaps"]})

        # 4) Optional lint_clean gate (default False stays remind-only; True enforces Layer 1 clean)
        cliche_text = (base_good * 3) + "他不由自主地微微一笑，缓缓地深吸了一口气，空气仿佛凝固了。"
        audit_remind = draft_loop.audit_draft_against_spec(cliche_text, spec, lint_clean=False)
        self.assertNotIn("LINT_CLICHE_HITS", {d["code"] for d in audit_remind["blocking_gaps"]})
        audit_strict_lint = draft_loop.audit_draft_against_spec(cliche_text, spec, lint_clean=True)
        self.assertIn("LINT_CLICHE_HITS", {d["code"] for d in audit_strict_lint["blocking_gaps"]})

    def test_09_stability_trials_10x_harness(self):
        outline = json.loads((ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json").read_text(encoding="utf-8"))
        for ch in outline["chapters"]:
            ch["target_cjk_min"] = 260
            ch["target_cjk_max"] = 900

        bad_r1 = "=== 上一章硬账本 ===\n林诚在201室人事科看了一眼单子就走了。"
        good_r2 = (
            "盛夏夜里老厂区红砖楼突发停电，核算科林诚在三〇一室发现36240元报销单缺副厂长签字。"
            "沈砚坚持封箱，林诚拒绝签字并反锁档案柜，沈砚决定留下复核。楼道忽然传来敲门声与门缝字条。"
        ) * 4

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            summary = weak_model_ab_bench.run_stability_trials(
                outline,
                td_p,
                chapter_id="ch01",
                trials=10,
                max_rounds=3,
                loop_gen_fn=lambda _p, r: bad_r1 if r == 1 else good_r2,
            )
            self.assertEqual(summary["trials"], 10)
            self.assertEqual(summary["passed_trials"], 10)
            self.assertEqual(summary["pass_rate"], 1.0)
            self.assertTrue((td_p / "stability_trials_report.json").is_file())

    def test_10_style_fingerprint_pd_calibration_copyright_safe_build_and_route(self):
        reg = style_fingerprint.load_fingerprint_registry()
        # In-repo PD Chinese authors must have real non-zero calibrated vectors
        for pd_author in ("鲁迅", "曹雪芹", "萧红"):
            self.assertIn(pd_author, reg)
            self.assertEqual(reg[pd_author]["calibration_tier"], "calibrated_pd", f"Expected calibrated PD vector for {pd_author}: {reg[pd_author]}")
            self.assertGreater(reg[pd_author]["vector_6d"]["avg_sentence_len"], 0.0)
            self.assertGreater(reg[pd_author]["vector_6d"]["sentence_length_cv"], 0.0)

        # Uncalibrated copyrighted authors must remain explicitly technique_only
        for cr_author in ("老舍", "张爱玲", "加缪"):
            self.assertIn(cr_author, reg)
            self.assertIsNone(reg[cr_author]["vector_6d"])
            self.assertEqual(reg[cr_author]["calibration_tier"], "technique_only")

        # Copyright-safe local fingerprint builder stores ONLY numeric vector, zero source text
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            src_dir = td_p / "laoshe_local"
            src_dir.mkdir()
            secret_sentinel = "UNIQUE_SENTINEL_PHRASE_MUST_NOT_APPEAR"
            (src_dir / "sample1.txt").write_text(
                f"北平的秋天来得干脆。车夫拉着洋车穿过胡同口，嘴里嘟囔着{secret_sentinel}，脚下却丝毫不慢。"
                "茶馆掌柜把抹布往肩上一搭，笑着问客官今天喝什么茶。风卷着槐树叶打了个旋儿。\n" * 6,
                encoding="utf-8",
            )
            out_fp = td_p / "fp" / "laoshe.json"
            payload = style_fingerprint.build_local_fingerprint("老舍", src_dir, out_fp)
            self.assertFalse(payload["source_text_stored"])
            self.assertTrue(payload["copyright_safe"])
            self.assertEqual(payload["calibration_tier"], "calibrated_local")
            raw_json = out_fp.read_text(encoding="utf-8")
            self.assertNotIn(secret_sentinel, raw_json)

            # Route by fingerprint with extra_dir picks up local 老舍 fingerprint
            sample_draft = (
                "北平的秋天来得干脆。车夫拉着洋车穿过胡同口，嘴里嘟囔着几句闲话，脚下却丝毫不慢。"
                "茶馆掌柜把抹布往肩上一搭，笑着问客官今天喝什么茶。"
            ) * 4
            routed = style_fingerprint.route_by_fingerprint(sample_draft, extra_dir=td_p / "fp", top_n=3)
            self.assertEqual(routed["top_matches"][0]["author"], "老舍")

            # CLI smoke test: fingerprint-build & style-route
            draft_p = td_p / "draft.txt"
            draft_p.write_text(sample_draft, encoding="utf-8")
            r_build = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "fingerprint-build",
                 "--author", "老舍", "--dir", str(src_dir), "--out", str(td_p / "fp2" / "laoshe.json")],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_build.returncode, 0, r_build.stderr)
            self.assertFalse(json.loads(r_build.stdout)["source_text_stored"])

            r_route = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "style-route",
                 "--file", str(draft_p), "--fingerprint-dir", str(td_p / "fp2"), "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_route.returncode, 0, r_route.stderr)
            self.assertEqual(json.loads(r_route.stdout)["top_matches"][0]["author"], "老舍")

    def test_11_draft_loop_style_fingerprint_drift_and_enforce(self):
        outline = json.loads((ROOT / "benchmarks" / "fixtures" / "weak_model_ab_outline.json").read_text(encoding="utf-8"))
        spec = dict(outline["chapters"][0])
        spec["canonical_facts"] = outline["canonical_facts"]
        spec["target_cjk_min"] = 260
        spec["target_cjk_max"] = 1000

        good_text = (
            "盛夏夜里老厂区红砖楼突发停电，核算科林诚在301室发现36240元报销单缺副厂长签字。"
            "沈砚坚持封箱，林诚拒绝签字并反锁档案柜，沈砚决定留下复核。楼道忽然传来敲门声与门缝字条。"
        ) * 4
        # Deliberately distant reference vector
        far_ref = {
            "avg_sentence_len": 8.0,
            "sentence_length_cv": 0.10,
            "dialogue_ratio": 0.85,
            "comma_density": 0.01,
            "short_sentence_ratio": 0.90,
            "lexical_diversity_ttr": 0.95,
        }
        # Default enforce_style=False: reports distance without blocking
        a_remind = draft_loop.audit_draft_against_spec(good_text, spec, style_fp_vec=far_ref, enforce_style=False)
        self.assertTrue(a_remind["passed"])
        self.assertIsNotNone(a_remind["style_fingerprint_report"]["distance"])
        self.assertNotIn("STYLE_FINGERPRINT_DRIFT", {d["code"] for d in a_remind["blocking_gaps"]})

        # enforce_style=True: flags STYLE_FINGERPRINT_DRIFT
        a_enf = draft_loop.audit_draft_against_spec(
            good_text, spec, style_fp_vec=far_ref, enforce_style=True, max_style_distance=0.5
        )
        self.assertFalse(a_enf["passed"])
        self.assertIn("STYLE_FINGERPRINT_DRIFT", {d["code"] for d in a_enf["blocking_gaps"]})


if __name__ == "__main__":
    unittest.main()
