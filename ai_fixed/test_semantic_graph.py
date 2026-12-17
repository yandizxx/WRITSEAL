#!/usr/bin/env python3
"""TDD suite for WRITSEAL v8.9.1 minimal semantic graph & `--semantic-dry-run` pipeline."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from ai_fixed import chapter_discovery, pipeline, semantic_memory


CH1 = (
    "2026年3月12日，林深走进老街茶馆。林深握着那只铜怀表，坐在靠窗木桌旁。\n"
    "林主任抬头看向门口，陈明推门进来，递给他一份合同。\n"
    "林深和陈明在老街茶馆核对了三笔账目，总额12万元。\n"
)

CH2 = (
    "2026年3月18日，陈刚赶到城南仓库，和林深核对旧货清单。\n"
    "老陈在门口抽烟，谁也没提那只铜怀表。林深带着笔记本离开城南仓库，回到公证处。\n"
)


class TestSemanticGraphV891(unittest.TestCase):
    def _write_chapters(self, root: str) -> str:
        cdir = Path(root) / "chapters"
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "ch01.txt").write_text(CH1, encoding="utf-8")
        (cdir / "ch02.txt").write_text(CH2, encoding="utf-8")
        return str(cdir)

    def test_01_semantic_graph_typed_nodes_aliases_and_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = self._write_chapters(tmp)
            rep = semantic_memory.build_semantic_memory(cdir, top_k=10)
            self.assertEqual(rep["schema_version"], "1.1")
            graph = rep.get("semantic_graph")
            self.assertIsInstance(graph, dict)

            nodes = {n["id"]: n for n in graph["nodes"]}
            # Typed nodes: character, item, location
            self.assertIn("林深", nodes)
            self.assertEqual(nodes["林深"]["entity_type"], "character")
            self.assertIn("林主任", nodes["林深"].get("aliases", []))
            # Ambiguous surname 陈 (陈明 + 陈刚) must NOT falsely merge 老陈
            self.assertNotIn("老陈", nodes.get("陈明", {}).get("aliases", []))
            self.assertNotIn("老陈", nodes.get("陈刚", {}).get("aliases", []))

            self.assertIn("怀表", nodes)
            self.assertEqual(nodes["怀表"]["entity_type"], "item")
            self.assertIn("老街茶馆", nodes)
            self.assertEqual(nodes["老街茶馆"]["entity_type"], "location")

            edges = graph["edges"]
            edge_triples = {(e["source"], e["relation"], e["target"]) for e in edges}
            self.assertIn(("林深", "possesses", "怀表"), edge_triples)
            self.assertIn(("林深", "located_at", "老街茶馆"), edge_triples)
            co_pairs = {
                tuple(sorted((e["source"], e["target"])))
                for e in edges
                if e["relation"] == "co_occurs"
            }
            self.assertIn(tuple(sorted(("林深", "陈明"))), co_pairs)

    def test_02_semantic_graph_zero_future_leakage_on_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = self._write_chapters(tmp)
            rep = semantic_memory.build_semantic_memory(cdir, target_chapter=1, top_k=10)
            cw = rep["context_window"]
            self.assertEqual(cw["target_chapter"], 1)
            active_names = {e["name"] for e in cw["active_entities"]}
            self.assertNotIn("陈刚", active_names)
            self.assertNotIn("城南仓库", active_names)
            self.assertGreater(len(cw.get("active_edges", [])), 0)
            for edge in cw.get("active_edges", []):
                self.assertTrue(all(ch <= 1 for ch in edge["chapters"]), f"Future leak in edge: {edge}")
                self.assertNotEqual(edge["target"], "城南仓库")
                self.assertNotEqual(edge["source"], "陈刚")
                self.assertNotEqual(edge["target"], "陈刚")

    def test_03_pipeline_semantic_dry_run_schema_3_1_and_evaluator_injection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = self._write_chapters(tmp)
            cache_file = str(Path(tmp) / "sem_cache.json")

            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                rc1 = pipeline.main([
                    "check",
                    "--dir", cdir,
                    "--semantic-dry-run",
                    "--semantic-cache", cache_file,
                    "--top-k", "6",
                    "--evaluate-dry-run",
                    "--json",
                ])
            self.assertEqual(rc1, 0)
            out1 = json.loads(buf1.getvalue())
            self.assertEqual(out1["schema_version"], "3.5")
            self.assertIn("semantic", out1)
            self.assertGreater(out1["summary"]["semantic_node_count"], 0)
            self.assertGreater(out1["summary"]["semantic_edge_count"], 0)
            self.assertEqual(out1["semantic"]["cache_stats"]["misses"], 2)
            self.assertEqual(out1["semantic"]["cache_stats"]["hits"], 0)
            # Evaluator prompt must include bounded semantic graph context
            prompt = out1["evaluator"]["review_prompt"]
            self.assertIn("本地跨章语义图谱与活跃实体参考", prompt)
            self.assertIn("林深", prompt)

            # Second run should hit SHA-256 cache 100%
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = pipeline.main([
                    "check",
                    "--dir", cdir,
                    "--semantic-dry-run",
                    "--semantic-cache", cache_file,
                    "--json",
                ])
            self.assertEqual(rc2, 0)
            out2 = json.loads(buf2.getvalue())
            self.assertEqual(out2["semantic"]["cache_stats"]["hits"], 2)
            self.assertEqual(out2["semantic"]["cache_stats"]["misses"], 0)

    def test_04_security_and_edge_regressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chapters"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text(CH1, encoding="utf-8")

            # (a) discover_chapters skips symlinked chapter files
            secret = Path(tmp) / "outside_secret.txt"
            secret.write_text("SECRET_CONTENT", encoding="utf-8")
            try:
                os.symlink(str(secret), str(cdir / "ch02_link.txt"))
            except OSError:
                pass
            else:
                found = chapter_discovery.discover_chapters(str(cdir))
                self.assertEqual([os.path.basename(p) for p in found], ["ch01.txt"])

            # (b) SemanticCache rejects parent directory symlink traversal
            real_target = Path(tmp) / "real_target"
            real_target.mkdir()
            link_dir = Path(tmp) / "link_dir"
            try:
                os.symlink(str(real_target), str(link_dir))
            except OSError:
                pass
            else:
                with self.assertRaises(ValueError):
                    semantic_memory.SemanticCache(cache_path=str(link_dir / "cache.json"))

            # (c) Two distinct lambda summarizers must NOT collide in cache
            cache_file = str(Path(tmp) / "lambda_cache.json")
            r1 = semantic_memory.build_semantic_memory(
                str(cdir),
                cache_path=cache_file,
                summarizer=lambda i, f, t: {"key_events": ["事件A"]},
            )
            r2 = semantic_memory.build_semantic_memory(
                str(cdir),
                cache_path=cache_file,
                summarizer=lambda i, f, t: {"key_events": ["事件B"]},
            )
            self.assertEqual(r1["chapters"][0]["key_events"], ["事件A"])
            self.assertEqual(r2["chapters"][0]["key_events"], ["事件B"])

            # (d) max_events=0 with custom summarizer returns []
            r0 = semantic_memory.build_semantic_memory(
                str(cdir),
                max_events=0,
                summarizer=lambda i, f, t: {"key_events": ["不应保留"]},
            )
            self.assertEqual(r0["chapters"][0]["key_events"], [])


    def test_05_negative_chinese_false_positives_and_alias_protection(self) -> None:
        text = (
            "他马上说不出话，对周围看了一眼，把白纸递给旁边的顾客。"
            "她把钱包拿出来，又把毛巾放在方桌上，高声说周末回到老家。"
            "黄昏在窗外褪去，万一走漏风声何必问我。马强走进房间，老马点点头。"
            "他在门外看医院，她在家里开书店，他在心里骂公司，林深在老街的茶馆等了半小时。"
            "随后林深躲进城南仓库，晚上住在和平酒店。"
        )
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chapters"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text(text, encoding="utf-8")
            rep = semantic_memory.build_semantic_memory(str(cdir), top_k=20)
            nodes = {n["id"]: n for n in rep["semantic_graph"]["nodes"]}
            for bad_char in ("马上", "万一", "高声", "黄昏", "周围", "白纸", "钱包", "毛巾"):
                self.assertNotIn(bad_char, nodes, f"False-positive character leaked: {bad_char}")
            for bad_loc in ("门外看医院", "家里开书店", "心里骂公司", "老街的茶馆"):
                self.assertNotIn(bad_loc, nodes, f"False-positive location leaked: {bad_loc}")
            # Alias merge for 马强 <- 老马 must succeed (not broken by 马上)
            self.assertIn("马强", nodes)
            self.assertIn("老马", nodes["马强"].get("aliases", []))
            # Real locations with 躲进 / 住在 must be extracted
            self.assertIn("城南仓库", nodes)
            self.assertIn("和平酒店", nodes)

    def test_06_corrupt_cache_entry_recovery_and_closure_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = self._write_chapters(tmp)
            cache_file = Path(tmp) / "corrupt_entry_cache.json"
            # Write a schema-valid cache containing a partially corrupt entry
            ch1_digest = semantic_memory.compute_chapter_digest(CH1)
            bad_key = semantic_memory.make_cache_key(ch1_digest, summary_mode="extractive")
            cache_file.write_text(
                json.dumps({
                    "schema_version": semantic_memory.SEMANTIC_SCHEMA_VERSION,
                    "version": "v8.9.1",
                    "entries": {bad_key: {"corrupt": True}},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            rep = semantic_memory.build_semantic_memory(cdir, cache_path=str(cache_file))
            self.assertTrue(rep["cache_stats"]["corrupt_reset"])
            self.assertEqual(rep["cache_stats"]["misses"], 2)

            # Two closures from the same factory must NOT collide when summary_mode is omitted
            def make_sum(tag: str):
                def _fn(i: int, f: str, t: str):
                    return {"key_events": [f"事件-{tag}"]}
                return _fn

            c2 = str(Path(tmp) / "closure_cache.json")
            r_a = semantic_memory.build_semantic_memory(cdir, cache_path=c2, summarizer=make_sum("A"))
            r_b = semantic_memory.build_semantic_memory(cdir, cache_path=c2, summarizer=make_sum("B"))
            self.assertEqual(r_a["chapters"][0]["key_events"], ["事件-A"])
            self.assertEqual(r_b["chapters"][0]["key_events"], ["事件-B"])

    def test_07_small_topk_preserves_item_location_edges_and_alias_query_boost(self) -> None:
        crowded = (
            "林深走进老街茶馆，握着那只铜怀表。林深和陈明说话，林深又和王磊、刘洋、张华、赵敏寒暄。\n"
            "王磊点头，刘洋起身，张华倒茶，赵敏递过名片，陈明笑着坐下，林主任合上笔记本。\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chapters"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text(crowded, encoding="utf-8")
            rep = semantic_memory.build_semantic_memory(str(cdir), top_k=4, query_text="林主任来了")
            cw = rep["context_window"]
            by_name = {e["name"]: e for e in cw["active_entities"]}
            self.assertIn("林深", by_name)
            self.assertTrue(by_name["林深"]["in_query"])
            triples = {(e["source"], e["relation"], e["target"]) for e in cw["active_edges"]}
            self.assertIn(("林深", "possesses", "怀表"), triples)
            self.assertIn(("林深", "located_at", "老街茶馆"), triples)

    def test_08_invalid_topk_rejected_with_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = self._write_chapters(tmp)
            self.assertEqual(
                pipeline.main(["check", "--dir", cdir, "--semantic-dry-run", "--top-k", "-3"]),
                2,
            )
            self.assertEqual(
                semantic_memory.main(["--dir", cdir, "--top-k", "0"]),
                2,
            )

    def test_09_directional_transferred_to_and_dialogue_with(self) -> None:
        text = (
            "2026年4月1日，林深走进老街茶馆。林深把那只铜怀表交给陈明，低声问陈明账本在哪里。\n"
            "陈明接过铜怀表，说道明早去公证处。\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chapters"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text(text, encoding="utf-8")
            rep = semantic_memory.build_semantic_memory(str(cdir), top_k=10)
            edges = rep["semantic_graph"]["edges"]
            transfers = [e for e in edges if e["relation"] == "transferred_to"]
            self.assertEqual(len(transfers), 1, f"Expected 1 transfer edge, got: {transfers}")
            t = transfers[0]
            self.assertEqual(t["source"], "林深")
            self.assertEqual(t["target"], "陈明")
            self.assertIn("怀表", t.get("items", []))
            self.assertEqual(t.get("confidence"), "high")
            self.assertTrue(t.get("evidence"))

            dialogues = {
                tuple(sorted((e["source"], e["target"])))
                for e in edges
                if e["relation"] == "dialogue_with"
            }
            self.assertIn(tuple(sorted(("林深", "陈明"))), dialogues)

            ctx_str = semantic_memory.format_semantic_context(rep["context_window"])
            self.assertIn("转交", ctx_str)
            self.assertIn("怀表", ctx_str)

    def test_10_custom_summarizer_strict_entity_types_and_extra_locations(self) -> None:
        text = "林深赶到白塔寺，把笔记本放在石阶上。\n"
        # Untyped new entity from custom summarizer must raise ValueError
        with self.assertRaises(ValueError):
            semantic_memory.map_chapter(
                1, "ch01.txt", text,
                summarizer=lambda i, f, t: {"key_events": ["到达"], "entities": {"旧码头": 2}},
            )
        # Invalid entity_type must raise ValueError
        with self.assertRaises(ValueError):
            semantic_memory.map_chapter(
                1, "ch01.txt", text,
                summarizer=lambda i, f, t: {
                    "key_events": ["到达"],
                    "entities": {"旧码头": 2},
                    "entity_types": {"旧码头": "planet"},
                },
            )
        # Valid typed custom entity succeeds
        rec = semantic_memory.map_chapter(
            1, "ch01.txt", text,
            summarizer=lambda i, f, t: {
                "key_events": ["到达"],
                "entities": {"旧码头": 2},
                "entity_types": {"旧码头": "location"},
            },
        )
        self.assertEqual(rec["entity_types"]["旧码头"], "location")

        # Configurable extra_locations extracts 白塔寺 as location + located_at edge
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chapters"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text(text, encoding="utf-8")
            rep = semantic_memory.build_semantic_memory(str(cdir), extra_locations=["白塔寺"])
            nodes = {n["id"]: n for n in rep["semantic_graph"]["nodes"]}
            self.assertIn("白塔寺", nodes)
            self.assertEqual(nodes["白塔寺"]["entity_type"], "location")
            triples = {(e["source"], e["relation"], e["target"]) for e in rep["semantic_graph"]["edges"]}
            self.assertIn(("林深", "located_at", "白塔寺"), triples)

    def test_11_semantic_hard_negative_benchmark_8_cases_gate(self) -> None:
        import benchmark_semantic
        report = benchmark_semantic.run_semantic_benchmark()
        self.assertEqual(report["case_count"], 8)
        self.assertGreaterEqual(report["entity_f1"], 0.90)
        self.assertGreaterEqual(report["relation_f1"], 0.90)
        self.assertEqual(report["hard_negative_fpr"], 0.0)
        self.assertTrue(report["gate_passed"])


    def test_12_review_regressions_clause_transfers_strict_schema_and_custom_relations(self) -> None:
        # 1. Multi-transfer clause isolation: each transfer binds ONLY its own clause item
        r_multi = semantic_memory.map_chapter(
            1, "ch01.txt", "林深把钥匙交给陈明，陈明把怀表递给周建。\n"
        )
        t_map = {
            (e["source"], e["target"]): e.get("items", [])
            for e in r_multi["relations"]
            if e["relation"] == "transferred_to"
        }
        self.assertEqual(t_map, {("林深", "陈明"): ["钥匙"], ("陈明", "周建"): ["怀表"]})

        # 2. Negated transfer clause must not emit transferred_to
        r_neg = semantic_memory.map_chapter(
            1, "ch01.txt", "林深把怀表还给陈明，但没有把钥匙交给周建。\n"
        )
        t_neg = {
            (e["source"], e["target"]): e.get("items", [])
            for e in r_neg["relations"]
            if e["relation"] == "transferred_to"
        }
        self.assertEqual(t_neg, {("林深", "陈明"): ["怀表"]})

        # 3. Custom summarizer strict fail-fast on bad entities / time_anchors / orphan entity_types
        base_text = "林深赶到白塔寺。\n"
        for bad_payload in (
            {"key_events": ["到达"], "entities": "not-a-dict"},
            {"key_events": ["到达"], "entities": {"林深": True}},
            {"key_events": ["到达"], "time_anchors": "2026年"},
            {"key_events": ["到达"], "entity_types": {"幽灵地点": "location"}},
        ):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_payload}"):
                semantic_memory.map_chapter(
                    1, "ch01.txt", base_text, summarizer=lambda i, f, t, p=bad_payload: p
                )

        # 4. Custom summarizer injected typed entity MUST participate in relation extraction
        r_custom = semantic_memory.map_chapter(
            1,
            "ch01.txt",
            base_text,
            summarizer=lambda i, f, t: {
                "key_events": ["到达"],
                "entities": {"白塔寺": 1},
                "entity_types": {"白塔寺": "location"},
            },
        )
        rel_triples = {(e["source"], e["relation"], e["target"]) for e in r_custom["relations"]}
        self.assertIn(("林深", "located_at", "白塔寺"), rel_triples)

    def test_13_zero_future_alias_and_edge_items_leakage(self) -> None:
        ch1 = ("ch01.txt", "老陈走进公证处，把怀表放下。林深把钥匙交给周建。")
        ch2 = ("ch02.txt", "陈明走进公证处，拿起怀表。林深把怀表交给周建。")
        rep = semantic_memory.build_semantic_memory(
            "mem_test", chapters_data=[ch1, ch2], target_chapter=1, top_k=10
        )
        cw = rep["context_window"]
        names = {e["name"] for e in cw["active_entities"]}
        self.assertIn("老陈", names)
        self.assertNotIn("陈明", names)
        tr_edges = [
            e for e in cw["active_edges"]
            if e["relation"] == "transferred_to" and e["source"] == "林深" and e["target"] == "周建"
        ]
        self.assertEqual(len(tr_edges), 1)
        self.assertEqual(tr_edges[0].get("items"), ["钥匙"])

    def test_14_interrogative_multi_item_long_negation_and_benchmark_metrics(self) -> None:
        ch1 = (
            "ch01.txt",
            "林深问陈明是否把怀表交给周建？"
            "林深拿着账本把怀表交给陈明。"
            "林深根本没有打算把那只祖传的铜钥匙交给周建。",
        )
        rep = semantic_memory.build_semantic_memory("mem_test", chapters_data=[ch1], top_k=10)
        trs = [e for e in rep["semantic_graph"]["edges"] if e["relation"] == "transferred_to"]
        self.assertEqual(len(trs), 1)
        self.assertEqual((trs[0]["source"], trs[0]["target"], trs[0].get("items")), ("林深", "陈明", ["怀表"]))
        import benchmark_semantic
        bm = benchmark_semantic.run_semantic_benchmark()
        self.assertEqual(bm["alias_merge_accuracy"], 1.0)
        self.assertEqual(len(bm["entity_recall_wilson_95ci"]), 2)

    def test_15_negated_location_trailing_negation_possess_and_clause_scoped_interrogative(self) -> None:
        ch1 = (
            "ch01.txt",
            "林深站在门口，林深没有走进老街茶馆。"
            "林深握着怀表没说话，陈明看着他。"
            "林深把钥匙交给陈明，陈明确认是否签字。",
        )
        rep = semantic_memory.build_semantic_memory("m", chapters_data=[ch1], top_k=10)
        edges = rep["semantic_graph"]["edges"]
        self.assertFalse(any(e["relation"] == "located_at" and e["target"] == "老街茶馆" for e in edges))
        self.assertTrue(any(e["relation"] == "possesses" and e["source"] == "林深" and e["target"] == "怀表" for e in edges))
        self.assertTrue(any(e["relation"] == "transferred_to" and e["source"] == "林深" and e["target"] == "陈明" and e.get("items") == ["钥匙"] for e in edges))


    def test_16_v270_cross_genre_role_prefix_paired_adverb_and_bleed_cleanup(self) -> None:
        ch1 = (
            "ch01.txt",
            "老将军魏征在冬夜病逝，门生韩墨守灵三日。"
            "剑修楚河在断魂崖力竭身亡，同门谢安含泪收殓。"
            "御史裴度与将军李恕在朝堂结盟，沈清与顾衡在青云峰立誓结盟。"
            "舰长宋凛特意瞒着导航员白露，副舱里藏着反应堆密钥。",
        )
        ch2 = (
            "ch02.txt",
            "白露忽然说道：“我知道反应堆密钥藏在副舱。”"
            "周建还在码头巡查，林深愣在原地，人群高声喊道。",
        )
        rep = semantic_memory.build_semantic_memory("m_v270", chapters_data=[ch1, ch2], top_k=20)
        nodes = {n["id"]: n["entity_type"] for n in rep["semantic_graph"]["nodes"]}
        for expected_char in ("魏征", "韩墨", "楚河", "谢安", "裴度", "李恕", "沈清", "顾衡", "宋凛", "白露", "周建", "林深"):
            self.assertEqual(nodes.get(expected_char), "character", f"Missed character: {expected_char}")
        for bad_bleed in ("周建还", "林深愣", "高声喊", "高声"):
            self.assertNotIn(bad_bleed, nodes, f"Trailing-char bleed leaked: {bad_bleed}")
        self.assertEqual(nodes.get("副舱"), "location")
        self.assertEqual(nodes.get("反应堆密钥"), "item")

if __name__ == "__main__":
    unittest.main()
