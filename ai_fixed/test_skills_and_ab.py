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
    def test_01_all_skills_present_with_references_and_negentropy_gates(self):
        skills_dir = os.path.join(ROOT, "03-进阶Skills完整版")
        skill_mds = sorted(glob.glob(os.path.join(skills_dir, "*", "SKILL.md")))
        _reg_authors = len(json.loads(_read(os.path.join(ROOT, 'ai_fixed', 'data', 'authors_config.json')))['author_profiles'])
        self.assertEqual(len(skill_mds), _reg_authors + 10)
        story_mds = [p for p in skill_mds if os.path.basename(os.path.dirname(p)).startswith("story-")]
        self.assertEqual(len(story_mds), 10)
        for p in story_mds:
            txt = _read(p)
            sname = os.path.basename(os.path.dirname(p))
            refs = glob.glob(os.path.join(os.path.dirname(p), "references", "*.md"))
            self.assertTrue(refs, f"{p} missing references/*.md")
            if sname == "story-chinese-ai-logic":
                from ai_fixed import brief_compiler
                self.assertLessEqual(len(txt), 2200, f"{p} exceeded negentropy cap ({len(txt)} chars)")
                self.assertIn(brief_compiler.RULE_PRECEDENCE_STACK, txt)
                for sm_key in brief_compiler.SCENE_MODE_PROFILES:
                    self.assertIn(f"`{sm_key}`", txt, f"SKILL.md missing scene_mode `{sm_key}`")
                dt_path = os.path.join(os.path.dirname(p), "references", "deep_theory.md")
                self.assertTrue(os.path.exists(dt_path))
                dt_txt = _read(dt_path)
                for author_name in json.loads(_read(os.path.join(ROOT, "ai_fixed", "data", "authors_config.json")))["author_profiles"]:
                    self.assertIn(f"| **{author_name}** |", dt_txt, f"deep_theory.md missing exemption row for {author_name}")
            else:
                lines = txt.splitlines()
                self.assertGreaterEqual(len(lines), 80, f"{p} has only {len(lines)} lines")
        for sp in sorted(glob.glob(os.path.join(skills_dir, "sepia-*", "SKILL.md"))):
            self.assertNotIn("叠加在 `story-short-write` / `story-scene-polish` 之上", _read(sp), f"{sp} has conflicting skill-stacking instruction")

    def test_02_ab_eval_framework_runs_and_reports_honest_live_status(self):
        res = subprocess.run(
            [sys.executable, "-B", os.path.join(ROOT, "ab_eval.py"), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        from ai_fixed.config_loader import get_package_version
        self.assertEqual(data["version"], f"v{get_package_version()}")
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
        from ai_fixed.config_loader import get_package_version
        pkg_ver = get_package_version()
        self.assertIn(f"v{pkg_ver}", readme)
        self.assertIn(f"## [v{pkg_ver}]", changelog)
        self.assertEqual(cfg["_schema_version"], pkg_ver)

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
        all_headers = re.findall(r"^## \[v(\d+\.\d+\.\d+)\]", cl, re.M)
        self.assertGreaterEqual(len(all_headers), 4)
        from ai_fixed.config_loader import get_package_version
        self.assertEqual(all_headers[0], get_package_version())
        self.assertEqual(len(all_headers), len(set(all_headers)), f"Duplicate versions in CHANGELOG: {all_headers}")
        sections = cl.split("### Legacy Pre-Reset History", 1)
        for sec in sections:
            sec_headers = re.findall(r"^## \[v(\d+\.\d+\.\d+)\]", sec, re.M)
            semver_tuples = [tuple(int(x) for x in h.split(".")) for h in sec_headers]
            self.assertEqual(semver_tuples, sorted(semver_tuples, reverse=True), f"CHANGELOG section not in descending order: {sec_headers}")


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
        # 3. Verify English corpus entries never store bogus 0.0 Chinese scores in corpus_benchmark.json
        import glob
        from ai_fixed.config_loader import get_package_version
        cb = json.loads(_read(os.path.join(ROOT, "corpus_benchmark.json")))
        self.assertEqual(cb["version"], f"v{get_package_version()}")
        en_authors = [a for a in cb["authors"] if a.get("status") == "verified_pd" and a.get("language") == "en"]
        zh_authors = [a for a in cb["authors"] if a.get("status") == "verified_pd" and a.get("language") == "zh"]
        self.assertGreaterEqual(len(en_authors), 10)
        self.assertGreaterEqual(len(zh_authors), 1)
        for a in en_authors:
            self.assertIsNone(a["avg_overall_craft"], f"{a['slug']} leaked numeric English avg_overall_craft")
            self.assertIsNone(a["avg_lang_ai"], f"{a['slug']} leaked numeric English avg_lang_ai")
            for ex in a["excerpts"]:
                self.assertIsNone(ex["overall_craft"], f"{ex['file']} leaked numeric English overall_craft")
        for a in zh_authors:
            self.assertIsInstance(a["avg_overall_craft"], float)
        # 4. Verify zero Goodhart "< 10" AI-score targets remain in polish-workflow.md or 03-进阶Skills完整版
        goodhart_pat = re.compile(r"(?:AI\s*味[^\n]{0,12}|复测[^\n]{0,8}|目标[^\n]{0,8}|score\s*)(?:<|<=)\s*10(?:\.0)?")
        for md in [os.path.join(ROOT, "docs", "polish-workflow.md")] + glob.glob(
            os.path.join(ROOT, "03-进阶Skills完整版", "**", "*.md"), recursive=True
        ):
            m = goodhart_pat.search(_read(md))
            self.assertIsNone(m, f"Goodhart <10 AI-score target leaked in {md}: {m.group(0) if m else ''}")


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
        from ai_fixed.config_loader import get_package_version
        self.assertIn(f"v{get_package_version()}", r_help.stdout)
        self.assertIn("退出码约定", r_help.stdout)
        r_pol = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "polish", "--file", "examples/00_orig_107.txt"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertIn(f"v{get_package_version()}", r_pol.stdout)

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
        from ai_fixed.config_loader import get_package_version
        self.assertIn(f"version: {get_package_version()}", bl_txt)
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

        # 2. Repo-wide AST complexity, bare-except & duplicate-dict-key ratchet (dynamic scan of all ai_fixed/*.py)
        prod_files = sorted(
            p for p in (Path(ROOT) / "ai_fixed").glob("*.py")
            if not p.name.startswith("test_")
        ) + [Path(ROOT) / "ab_eval.py", Path(ROOT) / "chapter_calibration.py"]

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
                if isinstance(node, ast.Dict):
                    seen_keys = set()
                    for k in node.keys:
                        if isinstance(k, ast.Constant) and isinstance(k.value, (str, int, float, bool)):
                            self.assertNotIn(k.value, seen_keys, f"Duplicate dict key {k.value!r} in {pf.name}:{node.lineno}")
                            seen_keys.add(k.value)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    flen = node.end_lineno - node.lineno + 1
                    cc = _cc(node)
                    self.assertLessEqual(flen, 120, f"{pf.name}:{node.name} exceeded 120 lines ({flen})")
                    self.assertLessEqual(cc, 28, f"{pf.name}:{node.name} exceeded CC 28 ({cc})")


    def test_17_novel_memory_scans_md_and_txt_chapters(self):
        from ai_fixed import novel_memory

        with tempfile.TemporaryDirectory() as td:
            Path_td = __import__("pathlib").Path(td)
            (Path_td / "ch01.md").write_text("# 第1章\n林诚在12月1日收起铜钥匙。\n", encoding="utf-8")
            (Path_td / "ch02.txt").write_text("第2章\n林诚在12月3日把铜钥匙交给周岚。\n", encoding="utf-8")
            mem = novel_memory.extract_memory(td)
            self.assertEqual(mem["chapter_count"], 2)
            self.assertIn("钥匙", mem["items"])
            self.assertEqual(mem["items"]["钥匙"]["chapters"], [1, 2])

    def test_18_ab_eval_mid_batch_checkpoint_and_resume(self):
        import http.server
        import threading

        state = {"calls": 0, "fail_after": 2}

        class _FlakyHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                _ = self.rfile.read(length)
                state["calls"] += 1
                if state["calls"] > state["fail_after"]:
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(b'{"error": "simulated mid-batch failure"}')
                    return
                resp = {"choices": [{"message": {"content": "他放下茶杯，转身拉上了门。"}}]}
                raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = http.server.HTTPServer(("127.0.0.1", 0), _FlakyHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory() as td:
                env = dict(os.environ, OPENAI_API_KEY="mock-key")
                out_dir = os.path.join(td, "resume_out")
                cmd = [
                    sys.executable, "-B", os.path.join(ROOT, "ab_eval.py"),
                    "--live", "--provider", "openai", "--model", "mock-gpt",
                    "--base-url", f"http://127.0.0.1:{port}/v1/chat/completions",
                    "--limit", "2", "--seed", "7", "--out-dir", out_dir,
                ]
                r1 = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
                self.assertEqual(r1.returncode, 1)
                ckpt_p = os.path.join(out_dir, "ab_live_results.json")
                self.assertTrue(os.path.isfile(ckpt_p), "Partial checkpoint must be saved after task 1")
                partial = json.loads(_read(ckpt_p))
                self.assertEqual(len(partial["records"]), 1)

                calls_before_resume = state["calls"]
                state["fail_after"] = 100
                r2 = subprocess.run(cmd + ["--resume"], capture_output=True, text=True, env=env, check=False)
                self.assertEqual(r2.returncode, 0, r2.stderr)
                final = json.loads(_read(ckpt_p))
                self.assertEqual(len(final["records"]), 2)
                # Task 1 was resumed from checkpoint, so only task 2 (2 API calls) should run
                self.assertEqual(state["calls"] - calls_before_resume, 2)
        finally:
            server.shutdown()
            server.server_close()


    def test_19_v83_authors_style_track_and_sync(self):
        """v8.3: all 20 authors carry style_track (subtraction|structural) and configs are byte-synced."""
        cfg = json.loads(_read(os.path.join(ROOT, "config", "authors_config.json")))
        tiers = cfg["author_prompt_tier"]
        self.assertEqual(len(tiers), len(cfg['author_profiles']))
        self.assertGreaterEqual(len(tiers), 20)
        for author, info in tiers.items():
            self.assertIn(info.get("style_track"), ("subtraction", "structural"), f"{author} missing style_track")
        self.assertIn("subtraction", cfg.get("style_tracks", {}))
        self.assertIn("structural", cfg.get("style_tracks", {}))
        for fname in ("authors_config.json", "lint_config.json"):
            with open(os.path.join(ROOT, "config", fname), "rb") as f1, open(
                os.path.join(ROOT, "ai_fixed", "data", fname), "rb"
            ) as f2:
                self.assertEqual(f1.read(), f2.read(), f"{fname} out of sync")

    def test_20_v83_scan_style_guidance_and_invalid_style(self):
        """v8.3: sepia-lint scan --style resolves author or track and exits 2 on invalid style."""
        sample = "他放下茶杯，转身拉上了窗帘，没再回头。"
        r_sub = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--text", sample, "--style", "海明威", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(r_sub.returncode, 0, r_sub.stderr)
        d_sub = json.loads(r_sub.stdout)
        self.assertEqual(d_sub["style_guidance"]["track"], "subtraction")

        r_str = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--text", sample, "--style", "简·奥斯汀", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(r_str.returncode, 0, r_str.stderr)
        d_str = json.loads(r_str.stdout)
        self.assertEqual(d_str["style_guidance"]["track"], "structural")

        r_bad = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--text", sample, "--style", "不存在的作家"],
            cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(r_bad.returncode, 2)

    def test_21_v83_brand_density_advisory_never_breaks_strict(self):
        """v8.3: lifestyle brand stacking emits advisory only and NEVER triggers --strict exit 1."""
        heavy = (
            "他穿着 Lululemon 外套，脚踩 Rimowa，手里拎着黑色 Porter 公文包，"
            "推开玻璃门坐下，没说话。"
        )
        r_heavy = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--text", heavy, "--strict", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(r_heavy.returncode, 0, f"advisory must never fail --strict: {r_heavy.stderr}")
        d_heavy = json.loads(r_heavy.stdout)
        f0 = d_heavy["files"][0]
        self.assertEqual(f0["hit_count"], 0)
        self.assertTrue(f0["advisory"]["brand_density"]["triggered"])

        clean = "他背着一台 MacBook Pro 和一台 Sony 微单，拎着 Porter 公文包进了会议室。"
        r_clean = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--text", clean, "--strict", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(r_clean.returncode, 0, r_clean.stderr)
        d_clean = json.loads(r_clean.stdout)
        self.assertFalse(d_clean["files"][0]["advisory"]["brand_density"]["triggered"])

    def test_22_v83_polish_accepts_style_and_emits_advisory(self):
        """v8.3: sepia-lint polish accepts --style and injects track checklist into copyable_prompt."""
        sample = "他穿着 Rimowa，拎着 Porter 公文包，翻开 Moleskine 记下两行数字。"
        r = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "polish", "--text", sample, "--style", "structural", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(r.stdout)
        self.assertEqual(plan["style_guidance"]["track"], "structural")
        self.assertTrue(plan["advisory"]["brand_density"]["triggered"])
        self.assertIn("结构轨", plan["copyable_prompt"])


    def test_23_v84_name_variant_suppresses_honorific_and_verb_noise(self):
        """v8.4: honorifics (老刘/老吴, 陈总/陈默) and verb tails (陈默站/陈默半) must not trigger name_variant."""
        from ai_fixed import novel_memory
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("老刘走进门，老吴在门口等着。陈总点头，陈默站起身，陈默半转身递出文件。")
            with open(os.path.join(td, "ch02.txt"), "w", encoding="utf-8") as f:
                f.write("老周和老姜一起核对单据，周叔也没说话。")
            mem = novel_memory.extract_memory(td)
            rep = novel_memory.check_consistency(mem)
            nv = [i for i in rep["issues"] if i["type"] == "name_variant"]
            self.assertEqual(nv, [], f"unexpected honorific/verb name_variant noise: {nv}")

    def test_24_v84_ledger_detects_valuation_phase_and_countdown_conflicts(self):
        """v8.4: detect >=5x valuation scale conflict, intra-chapter phase mismatch, and 3-day vs 后天 countdown."""
        from ai_fixed import novel_memory
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write(
                    "七月十四日，离他十八岁生日还有三天。父亲拍拍他的肩说，后天你满十八岁就能独立签字了。\n"
                    "投资人开出四百五十万美金高估值意向，但他算完觉得撑不起四千多万美金投后估值。\n"
                    "客户口头答应三期项目节点全交给他，桌上却签了《二期采购备忘录》。"
                )
            mem = novel_memory.extract_memory(td)
            rep = novel_memory.check_consistency(mem)
            types = {i["type"] for i in rep["issues"]}
            self.assertIn("valuation_scale_conflict", types)
            self.assertIn("intra_chapter_phase_conflict", types)
            self.assertIn("countdown_math_conflict", types)
            self.assertEqual(rep["error_count"], 0)
            rep_s = novel_memory.check_consistency(mem, strict_ledgers=True)
            self.assertGreaterEqual(rep_s["error_count"], 3)

    def test_25_v84_underage_driving_commonsense_conflict(self):
        """v8.4: detect solo driving strictly before anchored 18th birthday."""
        from ai_fixed import novel_memory
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("第07章 2026年12月：今晚我开车去趟城北三号仓，大雾里独自开车上高速。")
            with open(os.path.join(td, "ch02.txt"), "w", encoding="utf-8") as f:
                f.write("第12章 2027年7月：七月十七日他正式满十八岁，可以独立签字担责。")
            mem = novel_memory.extract_memory(td)
            rep = novel_memory.check_consistency(mem)
            types = {i["type"] for i in rep["issues"]}
            self.assertIn("underage_action_conflict", types)

    def test_26_v84_motif_repetition_and_strict_exit_codes(self):
        """v8.4: repeated height/motifs emit warning (not error); check --strict exits 0 on warnings and 1 on errors."""
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("她一米七二的个子缩进一米八八的怀抱里，发顶抵着薄唇轻抿。他顺手没收了喉结滚动。")
            with open(os.path.join(td, "ch02.txt"), "w", encoding="utf-8") as f:
                f.write("她一米七二靠在一米八八身侧，抵着薄唇轻抿，又念叨今晚眼尾泛红。一米八八的他笑了。")
            with open(os.path.join(td, "ch03.txt"), "w", encoding="utf-8") as f:
                f.write("她抬头看着一米八八的背影，发顶刚好齐他薄唇轻抿。")
            mem_p = os.path.join(td, "mem.json")
            r_ext = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.novel_memory", "extract", "--dir", td, "--out", mem_p],
                cwd=ROOT, capture_output=True, text=True, check=False
            )
            self.assertEqual(r_ext.returncode, 0, r_ext.stderr)
            r_chk = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.novel_memory", "check", "--memory", mem_p, "--strict", "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False
            )
            self.assertEqual(r_chk.returncode, 0, f"warnings-only must exit 0 under --strict: {r_chk.stderr}")
            rep = json.loads(r_chk.stdout)
            types = {i["type"] for i in rep["issues"]}
            self.assertIn("motif_repetition", types)
            self.assertEqual(rep["error_count"], 0)

            # Now add a hard error and verify --strict exits 1
            with open(os.path.join(td, "ch04.txt"), "w", encoding="utf-8") as f:
                f.write("合同先写三期项目节点，签字却落成二期采购备忘录。")
            subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.novel_memory", "extract", "--dir", td, "--out", mem_p],
                cwd=ROOT, capture_output=True, text=True, check=True
            )
            r_err = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.novel_memory", "check", "--memory", mem_p, "--strict", "--strict-ledgers", "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False
            )
            self.assertEqual(r_err.returncode, 1)


    def test_27_v85_store_status_and_baseline_regression(self):
        """v8.5: detect pending store counted as active in same chapter and cross-chapter baseline regression."""
        from ai_fixed import novel_memory
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write(
                    "城东五号店尚未动工，下周才把收银终端配好。\n"
                    "全市五家星河门店加上外部客户，十二月上半月跑过四万三千张入库单。"
                )
            with open(os.path.join(td, "ch02.txt"), "w", encoding="utf-8") as f:
                f.write("除了原本四家，今年上半年刚落地东城、西城、北城三家新店，扩到七家直营店。")
            mem = novel_memory.extract_memory(td)
            rep = novel_memory.check_consistency(mem)
            types = {i["type"] for i in rep["issues"]}
            self.assertIn("store_status_conflict", types)
            self.assertIn("store_ledger_regression", types)

    def test_28_v85_wardrobe_and_camera_shift_advisory_only(self):
        """v8.5: detect unannounced outerwear/camera swap as warning (never error) and honor explicit swap cue."""
        from ai_fixed import novel_memory
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("上午她斜挎微单拍展台，下午在海边重新举起胶片机按了两下快门。")
            with open(os.path.join(td, "ch02.txt"), "w", encoding="utf-8") as f:
                f.write("放学他穿羊毛短夹克出门，回到屋里顺手换上了硬壳外套。")
            mem = novel_memory.extract_memory(td)
            rep = novel_memory.check_consistency(mem)
            shifts = [i for i in rep["issues"] if i["type"] == "prop_or_wardrobe_shift"]
            self.assertEqual(len(shifts), 1, f"expected only ch01 shift, got {shifts}")
            self.assertEqual(shifts[0]["severity"], "warning")
            self.assertEqual(rep["error_count"], 0)


    def test_29_v86_evaluate_dry_run_offline_bundle(self):
        """v8.6: sepia-lint evaluate --dry-run works 100% offline and emits calibrated zero-context bundle."""
        sample = "他穿着 Lululemon 外套，拎着 Porter 公文包推开门，没有说话。"
        r = subprocess.run(
            [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "evaluate", "--text", sample, "--style", "structural", "--dry-run", "--json"],
            cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["mode"], "dry_run")
        self.assertTrue(data["deterministic_preflight"]["advisory"]["brand_density"]["triggered"])
        self.assertIn("过渡章豁免", data["review_prompt"])
        self.assertIn("结构轨", data["review_prompt"])

    def test_30_v86_evaluate_live_mock_drops_hallucinated_quotes(self):
        """v8.6: live evaluator verifies every quote against source text and drops fabricated quotes."""
        import http.server
        import threading

        sample = "他合上合同，把笔放回桌面，窗外雨点打在玻璃上。"
        mock_payload = json.dumps({
            "verdict": "REVISE",
            "is_transition_chapter": False,
            "summary": "发现 1 处真实问题与 1 处测试幻觉",
            "findings": [
                {"category": "主角代价缺失", "quote": "他合上合同，把笔放回桌面", "diagnosis": "测试真实引文", "fix": "补充代价"},
                {"category": "反派降智", "quote": "这是一段根本不在原文里的编造引文", "diagnosis": "测试幻觉拦截", "fix": "应被丢弃"},
            ],
        }, ensure_ascii=False)

        class _EvalHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass
            def do_POST(self):
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                resp = {"choices": [{"message": {"content": mock_payload}}]}
                raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = http.server.HTTPServer(("127.0.0.1", 0), _EvalHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            env = dict(os.environ, OPENAI_API_KEY="mock-key")
            r = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "evaluate",
                    "--text", sample, "--provider", "openai", "--model", "mock-gpt",
                    "--base-url", f"http://127.0.0.1:{port}/v1/chat/completions",
                    "--strict", "--json",
                ],
                cwd=ROOT, capture_output=True, text=True, env=env, check=False
            )
            self.assertEqual(r.returncode, 1, f"REVISE with verified finding must exit 1 under --strict: {r.stderr}")
            data = json.loads(r.stdout)
            self.assertEqual(data["verdict"], "REVISE")
            self.assertEqual(len(data["verified_findings"]), 1)
            self.assertEqual(len(data["hallucinated_dropped"]), 1)
            self.assertEqual(data["verified_findings"][0]["quote"], "他合上合同，把笔放回桌面")
        finally:
            server.shutdown()
            server.server_close()

    def test_31_v86_evaluate_live_mock_pass_on_transition_chapter(self):
        """v8.6: transition chapter PASS returns exit 0 even under --strict."""
        import http.server
        import threading

        sample = "冬雾落满窗台，两人喝完热汤各自回房睡下。"
        mock_payload = json.dumps({
            "verdict": "PASS",
            "is_transition_chapter": True,
            "summary": "日常过渡章，零硬伤放行。",
            "findings": [],
        }, ensure_ascii=False)

        class _PassHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass
            def do_POST(self):
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                resp = {"choices": [{"message": {"content": mock_payload}}]}
                raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = http.server.HTTPServer(("127.0.0.1", 0), _PassHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            env = dict(os.environ, OPENAI_API_KEY="mock-key")
            r = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "evaluate",
                    "--text", sample, "--provider", "openai", "--model", "mock-gpt",
                    "--base-url", f"http://127.0.0.1:{port}/v1/chat/completions",
                    "--strict", "--json",
                ],
                cwd=ROOT, capture_output=True, text=True, env=env, check=False
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["verdict"], "PASS")
            self.assertTrue(data["is_transition_chapter"])
        finally:
            server.shutdown()
            server.server_close()


    def test_32_v87_pipeline_end_to_end_and_strict_exit(self):
        """v8.7: unified pipeline runs Core + Memory + optional Evaluator dry-run with unified schema 3.0 & exit codes."""
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("他拎着 Porter 公文包，穿着 Lululemon 外套走过走廊，没回头。")
            r_ok = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", td, "--style", "structural", "--strict", "--evaluate-dry-run", "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False
            )
            self.assertEqual(r_ok.returncode, 0, f"advisory-only must exit 0 under --strict: {r_ok.stderr}")
            d_ok = json.loads(r_ok.stdout)
            self.assertEqual(d_ok["schema_version"], "3.5")
            self.assertEqual(d_ok["core"]["total_hits"], 0)
            self.assertEqual(d_ok["memory"]["error_count"], 0)
            self.assertEqual(d_ok["style_guidance"]["track"], "structural")
            self.assertEqual(d_ok["evaluator"]["mode"], "dry_run")

            # Add a hard memory ledger error -> --strict must exit 1
            with open(os.path.join(td, "ch02.txt"), "w", encoding="utf-8") as f:
                f.write("合同口头说三期项目节点，签字却落成二期采购备忘录。")
            r_fail = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", td, "--strict", "--strict-ledgers", "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False
            )
            self.assertEqual(r_fail.returncode, 1)
            d_fail = json.loads(r_fail.stdout)
            self.assertGreaterEqual(d_fail["memory"]["error_count"], 1)

    def test_33_v87_adapters_and_goldfish_blocker_regressions(self):
        """v8.7: verify CI/pre-commit adapters, bracketed dirs, SSRF/Gemini header guard, and CN number parsing."""
        from ai_fixed import evaluator, novel_memory, pipeline
        for rel in ("adapters/pre-commit-hook.sh", "adapters/writseal-ci.yml"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel)), f"Missing adapter file: {rel}")
        self.assertFalse(os.path.exists(os.path.join(ROOT, "adapters", "stdio_bridge.py")))
        self.assertIn("pip install", _read(os.path.join(ROOT, "adapters", "writseal-ci.yml")))

        # Bracketed directory name [终稿] must NOT silently return 0 chapters
        with tempfile.TemporaryDirectory() as base_td:
            bracket_dir = os.path.join(base_td, "[终稿]chapters")
            os.makedirs(bracket_dir)
            with open(os.path.join(bracket_dir, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("空气仿佛凝固了一秒，一股难以言喻的情绪涌上心头。")
            rep = pipeline.run_pipeline_check(bracket_dir)
            self.assertEqual(rep["summary"]["chapter_count"], 1)
            self.assertGreaterEqual(rep["core"]["total_hits"], 1)

        # SSRF / plaintext external HTTP must be rejected; loopback HTTP & HTTPS allowed
        with self.assertRaises(ValueError):
            evaluator._validate_url("http://169.254.169.254/latest/meta-data/")
        with self.assertRaises(ValueError):
            evaluator._validate_url("http://evil.example.com/v1/chat/completions")
        self.assertEqual(evaluator._validate_url("http://127.0.0.1:8080/v1"), "http://127.0.0.1:8080/v1")
        self.assertEqual(evaluator._validate_url("https://api.openai.com/v1/chat/completions"), "https://api.openai.com/v1/chat/completions")

        # Compound Chinese numbers
        self.assertEqual(novel_memory._parse_cn_number("三十万"), 300000.0)
        self.assertEqual(novel_memory._parse_cn_number("两千五"), 2500.0)
        self.assertEqual(novel_memory._parse_num("十二"), 12)


    def test_34_v880_empty_dir_non_chapter_and_bracket_discovery(self):
        """v8.8.0: empty dir, README-only dir, and 0-byte chapters must exit 2 across pipeline & novel_memory; bracketed dir works in sepia_lint."""
        # 1. Empty directory -> exit 2 on writseal check & novel-memory extract
        with tempfile.TemporaryDirectory() as empty_td:
            r_pipe = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", empty_td, "--strict"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_pipe.returncode, 2, f"Empty dir must exit 2: {r_pipe.stdout} {r_pipe.stderr}")
            r_mem = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.novel_memory", "extract", "--dir", empty_td, "--out", os.path.join(empty_td, "m.json")],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_mem.returncode, 2, f"novel_memory extract on empty dir must exit 2: {r_mem.stdout} {r_mem.stderr}")

        # 2. README.md-only directory -> excluded, must exit 2
        with tempfile.TemporaryDirectory() as doc_td:
            with open(os.path.join(doc_td, "README.md"), "w", encoding="utf-8") as f:
                f.write("# Project Readme\n2026年12月12日发布。\n")
            r_doc = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", doc_td, "--strict"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_doc.returncode, 2, f"README-only dir must exit 2: {r_doc.stdout} {r_doc.stderr}")

        # 3. Whitespace/0-byte chapter -> exit 2
        with tempfile.TemporaryDirectory() as blank_td:
            with open(os.path.join(blank_td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("   \n\t  \n")
            r_blank = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", blank_td, "--strict"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_blank.returncode, 2, f"0-char chapter dir must exit 2: {r_blank.stdout} {r_blank.stderr}")

        # 4. Bracketed directory works in sepia-lint scan too (os.scandir instead of glob)
        with tempfile.TemporaryDirectory() as base_td:
            bdir = os.path.join(base_td, "[终稿]chapters")
            os.makedirs(bdir)
            with open(os.path.join(bdir, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write("他推开铁门，把伞立在门廊角落。\n")
            r_sl = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "scan", "--file", bdir, "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_sl.returncode, 0, f"sepia-lint scan failed on bracketed dir: {r_sl.stderr}")
            self.assertEqual(json.loads(r_sl.stdout)["file_count"], 1)

    def test_35_v880_pipeline_strict_density_gate_vs_zero_hits(self):
        """v8.8.0: writseal check --strict aligns with 3-state density gate; --strict-zero-hits enforces zero-hit blocking."""
        with tempfile.TemporaryDirectory() as td:
            # ~280 chars with exactly 1 cliché hit -> below short_min_hits=2 -> density gate PASS (exit 0), zero-hits FAIL (exit 1)
            filler = "他把扳手放回工具箱，蹲在车间门口数了三遍螺丝，确认规格没拿错，又起身去茶水间倒了半杯凉白开。" * 6
            body = filler + "空气仿佛凝固了一秒。"
            with open(os.path.join(td, "ch01.txt"), "w", encoding="utf-8") as f:
                f.write(body)
            # README.md sitting next to ch01.txt must be ignored and not counted as chapter 2
            with open(os.path.join(td, "README.md"), "w", encoding="utf-8") as f:
                f.write("# Notes\nNot a chapter.\n")

            r_density = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", td, "--strict", "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_density.returncode, 0, f"1 hit in >200 chars must pass default density --strict: {r_density.stdout}")
            d_den = json.loads(r_density.stdout)
            self.assertEqual(d_den["summary"]["chapter_count"], 1)
            self.assertEqual(d_den["summary"]["core_total_hits"], 1)
            self.assertEqual(d_den["summary"]["core_review_files"], 0)
            self.assertEqual(d_den["summary"]["strict_mode"], "density")

            r_zero = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.pipeline", "check", "--dir", td, "--strict", "--strict-zero-hits", "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_zero.returncode, 1, f"--strict-zero-hits must exit 1 on 1 hit: {r_zero.stdout}")
            d_zero = json.loads(r_zero.stdout)
            self.assertEqual(d_zero["summary"]["strict_mode"], "zero_hits")
            self.assertTrue(d_zero["summary"]["strict_failed"])


    def test_36_v881_evaluator_security_redirect_and_model_whitelist(self):
        """v8.8.1: reject HTTP 302 redirect SSRF bypass and malicious model path injection."""
        import http.server
        import threading
        from ai_fixed import evaluator

        # 1. Model whitelist blocks path traversal / query injection
        with self.assertRaises(ValueError):
            evaluator._validate_model_name("gemini-2.5-flash?key=leak#")
        with self.assertRaises(ValueError):
            evaluator._validate_model_name("../models/evil")
        self.assertEqual(evaluator._validate_model_name("gemini-2.5-flash"), "gemini-2.5-flash")

        # 2. HTTP 302 redirect to metadata IP must be blocked (never followed)
        class _RedirectHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass
            def do_POST(self):
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                self.send_response(302)
                self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
                self.end_headers()

        server = http.server.HTTPServer(("127.0.0.1", 0), _RedirectHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            env = dict(os.environ, OPENAI_API_KEY="mock-key")
            r = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "evaluate",
                    "--text", "他推开门，雨停了。", "--provider", "openai", "--model", "mock-gpt",
                    "--base-url", f"http://127.0.0.1:{port}/v1/chat/completions", "--json",
                ],
                cwd=ROOT, capture_output=True, text=True, env=env, check=False,
            )
            self.assertEqual(r.returncode, 2, f"HTTP redirect must exit 2: {r.stdout} {r.stderr}")
        finally:
            server.shutdown()
            server.server_close()

    def test_37_v881_evaluator_strict_schema_quote_gate_and_inconclusive(self):
        """v8.8.1: strict bool/verdict/category schema, quote length + short-line fallback, and EVAL_INCONCLUSIVE."""
        import http.server
        import threading
        from ai_fixed import evaluator

        sample = "你骗我。\n他合上合同，把笔放回桌面，窗外雨点打在玻璃上。"
        verified, dropped = evaluator.verify_findings_against_text(
            sample,
            [
                {"category": "protagonist_cost", "quote": "他合上", "diagnosis": "太短", "fix": "应拦截"},
                {"category": "主角代价缺失", "quote": "你骗我。", "diagnosis": "短行精确匹配", "fix": "允许兜底"},
                {"category": "未知乱填类别", "quote": "他合上合同，把笔放回桌面", "diagnosis": "非法枚举", "fix": "应拦截"},
            ],
        )
        self.assertEqual(len(verified), 1)
        self.assertEqual(verified[0]["category"], "protagonist_cost")
        self.assertEqual(verified[0]["quote"], "你骗我。")
        drop_reasons = {d["drop_reason"] for d in dropped}
        self.assertIn("quote_length_out_of_range", drop_reasons)
        self.assertIn("invalid_category", drop_reasons)

        # Strict schema rejects string "false" for is_transition_chapter & unknown verdict
        with self.assertRaises(ValueError):
            evaluator._validate_eval_schema({"verdict": "PASS", "is_transition_chapter": "false", "findings": []})
        with self.assertRaises(ValueError):
            evaluator._validate_eval_schema({"verdict": "FAIL", "is_transition_chapter": False, "findings": []})

        # REVISE with all hallucinated quotes must become EVAL_INCONCLUSIVE (NEVER PASS) and exit 1 under --strict
        mock_inconclusive = json.dumps({
            "verdict": "REVISE",
            "is_transition_chapter": False,
            "summary": "全部引文编造",
            "findings": [
                {"category": "antagonist_flat", "quote": "这是一段完全编造的不存在引文内容", "diagnosis": "幻觉", "fix": "丢弃"}
            ],
        }, ensure_ascii=False)

        class _IncHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass
            def do_POST(self):
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                raw = json.dumps({"choices": [{"message": {"content": mock_inconclusive}}]}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = http.server.HTTPServer(("127.0.0.1", 0), _IncHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            env = dict(os.environ, OPENAI_API_KEY="mock-key")
            r = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "evaluate",
                    "--text", sample, "--provider", "openai", "--model", "mock-gpt",
                    "--base-url", f"http://127.0.0.1:{port}/v1/chat/completions",
                    "--strict", "--json",
                ],
                cwd=ROOT, capture_output=True, text=True, env=env, check=False,
            )
            self.assertEqual(r.returncode, 1, f"EVAL_INCONCLUSIVE must exit 1 under --strict: {r.stdout} {r.stderr}")
            data = json.loads(r.stdout)
            self.assertEqual(data["verdict"], "EVAL_INCONCLUSIVE")
            self.assertEqual(len(data["verified_findings"]), 0)
            self.assertEqual(len(data["hallucinated_dropped"]), 1)
        finally:
            server.shutdown()
            server.server_close()


    def test_38_v881_patch_ssrf_ip_whitelist_and_none_schema_safety(self):
        """v8.8.1 patch: block private/link-local/CGNAT/IPv4-mapped/zone-ID IPs, allow loopback, sanitize None & non-dict items."""
        from ai_fixed import evaluator

        for bad_url in (
            "https://169.254.169.254/latest/meta-data/",
            "https://100.100.100.200/latest/meta-data/",
            "https://10.0.0.1/v1",
            "https://0.0.0.0/v1",
            "https://[::ffff:169.254.169.254]/v1",
            "https://[fe80::1%25eth0]/v1",
        ):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_url}"):
                evaluator._validate_url(bad_url)

        for ok_url in ("https://127.0.0.1:8443/v1", "https://[::1]:8443/v1", "http://127.0.0.1:8080/v1", "https://api.openai.com/v1/chat/completions"):
            self.assertEqual(evaluator._validate_url(ok_url), ok_url)

        # summary=None -> "" (never "None"), quote=None -> dropped, non-dict -> uniform 5-key dropped
        _, _, _, summary = evaluator._validate_eval_schema({"verdict": "PASS", "is_transition_chapter": False, "summary": None, "findings": []})
        self.assertEqual(summary, "")
        verified, dropped = evaluator.verify_findings_against_text(
            "他合上合同，把笔放回桌面。",
            ["bad-item", {"category": "protagonist_cost", "quote": None, "diagnosis": None, "fix": None}],
        )
        self.assertEqual(verified, [])
        self.assertEqual(len(dropped), 2)
        self.assertEqual(dropped[0]["drop_reason"], "invalid_finding_item")
        for key in ("category", "quote", "diagnosis", "fix", "drop_reason"):
            self.assertIn(key, dropped[0])
        self.assertEqual(dropped[1]["quote"], "")
        self.assertEqual(dropped[1]["diagnosis"], "")

    def test_39_v881_patch_contradictory_pass_and_blank_memory_extract(self):
        """v8.8.1 patch: PASS+verified_findings escalates to EVAL_INCONCLUSIVE; novel-memory rejects blank/zero-width chapters."""
        import http.server
        import threading
        from pathlib import Path

        # 1. novel-memory extract on blank / zero-width chapter -> exit 2 without creating out file
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "ch01.txt").write_text("  \u200b\ufeff\n\t ", encoding="utf-8")
            out_json = Path(td) / "mem.json"
            r_mem = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.novel_memory", "extract", "--dir", td, "--out", str(out_json)],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_mem.returncode, 2, f"Blank chapter must exit 2: {r_mem.stdout} {r_mem.stderr}")
            self.assertFalse(out_json.exists())

        # 2. Contradictory PASS + verified finding -> EVAL_INCONCLUSIVE (exit 1 under --strict)
        sample = "他合上合同，把笔放回桌面，窗外雨点打在玻璃上。"
        mock_pass_with_finding = json.dumps({
            "verdict": "PASS",
            "is_transition_chapter": False,
            "summary": None,
            "findings": [
                {"category": "protagonist_cost", "quote": "他合上合同，把笔放回桌面", "diagnosis": "存在真实硬伤", "fix": "补充代价"}
            ],
        }, ensure_ascii=False)

        class _ContraHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass
            def do_POST(self):
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                raw = json.dumps({"choices": [{"message": {"content": mock_pass_with_finding}}]}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = http.server.HTTPServer(("127.0.0.1", 0), _ContraHandler)
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            env = dict(os.environ, OPENAI_API_KEY="mock-key")
            r = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "evaluate",
                    "--text", sample, "--provider", "openai", "--model", "mock-gpt",
                    "--base-url", f"http://127.0.0.1:{port}/v1/chat/completions",
                    "--strict", "--json",
                ],
                cwd=ROOT, capture_output=True, text=True, env=env, check=False,
            )
            self.assertEqual(r.returncode, 1, f"Contradictory PASS+finding must exit 1 under --strict: {r.stdout} {r.stderr}")
            data = json.loads(r.stdout)
            self.assertEqual(data["verdict"], "EVAL_INCONCLUSIVE")
            self.assertEqual(data["raw_verdict"], "PASS")
            self.assertEqual(data["inconclusive_reason"], "pass_with_verified_findings")
            self.assertEqual(data["summary"], "")
        finally:
            server.shutdown()
            server.server_close()

    def test_40_v882_immutable_lint_config_isolation(self):
        """v8.8.2: LintConfig is frozen and custom config overrides never mutate global sepia_lint state."""
        import dataclasses
        import tempfile
        from pathlib import Path
        from ai_fixed import config_loader, sepia_lint, pipeline, style_tools

        cfg = config_loader.build_lint_config()
        self.assertIsInstance(cfg, config_loader.LintConfig)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            cfg.rework_threshold = 42.0  # type: ignore[misc]
        with self.assertRaises(TypeError):
            cfg.genre_labels["x"] = "y"  # type: ignore[index]

        before_active = sepia_lint.get_active_config()
        before_thresh = sepia_lint.DEFAULT_REWORK_THRESHOLD

        with tempfile.TemporaryDirectory() as td:
            override_path = Path(td) / "override.json"
            override_path.write_text(
                json.dumps({
                    "thresholds": {"rework_threshold": 91.5},
                    "extra_rule_patterns": [{"category": "cliche", "label": "自定义隔离", "pattern": "隔离探针专用词", "suggestion": "测试隔离"}],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            custom_cfg = sepia_lint.load_runtime_config(str(override_path))
            self.assertEqual(custom_cfg.rework_threshold, 91.5)
            # Loading a runtime config must NOT mutate global active config
            self.assertIs(sepia_lint.get_active_config(), before_active)
            self.assertEqual(sepia_lint.DEFAULT_REWORK_THRESHOLD, before_thresh)

            probe_text = "他推开门，桌上放着隔离探针专用词。" + ("雨声从走廊尽头灌进来。" * 10)
            self.assertEqual(len(sepia_lint.scan_text(probe_text, config=custom_cfg)), 1)
            self.assertEqual(len(sepia_lint.scan_text(probe_text)), 0)

            ch_dir = Path(td) / "chapters"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text(probe_text, encoding="utf-8")
            report = pipeline.run_pipeline_check(
                chapters_dir=str(ch_dir),
                config_override=str(override_path),
            )
            self.assertEqual(report["summary"]["chapter_count"], 1)
            self.assertGreaterEqual(report["summary"]["core_total_hits"], 1)
            # Verify style_tools.build_polish_plan threads custom_cfg without leaking globally
            plan_custom = style_tools.build_polish_plan(probe_text, config=custom_cfg)
            plan_default = style_tools.build_polish_plan(probe_text)
            self.assertEqual(len(plan_custom["detection"]["hits"]), 1)
            self.assertEqual(len(plan_default["detection"]["hits"]), 0)
            # Global state remains untouched after pipeline + score + style_tools runs
            self.assertIs(sepia_lint.get_active_config(), before_active)
            self.assertEqual(sepia_lint.DEFAULT_REWORK_THRESHOLD, before_thresh)

            guidance = sepia_lint.resolve_style_guidance("鲁迅", config=custom_cfg)
            self.assertIsNotNone(guidance)

    def test_41_v882_first_person_pov_mix_and_overfit_regex_cleanup(self):
        """v8.8.2: First-person narration observing others must not false-positive pov_mix; overfit literals removed."""
        from ai_fixed import sepia_lint

        # 1. First-person observing he/she (no head-hopping) -> pov_mix_hits == 0
        fp_clean = (
            "我站在站台边，看着他把行李箱拖过黄线。我没喊他，只是把车票折了两下塞回口袋。"
            "她从检票口跑出来，冲他招了招手，我转身朝出口走去。"
        ) * 5
        sc_clean = sepia_lint.compute_score(fp_clean)
        self.assertEqual(sc_clean["dimensions"]["narrative"]["metrics"]["pov_mix_hits"], 0)

        # 2. First-person head-hopping into third-person inner thoughts -> pov_mix_hits >= 1
        fp_hop = (
            "我坐在他对面喝茶。我盯着茶杯边缘。他心里想，这场谈判肯定要黄了。她暗自思忖着退路。"
        ) * 4
        sc_hop = sepia_lint.compute_score(fp_hop)
        self.assertGreaterEqual(sc_hop["dimensions"]["narrative"]["metrics"]["pov_mix_hits"], 1)

        # 3. Third-person with benign compound words (自我/忘我/你我) -> pov_mix_hits == 0
        tp_compound = (
            "他压住情绪，做了一次短暂的自我反省。她忘我地修补着仪器，并没有在意你我之间的分寸。"
            "他合上笔记，转身走出车间。"
        ) * 5
        sc_tp_clean = sepia_lint.compute_score(tp_compound)
        self.assertEqual(sc_tp_clean["dimensions"]["narrative"]["metrics"]["pov_mix_hits"], 0)

        # 4. Third-person with stray first-person narration -> pov_mix_hits >= 1
        tp_drift = (
            "他推开铁门走进院子，他看了看表，她点亮台灯，他坐了下来，她倒了一杯茶，他低头翻开账本。"
        ) * 3 + "我却觉得今晚的风有点不对劲。"
        sc_tp_drift = sepia_lint.compute_score(tp_drift)
        self.assertGreaterEqual(sc_tp_drift["dimensions"]["narrative"]["metrics"]["pov_mix_hits"], 1)

        # 5. Overfit hardcoded literals removed while generic Chinese flashback markers still match
        sl_src = _read(os.path.join(ROOT, "ai_fixed", "sepia_lint.py"))
        self.assertNotIn("法医|人事", sl_src)
        self.assertIn(r"[一二三四五六七八九十百两\d]+年前", sepia_lint.FLASHBACK_MARKER_RE.pattern)
        self.assertIsNotNone(sepia_lint.FLASHBACK_MARKER_RE.search("十五年前的那个冬天"))
        self.assertIsNotNone(sepia_lint.FLASHBACK_MARKER_RE.search("3年前他们分开"))

    def test_42_v882_shared_llm_client_ssrf_and_ab_eval_integration(self):
        """v8.8.2: Shared llm_client unifies evaluator and ab_eval transport security (SSRF + model validation)."""
        import ab_eval
        from ai_fixed import evaluator, llm_client

        self.assertIs(evaluator._validate_url, llm_client.validate_url)
        self.assertIs(evaluator._validate_model_name, llm_client.validate_model_name)
        self.assertIs(evaluator._NoRedirectHandler, llm_client._NoRedirectHandler)
        self.assertIs(evaluator._parse_provider_reply, llm_client.parse_provider_reply)

        # Both llm_client and ab_eval reject cloud metadata & private/link-local IPs
        for bad_url in (
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/v1/chat/completions",
            "file:///etc/passwd",
        ):
            with self.assertRaises(ValueError):
                llm_client.validate_url(bad_url)
            with self.assertRaises(ValueError):
                ab_eval._validate_http_url(bad_url)

        # Model path-injection rejected
        for bad_model in ("../admin", "gpt-4o?key=1", "gemini#frag"):
            with self.assertRaises(ValueError):
                llm_client.validate_model_name(bad_model)

        # Reply parser handles OpenAI, Anthropic, and Gemini payloads
        self.assertEqual(llm_client.parse_provider_reply("openai", {"choices": [{"message": {"content": "ok"}}]}), "ok")
        self.assertEqual(llm_client.parse_provider_reply("anthropic", {"content": [{"type": "text", "text": "hi"}]}), "hi")
        self.assertEqual(
            llm_client.parse_provider_reply("gemini", {"candidates": [{"content": {"parts": [{"text": "yo"}]}}]}),
            "yo",
        )
        with self.assertRaises(RuntimeError):
            llm_client.parse_provider_reply("openai", {"choices": [{"message": {"content": None}}]})

    def test_43_v882_goldfish_patch_regressions(self):
        """v8.8.2 Goldfish patch: SSRF external-loopback/nonstd-IPv4/fail-closed DNS, deep-frozen LintConfig, compare --config, ab_eval ValueError/single-module, pov_mix/CHARACTER_REF_RE."""
        import socket
        import tempfile
        import typing
        from pathlib import Path
        from unittest import mock
        import ab_eval
        from ai_fixed import llm_client, sepia_lint, style_tools

        # 1. ab_eval shares exact same module instances as ai_fixed.*
        self.assertIs(ab_eval.llm_client, llm_client)
        self.assertIs(ab_eval.sepia_lint, sepia_lint)

        # 2. Deep-frozen LintConfig: nested dict/list cannot be mutated, and mutating legacy globals does not leak
        cfg = sepia_lint.get_active_config()
        with self.assertRaises(TypeError):
            cfg.advisory_rules["lifestyle_brands"]["enabled"] = False  # type: ignore[index]
        before_enabled = cfg.advisory_rules["lifestyle_brands"]["enabled"]
        sepia_lint.ADVISORY_RULES["lifestyle_brands"]["enabled"] = not before_enabled
        try:
            self.assertEqual(sepia_lint.get_active_config().advisory_rules["lifestyle_brands"]["enabled"], before_enabled)
        finally:
            sepia_lint.ADVISORY_RULES["lifestyle_brands"]["enabled"] = before_enabled

        # 3. SSRF: external domain resolving to 127.0.0.1 is BLOCKED, DNS failure is fail-closed, trailing-dot/decimal/hex IPv4 blocked
        for bad_ip_url in (
            "https://169.254.169.254./v1",
            "https://2852039166/v1",
            "https://0xa9fea9fe/v1",
            "https://169.254.43518/v1",
        ):
            with self.assertRaises(ValueError):
                llm_client.validate_url(bad_ip_url)

        with mock.patch.object(
            socket, "getaddrinfo",
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))],
        ):
            with self.assertRaises(ValueError):
                llm_client.check_resolved_host_ips("https://127.0.0.1.nip.io/v1")

        with mock.patch.object(socket, "getaddrinfo", side_effect=socket.gaierror("NXDOMAIN")):
            with self.assertRaises(ValueError):
                llm_client.check_resolved_host_ips("https://nonexistent.invalid/v1")

        # 4. Gemini model name forbids / and : (RPC/path injection)
        with self.assertRaises(ValueError):
            llm_client.validate_model_name("gemini-2.5-flash:batchGenerateContent", provider="gemini")
        with self.assertRaises(ValueError):
            llm_client.validate_model_name("a/b", provider="gemini")
        self.assertEqual(llm_client.validate_model_name("gemini-2.5-flash", provider="gemini"), "gemini-2.5-flash")

        # 5. Reply parser: Anthropic empty/None rejected; Gemini multi-part joined
        with self.assertRaises(RuntimeError):
            llm_client.parse_provider_reply("anthropic", {"content": []})
        with self.assertRaises(RuntimeError):
            llm_client.parse_provider_reply("anthropic", {"content": [{"text": None}]})
        self.assertEqual(
            llm_client.parse_provider_reply("gemini", {"candidates": [{"content": {"parts": [{"text": "A"}, {"text": "B"}]}}]}),
            "AB",
        )

        # 6. CLI compare --config honors custom config override
        with tempfile.TemporaryDirectory() as td:
            ov = Path(td) / "ov.json"
            ov.write_text(
                json.dumps({"extra_rule_patterns": [{"category": "cliche", "label": "探针", "pattern": "比较隔离探针词", "suggestion": "删"}]}, ensure_ascii=False),
                encoding="utf-8",
            )
            f_before = Path(td) / "b.txt"
            f_after = Path(td) / "a.txt"
            f_before.write_text("他推开门，桌上写着比较隔离探针词。" * 5, encoding="utf-8")
            f_after.write_text("他推开门，桌上什么也没写。" * 5, encoding="utf-8")
            r_cmp = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.sepia_lint", "compare", "--before", str(f_before), "--after", str(f_after), "--config", str(ov), "--json"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_cmp.returncode, 0, r_cmp.stderr)
            cmp_data = json.loads(r_cmp.stdout)
            self.assertEqual(cmp_data["before"]["total_hits"], 5)
            self.assertEqual(cmp_data["after"]["total_hits"], 0)

        # 7. ab_eval.py rejects invalid --model cleanly with exit code 2 (no traceback)
        r_ab = subprocess.run(
            [sys.executable, "-B", "ab_eval.py", "--dry-run", "--provider", "gemini", "--model", "gemini-2.5:evil", "--limit", "1"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_ab.returncode, 2)
        self.assertNotIn("Traceback", r_ab.stderr)

        # 8. pov_mix (0.2 observer ratio, comma head-hop, compound exclusions) & zero-scenery CHARACTER_REF_RE
        observer_fp = ("我站在廊下看着。他把箱子搬上车，她递过钥匙，他点点头，她关上车门。") * 3
        self.assertEqual(sepia_lint.compute_score(observer_fp)["dimensions"]["narrative"]["metrics"]["pov_mix_hits"], 0)
        comma_hop = ("我坐在对面喝茶。我看着他。他低下头，心里想这笔账肯定赖不掉。") * 3
        self.assertGreaterEqual(sepia_lint.compute_score(comma_hop)["dimensions"]["narrative"]["metrics"]["pov_mix_hits"], 1)
        tp_compounds = ("他看着街上你推我搡的人群，她听见两人你一言我一语，他想起商场上尔虞我诈，她转身离开。") * 3
        self.assertEqual(sepia_lint.compute_score(tp_compounds)["dimensions"]["narrative"]["metrics"]["pov_mix_hits"], 0)
        scenery = "周围高楼林立，马路上陈旧的胡同口马车缓缓经过，何处传来周遭的风声，高兴得朱红色的门徐徐开了。"
        self.assertEqual(len(sepia_lint.CHARACTER_REF_RE.findall(scenery)), 0)

        # 9. style_tools typing.get_type_hints resolves cleanly without NameError
        hints = typing.get_type_hints(style_tools.route_text)
        self.assertIn("config", hints)

    def test_44_v883_writseal_naming_and_disk_inventory_drift_guard(self):
        """v8.8.3: Lock WRITSEAL distribution name, 4 CLI aliases, README disk-inventory sync (29 SKILL / 28 cards), and zero broken local links."""
        from pathlib import Path

        root = Path(ROOT)
        pp_txt = _read(os.path.join(ROOT, "pyproject.toml"))
        self.assertIn('name = "writseal"', pp_txt)
        for cli in ("writseal =", "sepia-lint =", "ai-fixed =", "novel-memory ="):
            self.assertIn(cli, pp_txt)

        skill_count = len(list(root.rglob("SKILL.md")))
        cards_dir = root / "01-小白复制即用指令卡"
        card_count = len([p for p in cards_dir.rglob("*.md") if p.name != "README.md"])
        _reg_n = len(json.loads(_read(os.path.join(ROOT, "ai_fixed", "data", "authors_config.json")))["author_profiles"])
        self.assertEqual(skill_count, _reg_n + 10, f"Expected {_reg_n + 10} SKILL.md on disk, found {skill_count}")
        self.assertGreaterEqual(card_count, 28, f"Expected >=28 cards on disk, found {card_count}")

        readme = _read(os.path.join(ROOT, "README.md"))
        self.assertIn("WRITSEAL", readme)
        self.assertIn(f"{skill_count} 套 `SKILL.md`", readme)
        self.assertIn(f"{card_count} 张", readme)

        # Every local Markdown link in README.md must resolve to an existing file or directory
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", readme):
            if target.startswith(("http://", "https://", "#")):
                continue
            rel = target.split("#", 1)[0]
            self.assertTrue((root / rel).exists(), f"Broken local link in README.md: {target}")

    def test_45_v884_longform_benchmark_dev_vs_holdout(self):
        """v8.8.4: Reproducible longform multi-chapter benchmark (dev_set vs holdout_set) passes CI gate with 0 FPR and 1.0 recall."""
        r = subprocess.run(
            [sys.executable, "-B", "benchmark_longform.py", "--json", "--check-gate"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r.returncode, 0, msg=f"benchmark_longform failed: {r.stderr}\n{r.stdout}")
        data = json.loads(r.stdout)
        self.assertTrue(data["gate_passed"])
        self.assertEqual(data["overall"]["cases"], 8)
        self.assertEqual(data["overall"]["chapters"], 24)
        self.assertEqual(data["overall"]["case_pass_rate"], 1.0)
        for split_name in ("dev_set", "holdout_set"):
            sp = data["splits"][split_name]
            self.assertEqual(sp["cases"], 4)
            self.assertEqual(sp["chapters"], 12)
            self.assertEqual(sp["recall"], 1.0)
            self.assertEqual(sp["precision"], 1.0)
            self.assertEqual(sp["fpr"], 0.0)

        # Verify split filter isolation works cleanly
        r_hold = subprocess.run(
            [sys.executable, "-B", "benchmark_longform.py", "--split", "holdout_set", "--json", "--check-gate"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_hold.returncode, 0, msg=r_hold.stderr)
        hold_data = json.loads(r_hold.stdout)
        self.assertEqual(hold_data["overall"]["cases"], 4)
        self.assertEqual(list(hold_data["splits"].keys()), ["holdout_set"])

    def test_46_v890_semantic_memory_mapreduce_cache_and_topk(self):
        """v8.9.0: Map-Reduce semantic memory, SHA-256 incremental cache, corrupt/symlink safety, and Top-K zero-future-leakage."""
        from ai_fixed import semantic_memory

        with tempfile.TemporaryDirectory() as td:
            ch_dir = os.path.join(td, "chapters")
            os.makedirs(ch_dir)
            ch1 = os.path.join(ch_dir, "ch01.txt")
            ch2 = os.path.join(ch_dir, "ch02.txt")
            ch3 = os.path.join(ch_dir, "ch03.txt")
            cache_file = os.path.join(td, "sem_cache.json")

            with open(ch1, "w", encoding="utf-8") as f:
                f.write("第1章：2024年4月1日，周建拿着钢笔核对账本。周建说今天先清点库存。")
            with open(ch2, "w", encoding="utf-8") as f:
                f.write("第2章：2024年4月3日，老郑递给周建一把钥匙，提醒他把账本锁进抽屉。")
            with open(ch3, "w", encoding="utf-8") as f:
                f.write("第3章：2024年4月9日，许宁拿着船票来到码头，老郑在路口等她。")

            # 1. Cold run: 0 hits, 3 misses
            r1 = semantic_memory.build_semantic_memory(ch_dir, cache_path=cache_file, top_k=3)
            self.assertEqual(r1["schema_version"], "1.1")
            self.assertEqual(r1["chapter_count"], 3)
            self.assertEqual(r1["cache_stats"]["hits"], 0)
            self.assertEqual(r1["cache_stats"]["misses"], 3)
            self.assertTrue(os.path.exists(cache_file))

            # 2. Warm run: 3 hits, 0 misses
            r2 = semantic_memory.build_semantic_memory(ch_dir, cache_path=cache_file, top_k=3)
            self.assertEqual(r2["cache_stats"]["hits"], 3)
            self.assertEqual(r2["cache_stats"]["misses"], 0)
            self.assertEqual(r2["cache_stats"]["hit_rate"], 1.0)

            # 3. Edit 1 chapter -> 2 hits, 1 miss
            with open(ch2, "w", encoding="utf-8") as f:
                f.write("第2章：2024年4月4日，老郑递给周建一把钥匙和信封，提醒他核对账本。")
            r3 = semantic_memory.build_semantic_memory(ch_dir, cache_path=cache_file, top_k=3)
            self.assertEqual(r3["cache_stats"]["hits"], 2)
            self.assertEqual(r3["cache_stats"]["misses"], 1)

            # 4. Zero future leakage at target_chapter=1 (must NOT include ch3-only 许宁 / 船票)
            top_ch1 = semantic_memory.select_top_k_entities(r3, target_chapter=1, top_k=8)
            names_ch1 = {e["name"] for e in top_ch1}
            self.assertIn("周建", names_ch1)
            self.assertNotIn("许宁", names_ch1)
            self.assertNotIn("船票", names_ch1)

            # 5. Query boost & strict Top-K bound
            top_q = semantic_memory.select_top_k_entities(r3, target_chapter=3, top_k=2, query_text="检查账本")
            self.assertEqual(len(top_q), 2)
            self.assertEqual(top_q[0]["name"], "账本")
            self.assertTrue(top_q[0]["in_query"])

            # 6. Custom summarizer uses separate cache namespace & validates output
            r_custom = semantic_memory.build_semantic_memory(
                ch_dir,
                cache_path=cache_file,
                summarizer=lambda idx, fn, txt: {"key_events": [f"custom summary ch{idx}"]},
            )
            self.assertEqual(r_custom["cache_stats"]["hits"], 0)
            self.assertEqual(r_custom["chapters"][0]["summary_mode"], "custom")
            self.assertEqual(r_custom["chapters"][0]["key_events"], ["custom summary ch1"])
            with self.assertRaises(ValueError):
                semantic_memory.map_chapter(1, "ch01.txt", "测试文本", summarizer=lambda i, f, t: {"key_events": "bad"})  # type: ignore

            # 7. Corrupt cache recovers cleanly without crashing
            with open(cache_file, "w", encoding="utf-8") as f:
                f.write("{corrupt-json")
            r_rec = semantic_memory.build_semantic_memory(ch_dir, cache_path=cache_file)
            self.assertTrue(r_rec["cache_stats"]["corrupt_reset"])
            self.assertEqual(r_rec["cache_stats"]["misses"], 3)

            # 8. Symlink cache path rejected
            sym_cache = os.path.join(td, "sym_cache.json")
            try:
                os.symlink(cache_file, sym_cache)
            except OSError:
                pass
            else:
                with self.assertRaises(ValueError):
                    semantic_memory.build_semantic_memory(ch_dir, cache_path=sym_cache)

            # 9. CLI smoke + empty dir exits 2 with no traceback
            empty_dir = os.path.join(td, "empty")
            os.makedirs(empty_dir)
            r_empty = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.semantic_memory", "--dir", empty_dir],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_empty.returncode, 2)
            self.assertNotIn("Traceback", r_empty.stderr)

            out_json = os.path.join(td, "sem_out.json")
            r_cli = subprocess.run(
                [sys.executable, "-B", "-m", "ai_fixed.semantic_memory", "--dir", ch_dir, "--cache", cache_file, "--json", "--out", out_json],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_cli.returncode, 0, msg=r_cli.stderr)
            self.assertTrue(os.path.exists(out_json))
            cli_data = json.loads(r_cli.stdout)
            self.assertEqual(cli_data["cache_stats"]["hits"], 3)

if __name__ == "__main__":
    unittest.main()
