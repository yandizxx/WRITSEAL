#!/usr/bin/env python3
"""Security & Release Engineering regression suite for WRITSEAL."""

from __future__ import annotations

import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from ai_fixed import chapter_discovery, llm_client, release_audit, semantic_memory, sepia_lint, test_runner

ROOT = Path(__file__).resolve().parent.parent


class TestSecurityAndReleaseRegression(unittest.TestCase):
    """Regression tests for SSRF, header/model injection, bounded reads, symlinks, ReDoS, CI YAML & release parity."""

    def test_01_ssrf_url_validation_blocks_private_metadata_nonstd_and_schemes(self):
        blocked_urls = [
            "http://api.openai.com/v1/chat/completions",
            "https://169.254.169.254/latest/meta-data/",
            "https://10.0.0.1/v1/chat/completions",
            "https://192.168.1.5/v1/chat/completions",
            "https://172.16.0.9/v1/chat/completions",
            "https://[fc00::1]/v1/chat/completions",
            "https://[::ffff:169.254.169.254]/v1/chat/completions",
            "https://0x7f000001/v1/chat/completions",
            "https://2130706433/v1/chat/completions",
            "file:///etc/passwd",
            "ftp://example.com/model",
            "https:///missing-host",
        ]
        for url in blocked_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    llm_client.validate_url(url)

        self.assertEqual(
            llm_client.validate_url("http://127.0.0.1:11434/v1/chat/completions"),
            "http://127.0.0.1:11434/v1/chat/completions",
        )
        self.assertEqual(
            llm_client.validate_url("https://api.openai.com/v1/chat/completions"),
            "https://api.openai.com/v1/chat/completions",
        )

    def test_02_dns_fail_closed_and_no_redirect_ssrf_guards(self):
        fake_private_dns = [(2, 1, 6, "", ("169.254.169.254", 443))]
        with mock.patch("socket.getaddrinfo", return_value=fake_private_dns):
            with self.assertRaises(ValueError):
                llm_client.check_resolved_host_ips("https://evil.example.com/v1")

        fake_loopback_dns = [(2, 1, 6, "", ("127.0.0.1", 443))]
        with mock.patch("socket.getaddrinfo", return_value=fake_loopback_dns):
            with self.assertRaises(ValueError):
                llm_client.check_resolved_host_ips("https://rebind.example.com/v1")

        with mock.patch("socket.getaddrinfo", side_effect=OSError("DNS failure")):
            with self.assertRaises(ValueError):
                llm_client.check_resolved_host_ips("https://unresolvable.example.com/v1")

        handler = llm_client._NoRedirectHandler()
        with self.assertRaises(ValueError):
            handler.redirect_request(None, None, 302, "Found", {}, "http://169.254.169.254/")

    def test_03_model_name_and_crlf_header_injection_blocked(self):
        for bad_model in ["../admin", "gpt-4o\r\nX-Evil: 1", "gemini-2.5:generateContent", "bad model"]:
            with self.subTest(bad_model=bad_model):
                prov = "gemini" if ":" in bad_model else "openai"
                with self.assertRaises(ValueError):
                    llm_client.validate_model_name(bad_model, provider=prov)

        with self.assertRaises(ValueError):
            llm_client._build_request_spec(
                provider="openai",
                model="gpt-4o",
                user_prompt="hi",
                api_key="sk-test\r\nX-Injected: true",
            )
        with self.assertRaises(ValueError):
            llm_client._build_request_spec(
                provider="openai",
                model="gpt-4o",
                user_prompt="hi",
                api_key="sk-test",
                user_agent="WRITSEAL\nX-Injected: true",
            )

    def test_04_bounded_http_response_blocks_oversized_payload(self):
        oversized = io.BytesIO(b"{" + b"a" * 2048 + b"}")
        with self.assertRaises(RuntimeError):
            llm_client._read_bounded_json(oversized, max_bytes=1024)

        valid = io.BytesIO(b'{"ok": true}')
        self.assertEqual(llm_client._read_bounded_json(valid, max_bytes=1024), {"ok": True})

    def test_05_symlink_traversal_rejected_in_chapter_discovery(self):
        if os.name == "nt":
            self.skipTest("POSIX symlink test")
        with tempfile.TemporaryDirectory(prefix="writseal_sec_") as td:
            root = Path(td)
            outside = root / "secret.txt"
            outside.write_text("机密内容", encoding="utf-8")
            ch_dir = root / "chapters"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text("武松走上山冈。", encoding="utf-8")
            link_path = ch_dir / "ch02.txt"
            link_path.symlink_to(outside)

            found = chapter_discovery.discover_chapters(str(ch_dir))
            self.assertEqual([Path(p).name for p in found], ["ch01.txt"])
            with self.assertRaises(ValueError):
                chapter_discovery.ensure_no_symlink_in_path(link_path)

    def test_06_pathological_repetitive_input_no_redos(self):
        text = ("「……（——）」她看了一眼，" * 1500) + "林深走进老宅。"
        with tempfile.TemporaryDirectory(prefix="writseal_redos_") as td:
            (Path(td) / "ch01.txt").write_text(text, encoding="utf-8")
            t0 = time.perf_counter()
            res = sepia_lint.compute_score(text)
            mem = semantic_memory.build_semantic_memory(td)
            elapsed = time.perf_counter() - t0
        self.assertLess(elapsed, 2.5, f"Potential ReDoS regression: took {elapsed:.2f}s")
        self.assertIn("total", res)
        self.assertIn("entity_index", mem)

    def test_07_ci_yaml_syntax_and_release_audit_parity(self):
        ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn('python-version: ["3.10", "3.11", "3.12", "3.13"]', ci_text)
        self.assertIn("ubuntu-latest", ci_text)
        self.assertIn("windows-latest", ci_text)
        self.assertIn("contents: read", ci_text)
        self.assertIn("core.autocrlf false", ci_text)
        self.assertIn("- name: Verify CLI versions\n        run: |\n", ci_text)
        self.assertIn("writseal --version", ci_text)
        self.assertIn("ai_fixed.release_audit --check-tree", ci_text)
        self.assertIn('"setuptools>=61.0"', ci_text)
        self.assertIn("ai_fixed.test_runner --tier fast", ci_text)
        self.assertIn("ai_fixed.test_runner --tier skills", ci_text)
        self.assertIn("ai_fixed.test_runner --tier packaging", ci_text)
        self.assertIn("reproduce_corpus_calibration.py --verify-manifest", ci_text)

        tree_report = release_audit.audit_source_tree(ROOT)
        self.assertTrue(tree_report["ok"], f"Release tree audit failed: {tree_report}")
        self.assertEqual(tree_report["html_files"], [])
        self.assertEqual(tree_report["secret_files"], [])

        fast_mods = test_runner.discover_test_modules("fast")
        slow_mods = test_runner.discover_test_modules("slow")
        all_mods = test_runner.discover_test_modules("all")
        self.assertIn("ai_fixed.test_security_regression", fast_mods)
        self.assertEqual(sorted(fast_mods + slow_mods), all_mods)

        with tempfile.TemporaryDirectory(prefix="writseal_zip_audit_") as td:
            sample_root = Path(td) / "repo"
            sample_root.mkdir()
            (sample_root / "a.txt").write_text("hello", encoding="utf-8")
            (sample_root / "__pycache__").mkdir()
            (sample_root / "__pycache__" / "x.pyc").write_bytes(b"junk")
            out_zip = Path(td) / "out.zip"
            rep = release_audit.build_release_zip(sample_root, out_zip, prefix="WRITSEAL")
            self.assertTrue(rep["ok"], f"ZIP parity failed: {rep}")
            self.assertEqual(rep["zip_files"], 1)



    def test_08_v241_llm_client_proxy_ssrf_controls_and_deterministic_zip(self):
        # 1. allow_proxy=True with NO active proxy env must still check DNS
        with mock.patch.dict(os.environ, {}, clear=True),              mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
            self.assertFalse(llm_client._has_active_proxy("https://api.example.com/v1"))
            with self.assertRaises(ValueError):
                llm_client.check_resolved_host_ips("https://api.example.com/v1")

        # 2. Malformed IP in getaddrinfo fails closed
        with mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("not-an-ip", 443))]):
            with self.assertRaises(ValueError):
                llm_client.check_resolved_host_ips("https://api.example.com/v1")

        # 3. ASCII control chars rejected in headers & invalid UTF-8/JSON normalized to RuntimeError
        with self.assertRaises(ValueError):
            llm_client._validate_header_value("bad\x00header", "X-Test")
        with self.assertRaises(RuntimeError):
            llm_client._read_bounded_json(io.BytesIO(b"\xff\xfe"), max_bytes=1024)
        with self.assertRaises(RuntimeError):
            llm_client._read_bounded_json(io.BytesIO(b"{not-json"), max_bytes=1024)

        # 4. Deterministic ZIP produces identical SHA-256 bytes across repeated builds
        with tempfile.TemporaryDirectory(prefix="writseal_detzip_") as td:
            sroot = Path(td) / "repo"
            sroot.mkdir()
            (sroot / "x.txt").write_text("deterministic", encoding="utf-8")
            z1 = Path(td) / "z1.zip"
            z2 = Path(td) / "z2.zip"
            release_audit.build_release_zip(sroot, z1, prefix="WRITSEAL")
            release_audit.build_release_zip(sroot, z2, prefix="WRITSEAL")
            self.assertEqual(z1.read_bytes(), z2.read_bytes())


    def test_09_dns_rebinding_pinned_ip_prevents_second_lookup(self):
        """Pinned transport must connect directly to the validated IP with only 1 DNS lookup."""
        getaddr_calls = []
        connect_targets = []

        def fake_getaddrinfo(host, port, *args, **kwargs):
            getaddr_calls.append((host, port))
            if len(getaddr_calls) == 1:
                return [(2, 1, 6, "", ("93.184.216.34", port))]
            return [(2, 1, 6, "", ("169.254.169.254", port))]

        class _StopSentinel(RuntimeError):
            pass

        def fake_create_connection(address, *args, **kwargs):
            connect_targets.append(address)
            raise _StopSentinel("pinned_connect_verified")

        with mock.patch.dict(os.environ, {}, clear=True),              mock.patch("socket.getaddrinfo", side_effect=fake_getaddrinfo),              mock.patch("socket.create_connection", side_effect=fake_create_connection):
            with self.assertRaises(_StopSentinel):
                llm_client.post_json_with_retry(
                    "https://rebind.example.com/v1/chat/completions",
                    {"model": "gpt-4o-mini"},
                    {"Authorization": "Bearer test"},
                    retries=0,
                )
        self.assertEqual(len(getaddr_calls), 1, f"Expected single DNS lookup, got {getaddr_calls}")
        self.assertEqual(connect_targets, [("93.184.216.34", 443)])

    def test_10_release_audit_rejects_duplicate_zip_entries_and_fifo(self):
        """verify_release_zip must reject duplicate archive entries; audit_source_tree must not hang on FIFO."""
        import warnings, zipfile
        with tempfile.TemporaryDirectory(prefix="writseal_dupzip_") as td:
            sroot = Path(td) / "repo"
            sroot.mkdir()
            (sroot / "a.txt").write_text("clean", encoding="utf-8")
            dup_zip = Path(td) / "dup.zip"
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(dup_zip, "w") as zf:
                    zf.writestr("WRITSEAL/a.txt", "poisoned")
                    zf.writestr("WRITSEAL/a.txt", "clean")
            rep = release_audit.verify_release_zip(sroot, dup_zip, prefix="WRITSEAL")
            self.assertFalse(rep["ok"])
            self.assertIn("a.txt", rep["duplicate_entries"])

            if hasattr(os, "mkfifo"):
                os.mkfifo(sroot / "hang_pipe")
                tree_rep = release_audit.audit_source_tree(sroot)
                self.assertTrue(tree_rep["ok"])
                self.assertEqual(tree_rep["file_count"], 1)


if __name__ == "__main__":
    unittest.main()
