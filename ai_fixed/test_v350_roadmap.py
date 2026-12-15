#!/usr/bin/env python3
"""Tests for WRITSEAL v3.2.6 roadmap deliverables."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ai_fixed import longform_conflict_bench, novel_state_core, quality_report, review_ledger, state_schema, test_runner


class TestV322Roadmap(unittest.TestCase):
    def test_gate_metadata_clean_ai_probe_and_voice_drift(self) -> None:
        ch1 = "第1章：2024年5月1日，沈砚推开旧木门，门环轻响了一声。" * 25
        ch2 = "第2章：2024年5月2日，窗外雨水顺着屋檐滴落。" * 25
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            (td_p / "ch01.txt").write_text(ch1, encoding="utf-8")
            (td_p / "ch02.txt").write_text(ch2, encoding="utf-8")
            rep = quality_report.build_unified_quality_report(chapters_dir=td_p, strict=False)
            for k in ("blocking_issue_count", "advisory_issue_count", "review_required", "gate_policy", "gate_reasons"):
                self.assertIn(k, rep)
            self.assertTrue(rep["gate_passed"])
            self.assertEqual(rep["gate_policy"], "remind_only_default")
            self.assertIn("voice_drift_count", rep["style_deviations"])
            self.assertIn("voice_drift_advisories", rep["style_deviations"])
            if rep["ai_risk_advisory"]["verdict"] == "clean":
                self.assertEqual(rep["advisory_issue_count"], 0)

    def test_state_schema_evidence_and_semantic_v3_propagation(self) -> None:
        e1 = state_schema.make_entity_ref(" 林晚舟 ", aliases=["晚舟", "林晚舟"])
        e2 = state_schema.make_entity_ref("林晚舟", aliases=["晚舟"])
        self.assertEqual(e1["entity_id"], e2["entity_id"])
        self.assertEqual(e1["aliases"], ["晚舟"])

        inj, expected = longform_conflict_bench.build_injected_30ch_corpus()
        u = novel_state_core.audit_chapters_unified(inj)
        self.assertEqual(u["schema_version"], "3.0")
        self.assertGreaterEqual(u["unified_finding_count"], len(expected))
        first = u["unified_findings"][0]
        self.assertTrue(first["finding_id"].startswith("fnd_"))
        self.assertGreater(first["evidence"]["chapter_index"], 0)
        self.assertNotEqual(first["evidence"]["file"], "")

        dual = [
            ("ch_01.txt", "第1章：当晚八点，顾清河在咖啡馆里等人。"),
            ("ch_02.txt", "第2章：当晚八点，顾清河在图书馆里看书。"),
        ]
        u_dual = novel_state_core.audit_chapters_unified(dual)
        self.assertGreater(u_dual["semantic_v3"]["known_character_count"], 0)
        self.assertIn("simultaneous_dual_location", u_dual["detected_types"])

    def test_multigenre_and_hard_negative_30ch_suites(self) -> None:
        rep = longform_conflict_bench.run_30ch_benchmark()
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["multigenre_30ch"]["recall"], 1.0)
        self.assertIn("deceased_character_active", rep["multigenre_30ch"]["matched_types"])
        self.assertEqual(rep["hard_negative_30ch"]["fpr_per_chapter"], 0.0)
        self.assertEqual(len(rep["multigenre_30ch"]["genres"]), 5)

        rep_full_win = longform_conflict_bench.run_30ch_benchmark(window_size=30)
        self.assertTrue(rep_full_win["ok"], rep_full_win)

    def test_arbitration_ledger_exemption_closure_in_quality_report(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            draft_p = td_p / "ch01.txt"
            draft_p.write_text("第1章：2024年5月1日，风吹过青石阶，空气仿佛凝固了，沈砚推开旧木门。", encoding="utf-8")
            ledger_p = td_p / "arbitration.json"
            issue_id = review_ledger.compute_issue_id("cliche", "空气仿佛凝固")
            review_ledger.record_arbitration(
                str(ledger_p), issue_id=issue_id, decision="intentional", reason="刻意反讽"
            )
            proc = subprocess.run(
                [
                    sys.executable, "-B", "-m", "ai_fixed.pipeline", "quality-report",
                    "--input", str(draft_p), "--arbitration-ledger", str(ledger_p),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            cli_rep = json.loads(proc.stdout)
            adj = cli_rep["review_adjudication"]
            self.assertIsNotNone(adj)
            self.assertEqual(adj["ledger_file"], "arbitration.json")
            self.assertIn("calibration_stats", adj)
            self.assertGreaterEqual(adj["arbitrated_exempted_count"], 1)



    def test_canonical_state_schema_contracts_and_alias_dedup(self) -> None:
        self.assertEqual(state_schema.normalize_conflict_type("dead_character_reappearance"), "deceased_character_active")
        self.assertEqual(state_schema.normalize_conflict_type("dual_location_conflict"), "simultaneous_dual_location")
        self.assertEqual(state_schema.normalize_conflict_type("age_timeline_contradiction"), "age_timeline_conflict")
        self.assertEqual(state_schema.normalize_conflict_type("uncaused_relationship_flip"), "causal_chain_gap")
        self.assertEqual(state_schema.normalize_conflict_type("dangling_foreshadowing"), "unresolved_foreshadowing")
        et = state_schema.make_event_time(raw_text="2024年5月18日夜", chapter_index=3)
        self.assertEqual(et["iso_date"], "2024-05-18")
        self.assertEqual(et["chapter_index"], 3)

        id_canon = state_schema.make_entity_id("沈砚", "character")
        id_alias = state_schema.make_entity_id("小沈", "character", alias_map={"小沈": "沈砚"})
        self.assertEqual(id_canon, id_alias)

        snap = state_schema.make_chapter_snapshot(
            chapter_index=1, file_name="ch01.txt", char_count=120,
            tracked_characters=["沈砚"], character_statuses={"沈砚": "alive"},
            tracked_items=["旧怀表"], item_statuses={"旧怀表": "intact"},
        )
        self.assertEqual(snap["chapter"], 1)
        self.assertEqual(snap["tracked_characters"], ["沈砚"])

        u = novel_state_core.audit_chapters_unified([
            ("ch_01.txt", "第1章：2024年5月10日，当晚八点，顾清河在咖啡馆里等人。"),
            ("ch_02.txt", "第2章：2024年5月02日，当晚八点，顾清河在图书馆里看书。"),
        ])
        self.assertIn("timeline_conflict", u["detected_types"])
        self.assertIn("simultaneous_dual_location", u["detected_types"])
        for f in u["unified_findings"]:
            self.assertIn("event_time", f)
            self.assertIn("conflict_type", f)
            self.assertIn("evidence", f)


    def test_multigenre_240ch_regression_suite(self) -> None:
        rep = longform_conflict_bench.run_30ch_benchmark(window_size=5)
        self.assertTrue(rep["ok"], rep)
        suite = rep["multigenre_regression_suite"]
        self.assertTrue(suite["ok"], suite)
        self.assertEqual(suite["genre_count"], 8)
        self.assertEqual(suite["total_chapters"], 240)
        self.assertEqual(suite["macro_recall"], 1.0)
        self.assertEqual(suite["micro_recall"], 1.0)
        self.assertEqual(suite["macro_precision"], 1.0)
        for genre, gdata in suite["per_genre"].items():
            self.assertEqual(gdata["recall"], 1.0, genre)
            self.assertGreater(gdata["recall_advantage"], 0.0, genre)


    def test_test_runner_timeout_and_failure_classification(self) -> None:
        self.assertEqual(test_runner.classify_failure("", timed_out=True), "timeout")
        self.assertEqual(test_runner.classify_failure("ModuleNotFoundError: No module named 'foo'"), "env_failure")
        self.assertEqual(test_runner.classify_failure("AssertionError: 1 != 2"), "code_failure")
        self.assertEqual(test_runner.classify_failure(""), "none")
        res = test_runner._run_module_isolated("ai_fixed.test_v220_dedup_and_shortcut_pruning", module_timeout_sec=30.0)
        self.assertTrue(res["ok"], res)
        self.assertFalse(res["timed_out"])



    def test_goldfish_blocker_regressions(self) -> None:
        import subprocess
        import sys
        import tempfile
        from ai_fixed import brief_compiler, narrative_state_v2, pipeline, semantic_memory, semantic_v3, state_schema

        # Blocker 1 & 5: compile_state_brief works + pipeline lazy execution does not write cache when disabled
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "ch01.txt").write_text("第1章：林沉在老码头遇害身亡，死后成为传奇人物。陈墨在茶馆喝茶。", encoding="utf-8")
            (Path(td) / "ch02.txt").write_text("第2章：当晚八点，陈总在茶馆喝茶。当晚八点，陈墨在车站等人。", encoding="utf-8")
            brief = novel_state_core.compile_state_brief(td, next_chapter=3)
            self.assertIn("prompt_markdown", brief)
            self.assertIn("林沉", brief["forbidden_deceased_characters"])

            cache_path = Path(td) / "sem_cache.json"
            rep_lazy = pipeline.run_pipeline_check(td, semantic_cache=str(cache_path))
            self.assertFalse(cache_path.exists(), "lazy default check must not write semantic cache")
            self.assertNotIn("semantic_v3", rep_lazy)

        # Blocker 2: nested semantic_graph.alias_map flows into semantic_v3 & legacy_state_summary count > 0
        alias_chs = [
            ("ch01.txt", "陈墨走进旧茶馆，大家都叫陈墨为陈总，老陈笑了笑。"),
            ("ch02.txt", "当晚八点，陈总在茶馆喝茶。当晚八点，陈墨在车站等人。"),
        ]
        u_alias = novel_state_core.audit_chapters_unified(alias_chs, include_v1_state=True)
        self.assertGreater(u_alias["legacy_state_summary"]["semantic_entity_count"], 0)
        self.assertIn("simultaneous_dual_location", u_alias["detected_types"])

        # Blocker 3: standalone pipeline.py script execution must exit 0
        r_cli = subprocess.run(
            [sys.executable, "-B", "ai_fixed/pipeline.py", "--help"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_cli.returncode, 0, r_cli.stderr)

        # Blocker 4: role:* transition after deceased never resurrects character in v2 snapshot
        snap_state = {
            "character_states": {
                "林沉": {
                    "vital_status": "deceased",
                    "transitions": [
                        {"chapter": 1, "state": "deceased"},
                        {"chapter": 1, "state": "role:成为传奇人物"},
                    ],
                }
            },
            "item_states": {},
            "advisories": [],
        }
        snaps = narrative_state_v2.build_chapter_snapshots([("ch01.txt", None)], snap_state)
        self.assertEqual(snaps[0]["character_statuses"]["林沉"], "deceased")

    def test_goldfish_major_integrity_and_edge_cases(self) -> None:
        import json
        import tempfile
        from ai_fixed import narrative_state, narrative_state_v2, semantic_memory, semantic_v3, state_schema

        # parse_cn_or_int strictness
        self.assertIsNone(state_schema.parse_cn_or_int("乱码十乱码"))
        self.assertIsNone(state_schema.parse_cn_or_int("十万"))
        self.assertIsNone(state_schema.parse_cn_or_int("十十"))
        self.assertIsNone(state_schema.parse_cn_or_int("²³"))
        self.assertEqual(state_schema.parse_cn_or_int("二十五"), 25)

        # Same-line age + elapsed years must not false-positive
        age_adv = narrative_state_v2.audit_age_timeline_consistency([
            ("ch01.txt", "林沉今年20岁，五年后，林沉已经25岁。")
        ])
        self.assertEqual(age_adv, [])

        # Negated item reappear / location reopen must not flip state
        neg_chs = [
            ("ch01.txt", "林沉弄丢了玉佩。旧茶馆彻底倒闭了。"),
            ("ch02.txt", "林沉始终没有找回玉佩。旧茶馆也没有重新开业。"),
        ]
        sem = semantic_memory.build_semantic_memory(".", chapters_data=neg_chs)
        ns = narrative_state.build_narrative_state(neg_chs, sem)
        if "玉佩" in ns["item_states"]:
            self.assertNotEqual(ns["item_states"]["玉佩"]["current_state"], "reappeared")
        if "旧茶馆" in ns["location_states"]:
            self.assertNotEqual(ns["location_states"]["旧茶馆"]["current_state"], "open")

        # EVENT_DESTROY_RE non-greedy obj boundary
        ev_conflicts = semantic_v3.detect_semantic_conflicts([
            ("ch01.txt", "林沉烧毁了那本账本后离开房间。"),
            ("ch02.txt", "桌上的账本完好无损。"),
        ], known_characters=["林沉"])
        self.assertTrue(any(c["type"] == "contradictory_event_version" for c in ev_conflicts), ev_conflicts)

        # state_schema: preserve str evidence quote & keep distinct characters in cross-module dedup
        fnds = state_schema.normalize_legacy_findings(
            [("ch01.txt", "正文")],
            [{"type": "deceased_character_active", "character": "林沉", "chapter": 1, "message": "林沉复活"}],
            [],
            [],
            ns1_advisories=[{"type": "deceased_character_active", "entity": "周叙", "chapter": 1, "evidence": "周叙推门进来", "message": "周叙复活"}],
        )
        self.assertEqual(len(fnds), 2)
        zhou = [f for f in fnds if "周叙" in f["message"]][0]
        self.assertEqual(zhou["evidence"]["quote"], "周叙推门进来")

        # Empty chapters_data returns cleanly + corrupt SemanticCache resets safely
        u_empty = novel_state_core.audit_chapters_unified([])
        self.assertEqual(u_empty["chapter_count"], 0)
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "bad.json"
            cp.write_text(json.dumps({
                "schema_version": semantic_memory.SEMANTIC_SCHEMA_VERSION,
                "entries": {"k": {"char_count": 10, "entities": {"林沉": "bad"}, "entity_types": {}, "relations": [], "time_anchors": [], "key_events": []}},
            }), encoding="utf-8")
            sc = semantic_memory.SemanticCache(str(cp))
            self.assertTrue(sc.corrupt_reset)
            self.assertEqual(sc.entries, {})

    def test_round2_slice2_boundary_contracts(self) -> None:
        import json
        import tempfile
        from ai_fixed import semantic_extract, semantic_memory, state_schema

        # None safety in schema constructors (no crash, no literal "None")
        snap = state_schema.make_chapter_snapshot(
            chapter_index=1,
            file_name="ch01.txt",
            char_count=10,
            tracked_characters=[None, "林沉", ""],  # type: ignore[list-item]
            character_statuses={},
            tracked_items=[None, "玉佩"],  # type: ignore[list-item]
            item_statuses={},
        )
        self.assertEqual(snap["tracked_characters"], ["林沉"])
        self.assertEqual(snap["tracked_items"], ["玉佩"])
        eref = state_schema.make_entity_ref("林沉", aliases=[None, "老林", ""])  # type: ignore[list-item]
        self.assertEqual(eref["aliases"], ["老林"])
        fnd = state_schema.make_unified_finding(
            conflict_type="deceased_character_active",
            severity="error",
            entity_names=[None, "林沉"],  # type: ignore[list-item]
            evidence=state_schema.make_evidence_span(1, "ch01.txt"),
            message="林沉复活",
            source_module="novel_memory",
        )
        self.assertEqual(len(fnd["entity_ids"]), 1)

        # Cross-module dedup preserves higher severity and does not swallow distinct empty-entity findings
        f_dedup = state_schema.normalize_legacy_findings(
            [("ch01.txt", "正文")],
            [{"type": "deceased_character_active", "severity": "error", "character": "林沉", "chapter": 1, "message": "林沉复活"}],
            [],
            [],
            ns1_advisories=[
                {"type": "deceased_character_active", "entity": "林沉", "chapter": 1, "line": 8, "evidence": "林沉推门进来", "message": "林沉再次活动"},
                {"type": "deceased_character_active", "chapter": 1, "evidence": "未知角色活动", "message": "另一处无实体告警"},
            ],
        )
        self.assertEqual(len(f_dedup), 2)
        lin_f = [x for x in f_dedup if x["entity_ids"]][0]
        self.assertEqual(lin_f["severity"], "error")
        self.assertEqual(lin_f["evidence"]["line"], 8)

        # Plain-text evidence must not fabricate L9 or strip dialogue speaker before ':'
        ev_plain = state_schema._resolve_evidence(
            [("ch01.txt", "正文")],
            {"chapter": 1, "evidence": "林青说道:「舱室L9已经封锁了」"},
            "msg",
        )
        self.assertEqual(ev_plain["line"], 0)
        self.assertEqual(ev_plain["quote"], "林青说道:「舱室L9已经封锁了」")
        ev_struct = state_schema._resolve_evidence(
            [("ch01.txt", "正文")],
            {"chapter": 1, "evidence": "ch01.txt:L12: 林青推门进来"},
            "msg",
        )
        self.assertEqual(ev_struct["line"], 12)
        self.assertEqual(ev_struct["quote"], "林青推门进来")

        # extract_known_entities honors top-level alias_map
        _, _, _, amap = state_schema.extract_known_entities({"alias_map": {"老林": "林沉"}})
        self.assertEqual(amap.get("老林"), "林沉")

        # SemanticCache rejects malformed relation dicts and non-str entity_types
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "bad_rel.json"
            cp.write_text(json.dumps({
                "schema_version": semantic_memory.SEMANTIC_SCHEMA_VERSION,
                "entries": {
                    "k1": {"char_count": 10, "entities": {"林沉": 1}, "entity_types": {"林沉": "character"}, "relations": [{}], "time_anchors": [], "key_events": []},
                    "k2": {"char_count": 10, "entities": {"林沉": 1}, "entity_types": {"林沉": 999}, "relations": [], "time_anchors": [], "key_events": []},
                },
            }), encoding="utf-8")
            sc = semantic_memory.SemanticCache(str(cp))
            self.assertTrue(sc.corrupt_reset)
            self.assertEqual(sc.entries, {})

        # Whitespace-only chapters_data must not crash audit_chapters_unified
        u_blank = novel_state_core.audit_chapters_unified([("ch01.txt", "   \n\t  ")])
        self.assertEqual(u_blank["chapter_count"], 1)
        self.assertEqual(u_blank["unified_finding_count"], 0)

        # Shared constants & deduplicated LOCATION_SUFFIXES
        self.assertEqual(len(semantic_extract.LOCATION_SUFFIXES), len(set(semantic_extract.LOCATION_SUFFIXES)))
        self.assertIs(semantic_memory.compute_chapter_digest, semantic_extract.compute_chapter_digest)

    def test_round2_slice3_brief_and_regex_precision(self) -> None:
        import inspect
        from ai_fixed import brief_compiler, narrative_state, narrative_state_v2, semantic_v3

        # Brief markdown: inc=0 header + v1 detail fallback + aligned tail_chars default
        md_ch1 = brief_compiler.render_brief_markdown({
            "version": "3.2.6",
            "next_chapter": 1,
            "included_chapters": 0,
            "excluded_future_chapters": 2,
            "style_lock": {"hard_constraints": []},
        })
        self.assertNotIn("第 1–0 章", md_ch1)
        self.assertIn("无（共 0 章", md_ch1)

        md_v1 = brief_compiler.render_brief_markdown({
            "version": "3.2.6",
            "next_chapter": 2,
            "included_chapters": 1,
            "excluded_future_chapters": 0,
            "forbidden_deceased_characters": [],
            "forbidden_unusable_items": [],
            "active_state_advisories": [{"type": "deceased_character_active", "detail": "林沉身亡后再次出场"}],
            "dangling_foreshadowing": [],
            "semantic_context": "",
            "recent_chapter_bridge": {"chapter_index": 1, "chapter_name": "ch01.txt", "char_count": 20, "tail_excerpt": "结尾"},
            "style_lock": {"hard_constraints": []},
        })
        self.assertIn("林沉身亡后再次出场", md_v1)
        sig = inspect.signature(novel_state_core.compile_state_brief)
        self.assertEqual(sig.parameters["tail_chars"].default, brief_compiler.DEFAULT_TAIL_CHARS)

        # Negated location reopen must not flip closed -> open
        ns_loc = narrative_state.build_narrative_state(
            [
                ("ch01.txt", "林沉来到旧茶馆，旧茶馆彻底倒闭了。"),
                ("ch02.txt", "旧茶馆没有重新开业。"),
            ],
            {"semantic_graph": {"nodes": [
                {"id": "林沉", "entity_type": "character", "chapters": [1]},
                {"id": "旧茶馆", "entity_type": "location", "chapters": [1, 2]},
            ], "alias_map": {}}},
        )
        self.assertEqual(ns_loc["location_states"]["旧茶馆"]["current_state"], "closed")

        # ELAPSED_YEARS_RE: 3-char Chinese numerals + future promise guard
        self.assertEqual(
            narrative_state_v2.audit_age_timeline_consistency([
                ("ch01.txt", "林沉今年20岁。二十三年后，林沉已经43岁。"),
            ]),
            [],
        )
        self.assertEqual(
            narrative_state_v2.audit_age_timeline_consistency([
                ("ch01.txt", "林沉今年20岁，与友人约定十年后再见。次年，林沉已经21岁。"),
            ]),
            [],
        )

        # FORESHADOW_ANCHOR_RE stops before connector chars
        m_fs = narrative_state_v2.FORESHADOW_ANCHOR_RE.search("林沉悄悄藏起了青铜钥匙并暗暗记下。")
        self.assertIsNotNone(m_fs)
        assert m_fs is not None
        self.assertEqual(m_fs.group("anchor"), "青铜钥匙")

        # TIME_LOC_PRESENCE_RE does not swallow adverb "独自" into actor
        m_tl = semantic_v3.TIME_LOC_PRESENCE_RE.search("当晚八点，陈默独自在码头等候。")
        self.assertIsNotNone(m_tl)
        assert m_tl is not None
        self.assertEqual(m_tl.group("actor"), "陈默")
        self.assertEqual(m_tl.group("loc"), "码头")

if __name__ == "__main__":
    unittest.main()
