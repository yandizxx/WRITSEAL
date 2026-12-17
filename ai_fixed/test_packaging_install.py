import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestRealVenvInstallationAndWorkOrder(unittest.TestCase):
    """Real venv pip-install & #1-#8 behavioral verification (runs installed CLIs from /tmp)."""

    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory(prefix="ai_fixed_venv_test_")
        cls.td = Path(cls._td.name)
        cls.venv_dir = cls.td / "venv"

        offline_env = dict(os.environ)
        offline_env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        offline_env["PIP_NO_INDEX"] = "1"

        # Prefer --without-pip first to avoid slow ensurepip unpacking when system pip exists
        r_venv = subprocess.run(
            [sys.executable, "-m", "venv", "--without-pip", "--system-site-packages", str(cls.venv_dir)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=60,
        )
        bin_dir = cls.venv_dir / ("Scripts" if os.name == "nt" else "bin")
        ext = ".exe" if os.name == "nt" else ""
        cls.tmp_cwd = tempfile.gettempdir()
        cls.py_bin = bin_dir / f"python{ext}"
        if r_venv.returncode != 0 or subprocess.run(
            [str(cls.py_bin), "-m", "pip", "--version"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, env=offline_env, timeout=30,
        ).returncode != 0:
            r_venv = subprocess.run(
                [sys.executable, "-m", "venv", "--system-site-packages", str(cls.venv_dir)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=60,
            )
        if r_venv.returncode != 0:
            cls._td.cleanup()
            raise RuntimeError(f"venv creation failed: {r_venv.stdout}\n{r_venv.stderr}")

        cls.lint_bin = bin_dir / f"sepia-lint{ext}"
        cls.mem_bin = bin_dir / f"novel-memory{ext}"
        cls.writseal_bin = bin_dir / f"writseal{ext}"
        cls.aifixed_bin = bin_dir / f"ai-fixed{ext}"

        r_inst = subprocess.run(
            [
                str(cls.py_bin), "-m", "pip", "install",
                "--no-build-isolation", "--no-deps", "--no-index",
                "--disable-pip-version-check", "--no-cache-dir",
                str(ROOT),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, env=offline_env, timeout=90,
        )
        if r_inst.returncode != 0:
            cls._td.cleanup()
            raise RuntimeError(f"pip install failed: {r_inst.stdout}\n{r_inst.stderr}")

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_v1_v2_installed_cli_runs_all_subcommands_from_tmp(self):
        self.assertTrue(self.lint_bin.is_file(), "sepia-lint console script not installed")
        self.assertTrue(self.mem_bin.is_file(), "novel-memory console script not installed")
        self.assertTrue(self.writseal_bin.is_file(), "writseal console script not installed")
        self.assertTrue(self.aifixed_bin.is_file(), "ai-fixed console script not installed")

        f_ai = self.td / "ai_sample.txt"
        f_clean = self.td / "clean_sample.txt"
        f_ai.write_text("她眼底闪过一丝悲伤，空气仿佛凝固了，终于明白这就是人生的意义。", encoding="utf-8")
        f_clean.write_text("武松接过碗，一饮而尽，把碗往桌上一墩，起身拿了哨棒往冈上走。", encoding="utf-8")

        subcommands = [
            ["--version"],
            ["scan", "--file", str(f_ai)],
            ["stats", "--file", str(f_ai)],
            ["score", "--file", str(f_ai)],
            ["compare", "--before", str(f_ai), "--after", str(f_clean)],
            ["route", "--text", "雨夜老宅悬疑推理"],
            ["style-check", "--file", str(f_clean), "--pair", "camus_vs_chekhov"],
            ["outline", "--text", "一个落魄侦探在雨夜查案"],
            ["polish", "--file", str(f_ai)],
            ["evaluate", "--dry-run", "--file", str(f_ai), "--json"],
        ]
        for sub in subcommands:
            r = subprocess.run(
                [str(self.lint_bin), *sub],
                cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
            timeout=30,
            )
            self.assertEqual(r.returncode, 0, f"Installed sepia-lint {sub} failed from /tmp: {r.stderr}")

        # Verify installed `writseal` CLI and `ai_fixed.llm_client` import from /tmp
        ch_dir = self.td / "ws_chapters"
        ch_dir.mkdir(exist_ok=True)
        (ch_dir / "ch01.txt").write_text("武松接过碗，一饮而尽，把碗往桌上一墩，起身拿了哨棒往冈上走。", encoding="utf-8")
        r_ws_ver = subprocess.run([str(self.writseal_bin), "--version"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_ws_ver.returncode, 0, f"Installed writseal --version failed: {r_ws_ver.stderr}")
        r_ws_chk = subprocess.run([str(self.writseal_bin), "check", "--dir", str(ch_dir), "--json"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_ws_chk.returncode, 0, f"Installed writseal check failed: {r_ws_chk.stderr}")
        ws_data = json.loads(r_ws_chk.stdout)
        self.assertEqual(ws_data["summary"]["chapter_count"], 1)
        r_ws_v3 = subprocess.run(
            [str(self.writseal_bin), "check", "--dir", str(ch_dir), "--semantic-dry-run", "--state-check", "--json"],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        timeout=30,
        )
        self.assertEqual(r_ws_v3.returncode, 0, f"Installed writseal check --state-check failed: {r_ws_v3.stderr}")
        v3_data = json.loads(r_ws_v3.stdout)
        self.assertEqual(v3_data["schema_version"], "3.5")
        self.assertIn("semantic_v3", v3_data)
        self.assertIn("narrative_state_v2", v3_data)
        self.assertIn("voice_preservation", v3_data)
        self.assertIn("flat_sketch_v15", v3_data)
        r_qr = subprocess.run([str(self.writseal_bin), "quality-report", "--chapters-dir", str(ch_dir)], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_qr.returncode, 0, f"Installed writseal quality-report failed: {r_qr.stderr}")
        self.assertEqual(json.loads(r_qr.stdout)["schema_version"], "writseal.quality_report.v3")
        r_lb = subprocess.run([str(self.writseal_bin), "longform-bench", "--check-gate"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_lb.returncode, 0, f"Installed writseal longform-bench failed: {r_lb.stderr}")
        self.assertTrue(json.loads(r_lb.stdout)["ok"])
        r_mcp = subprocess.run([str(self.writseal_bin), "mcp", "--info"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_mcp.returncode, 0, f"Installed writseal mcp --info failed: {r_mcp.stderr}")
        self.assertIn("mcpServers", json.loads(r_mcp.stdout))
        r_br = subprocess.run([str(self.writseal_bin), "brief", "--dir", str(ch_dir), "--json"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_br.returncode, 0, f"Installed writseal brief failed: {r_br.stderr}")
        self.assertIn("prompt_markdown", json.loads(r_br.stdout))
        r_sc = subprocess.run([str(self.writseal_bin), "style-contract", "--author", "鲁迅", "--file", str(f_clean), "--json"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_sc.returncode, 0, f"Installed writseal style-contract failed: {r_sc.stderr}")
        sc_data = json.loads(r_sc.stdout)
        self.assertIn("calibrator_threshold_source", sc_data)
        r_sr = subprocess.run([str(self.writseal_bin), "style-route", "--file", str(f_clean), "--top-n", "2", "--json"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_sr.returncode, 0, f"Installed writseal style-route failed: {r_sr.stderr}")
        self.assertEqual(len(json.loads(r_sr.stdout)["top_matches"]), 2)
        r_sb_list = subprocess.run([str(self.writseal_bin), "style-blend", "--list-presets"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_sb_list.returncode, 0, f"Installed writseal style-blend --list-presets failed: {r_sb_list.stderr}")
        self.assertEqual(json.loads(r_sb_list.stdout)["count"], 14)
        r_sb_prompt = subprocess.run([str(self.writseal_bin), "style-blend", "--preset", "preset_01_lu_xun_x_wang_zengqi", "--pressure", "high", "--print-prompt"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_sb_prompt.returncode, 0, f"Installed writseal style-blend --print-prompt failed: {r_sb_prompt.stderr}")
        self.assertIn("强压骨肉味融合契约", r_sb_prompt.stdout)
        r_sb_audit = subprocess.run([str(self.writseal_bin), "style-blend", "--bone", "鲁迅", "--flesh", "汪曾祺", "--flavor", "契诃夫", "--file", str(f_ai), "--pressure", "high", "--strict", "--json"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_sb_audit.returncode, 1, f"Installed writseal style-blend --file --strict expected exit 1, got {r_sb_audit.returncode}: {r_sb_audit.stderr}")
        sb_rep = json.loads(r_sb_audit.stdout)
        self.assertEqual(sb_rep["schema_version"], "writseal.style_blend_audit.v1")
        self.assertIn("distance_to_target_16d", sb_rep)
        r_br_blend = subprocess.run([str(self.writseal_bin), "brief", "--dir", str(ch_dir), "--blend-preset", "preset_01_lu_xun_x_wang_zengqi", "--scene-mode", "transition", "--json"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30)
        self.assertEqual(r_br_blend.returncode, 0, f"Installed writseal brief --blend-preset failed: {r_br_blend.stderr}")
        self.assertIn("style_blend", json.loads(r_br_blend.stdout)["style_lock"])
        venv_root = str(self.venv_dir.resolve())
        r_imp = subprocess.run(
            [
                str(self.py_bin), "-c",
                "from pathlib import Path; import ai_fixed; "
                "from ai_fixed import llm_client, pipeline, sepia_lint, semantic_v3, narrative_state_v2, style_profile, model_reliability; "
                "pkg_dir = Path(ai_fixed.__file__).resolve().parent; "
                "leaked = sorted(p.name for p in pkg_dir.glob('test_*.py')); "
                "assert not leaked, f'test files leaked into installed package: {leaked}'; assert not (pkg_dir / 'data' / 'business_calibrator_features.json').exists(), 'CC BY 2.5 training features leaked into MIT wheel'; "
                f"assert str(Path(ai_fixed.__file__).resolve()).startswith({venv_root!r}), ai_fixed.__file__; "
                "assert callable(llm_client.validate_url) and callable(semantic_v3.analyze_semantic_v3) "
                "and callable(narrative_state_v2.analyze_narrative_state_v2)",
            ],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        timeout=30,
        )
        self.assertEqual(r_imp.returncode, 0, f"Installed ai_fixed venv import/origin check failed: {r_imp.stderr}")

    def test_v3_broken_config_exits_2_with_chinese_msg_and_no_traceback(self):
        bad_cfg = self.td / "broken.json"
        bad_cfg.write_text("{not valid json", encoding="utf-8")
        r = subprocess.run(
            [str(self.lint_bin), "score", "--text", "测试文本", "--config", str(bad_cfg)],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        timeout=30,
        )
        self.assertEqual(r.returncode, 2, f"Expected exit 2, got {r.returncode}: {r.stderr}")
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("配置错误", r.stderr)
        err_lines = [ln for ln in r.stderr.splitlines() if ln.strip()]
        self.assertEqual(len(err_lines), 2, f"Expected 2-line diagnostic, got: {err_lines}")

    def test_v4_precommit_multifile_strict_and_missing_file(self):
        f_ai = self.td / "pc_ai.txt"
        f_h1 = self.td / "pc_human_1.md"
        f_h2 = self.td / "pc_human_2.txt"
        f_ai.write_text(
            ("她眼底闪过一丝不易察觉的悲伤，内心掀起了惊涛骇浪，空气仿佛在这一刻凝固了，她终于明白这就是人生的真谛。") * 5,
            encoding="utf-8",
        )
        f_h1.write_text(
            ("林冲扛了花枪，挑着酒葫芦，踏着雪往草料场走。朔风紧，雪花扑面打来，他只把毡笠压低些，顺着小路往庄外行去。") * 5,
            encoding="utf-8",
        )
        f_h2.write_text(
            ("武松接过碗，一饮而尽，把碗往桌上一墩，起身拿了哨棒往冈上走。山道弯斜，枯草在风里响个不停，他只顾迈步。") * 5,
            encoding="utf-8",
        )

        # Single-file strict discrimination
        r_ai = subprocess.run([str(self.lint_bin), "score", "--strict", "--file", str(f_ai)], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        r_hum = subprocess.run([str(self.lint_bin), "score", "--strict", "--file", str(f_h1)], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(r_ai.returncode, 1)
        self.assertEqual(r_hum.returncode, 0)

        # Multi-file pre-commit invocation: two clean files -> 0; clean + AI -> 1; missing -> 2
        r_multi_clean = subprocess.run(
            [str(self.lint_bin), "score", "--strict", "--file", str(f_h1), str(f_h2)],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30,
        )
        self.assertEqual(r_multi_clean.returncode, 0, f"Multi-file clean failed: {r_multi_clean.stdout}\n{r_multi_clean.stderr}")

        r_multi_mixed = subprocess.run(
            [str(self.lint_bin), "score", "--strict", "--file", str(f_h1), str(f_ai)],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30,
        )
        self.assertEqual(r_multi_mixed.returncode, 1, f"Multi-file mixed should exit 1: {r_multi_mixed.stdout}")

        r_scan_mixed = subprocess.run(
            [str(self.lint_bin), "scan", "--strict", "--file", str(f_h1), str(f_ai)],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30,
        )
        self.assertEqual(r_scan_mixed.returncode, 1, f"Multi-file scan mixed should exit 1: {r_scan_mixed.stdout}")

        r_multi_missing = subprocess.run(
            [str(self.lint_bin), "score", "--strict", "--file", str(f_h1), str(self.td / "no_such_file.md")],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30,
        )
        self.assertEqual(r_multi_missing.returncode, 2)

    def test_v6_novel_memory_yearless_dates_and_cross_year_wrap(self):
        cases = [
            ("backward", "第1章：3月5日，他到码头。", "第2章：2月1日，他离开码头。", True),
            ("cross_year", "第1章：12月28日，大雪封路。", "第2章：1月3日，雪停了。", False),
            ("forward", "第1章：3月5日，开张。", "第2章：3月9日，盘账。", False),
        ]
        for label, c1, c2, expect_conflict in cases:
            case_dir = self.td / f"nm_{label}"
            ch_dir = case_dir / "ch"
            ch_dir.mkdir(parents=True, exist_ok=True)
            (ch_dir / "ch01.txt").write_text(c1, encoding="utf-8")
            (ch_dir / "ch02.txt").write_text(c2, encoding="utf-8")
            mem_p = case_dir / "mem.json"

            r1 = subprocess.run(
                [str(self.mem_bin), "extract", "--dir", str(ch_dir), "--out", str(mem_p)],
                cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
            timeout=30,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            mem_data = json.loads(mem_p.read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(mem_data["timeline"]), 2, f"{label}: yearless dates not extracted")

            r2 = subprocess.run(
                [str(self.mem_bin), "check", "--memory", str(mem_p)],
                cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
            timeout=30,
            )
            has_conflict = "timeline_conflict" in r2.stdout
            self.assertEqual(has_conflict, expect_conflict, f"{label}: unexpected conflict={has_conflict}\n{r2.stdout}")

        bad_struct = self.td / "bad_types.json"
        bad_struct.write_text('{"timeline": "not_a_list", "characters": 123}', encoding="utf-8")
        r_bad = subprocess.run([str(self.mem_bin), "check", "--memory", str(bad_struct)], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(r_bad.returncode, 2)
        self.assertNotIn("Traceback", r_bad.stderr)

    def test_v9_version_dynamic_ssot_and_cli_version_flags(self):
        pyproj = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('dynamic = ["version"]', pyproj)
        self.assertIn('attr = "ai_fixed.__version__"', pyproj)
        from ai_fixed.config_loader import get_package_version
        pkg_ver = get_package_version()
        self.assertNotIn(f'version = "{pkg_ver}"', pyproj)
        self.assertIn('requires-python = ">=3.10"', pyproj)

        cfg = json.loads((ROOT / "config" / "lint_config.json").read_text(encoding="utf-8"))
        pkg_cfg = json.loads((ROOT / "ai_fixed" / "data" / "lint_config.json").read_text(encoding="utf-8"))
        ver = cfg["_schema_version"]
        self.assertEqual(ver, pkg_ver)
        self.assertEqual(pkg_cfg["_schema_version"], ver)

        r_ver = subprocess.run([str(self.lint_bin), "--version"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(r_ver.returncode, 0)
        self.assertIn(f"v{ver}", r_ver.stdout)

        r_mver = subprocess.run([str(self.mem_bin), "--version"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(r_mver.returncode, 0)
        self.assertIn(f"v{ver}", r_mver.stdout)

        r_help = subprocess.run([str(self.lint_bin), "--help"], cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertIn(f"v{ver}", r_help.stdout)

        hooks = (ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8")
        self.assertIn(r"files: \.(md|txt)$", hooks)
        self.assertNotIn("types: [text]", hooks)


    def test_tier1_tier2_chapter_dilution_fix_and_20_human_chapters(self):
        # 1. Chapter dilution fix: 3000-char neutral text + 18 clichés MUST trigger 建议人工复核 & exit 1 under --strict
        neutral = "他推开院门，把米袋靠在墙根，弯腰拍掉袖口上的灰。灶台里的柴火还没熄，壶嘴冒着细烟，院外有卖豆腐的梆子声。"
        cliche_line = "她眼底闪过一丝不易察觉的失落。"
        chapter_3k = (neutral * 50) + (cliche_line * 18)
        f_3k = self.td / "chapter_3k_18cliches.txt"
        f_3k.write_text(chapter_3k, encoding="utf-8")
        r_3k = subprocess.run(
            [str(self.lint_bin), "score", "--strict", "--json", "--file", str(f_3k)],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30,
        )
        self.assertEqual(r_3k.returncode, 1, f"3000-char 18-cliche chapter must exit 1: {r_3k.stdout}")
        data = json.loads(r_3k.stdout)
        self.assertEqual(data["schema_version"], "2.0")
        self.assertEqual(data["file_count"], 1)
        item = data["files"][0]
        self.assertEqual(item["meter"]["state"], "review_recommended")
        self.assertGreaterEqual(item["meter"]["density_per_1k"], 3.0)

        # 2. All 20 ~3000-char public-domain human chapters must pass --strict (0/20 FP)
        ch_files = sorted((ROOT / "blindtest" / "human_chapters_20").glob("c*.txt"))
        self.assertEqual(len(ch_files), 20)
        r_20 = subprocess.run(
            [str(self.lint_bin), "score", "--strict", "--file", *[str(p) for p in ch_files]],
            cwd=self.tmp_cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30,
        )
        self.assertEqual(r_20.returncode, 0, f"Human 20 chapters had FP:\n{r_20.stdout}")

if __name__ == "__main__":
    unittest.main()
