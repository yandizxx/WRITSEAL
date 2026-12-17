#!/usr/bin/env python3
"""Unit & loopback-HTTP integration tests for WRITSEAL Optional local-ml & v3 cross-model tracking."""

from __future__ import annotations

import contextlib
import http.server
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path

from ai_fixed import annotation_pipeline, benchmark_v2, local_ml_perplexity as lml, mcp_server, pipeline


class _MockOllamaHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        return

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)
        if self.path == "/v1/completions":
            toks = ["他", "推", "开", "门", "。", "院", "子", "里", "全", "是", "雪", "。", "风", "吹", "得", "门", "板", "响", "。"]
            lps = [-0.8, -0.9, -0.7, -0.8, -0.5, -0.9, -0.8, -0.7, -0.8, -0.9, -0.6, -0.5, -0.8, -0.7, -0.9, -0.8, -0.7, -0.8, -0.6]
            resp = {"choices": [{"logprobs": {"tokens": toks, "token_logprobs": lps}}]}
        elif self.path == "/api/generate":
            items = [{"token": t, "logprob": lp} for t, lp in zip(
                ["武", "松", "把", "碗", "一", "墩", "。", "山", "风", "猛", "地", "刮", "过", "枯", "草", "。", "哨", "棒", "一", "横", "。"],
                [-0.4, -0.5, -0.6, -0.7, -0.5, -4.8, -0.2, -3.5, -4.2, -5.1, -0.9, -4.4, -0.8, -3.9, -4.5, -0.3, -4.9, -5.0, -0.6, -4.7, -0.2],
            )]
            resp = {"logprobs": items}
        else:
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class TestLocalMlPerplexityAndV3CrossModel(unittest.TestCase):
    def test_01_loopback_firewall_blocks_remote_hosts(self):
        for ok_url in ("http://127.0.0.1:11434", "http://localhost:11434/", "http://[::1]:11434"):
            self.assertTrue(lml.validate_loopback_url(ok_url).startswith("http"))
        for bad_url in (
            "https://api.openai.com",
            "http://8.8.8.8:11434",
            "http://0.0.0.0:11434",
            "http://user:pass@127.0.0.1:11434",
            "file:///etc/passwd",
        ):
            with self.assertRaises(ValueError):
                lml.validate_loopback_url(bad_url)

    def test_02_perplexity_and_burstiness_math_separation(self):
        # Short token guard (<16 tokens)
        short = lml.compute_perplexity_metrics(["雨", "停", "了"], [-1.0, -1.0, -1.0])
        self.assertEqual(short["band"], "insufficient_tokens")
        self.assertFalse(short["triggered"])

        # Smooth low-PPL flat AI tokens
        ai_toks = ["早上", "七点", "他", "走", "出门", "。"] * 4
        ai_lps = [-0.9] * len(ai_toks)
        r_ai = lml.compute_perplexity_metrics(ai_toks, ai_lps)
        self.assertTrue(r_ai["advisory_only"])
        self.assertEqual(r_ai["band"], "low_ppl_flat_ai_risk")
        self.assertTrue(r_ai["triggered"])
        self.assertLess(r_ai["perplexity"], 5.0)
        self.assertEqual(r_ai["ppl_burstiness_cv"], 0.0)

        # High-burstiness spiky human prose
        h_toks = ["炉火", "熄", "了", "。"] * 5
        h_lps = [-0.5, -0.5, -0.5, -0.5, -4.5, -5.0, -4.2, -0.3, -0.6, -0.7, -0.6, -0.4, -5.2, -4.8, -4.6, -0.2, -0.5, -0.6, -0.5, -0.5]
        r_h = lml.compute_perplexity_metrics(h_toks, h_lps)
        self.assertEqual(r_h["band"], "high_burstiness_human_like")
        self.assertFalse(r_h["triggered"])
        self.assertGreater(r_h["ppl_burstiness_cv"], 0.5)

    def test_03_live_loopback_http_openai_compat_and_ollama_backends(self):
        srv = http.server.HTTPServer(("127.0.0.1", 0), _MockOllamaHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            base = f"http://127.0.0.1:{port}"
            r1 = lml.query_local_perplexity("测试文本", base_url=base, model="qwen2.5:7b", backend="openai_compat")
            self.assertEqual(r1["backend"], "openai_compat")
            self.assertEqual(r1["band"], "low_ppl_flat_ai_risk")

            r2 = lml.query_local_perplexity("测试文本", base_url=base, model="qwen2.5:7b", backend="ollama")
            self.assertEqual(r2["backend"], "ollama")
            self.assertEqual(r2["band"], "high_burstiness_human_like")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_04_offline_logprobs_cli_and_mcp_tool(self):
        with tempfile.TemporaryDirectory() as td:
            lp_path = Path(td) / "sample_lp.json"
            lp_path.write_text(json.dumps({
                "model": "qwen2.5:7b",
                "tokens": ["他", "看", "了", "一眼", "表", "。"] * 4,
                "token_logprobs": [-0.8] * 24,
            }), encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pipeline.main(["local-ml", "--logprobs-json", str(lp_path), "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(parsed["backend"], "offline_replay")
            self.assertTrue(parsed["triggered"])

            # MCP 5th tool replay
            mcp_resp = mcp_server.handle_jsonrpc_message({
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "writseal_local_ml_perplexity", "arguments": {"logprobs_json": str(lp_path)}},
            })
            self.assertFalse(mcp_resp["result"]["isError"])
            self.assertTrue(mcp_resp["result"]["structuredContent"]["triggered"])

            # Remote URL rejected with exit code 2 and zero traceback
            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                rc_err = pipeline.main(["local-ml", "--text", "测试", "--url", "https://api.openai.com"])
            self.assertEqual(rc_err, 2)
            self.assertIn("零上传防火墙", err_buf.getvalue())

            # Symlink `--file` must be rejected with exit code 2
            secret = Path(td) / "secret.txt"
            secret.write_text("秘密草稿", encoding="utf-8")
            sym_in = Path(td) / "sym_in.txt"
            try:
                sym_in.symlink_to(secret)
            except OSError:
                pass
            else:
                err_sym = io.StringIO()
                with contextlib.redirect_stderr(err_sym):
                    rc_sym = pipeline.main(["local-ml", "--file", str(sym_in)])
                self.assertEqual(rc_sym, 2)

    def test_05_v3_cross_model_source_tracking_and_blind_stripping(self):
        with tempfile.TemporaryDirectory() as td:
            ch_dir = Path(td) / "ch"
            ch_dir.mkdir()
            txt = "陈默在城南码头等候线人，夜风吹得铁皮棚哐当作响。他把怀表塞回大衣内袋，盯着远处微弱的航标灯。" * 10
            (ch_dir / "ch01.txt").write_text(txt, encoding="utf-8")
            (ch_dir / "ch02.txt").write_text("次日清晨，林霜带着卷宗赶到码头，顺着石阶往下看，水面上浮着一层油花。" * 10, encoding="utf-8")

            pool = Path(td) / "pool.jsonl"
            annotation_pipeline.ingest_chapters(
                input_dir=str(ch_dir),
                out_path=str(pool),
                work_id="w_deepseek",
                author_id="m_deepseek",
                genre="urban_suspense",
                split="dev_set",
                origin="author_contributed",
                license_name="CC-BY-4.0",
                source_model="deepseek-r1",
            )
            row = json.loads(pool.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(row["provenance"]["source_model"], "deepseek-r1")

            # Blind dispatch MUST NOT leak `source_model` or `provenance` to annotator packets!
            disp_dir = Path(td) / "disp"
            annotation_pipeline.dispatch_blind_packets(str(pool), str(disp_dir), "ann_1", "ann_2")
            pkt_raw = (disp_dir / "packet_ann_1.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("deepseek-r1", pkt_raw)
            self.assertNotIn("source_model", pkt_raw)

        # Verify benchmark_v2 emits `by_source_model`
        seed = Path(__file__).resolve().parent.parent / "benchmarks" / "semantic_v2" / "starter_seed.jsonl"
        cases = benchmark_v2.load_dataset(str(seed))
        rep = benchmark_v2.evaluate_benchmark_v2(cases)
        self.assertIn("by_source_model", rep)
        self.assertGreaterEqual(len(rep["by_source_model"]), 1)


if __name__ == "__main__":
    unittest.main()
