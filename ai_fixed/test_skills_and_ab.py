import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestSkillsAndABFramework(unittest.TestCase):
    def test_01_all_28_skills_present_with_references_and_thick_story_tools(self):
        skills_dir = os.path.join(ROOT, "03-进阶Skills完整版")
        skill_mds = sorted(glob.glob(os.path.join(skills_dir, "*", "SKILL.md")))
        self.assertEqual(len(skill_mds), 28)
        story_mds = [p for p in skill_mds if os.path.basename(os.path.dirname(p)).startswith("story-")]
        self.assertEqual(len(story_mds), 8)
        for p in story_mds:
            lines = _read(p).splitlines()
            self.assertGreaterEqual(len(lines), 80, f"{p} has only {len(lines)} lines")
            refs = glob.glob(os.path.join(os.path.dirname(p), "references", "*.md"))
            self.assertTrue(refs, f"{p} missing references/*.md")

    def test_02_ab_eval_framework_runs_and_reports_honest_live_status(self):
        res = subprocess.run(
            [sys.executable, "-B", os.path.join(ROOT, "ab_eval.py"), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["version"], "v8.2.6")
        self.assertIn("未验证", data["live_llm_ab_status"])
        by_stage = {e["stage"]: e for e in data["entries"]}
        self.assertLess(by_stage["with_skills"]["reference_score"], by_stage["without_skills"]["reference_score"])
        self.assertLess(by_stage["with_skills"]["emotion_per_1k"], by_stage["without_skills"]["emotion_per_1k"])

    def test_03_readme_dehyped_no_banned_claims_and_version_v824_synced(self):
        readme = _read(os.path.join(ROOT, "README.md"))
        changelog = _read(os.path.join(ROOT, "CHANGELOG.md"))
        cfg = json.loads(_read(os.path.join(ROOT, "config", "lint_config.json")))
        self.assertIsNone(re.search(r"零漏报|零漏報|双0|雙0|检测器|檢測器", readme))
        self.assertNotIn("115/115", readme)
        self.assertIn("v8.2.6", readme)
        self.assertIn("## [v8.2.6]", changelog)
        self.assertEqual(cfg["_schema_version"], "8.2.6")

    def test_04_novel_memory_continuity_check_extract_and_detect(self):
        nm = os.path.join(ROOT, "ai_fixed", "novel_memory.py")
        self.assertTrue(os.path.isfile(nm), "ai_fixed/novel_memory.py must exist as optional tool")
        with tempfile.TemporaryDirectory() as td:
            ch_dir = os.path.join(td, "chapters")
            os.makedirs(ch_dir)
            with open(os.path.join(ch_dir, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("第1章：2024年3月10日，林默住在城东旧楼，他左手戴着一枚银戒。王明说他从未离开过上海。")
            with open(os.path.join(ch_dir, "ch02.txt"), "w", encoding="utf-8") as f:
                f.write("第2章：2024年3月5日，林默走出门口。王鸣笑着打招呼，他左手并无戒指。")
            mem_json = os.path.join(td, "memory.json")
            r1 = subprocess.run(
                [sys.executable, "-B", nm, "extract", "--dir", ch_dir, "--out", mem_json],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertTrue(os.path.isfile(mem_json))
            r2 = subprocess.run(
                [sys.executable, "-B", nm, "check", "--memory", mem_json],
                capture_output=True, text=True, check=False,
            )
            self.assertIn(r2.returncode, (0, 1), r2.stderr)
            self.assertTrue(len((r2.stdout + r2.stderr).strip()) > 0)

    def test_05_no_broken_deleted_script_references_in_docs_or_skills(self):
        deleted_scripts = [
            "novel_workflow.py",
            "benchmark_cross_model.py",
            "benchmark_voices.py",
            "benchmark_ai_train_79.py",
        ]
        targets = (
            [os.path.join(ROOT, f) for f in ["README.md", "SELECTION.md", "COMPATIBILITY.md"]]
            + sorted(glob.glob(os.path.join(ROOT, "docs", "*.md")))
            + sorted(glob.glob(os.path.join(ROOT, "03-进阶Skills完整版", "*", "SKILL.md")))
        )
        for path in targets:
            txt = _read(path)
            for dead in deleted_scripts:
                self.assertNotIn(dead, txt, f"Stale reference to deleted {dead} in {path}")

    def test_06_changelog_strict_reverse_order(self):
        cl = _read(os.path.join(ROOT, "CHANGELOG.md"))
        headers = re.findall(r"^## \[v(\d+\.\d+\.\d+)\]", cl, re.M)
        self.assertGreaterEqual(len(headers), 4)
        self.assertEqual(headers[0], "8.2.6")
        self.assertEqual(headers[1], "8.2.5")
        self.assertEqual(headers[2], "8.2.4")
        self.assertEqual(headers[3], "8.2.3")


    def test_07_ab_eval_dry_run_live_mock_http_and_blind_scoring(self):
        import http.server
        import threading

        # 1. Dry-run offline check across all 20 tasks
        r_dry = subprocess.run(
            [sys.executable, "-B", os.path.join(ROOT, "ab_eval.py"), "--dry-run", "--limit", "20"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_dry.returncode, 0, r_dry.stderr)
        dry_data = json.loads(r_dry.stdout)
        self.assertEqual(dry_data["task_count"], 20)

        # 2. Local mock HTTP server simulating OpenAI-compatible & Anthropic responses
        class _MockHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                is_anthropic = "x-api-key" in self.headers
                sys_prompt = body.get("system", "") if is_anthropic else body["messages"][0]["content"]
                has_skill = "目标作家技法规范" in sys_prompt
                text = (
                    "窗台上的铁皮杯凉了，他把半截烟按进灰里，推门走到雨中。"
                    if has_skill
                    else "他心中涌起一阵莫名的悲伤，空气仿佛凝固了，终于明白这就是人生的意义。"
                )
                resp = (
                    {"content": [{"type": "text", "text": text}]}
                    if is_anthropic
                    else {"choices": [{"message": {"content": text}}]}
                )
                raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = http.server.HTTPServer(("127.0.0.1", 0), _MockHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory() as td:
                env = dict(os.environ, OPENAI_API_KEY="mock-key", ANTHROPIC_API_KEY="mock-key")
                # Test OpenAI-compatible path (4 tasks)
                out_oa = os.path.join(td, "oa")
                r_live = subprocess.run(
                    [
                        sys.executable, "-B", os.path.join(ROOT, "ab_eval.py"),
                        "--live", "--provider", "openai", "--model", "mock-gpt",
                        "--base-url", f"http://127.0.0.1:{port}/v1/chat/completions",
                        "--limit", "4", "--seed", "7", "--out-dir", out_oa,
                    ],
                    capture_output=True, text=True, env=env, check=False,
                )
                self.assertEqual(r_live.returncode, 0, r_live.stderr)
                quiz_p = os.path.join(out_oa, "blind_review_quiz.md")
                key_p = os.path.join(out_oa, "blind_review_key.json")
                quiz_txt = _read(quiz_p)
                key_doc = json.loads(_read(key_p))
                # Verify zero arm leakage in blind quiz
                self.assertNotIn("with_skills", quiz_txt)
                self.assertNotIn("without_skills", quiz_txt)
                self.assertEqual(len(key_doc["key"]), 4)

                # Simulate human rater picking the cleaner arm on all 4 tasks
                for qid, meta in key_doc["key"].items():
                    pick = "A" if meta["A"] == "with_skills" else "B"
                    quiz_txt = quiz_txt.replace(f"VERDICT[{qid}]: PENDING", f"VERDICT[{qid}]: {pick}")
                with open(quiz_p, "w", encoding="utf-8") as f:
                    f.write(quiz_txt)

                r_score = subprocess.run(
                    [
                        sys.executable, "-B", os.path.join(ROOT, "ab_eval.py"),
                        "--score-blind", "--quiz", quiz_p, "--key", key_p, "--json",
                    ],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(r_score.returncode, 0, r_score.stderr)
                scored = json.loads(r_score.stdout)
                self.assertEqual(scored["skills_wins"], 4)
                self.assertEqual(scored["win_rate_excluding_ties_pct"], 100.0)
                self.assertAlmostEqual(scored["two_sided_sign_test_p_value"], 0.125, places=4)

                # Test Anthropic protocol path (1 task)
                out_an = os.path.join(td, "an")
                r_an = subprocess.run(
                    [
                        sys.executable, "-B", os.path.join(ROOT, "ab_eval.py"),
                        "--live", "--provider", "anthropic", "--model", "mock-claude",
                        "--base-url", f"http://127.0.0.1:{port}/v1/messages",
                        "--limit", "1", "--out-dir", out_an,
                    ],
                    capture_output=True, text=True, env=env, check=False,
                )
                self.assertEqual(r_an.returncode, 0, r_an.stderr)
        finally:
            server.shutdown()
            server.server_close()


    def test_08_modular_style_tools_and_corpus_audit_honest_en_na(self):
        # 1. Verify ai_fixed/style_tools.py exists & enforce function-level (lines, complexity) ratchet on sepia_lint.py
        import ast
        from pathlib import Path
        st_path = os.path.join(ROOT, "ai_fixed", "style_tools.py")
        lint_path = os.path.join(ROOT, "ai_fixed", "sepia_lint.py")
        self.assertTrue(os.path.isfile(st_path))
        def _mccabe(fn_node):
            c = 1
            for n in ast.walk(fn_node):
                if isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp, ast.comprehension)):
                    c += 1
                elif isinstance(n, ast.BoolOp):
                    c += len(n.values) - 1
            return c
        ratchet_caps = {
            "compute_score": (118, 17),
            "compute_chinese_four_layers": (106, 20),
        }
        tree = ast.parse(_read(lint_path))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_lines = node.end_lineno - node.lineno + 1
                fn_cc = _mccabe(node)
                max_l, max_cc = ratchet_caps.get(node.name, (80, 20))
                self.assertLessEqual(fn_lines, max_l, f"Ratchet violated (lines): {node.name} has {fn_lines} > {max_l}")
                self.assertLessEqual(fn_cc, max_cc, f"Ratchet violated (cc): {node.name} has {fn_cc} > {max_cc}")

        # 2. Verify corpus_audit.py produces 0 false English anomalies
        r_ca = subprocess.run(
            [sys.executable, "-B", os.path.join(ROOT, "corpus_audit.py")],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_ca.returncode, 0, r_ca.stderr)
        self.assertIn("Low-score anomalies (<65 overall_craft): 0", r_ca.stdout)
        self.assertIn("N/A (英文)", r_ca.stdout)


    def test_09_package_mode_dash_m_version_sync_exit_codes_and_genre_prompts(self):
        # 1. Verify python3 -m ai_fixed.sepia_lint works from repo root for all split subcommands
        cmds = [
            ["route", "--text", "雨夜老宅悬疑推理"],
            ["style-check", "--file", "examples/01_camus.txt", "--pair", "camus_vs_chekhov"],
            ["outline", "--text", "一个落魄侦探在雨夜查案"],
            ["polish", "--file", "examples/00_orig_107.txt"],
            ["scan", "--file", "examples/00_orig_107.txt"],
            ["score", "--file", "examples/00_orig_107.txt"],
        ]
        for sub in cmds:
            r = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", *sub],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r.returncode, 0, f"-m ai_fixed.sepia_lint {sub} failed: {r.stderr}")

        # 2. Verify programmatic import `from ai_fixed import sepia_lint`
        r_imp = subprocess.run(
            [sys.executable, "-B", "-c", "from ai_fixed import sepia_lint; assert sepia_lint.route_text('雨夜悬疑')['top_authors']"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_imp.returncode, 0, r_imp.stderr)

        # 3. Verify --help & polish banner version sync + explicit 0/1/2 exit code doc
        r_help = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "--help"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_help.returncode, 0)
        self.assertIn("v8.2.6", r_help.stdout)
        self.assertIn("退出码约定", r_help.stdout)
        r_pol = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "polish", "--file", "examples/00_orig_107.txt"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertIn("v8.2.6", r_pol.stdout)

        # 4. Verify exit code 2 on missing file
        r_miss = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", "nonexistent_file_xyz.txt"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_miss.returncode, 2)

        # 5. Verify prompts_20.json genre matching (no urban romance -> asimov, no wuxia -> tolstoy)
        p20 = json.loads(_read(os.path.join(ROOT, "examples", "ab_eval", "prompts_20.json")))
        by_src = {t["source_file"]: t["target_skill"] for t in p20["tasks"]}
        self.assertEqual(by_src["blindtest/ai/a01_urban_romance.txt"], "sepia-austen")
        self.assertEqual(by_src["blindtest/ai/a02_scifi_station.txt"], "sepia-asimov")
        self.assertEqual(by_src["blindtest/ai/a19_std_wuxia.txt"], "sepia-jin-yong")
        self.assertEqual(len(set(by_src.values())), 20)


    def test_10_ab_eval_does_not_truncate_base_logic_or_author_skill(self):
        from pathlib import Path
        import ab_eval
        tasks = json.loads((Path(ROOT) / "examples" / "ab_eval" / "prompts_20.json").read_text(encoding="utf-8"))["tasks"]
        task = tasks[0]
        full_base = (Path(ROOT) / task["base_logic_path"]).read_text(encoding="utf-8-sig")
        full_skill = (Path(ROOT) / task["skill_path"]).read_text(encoding="utf-8-sig")
        prompt = ab_eval._build_skill_system_prompt(task)
        self.assertIn(full_base, prompt, "base_logic SKILL.md was truncated")
        self.assertIn(full_skill, prompt, "author SKILL.md was truncated")
        self.assertGreater(len(prompt), len(full_base) + len(full_skill))

    def test_11_direct_script_w_error_and_ab_score_blind_error(self):
        # Direct script invocation under -W error must not trigger ImportWarning
        for cmd in [
            [sys.executable, "-B", "-W", "error", "ai_fixed/sepia_lint.py", "--version"],
            [sys.executable, "-B", "-W", "error", "ai_fixed/sepia_lint.py", "score", "--text", "普通句子。"],
            [sys.executable, "-B", "-W", "error", "ai_fixed/novel_memory.py", "--version"],
        ]:
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, f"{cmd} failed: {r.stderr}")
            self.assertNotIn("ImportWarning", r.stderr)

        # ab_eval.py --score-blind with missing files must exit 2 cleanly without Traceback
        r_blind = subprocess.run(
            [sys.executable, "-B", "-W", "error", "ab_eval.py", "--score-blind", "--quiz", "no_q.md", "--key", "no_k.json"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_blind.returncode, 2, f"Expected exit 2, got {r_blind.returncode}: {r_blind.stderr}")
        self.assertNotIn("Traceback", r_blind.stderr)
        self.assertIn("Error:", r_blind.stderr)

        # ab_eval.py --score-blind with non-object key JSON and --dry-run with missing --prompts must exit 2
        with tempfile.TemporaryDirectory() as td:
            q_p = os.path.join(td, "q.md")
            k_p = os.path.join(td, "k.json")
            with open(q_p, "w", encoding="utf-8") as f:
                f.write("# empty")
            with open(k_p, "w", encoding="utf-8") as f:
                f.write("[]")
            r_list = subprocess.run(
                [sys.executable, "-B", "-W", "error", "ab_eval.py", "--score-blind", "--quiz", q_p, "--key", k_p],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_list.returncode, 2, r_list.stderr)
            self.assertNotIn("Traceback", r_list.stderr)

            r_pr = subprocess.run(
                [sys.executable, "-B", "-W", "error", "ab_eval.py", "--dry-run", "--prompts", os.path.join(td, "no.json")],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_pr.returncode, 2, r_pr.stderr)
            self.assertNotIn("Traceback", r_pr.stderr)

    def test_12_no_stale_cli_paths_in_docs_or_skills(self):
        import re
        from pathlib import Path
        stale_re = re.compile(r"\bcli/(?:sepia_lint|novel_memory|config_loader|style_tools|zh_char_tables|data|\*\.py)")
        hits = []
        for p in sorted(Path(ROOT).rglob("*")):
            if not p.is_file() or p.suffix not in {".md", ".py", ".yml", ".yaml", ".toml"}:
                continue
            if "CHANGELOG" in p.name or p.name == "test_skills_and_ab.py" or "__pycache__" in p.parts:
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")
            for idx, line in enumerate(txt.splitlines(), 1):
                if stale_re.search(line):
                    hits.append(f"{p.relative_to(ROOT)}:{idx}")
        self.assertEqual(hits, [], f"Stale cli/ path references found: {hits}")

    def test_13_demon_audit_regressions(self):
        with tempfile.TemporaryDirectory() as td:
            # DEMON-01: ab_eval --prompts path traversal / absolute path rejected (exit 2)
            trav = os.path.join(td, "trav.json")
            with open(trav, "w", encoding="utf-8") as f:
                json.dump({"tasks": [{"id": "T01", "source_file": "/etc/hosts", "base_logic_path": "/etc/hosts", "skill_path": "/etc/hosts", "target_skill": "x"}]}, f)
            r1 = subprocess.run([sys.executable, "-B", "ab_eval.py", "--dry-run", "--prompts", trav], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r1.returncode, 2, r1.stderr)
            self.assertNotIn("Traceback", r1.stderr)

            # DEMON-02: ab_eval --base-url file:// rejected (exit 2)
            r2 = subprocess.run([sys.executable, "-B", "ab_eval.py", "--live", "--provider", "openai_compatible", "--base-url", "file:///etc/hosts", "--limit", "1", "--out-dir", td], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r2.returncode, 2, r2.stderr)
            self.assertNotIn("Traceback", r2.stderr)

            # DEMON-03 & DEMON-07: novel_memory natural chapter sort (ch1, ch2, ch10) + invalid date 2024-02-30 rejected
            ch_dir = os.path.join(td, "chs")
            os.makedirs(ch_dir)
            with open(os.path.join(ch_dir, "ch1.txt"), "w", encoding="utf-8") as f:
                f.write("2024年2月30日，张三来到京城。")
            with open(os.path.join(ch_dir, "ch2.txt"), "w", encoding="utf-8") as f:
                f.write("2024年3月1日，张三买了剑。")
            with open(os.path.join(ch_dir, "ch10.txt"), "w", encoding="utf-8") as f:
                f.write("2024年3月10日，张三离开。")
            mem_out = os.path.join(td, "mem.json")
            r3 = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.novel_memory", "extract", "--dir", ch_dir, "--out", mem_out], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r3.returncode, 0, r3.stderr)
            mem = json.loads(_read(mem_out))
            self.assertEqual([t["file"] for t in mem["timeline"]], ["ch1.txt", "ch2.txt", "ch10.txt"])
            self.assertIsNone(mem["timeline"][0]["iso_date"])
            r3c = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.novel_memory", "check", "--memory", mem_out, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r3c.returncode, 0, r3c.stderr)
            self.assertEqual(json.loads(r3c.stdout)["error_count"], 0)

            # DEMON-04: ab_eval --resume on corrupt checkpoint exits 2 without Traceback
            res_dir = os.path.join(td, "res")
            os.makedirs(res_dir)
            with open(os.path.join(res_dir, "ab_live_results.json"), "w", encoding="utf-8") as f:
                f.write("{corrupt")
            r4 = subprocess.run([sys.executable, "-B", "ab_eval.py", "--live", "--provider", "openai_compatible", "--resume", "--limit", "1", "--out-dir", res_dir], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r4.returncode, 2, r4.stderr)
            self.assertNotIn("Traceback", r4.stderr)

            # DEMON-05: score_blind rejects invalid winner mapping (exit 2)
            q_f = os.path.join(td, "q.md")
            k_f = os.path.join(td, "k.json")
            with open(q_f, "w", encoding="utf-8") as f:
                f.write("VERDICT[Q01]: A\n")
            with open(k_f, "w", encoding="utf-8") as f:
                json.dump({"key": {"Q01": {"A": "typo_value", "B": "without_skills", "target_skill": "s"}}}, f)
            r5 = subprocess.run([sys.executable, "-B", "ab_eval.py", "--score-blind", "--quiz", q_f, "--key", k_f], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r5.returncode, 2, r5.stderr)
            self.assertNotIn("Traceback", r5.stderr)

            # DEMON-06: ab_eval --limit -1 / 0 rejected (exit 2)
            for bad_lim in ("-1", "0"):
                r6 = subprocess.run([sys.executable, "-B", "ab_eval.py", "--dry-run", "--limit", bad_lim], cwd=ROOT, capture_output=True, text=True, check=False)
                self.assertEqual(r6.returncode, 2, r6.stderr)

    def test_14_v826_entry_fixes_json_unification_and_overlap(self):
        with tempfile.TemporaryDirectory() as td:
            # 1. GBK / GB18030 file decoded cleanly; undecodable binary exits 2
            gbk_f = os.path.join(td, "gbk.txt")
            with open(gbk_f, "wb") as f:
                f.write("她眼底闪过一丝悲伤，空气仿佛凝固了，心中涌起一股莫名的情绪。".encode("gb18030"))
            r_gbk = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", gbk_f, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_gbk.returncode, 0, r_gbk.stderr)
            d_gbk = json.loads(r_gbk.stdout)
            self.assertEqual(d_gbk["file_count"], 1)
            self.assertEqual(len(d_gbk["files"]), 1)
            gbk_item = d_gbk["files"][0]
            self.assertEqual(gbk_item["meter"]["distinct_sentences"], 1)
            self.assertEqual(gbk_item["meter"]["rule_overlap"], 1)
            self.assertGreaterEqual(gbk_item["meter"]["hit_count"], 3)

            r_gbk_txt = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", gbk_f], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertIn("涉及 1 句", r_gbk_txt.stdout)

            bin_f = os.path.join(td, "bad.bin")
            with open(bin_f, "wb") as f:
                f.write(b"\xff\xfe\x80\x80\xff\xff")
            r_bin = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", bin_f], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_bin.returncode, 2)
            self.assertNotIn("Traceback", r_bin.stderr)

            # 2. Repeatable --file a --file b (must NOT overwrite a!)
            f_a = os.path.join(td, "a.txt")
            f_b = os.path.join(td, "b.txt")
            with open(f_a, "w", encoding="utf-8") as f:
                f.write("她眼底闪过一丝悲伤，心中涌起一阵酸楚。")
            with open(f_b, "w", encoding="utf-8") as f:
                f.write("普通正常句子。")
            r_rep = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--strict", "--file", f_a, "--file", f_b, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_rep.returncode, 1, "Must flag a.txt even when --file b.txt follows")
            d_rep = json.loads(r_rep.stdout)
            self.assertEqual(d_rep["file_count"], 2)
            self.assertEqual(d_rep["review_recommended_count"], 1)

            # 3. Directory expansion in natural order (ch1, ch2, ch10) + glob expansion
            ch_dir = os.path.join(td, "chapters")
            os.makedirs(ch_dir)
            for nm in ("ch1.txt", "ch2.txt", "ch10.txt"):
                with open(os.path.join(ch_dir, nm), "w", encoding="utf-8") as f:
                    f.write("普通测试句子。")
            r_dir = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", ch_dir, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_dir.returncode, 0, r_dir.stderr)
            d_dir = json.loads(r_dir.stdout)
            self.assertEqual([os.path.basename(x["file"]) for x in d_dir["files"]], ["ch1.txt", "ch2.txt", "ch10.txt"])

            r_glob = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", os.path.join(ch_dir, "*.txt"), "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_glob.returncode, 0, r_glob.stderr)
            self.assertEqual(json.loads(r_glob.stdout)["file_count"], 3)

            # 4. Empty file friendly copy (exit 0 even under --strict)
            emp_f = os.path.join(td, "empty.txt")
            with open(emp_f, "w", encoding="utf-8") as f:
                f.write("")
            r_emp = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--strict", "--file", emp_f], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_emp.returncode, 0)
            self.assertIn("空文件（0 字）", r_emp.stdout)
            self.assertNotIn("0.0/100", r_emp.stdout)

            # 5. Subdirectory named *.md inside chapters/ must be skipped (not crash)
            os.makedirs(os.path.join(ch_dir, "subdir.md"))
            r_dir2 = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", ch_dir, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_dir2.returncode, 0, r_dir2.stderr)
            self.assertEqual(json.loads(r_dir2.stdout)["file_count"], 3)

            # 6. Single-file subcommand (stats) must reject directory with exit 2 (no silent 1st-file truncation)
            r_st_dir = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "stats", "--file", ch_dir], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_st_dir.returncode, 2)
            self.assertNotIn("Traceback", r_st_dir.stderr)

            # 7. novel_memory extract supports GBK/GB18030 chapters & scan --json exposes distinct_sentences/rule_overlap
            gbk_ch_dir = os.path.join(td, "gbk_chs")
            os.makedirs(gbk_ch_dir)
            with open(os.path.join(gbk_ch_dir, "ch1.txt"), "wb") as f:
                f.write("2024年3月1日，张三来到京城。".encode("gb18030"))
            r_nm_gbk = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.novel_memory", "extract", "--dir", gbk_ch_dir, "--out", os.path.join(td, "m_gbk.json")], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_nm_gbk.returncode, 0, r_nm_gbk.stderr)

            r_scan_ov = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--file", gbk_f, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_scan_ov.returncode, 0, r_scan_ov.stderr)
            d_sc = json.loads(r_scan_ov.stdout)
            self.assertEqual(d_sc["file_count"], 1)
            self.assertEqual(d_sc["files"][0]["distinct_sentences"], 1)
            self.assertEqual(d_sc["files"][0]["rule_overlap"], 1)

            # 8. novel_memory skips subdir named *.txt & sepia-lint deduplicates relative+absolute paths to same file
            os.makedirs(os.path.join(gbk_ch_dir, "fake.txt"))
            r_nm_sub = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.novel_memory", "extract", "--dir", gbk_ch_dir, "--out", os.path.join(td, "m_gbk2.json")], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_nm_sub.returncode, 0, r_nm_sub.stderr)

            rel_ex = "examples/00_orig_107.txt"
            abs_ex = os.path.realpath(os.path.join(ROOT, rel_ex))
            r_dedup = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--file", rel_ex, "--file", abs_ex, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(r_dedup.returncode, 0, r_dedup.stderr)
            self.assertEqual(json.loads(r_dedup.stdout)["file_count"], 1)

    def test_15_ux_first_screen_invariants_and_baseline_lock(self):
        # 0. BASELINE.txt exists and matches active version
        bl_path = os.path.join(ROOT, "BASELINE.txt")
        self.assertTrue(os.path.isfile(bl_path), "BASELINE.txt missing")
        bl_txt = _read(bl_path)
        self.assertIn("version: 8.2.6", bl_txt)
        self.assertIn("short_min_hits: 2", bl_txt)

        # F1: Short sample (<200 chars) MUST NEVER print /100 scores anywhere on first screen
        short_txt = "她眼底闪过一丝悲伤，空气仿佛凝固了，心中涌起一股莫名的情绪。" + "天" * 20
        r_f1 = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--text", short_txt], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(r_f1.returncode, 0, r_f1.stderr)
        self.assertNotIn("/100", r_f1.stdout, f"F1 regressed: short sample printed /100:\n{r_f1.stdout}")

        # N1: 228 chars with 1 hit (4.39/1k >= 3.0) MUST NOT say "未超返工线"
        n1_txt = "他眼底闪过一丝冷意。" + "天" * 218
        r_n1 = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--text", n1_txt], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(r_n1.returncode, 0, r_n1.stderr)
        self.assertNotIn("未超返工线", r_n1.stdout, f"N1 regressed:\n{r_n1.stdout}")
        self.assertIn("低于复核最少命中数 2 处", r_n1.stdout)

        # F2: >=200 chars score line MUST explicitly state opposite score directions
        self.assertIn("AI味参考(越低越自然)", r_n1.stdout)
        self.assertIn("四维工艺分(越高越完整)", r_n1.stdout)

        # L2: Pure unified JSON envelope (0 duplicate top-level keys) for both score & scan
        r_j_sc = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--text", n1_txt, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
        d_sc = json.loads(r_j_sc.stdout)
        self.assertEqual(set(d_sc.keys()), {"schema_version", "file_count", "review_recommended_count", "failed_files", "files"})
        self.assertNotIn("meter", d_sc)

        r_j_sn = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--text", n1_txt, "--json"], cwd=ROOT, capture_output=True, text=True, check=False)
        d_sn = json.loads(r_j_sn.stdout)
        self.assertEqual(set(d_sn.keys()), {"schema_version", "file_count", "total_hits", "failed_files", "files"})
        self.assertNotIn("hits", d_sn)

        # Ghost-alarm guard: 0-hit Traditional Chinese passage must NEVER trigger review_recommended under --strict
        trad_0hit = ("工廠的車間很大，屋頂很高，幾十台機器排成整齊的幾排，地面是灰色的環氧地坪，工人們穿著統一的藍色工裝，各自守著一個工位。") * 8
        r_tr = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "score", "--strict", "--json", "--text", trad_0hit], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(r_tr.returncode, 0, f"0-hit passage triggered --strict:\n{r_tr.stdout}")
        m_tr = json.loads(r_tr.stdout)["files"][0]["meter"]
        self.assertEqual(m_tr["hit_count"], 0)
        self.assertEqual(m_tr["state"], "clean")

        # Template-prose guard: opening weather cliche + expectation/comfort wrap-up MUST be detected
        tmpl_txt = "清晨的阳光透过窗户洒在书桌上，他收拾好书包走出门。他对未来充满了期待与憧憬，相信只要坚持努力，总会慢慢看到进步。"
        r_tmpl = subprocess.run([sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--json", "--text", tmpl_txt], cwd=ROOT, capture_output=True, text=True, check=False)
        d_tmpl = json.loads(r_tmpl.stdout)
        tmpl_labels = {h["label"] for h in d_tmpl["files"][0]["hits"]}
        self.assertIn("模板化开篇天气/光影起手式", tmpl_labels)
        self.assertIn("模板化期待/平稳励志收尾", tmpl_labels)

    def test_16_repo_wide_quality_ratchet_and_config_sync(self):
        """Lock config/data byte-sync and repo-wide AST function complexity ceilings across all production modules."""
        import ast
        from pathlib import Path

        # 1. Config/data byte-for-byte sync (prevents wheel packaging drift)
        for cfg_name in ("lint_config.json", "authors_config.json"):
            c_repo = (Path(ROOT) / "config" / cfg_name).read_bytes()
            c_pkg = (Path(ROOT) / "ai_fixed" / "data" / cfg_name).read_bytes()
            self.assertEqual(c_repo, c_pkg, f"Config drift detected between config/{cfg_name} and ai_fixed/data/{cfg_name}")

        # 2. Repo-wide AST complexity & bare-except ratchet
        prod_files = [
            Path(ROOT) / "ai_fixed" / fn
            for fn in ("sepia_lint.py", "score_meter.py", "novel_memory.py", "style_tools.py", "outline_recommender.py", "config_loader.py")
        ] + [Path(ROOT) / "ab_eval.py", Path(ROOT) / "chapter_calibration.py"]

        def _cc(node):
            cc = 1
            for ch in ast.walk(node):
                if isinstance(ch, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp, ast.comprehension)):
                    cc += 1
                elif isinstance(ch, ast.BoolOp):
                    cc += len(ch.values) - 1
            return cc

        for pf in prod_files:
            tree = ast.parse(pf.read_text(encoding="utf-8"), filename=str(pf))
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    self.assertIsNotNone(node.type, f"Bare except found in {pf.name}:{node.lineno}")
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    flen = node.end_lineno - node.lineno + 1
                    cc = _cc(node)
                    self.assertLessEqual(flen, 120, f"{pf.name}:{node.name} exceeded 120 lines ({flen})")
                    self.assertLessEqual(cc, 28, f"{pf.name}:{node.name} exceeded CC 28 ({cc})")

if __name__ == "__main__":
    unittest.main()
