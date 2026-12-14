#!/usr/bin/env python3
"""Unit & protocol tests for WRITSEAL Local Zero-Dependency MCP Server (`writseal mcp`)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import mcp_server, pipeline, style_profile


class TestWritsealMcpServer(unittest.TestCase):
    def test_01_initialize_ping_and_notification_silence(self):
        init_resp = mcp_server.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "clientInfo": {"name": "test"}},
        })
        self.assertIsNotNone(init_resp)
        self.assertEqual(init_resp["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "writseal-mcp")

        # Notifications (no id) MUST return None
        notif_resp = mcp_server.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        })
        self.assertIsNone(notif_resp)

        ping_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(ping_resp["result"], {})

    def test_02_tools_list_exposes_four_valid_schemas(self):
        resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        tools = resp["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(
            names,
            {"writseal_check", "writseal_scan_text", "writseal_chapter_snapshot", "writseal_style_profile", "writseal_local_ml_perplexity", "writseal_brief", "writseal_detect"},
        )
        for t in tools:
            self.assertEqual(t["inputSchema"]["type"], "object")

    def test_03_tool_scan_text_inline_with_layer15_and_voice(self):
        resp = mcp_server.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "writseal_scan_text",
                "arguments": {
                    "text": "她眼底闪过一丝悲伤，空气仿佛凝固了，终于明白这就是人生的意义。",
                },
            },
        })
        res = resp["result"]
        self.assertFalse(res["isError"])
        sc = res["structuredContent"]
        self.assertGreaterEqual(sc["core"]["hit_count"], 2)
        self.assertIn("flat_sketch_v15", sc)
        self.assertIn("voice_signals", sc)

    def test_04_tool_check_and_chapter_snapshot_real_continuity(self):
        with tempfile.TemporaryDirectory() as td:
            ch_dir = Path(td) / "chapters"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text("陈默清晨来到码头，悄悄藏起那枚青铜怀表，暗暗记下终有一天会派上用场。", encoding="utf-8")
            (ch_dir / "ch02.txt").write_text("陈默在码头遇袭，当场身亡，咽了气。", encoding="utf-8")

            r_chk = mcp_server.handle_jsonrpc_message({
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "writseal_check", "arguments": {"dir": str(ch_dir), "state_check": True}},
            })
            self.assertFalse(r_chk["result"]["isError"])
            chk_data = r_chk["result"]["structuredContent"]
            self.assertEqual(chk_data["schema_version"], "3.5")
            self.assertIn("flat_sketch_v15", chk_data)

            r_snap = mcp_server.handle_jsonrpc_message({
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "writseal_chapter_snapshot", "arguments": {"dir": str(ch_dir)}},
            })
            self.assertFalse(r_snap["result"]["isError"])
            snap_data = r_snap["result"]["structuredContent"]
            self.assertIn("陈默", snap_data["forbidden_deceased_characters"])
            self.assertEqual(len(snap_data["dangling_foreshadowing"]), 1)

    def test_05_tool_style_profile_build_and_compare(self):
        with tempfile.TemporaryDirectory() as td:
            ref_dir = Path(td) / "ref"
            ref_dir.mkdir()
            sample = "武松接过碗，一饮而尽，把碗往桌上一墩，起身拿了哨棒往冈上走。山风吹得枯草沙沙作响，他只顾迈步。"
            (ref_dir / "ch01.txt").write_text(sample * 3, encoding="utf-8")

            r_build = mcp_server.handle_jsonrpc_message({
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "writseal_style_profile", "arguments": {"dir": str(ref_dir)}},
            })
            self.assertFalse(r_build["result"]["isError"])
            prof = r_build["result"]["structuredContent"]
            prof_path = Path(td) / "profile.json"
            style_profile.save_style_profile(prof, str(prof_path))

            r_cmp = mcp_server.handle_jsonrpc_message({
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {
                    "name": "writseal_style_profile",
                    "arguments": {"text": sample * 2, "baseline_path": str(prof_path)},
                },
            })
            self.assertFalse(r_cmp["result"]["isError"])
            self.assertIn("style_drift_score", r_cmp["result"]["structuredContent"])

    def test_06_error_handling_unknown_method_tool_and_missing_dir(self):
        r_m = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 9, "method": "no/such"})
        self.assertEqual(r_m["error"]["code"], -32601)

        r_t = mcp_server.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "no_such_tool", "arguments": {}},
        })
        self.assertEqual(r_t["error"]["code"], -32602)

        r_missing = mcp_server.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "writseal_check", "arguments": {"dir": "/nonexistent/writseal_dir_xyz"}},
        })
        self.assertTrue(r_missing["result"]["isError"])
        self.assertIn("WRITSEAL MCP", r_missing["result"]["content"][0]["text"])

    def test_07_stdio_loop_and_cli_mcp_info(self):
        req_lines = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "{broken json",
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        ]) + "\n"
        out_buf = io.StringIO()
        rc = mcp_server.serve_stdio(io.StringIO(req_lines), out_buf)
        self.assertEqual(rc, 0)
        resps = [json.loads(ln) for ln in out_buf.getvalue().splitlines() if ln.strip()]
        self.assertEqual(len(resps), 3)
        self.assertEqual(resps[0]["id"], 1)
        self.assertEqual(resps[1]["error"]["code"], -32700)
        self.assertEqual(resps[2]["id"], 2)

        # CLI `writseal mcp --info` emits valid mcpServers JSON
        cli_buf = io.StringIO()
        with contextlib.redirect_stdout(cli_buf):
            rc_cli = pipeline.main(["mcp", "--info"])
        self.assertEqual(rc_cli, 0)
        cfg = json.loads(cli_buf.getvalue())
        self.assertEqual(cfg["mcpServers"]["writseal"]["args"], ["mcp"])


if __name__ == "__main__":
    unittest.main()
