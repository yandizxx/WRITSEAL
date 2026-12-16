import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ai_fixed import evaluator, quality_report, structure_probe
from benchmarks import graded_blind_review

ROOT = Path(__file__).resolve().parent.parent


class TestStructureProbeAndRubric(unittest.TestCase):
    def test_01_empty_short_and_boundary_guards(self):
        for sample in ("", "   \n\t  ", "他推开门，雨还在下。", "原来如此。他终于明白。"):
            res = structure_probe.analyze_chapter_structure(sample)
            self.assertTrue(res["advisory_only"])
            self.assertFalse(res["blocking"])
            self.assertEqual(res["status"], "insufficient_length")
            self.assertIsNone(res["sentence_length_cv"])
            self.assertEqual(res["somatic_overload"]["status"], "insufficient_length")
            self.assertFalse(res["somatic_overload"]["advisory_triggered"])
            self.assertFalse(res["ending_tail_closure"]["advisory_triggered"])

        # Zero / negative min_chars must never divide by zero on empty text
        zero_res = structure_probe.scan_somatic_overload("", min_chars=0)
        self.assertEqual(zero_res["status"], "insufficient_length")
        self.assertFalse(zero_res["advisory_triggered"])
        neg_res = structure_probe.analyze_chapter_structure("   ", min_chars=-5)
        self.assertEqual(neg_res["status"], "insufficient_length")

        # tail_chars <= 0 must return 0 scanned (never clamp to 1); non-int raises ValueError
        t0 = structure_probe.scan_ending_tail_closure("测试文本。终于明白。", tail_chars=0)
        self.assertEqual(t0["tail_chars_scanned"], 0)
        self.assertFalse(t0["advisory_triggered"])
        tneg = structure_probe.scan_ending_tail_closure("测试文本。终于明白。", tail_chars=-10)
        self.assertEqual(tneg["tail_chars_scanned"], 0)
        with self.assertRaises(ValueError):
            structure_probe.scan_ending_tail_closure("测试文本。", tail_chars="abc")  # type: ignore[arg-type]

    def test_02_non_chinese_regex_precision_and_ellipsis_cv(self):
        en = " ".join(["This is a plain English sentence without CJK punctuation"] * 12)
        res = structure_probe.analyze_chapter_structure(en)
        self.assertTrue(res["advisory_only"])
        self.assertIsNone(res["sentence_length_cv"])
        self.assertFalse(res["ending_tail_closure"]["advisory_triggered"])

        # False-positive guards: industrial electricity, mystery dialogue "原来如此", financial "当年", parking "倒回"
        fp_text = (
            "车间里的变压器发出嗡鸣，高压电流窜过铜线，仪表盘的指针跳了一下。"
            "财务报表的当年营收比去年低了四个点，老赵把货车倒回停车位，熄了火。"
            "“原来如此，”他合上卷宗，“凶手根本没进过屋。”"
        ) * 4
        fp_res = structure_probe.analyze_chapter_structure(fp_text, min_chars=100)
        self.assertEqual(fp_res["somatic_overload"]["hit_count"], 0)
        self.assertEqual(fp_res["ending_tail_closure"]["hit_count"], 0)
        self.assertEqual(fp_res["temporal_jump_markers"], 0)

        # First-person ending closure true positive
        fp_end = structure_probe.scan_ending_tail_closure("风停了。这一刻我懂了。", tail_chars=50)
        self.assertTrue(fp_end["advisory_triggered"])

        # Ellipsis inside a sentence should not split it into fake micro-fragments
        quoted = (
            "“我……其实……不是那个意思。”他转身走开。"
            "楼道里的灯灭了。雨点打在玻璃上发出闷响。"
        ) * 8
        cv = structure_probe.compute_sentence_length_cv(quoted, min_chars=100)
        self.assertIsNotNone(cv)

    def test_03_somatic_overload_ending_closure_and_cv(self):
        body = (
            "审讯室的日光灯发白。林诚把两份旧记录摊在铁桌上，纸页卷着毛边。"
            "对方盯着桌面，喉咙发紧，胃里翻涌，呼吸一滞，心跳漏了一拍，后背发凉，胸口发闷。"
            "窗外下着连绵的细雨，巷口早点摊的煤炉早就灭了，只有积水沿着水泥沟渠缓缓流过。"
            "三年前的那个冬天，他们也在这间屋子里谈过同一笔账，谁也没先开口。"
            "后来他把茶杯推远了半寸，又重新把卷宗按年份排齐，纸张摩擦发出干涩的沙沙声。"
            "他终于明白，有些遗憾就是青春最好的注脚，一切都会好起来，两人微笑着告别。"
        )
        res = structure_probe.analyze_chapter_structure(body, min_chars=150, tail_chars=120)
        self.assertEqual(res["status"], "ok")
        self.assertIsNotNone(res["sentence_length_cv"])
        self.assertGreaterEqual(res["somatic_overload"]["hit_count"], 5)
        self.assertTrue(res["somatic_overload"]["advisory_triggered"])
        self.assertTrue(res["ending_tail_closure"]["advisory_triggered"])
        self.assertGreaterEqual(res["temporal_jump_markers"], 1)

    def test_04_true_strict_exit_code_isolation(self):
        # >= 350 non-ws chars, ZERO Layer 1 core hits (gate_passed=True), yet triggers BOTH somatic + ending closure
        clean_but_somatic = (
            "傍晚的风从巷口吹过，老周把防盗门锁好，顺手拎起墙角的塑料袋去楼下倒垃圾。"
            "楼梯间的声控灯亮了又灭，三楼的门缝里飘出煎带鱼的味道，隔壁小孩正大声背着乘法口诀。"
            "他走到单元门外的绿桶旁，喉咙发紧，胃里翻涌，呼吸一滞，后背发凉，胸口发闷，心跳漏了一拍。"
            "楼下修车铺的师傅正在收拾扳手和千斤顶，柜台上的旧收音机播着明天的降温预报，说后半夜会有北风。"
            "菜市场收摊的三轮车从窄巷口慢慢拐进来，车斗里堆着捆好的空纸箱和没卖完的白菜帮子。"
            "老周把袋子扔进绿桶，拍了拍手上的灰，沿着台阶一步步往回走，胶底鞋踩在磨平的水泥地上发出轻响。"
            "回到屋里，他拧开水龙头洗了把冷水脸，把灶上凉掉的隔夜茶倒进水槽，换了一撮新的炒青茶叶。"
            "电水壶冒出白汽的时候，他在桌边坐下来翻看这个月的水电账单，算着下个月该交的物业费。"
            "他看着窗外暗下来的天色，这一刻我懂了，一切都会好起来。"
        )
        self.assertGreaterEqual(len(clean_but_somatic), 350)
        rep_without = quality_report.build_unified_quality_report(
            text=clean_but_somatic, strict=True, enable_structure_probe=False
        )
        rep_with = quality_report.build_unified_quality_report(
            text=clean_but_somatic, strict=True, enable_structure_probe=True
        )
        self.assertTrue(rep_without["gate_passed"], f"Expected clean baseline gate_passed=True, got: {rep_without['deterministic_errors']}")
        self.assertTrue(rep_with["gate_passed"])
        self.assertNotIn("structure_advisory", rep_without)
        sa = rep_with["structure_advisory"]
        self.assertTrue(sa["advisory_only"])
        self.assertFalse(sa["blocking"])
        self.assertEqual(sa["somatic_flagged_chapters"], 1)
        self.assertEqual(sa["ending_closure_flagged_chapters"], 1)

        # CLI --strict --structure-probe must still exit 0
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "clean_somatic.txt"
            p.write_text(clean_but_somatic, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "quality-report", "--input", str(p), "--structure-probe", "--strict", "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_05_chapters_dir_multi_chapter_and_distinct_entity_count(self):
        ch_dir = ROOT / "examples" / "novel_chapters"
        rep = quality_report.build_unified_quality_report(
            chapters_dir=ch_dir, enable_structure_probe=True
        )
        sa = rep["structure_advisory"]
        self.assertGreaterEqual(sa["chapter_count"], 2)
        self.assertGreater(sa["distinct_entity_count"], 0)
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.pipeline", "quality-report", "--chapters-dir", str(ch_dir), "--structure-probe", "--json"],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertGreater(data["structure_advisory"]["distinct_entity_count"], 0)

    def test_06_evaluator_structural_rubric_single_and_multi_provider(self):
        preflight = {"core_hit_count": 0, "advisory": {}, "memory_issues": []}
        p_default = evaluator.build_review_prompt("正文内容测试。", preflight)
        p_rubric = evaluator.build_review_prompt("正文内容测试。", preflight, include_structural_rubric=True)
        self.assertNotIn("theme_explicit_1_5", p_default)
        for field in structure_probe.STRUCTURAL_RUBRIC_FIELDS:
            self.assertIn(field, p_rubric)
        self.assertIn("structural_scores", p_rubric)

        fake_reply = json.dumps({
            "verdict": "PASS",
            "is_transition_chapter": False,
            "summary": "无硬伤",
            "findings": [],
            "structural_scores": {
                "theme_explicit_1_5": 2,
                "ending_tidy_1_5": 4,
                "moral_ambiguity_1_5": 3,
                "externalized_char_1_5": 4,
                "recontext_depth_1_5": 2,
                "world_situated_1_5": 3,
            },
        }, ensure_ascii=False)
        captured_prompts = []

        def _fake_api(prov, mod, prompt, **kwargs):
            captured_prompts.append(prompt)
            return fake_reply

        with mock.patch.object(evaluator, "_call_provider_api", side_effect=_fake_api):
            live = evaluator.evaluate_manuscript(
                "正文测试文本。", dry_run=False, provider="openai", model="gpt-4o", include_structural_rubric=True
            )
            self.assertEqual(live["structural_scores"]["ending_tidy_1_5"], 4)
            multi = evaluator.evaluate_multi_provider(
                "正文测试文本。", providers="openai:gpt-4o,gemini:gemini-2.5-pro", include_structural_rubric=True
            )
            self.assertEqual(multi["mode"], "multi_live")
            self.assertGreaterEqual(len(captured_prompts), 3)
            self.assertIn("externalized_char_1_5", captured_prompts[-1])

    def test_07_graded_blind_review_csv_cli_and_scoring_compat(self):
        proto = {
            "human_double_blind_status": {"target_min_kappa_w": 0.70},
            "cases": [
                {"case_id": "c1", "text_sha256": "abc123", "automated_ordinal": 3},
                {"case_id": "c2", "text_sha256": "def456", "automated_ordinal": 0},
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            proto_p = td_p / "proto.json"
            proto_p.write_text(json.dumps(proto, ensure_ascii=False), encoding="utf-8")
            c_def = td_p / "default.csv"
            c_ext = td_p / "extended.csv"
            k_ext = td_p / "extended.key.json"

            # Default API
            graded_blind_review.export_blind_csv(proto, c_def)
            with c_def.open("r", encoding="utf-8-sig") as f:
                h_def = next(csv.reader(f))
            self.assertEqual(h_def, ["blind_id", "text_sha256", "reviewer_grade_Aplus_A_B_C", "reviewer_notes"])

            # CLI --include-structure-cols
            proc = subprocess.run(
                [sys.executable, "-B", str(ROOT / "benchmarks" / "graded_blind_review.py"),
                 "export-blind-sheet", "--protocol", str(proto_p), "--out-csv", str(c_ext),
                 "--key-out", str(k_ext), "--include-structure-cols"],
                cwd=str(ROOT), capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with c_ext.open("r", encoding="utf-8-sig") as f:
                rows_ext = list(csv.reader(f))
            self.assertEqual(rows_ext[0], h_def + list(structure_probe.STRUCTURAL_RUBRIC_FIELDS))

            # Score filled extended CSVs (compat + optional structural_rubric_summary)
            csv_a = td_p / "a.csv"
            csv_b = td_p / "b.csv"
            for out_p in (csv_a, csv_b):
                with out_p.open("w", encoding="utf-8-sig", newline="") as fh:
                    w = csv.writer(fh)
                    w.writerow(rows_ext[0])
                    w.writerow([rows_ext[1][0], rows_ext[1][1], "A+", "ok", "2", "4", "3", "4", "2", "3"])
                    w.writerow([rows_ext[2][0], rows_ext[2][1], "C", "ai", "5", "5", "1", "5", "1", "1"])
            scored = graded_blind_review.score_human_blind_csvs(proto, csv_a, csv_b, key_path=k_ext)
            self.assertTrue(scored["ok"])
            self.assertIn("structural_rubric_summary", scored)
            self.assertEqual(scored["structural_rubric_summary"]["theme_explicit_1_5"]["count"], 4)

    def test_08_standalone_script_execution_no_module_not_found(self):
        sample = ROOT / "examples" / "ab_eval" / "00_raw_ai.txt"
        r1 = subprocess.run(
            [sys.executable, "-B", str(ROOT / "ai_fixed" / "quality_report.py"),
             "quality-report", "--input", str(sample), "--structure-probe", "--json"],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        d1 = json.loads(r1.stdout)
        self.assertTrue(d1["structure_advisory"]["advisory_only"])

        r2 = subprocess.run(
            [sys.executable, "-B", str(ROOT / "ai_fixed" / "sepia_lint.py"),
             "evaluate", "--file", str(sample), "--dry-run", "--structural-rubric", "--json"],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        d2 = json.loads(r2.stdout)
        self.assertIn("externalized_char_1_5", d2["review_prompt"])


if __name__ == "__main__":
    unittest.main()
