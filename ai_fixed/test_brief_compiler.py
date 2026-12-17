#!/usr/bin/env python3
"""Tests for WRITSEAL Pre-Write Context Compiler (`writseal brief` + MCP `writseal_brief`)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import brief_compiler, mcp_server, pipeline, style_profile


class TestBriefCompiler(unittest.TestCase):
    def _make_sample_chapters(self, root: Path) -> Path:
        ch_dir = root / "chapters"
        ch_dir.mkdir(parents=True, exist_ok=True)
        (ch_dir / "ch01.txt").write_text(
            "第一章 雨夜码头\n"
            "林默在雨夜的码头清点货物，口袋里只剩三百两银子。苏婉低声告诉他，老周昨晚已经在药铺遇害身亡，绝不可能再露面。"
            "林默把那枚青铜印章揣进怀里，决定三天后去城西茶楼查清密信的下落。",
            encoding="utf-8",
        )
        (ch_dir / "ch02.txt").write_text(
            "第二章 茶楼断钥\n"
            "次日清晨，林默赶到城西茶楼，青铜印章在混乱中彻底碎裂损毁。"
            "苏婉推开后窗，示意他顺着青石小巷撤离。远处传来三声短促的梆子响，林默回头望见屋檐下垂着半截红绳。",
            encoding="utf-8",
        )
        (ch_dir / "ch03.txt").write_text(
            "第三章 未来章节不应泄露\n"
            "三天后，林默在北门遭遇伏击，苏婉为了掩护他当场中箭身亡。幕后黑手陆沉舟首次现身，亮出了传说中的黑曜石虎符。",
            encoding="utf-8",
        )
        return ch_dir

    def test_01_zero_future_leakage_cutoff(self):
        with tempfile.TemporaryDirectory() as td:
            ch_dir = self._make_sample_chapters(Path(td))
            brief = brief_compiler.compile_prewrite_brief(str(ch_dir), next_chapter=3)
            self.assertEqual(brief["next_chapter"], 3)
            self.assertEqual(brief["available_chapters"], 3)
            self.assertEqual(brief["included_chapters"], 2)
            self.assertEqual(brief["excluded_future_chapters"], 1)
            # Chapter 3 future plot details MUST NOT leak into Chapter 3 pre-write brief!
            md = brief["prompt_markdown"]
            self.assertNotIn("陆沉舟", md)
            self.assertNotIn("黑曜石虎符", md)
            self.assertNotIn("苏婉", brief["forbidden_deceased_characters"])
            self.assertEqual(brief["recent_chapter_bridge"]["chapter_index"], 2)
            self.assertEqual(brief["recent_chapter_bridge"]["chapter_name"], "ch02.txt")
            self.assertIn("半截红绳", brief["recent_chapter_bridge"]["tail_excerpt"])

    def test_02_default_next_chapter_includes_all_and_tracks_deceased(self):
        with tempfile.TemporaryDirectory() as td:
            ch_dir = self._make_sample_chapters(Path(td))
            brief = brief_compiler.compile_prewrite_brief(str(ch_dir))
            self.assertEqual(brief["next_chapter"], 4)
            self.assertEqual(brief["included_chapters"], 3)
            self.assertEqual(brief["excluded_future_chapters"], 0)
            self.assertIn("苏婉", brief["forbidden_deceased_characters"])
            self.assertIn("WRITSEAL 写前上下文简报 — 第 4 章", brief["prompt_markdown"])
            self.assertIn("已身亡角色", brief["prompt_markdown"])

    def test_03_first_chapter_and_style_profile_lock(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ch_dir = self._make_sample_chapters(root)
            prof = style_profile.build_profile_from_dir(str(ch_dir))
            prof_path = root / "author_profile.json"
            prof_path.write_text(json.dumps(prof, ensure_ascii=False), encoding="utf-8")

            b1 = brief_compiler.compile_prewrite_brief(
                str(ch_dir),
                next_chapter=1,
                author_profile=str(prof_path),
                style="鲁迅",
            )
            self.assertEqual(b1["included_chapters"], 0)
            self.assertEqual(b1["excluded_future_chapters"], 3)
            ap = b1["style_lock"]["author_profile"]
            self.assertIsNotNone(ap)
            self.assertGreaterEqual(ap["sample_count"], 1)
            self.assertIsNotNone(ap["dialogue_ratio"])
            self.assertIsNotNone(ap["lexical_diversity"])
            self.assertIsNotNone(b1["style_lock"]["style_guidance"])
            self.assertIn("首章创作", b1["prompt_markdown"])
            self.assertIn("6D 作者文风基线", b1["prompt_markdown"])
            self.assertNotIn("=None", b1["prompt_markdown"])
            self.assertIn("鲁迅", b1["prompt_markdown"])
            self.assertIn("核心抓手", b1["prompt_markdown"])
            self.assertIn("约束：", b1["prompt_markdown"])

    def test_04_cli_markdown_json_out_and_error_exit2(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ch_dir = self._make_sample_chapters(root)
            out_md = root / "brief_ch3.md"

            rc = pipeline.main(["brief", "--dir", str(ch_dir), "--next-chapter", "3", "--focus", "茶楼", "--out", str(out_md)])
            self.assertEqual(rc, 0)
            saved = out_md.read_text(encoding="utf-8")
            self.assertIn("第 3 章", saved)
            self.assertNotIn("陆沉舟", saved)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_json = pipeline.main(["brief", "--dir", str(ch_dir), "--next-chapter", "3", "--json"])
            self.assertEqual(rc_json, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(parsed["schema_version"], brief_compiler.BRIEF_SCHEMA_VERSION)
            self.assertEqual(parsed["included_chapters"], 2)

            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                rc_err = pipeline.main(["brief", "--dir", str(ch_dir), "--next-chapter", "0"])
            self.assertEqual(rc_err, 2)
            self.assertIn("写前上下文编译错误", err_buf.getvalue())

            # Symlink `--out` must be rejected with exit code 2
            real_target = root / "real_target.txt"
            real_target.write_text("PROTECTED", encoding="utf-8")
            sym_out = root / "sym_out.md"
            try:
                sym_out.symlink_to(real_target)
            except OSError:
                pass
            else:
                err_sym = io.StringIO()
                with contextlib.redirect_stderr(err_sym):
                    rc_sym = pipeline.main(["brief", "--dir", str(ch_dir), "--next-chapter", "2", "--out", str(sym_out)])
                self.assertEqual(rc_sym, 2)
                self.assertEqual(real_target.read_text(encoding="utf-8"), "PROTECTED")

    def test_05_mcp_6th_tool_writseal_brief(self):
        list_resp = mcp_server.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/list",
            "params": {},
        })
        names = [t["name"] for t in list_resp["result"]["tools"]]
        self.assertIn("writseal_brief", names)
        self.assertEqual(len(names), 7)

        with tempfile.TemporaryDirectory() as td:
            ch_dir = self._make_sample_chapters(Path(td))
            call_resp = mcp_server.handle_jsonrpc_message({
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "writseal_brief",
                    "arguments": {"dir": str(ch_dir), "next_chapter": 3, "focus": "茶楼"},
                },
            })
            self.assertFalse(call_resp["result"]["isError"])
            sc = call_resp["result"]["structuredContent"]
            self.assertEqual(sc["included_chapters"], 2)
            self.assertEqual(sc["excluded_future_chapters"], 1)
            self.assertNotIn("陆沉舟", sc["prompt_markdown"])


    def test_06_scene_mode_style_dial_precedence_and_budget(self):
        from ai_fixed import novel_state_core

        with tempfile.TemporaryDirectory() as td:
            ch_dir = self._make_sample_chapters(Path(td))
            b_trans = brief_compiler.compile_prewrite_brief(
                str(ch_dir), next_chapter=3, style="鲁迅", scene_mode="transition"
            )
            self.assertEqual(b_trans["style_lock"]["scene_mode"]["mode"], "transition")
            self.assertEqual(b_trans["style_lock"]["scene_mode"]["style_intensity"], "20%")
            md_trans = b_trans["prompt_markdown"]
            self.assertIn(brief_compiler.RULE_PRECEDENCE_STACK, md_trans)
            self.assertIn("过渡场严禁强行硬拗比喻", md_trans)
            self.assertNotIn("核心抓手", md_trans)
            self.assertLessEqual(md_trans.count("  - 约束："), 1)

            b_climax = brief_compiler.compile_prewrite_brief(
                str(ch_dir), next_chapter=3, style="鲁迅", scene_mode="climax"
            )
            self.assertEqual(b_climax["style_lock"]["scene_mode"]["style_intensity"], "80%")
            self.assertIn("核心抓手", b_climax["prompt_markdown"])
            self.assertLessEqual(b_climax["prompt_markdown"].count("  - 约束："), 3)

            # Force 600-char truncation and verify author_profile is NEVER dropped
            oversized_lock = {
                "core_rule_count": 22,
                "precedence_stack": brief_compiler.RULE_PRECEDENCE_STACK,
                "scene_mode": brief_compiler.SCENE_MODE_PROFILES["climax"],
                "author_profile": {
                    "sample_count": 5, "sentence_length_cv": 0.62, "sentence_length_entropy": 2.4,
                    "dialogue_ratio": 0.35, "sensory_density": 0.18, "narrator_explanation_ratio": 0.05, "lexical_diversity": 0.71,
                },
                "style_guidance": {
                    "requested": "自定义", "label": "长测试",
                    "focus": "甲" * 80,
                    "checklist": ["乙" * 70, "丙" * 70, "丁" * 70],
                },
            }
            rendered_lines = brief_compiler._render_style_section(oversized_lock)
            rendered_str = "\n".join(rendered_lines)
            self.assertLessEqual(len(rendered_str), brief_compiler.MAX_STYLE_SECTION_CHARS)
            self.assertIn("6D 作者文风基线", rendered_str)
            self.assertLess(rendered_str.count("  - 约束："), 3)

            # novel_state_core.compile_state_brief pass-through
            b_core = novel_state_core.compile_state_brief(ch_dir, next_chapter=3, style="鲁迅", scene_mode="dialogue")
            self.assertEqual(b_core["style_lock"]["scene_mode"]["mode"], "dialogue")

            # CLI valid + invalid + empty scene-mode
            buf_ok = io.StringIO()
            with contextlib.redirect_stdout(buf_ok):
                rc_ok = pipeline.main(["brief", "--dir", str(ch_dir), "--next-chapter", "3", "--scene-mode", "transition"])
            self.assertEqual(rc_ok, 0)
            self.assertIn("过渡/交代场", buf_ok.getvalue())

            for bad_mode in ("invalid_mode", ""):
                err_buf = io.StringIO()
                with contextlib.redirect_stderr(err_buf):
                    rc_bad = pipeline.main(["brief", "--dir", str(ch_dir), "--next-chapter", "3", "--scene-mode", bad_mode])
                self.assertEqual(rc_bad, 2)
                self.assertIn("scene_mode", err_buf.getvalue())

            # MCP valid + malformed types must NEVER crash
            call_resp = mcp_server.handle_jsonrpc_message({
                "jsonrpc": "2.0", "id": 12, "method": "tools/call",
                "params": {"name": "writseal_brief", "arguments": {"dir": str(ch_dir), "next_chapter": 3, "style": "鲁迅", "scene_mode": "action"}},
            })
            self.assertFalse(call_resp["result"]["isError"])
            self.assertEqual(call_resp["result"]["structuredContent"]["style_lock"]["scene_mode"]["mode"], "action")

            for idx_b, bad_args in enumerate([
                {"dir": str(ch_dir), "focus": 123},
                {"dir": str(ch_dir), "style": 123},
                {"dir": str(ch_dir), "next_chapter": True},
                {"dir": str(ch_dir), "unreliable_chapters": "1,2"},
                {"dir": str(ch_dir), "scene_mode": ""},
                {"dir": str(ch_dir), "scene_mode": "bogus"},
            ], 20):
                bad_resp = mcp_server.handle_jsonrpc_message({
                    "jsonrpc": "2.0", "id": idx_b, "method": "tools/call",
                    "params": {"name": "writseal_brief", "arguments": bad_args},
                })
                self.assertTrue(bad_resp["result"]["isError"], f"Expected isError for {bad_args}")


if __name__ == "__main__":
    unittest.main()
