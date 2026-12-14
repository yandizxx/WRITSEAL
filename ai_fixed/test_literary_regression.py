#!/usr/bin/env python3
"""Permanent Literary Regression Test Suite for WRITSEAL v2.9–v2.12.1.

Encodes concrete literary QA failure modes, craft-preservation invariants,
and end-to-end pipeline/CLI verification:
  1. Simultaneous dual-location impossibility (Semantic Engine 3.0)
  2. Character age & elapsed-years mathematical conflict (Narrative State 2.0)
  3. Lost/destroyed item reused across chapters (Narrative State 1.0/2.0)
  4. Epistemic knowledge boundary leak before learning (Narrative State)
  5. Uncaused sudden relationship reversal (Narrative State 2.0 causal audit)
  6. Contradictory event versions across chapters & foreshadowing (Semantic 3.0 / NS 2.0)
  7. Figurative/metaphor expression protection (zero literal false positives)
  8. Author intentional craft preservation, dialogue-POV isolation & real POV drift detection
  9. Model Reliability 2.0 conditional error matrix, evidence quality & uncertainty flags
 10. Cross-chapter coref, alias mapping & real semantic_graph consumption
 11. End-to-end pipeline.run_pipeline_check (opt-in gating, baseline wiring, CLI text/JSON)
 12. Zero future-chapter leakage in Narrative State 2.0 chapter snapshots
 13. Semantic Engine 3.0 edge cases (cross-day, bare-digit, alias-linked, negation, KILL_ACTION_RE)
 14. Narrative State 2.0 edge cases (dialogue/flashback age guard, cross-chapter cause, unanchored foreshadowing)
 15. Model Reliability 2.0 edge cases (None model entry, ea==0 -> None, n_eff is None, multi-reason, manifest mode)
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import (
    model_reliability,
    narrative_state,
    narrative_state_v2,
    pipeline,
    semantic_memory,
    semantic_v3,
    style_profile,
)


class TestLiteraryRegressionSuite(unittest.TestCase):
    def _build_real_state(self, chapters):
        with tempfile.TemporaryDirectory() as td:
            for name, text in chapters:
                (Path(td) / name).write_text(text, encoding="utf-8")
            sem = semantic_memory.build_semantic_memory(td)
            return sem, narrative_state.build_narrative_state(chapters, sem)

    def test_01_simultaneous_dual_location_impossibility(self):
        chapters = [
            ("ch01.txt", "当晚八点，陈默在城南码头等候线人。"),
            ("ch02.txt", "当晚八点，陈默在城北酒店与林霜喝茶。"),
        ]
        conflicts = semantic_v3.detect_semantic_conflicts(chapters, known_characters=["陈默", "林霜"])
        types = [c["type"] for c in conflicts]
        self.assertIn("simultaneous_dual_location", types)
        self.assertEqual(conflicts[0]["entity"], "陈默")
        self.assertEqual(len(conflicts[0]["evidence"]), 2)

    def test_02_age_and_elapsed_years_contradiction(self):
        chapters = [
            ("ch01.txt", "那年林霜今年24岁，刚调进刑侦支队。"),
            ("ch02.txt", "五年后，风雪依旧。此时林霜已经25岁，独自重回旧案现场。"),
        ]
        advs = narrative_state_v2.audit_age_timeline_consistency(chapters)
        self.assertEqual(len(advs), 1)
        self.assertEqual(advs[0]["type"], "age_timeline_contradiction")
        self.assertEqual(advs[0]["expected_age"], 29)
        self.assertEqual(advs[0]["observed_age"], 25)

    def test_03_destroyed_item_reused_regression(self):
        chapters = [
            ("ch01.txt", "陈默将那把铜钥匙摔碎，彻底毁了。"),
            ("ch02.txt", "陈默掏出铜钥匙，顺手打开了地下室的铁门。"),
        ]
        _, res = self._build_real_state(chapters)
        types = {a["type"] for a in res.get("advisories", [])}
        self.assertTrue(
            bool(types & {"item_used_after_destroyed", "item_used_after_lost"}),
            f"Expected item reuse advisory, got: {types}",
        )

    def test_04_epistemic_knowledge_boundary_leak(self):
        chapters = [
            ("ch01.txt", "陈默瞒着周衡藏起密信，绝口不提。周衡对此毫不知情。"),
            ("ch02.txt", "周衡走到桌前，冷笑着说出了密信的下落。"),
        ]
        _, res = self._build_real_state(chapters)
        types = {a["type"] for a in res.get("advisories", [])}
        self.assertIn("knowledge_boundary_leak", types)

    def test_05_uncaused_relationship_flip_vs_caused_flip(self):
        uncaused = [
            ("ch01.txt", "陈默与周衡结为生死之交，立誓共进退。"),
            ("ch02.txt", "清晨下了小雨。\n陈默与周衡反目成仇，彼此不再来往。"),
        ]
        adv_uncaused = narrative_state_v2.audit_causal_chains(uncaused)
        self.assertEqual(len(adv_uncaused), 1)
        self.assertEqual(adv_uncaused[0]["type"], "uncaused_relationship_flip")

        caused = [
            ("ch01.txt", "陈默与周衡结为生死之交，立誓共进退。"),
            ("ch02.txt", "因为周衡暗中出卖了行动路线，陈默与周衡反目成仇。"),
        ]
        adv_caused = narrative_state_v2.audit_causal_chains(caused)
        self.assertEqual(adv_caused, [])

    def test_06_contradictory_event_versions_and_foreshadowing(self):
        chapters = [
            ("ch01.txt", "陈默亲手烧毁了那本账本，又悄悄藏起那枚银徽章，暗暗记下终有一天会派上用场。"),
            ("ch02.txt", "审讯室里，陈默从未见过那本账本，账本一直完好无损地躺在保险柜中。"),
        ]
        conflicts = semantic_v3.detect_semantic_conflicts(chapters, known_characters=["陈默"])
        self.assertTrue(any(c["type"] == "contradictory_event_version" for c in conflicts))

        fs = narrative_state_v2.track_foreshadowing_payoffs(chapters)
        self.assertEqual(len(fs["setups"]), 1)
        self.assertEqual(len(fs["dangling_advisories"]), 1)

    def test_07_figurative_expression_protected_zero_fp(self):
        chapters = [
            ("ch01.txt", "连熬三夜后，陈默累得像死了一样倒在沙发上，心如死灰。"),
            ("ch02.txt", "次日清晨，陈默推门走进警局，倒了杯热茶。"),
        ]
        sem, res = self._build_real_state(chapters)
        deceased_advs = [a for a in res.get("advisories", []) if a.get("type") == "deceased_character_active"]
        self.assertEqual(deceased_advs, [])

        v3 = semantic_v3.analyze_semantic_v3(chapters, sem, res)
        self.assertGreaterEqual(v3["figurative_expressions_protected"], 1)

    def test_08_author_voice_preservation_dialogue_isolation_and_real_pov_drift(self):
        craft_ch1 = "雨。\n停了。\n她站在门口……\n没有说话……\n没有回头……\n门合上了。"
        sig = style_profile.extract_voice_preservation_signals(craft_ch1)
        self.assertIn("intentional_short_staccato", sig["protected_craft_signals"])
        self.assertIn("intentional_ellipsis_negative_space", sig["protected_craft_signals"])

        # Em-dash (——) must NOT be counted as ellipsis
        dash_sig = style_profile.extract_voice_preservation_signals("他推开门——院子里全是雪——风吹得门板直响。")
        self.assertEqual(dash_sig["ellipsis_per_1k"], 0.0)

        # Third-person narration with heavy first-person dialogue ("我") must NOT cause false POV drift
        tp_ch1 = "他推开院门，把米袋靠在墙根，拍掉袖口上的灰。"
        tp_ch2 = '他对掌柜说道：“我昨天来过，我把银子放桌上，我没拿你的东西。”她点头应了。'
        tp_drift = style_profile.detect_chapter_voice_drift([("ch01.txt", tp_ch1), ("ch02.txt", tp_ch2)])
        self.assertEqual(tp_drift["schema_version"], "1.0")
        self.assertEqual(tp_drift["drift_advisories"], [])

        # Genuine narration POV switch MUST be flagged even when short-sentence craft signals exist
        craft_ch2_fp = "风。\n又起。\n我站在廊下……\n我想开口……\n我终究没说。"
        real_drift = style_profile.detect_chapter_voice_drift([("ch01.txt", craft_ch1), ("ch02.txt", craft_ch2_fp)])
        self.assertTrue(any(a["type"] == "chapter_voice_pov_drift" for a in real_drift["drift_advisories"]))

    def test_09_model_reliability_v2_conditional_error_evidence_and_uncertainty(self):
        records = [
            {
                "case_id": "c1",
                "gold_verdict": "revise",
                "models": {
                    "mA": {"verdict": "pass", "quote": "她眼底闪过一丝悲伤", "line_no": 3, "reason": "存在明显套话但误放行"},
                    "mB": {"verdict": "pass", "quote": "", "reason": ""},
                },
            },
            {
                "case_id": "c2",
                "gold_verdict": "pass",
                "models": {
                    "mA": {"verdict": "pass", "quote": "武松把碗一墩", "chapter": 1, "reason": "动作具体自然"},
                    "mB": {"verdict": "revise", "quote": "武松把碗一墩", "line_no": 1, "reason": "误判短句"},
                },
            },
        ]
        rep = model_reliability.analyze_model_reliability(records)
        v2 = rep["reliability_v2"]
        self.assertEqual(v2["schema_version"], "2.0")
        cond = v2["conditional_error_matrix"][0]
        self.assertEqual(cond["p_err_b_given_err_a"], 1.0)
        cu = v2["conflict_and_uncertainty"]
        self.assertEqual(cu["conflict_count"], 1)
        self.assertGreaterEqual(cu["uncertain_case_count"], 1)
        self.assertGreater(cu["avg_evidence_quality_by_model"]["mA"], cu["avg_evidence_quality_by_model"]["mB"])

    def test_10_cross_chapter_coref_alias_and_real_graph_nodes(self):
        chapters = [
            ("ch01.txt", "陈默，江湖人称“灰鸦”，独自潜入仓库。\n他摸了摸口袋里的怀表。"),
            ("ch02.txt", "灰鸦离开仓库，把怀表交给了林霜。"),
        ]
        sem, state = self._build_real_state(chapters)
        v3 = semantic_v3.analyze_semantic_v3(chapters, sem, state)
        self.assertEqual(v3["coreference"]["alias_map"].get("灰鸦"), "陈默")
        self.assertGreaterEqual(v3["coreference"]["pronoun_resolution_count"], 1)

        ns2 = narrative_state_v2.analyze_narrative_state_v2(
            chapters, {"character_states": {"陈默": {"since_chapter": 1, "vital_status": "alive"}}}
        )
        self.assertEqual(len(ns2["chapter_snapshots"]), 2)
        self.assertIn("陈默", ns2["chapter_snapshots"][0]["tracked_characters"])

    def test_11_end_to_end_pipeline_and_cli_rendering(self):
        with tempfile.TemporaryDirectory() as td:
            ch_dir = Path(td) / "chapters"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text(
                "当晚八点，陈默在城南码头等候线人。他把雨衣领口扣紧，盯着水面。",
                encoding="utf-8",
            )
            (ch_dir / "ch02.txt").write_text(
                "当晚八点，陈默在城北酒店与林霜喝茶。她推开窗，听见楼下车声。",
                encoding="utf-8",
            )
            prof_path = Path(td) / "author_profile.json"
            prof = style_profile.build_profile_from_dir(str(ch_dir))
            style_profile.save_style_profile(prof, str(prof_path))

            # Default mode: voice_preservation present, semantic_v3/narrative_state_v2 opted-out
            rep_default = pipeline.run_pipeline_check(str(ch_dir))
            self.assertEqual(rep_default["schema_version"], "3.5")
            self.assertNotIn("semantic_v3", rep_default)
            self.assertNotIn("narrative_state_v2", rep_default)
            self.assertIn("voice_preservation", rep_default)
            self.assertFalse(rep_default["voice_preservation"]["baseline_applied"])

            # Full opted-in mode + author_profile: all v2.12 blocks populated & baseline genuinely applied
            rep_full = pipeline.run_pipeline_check(
                str(ch_dir),
                semantic_dry_run=True,
                state_check=True,
                author_profile=str(prof_path),
            )
            self.assertEqual(rep_full["schema_version"], "3.5")
            self.assertIn("semantic_v3", rep_full)
            self.assertIn("narrative_state_v2", rep_full)
            self.assertTrue(rep_full["voice_preservation"]["baseline_applied"])
            self.assertGreaterEqual(rep_full["summary"]["semantic_v3_conflict_count"], 1)

            # CLI text report must render semantic_v3, narrative_state_v2, and voice_preservation
            buf_txt = io.StringIO()
            with contextlib.redirect_stdout(buf_txt):
                rc_txt = pipeline.main([
                    "check", "--dir", str(ch_dir),
                    "--semantic-dry-run", "--state-check",
                    "--author-profile", str(prof_path),
                ])
            self.assertEqual(rc_txt, 0)
            txt_out = buf_txt.getvalue()
            self.assertIn("语义引擎 3.0", txt_out)
            self.assertIn("叙事状态 2.0", txt_out)
            self.assertIn("作者文风保护", txt_out)
            self.assertIn("基线校准=已启用", txt_out)

            # CLI JSON report must parse cleanly with schema 3.4
            buf_json = io.StringIO()
            with contextlib.redirect_stdout(buf_json):
                rc_json = pipeline.main(["check", "--dir", str(ch_dir), "--state-check", "--json"])
            self.assertEqual(rc_json, 0)
            parsed = json.loads(buf_json.getvalue())
            self.assertEqual(parsed["schema_version"], "3.5")

    def test_12_narrative_state_v2_snapshots_zero_future_leakage(self):
        chapters = [
            ("ch01.txt", "陈默清晨来到码头，买了两张船票。"),
            ("ch02.txt", "陈默在码头遇袭，当场身亡，咽了气。"),
        ]
        _, state = self._build_real_state(chapters)
        snaps = narrative_state_v2.build_chapter_snapshots(chapters, state)
        self.assertEqual(len(snaps), 2)
        self.assertEqual(snaps[0]["character_statuses"].get("陈默"), "alive")
        self.assertEqual(snaps[1]["character_statuses"].get("陈默"), "deceased")

    def test_13_semantic_v3_edge_case_regressions(self):
        # Cross-day ("昨晚八点" vs "今晚八点") & bare digits ("今年10岁") must NOT trigger dual-location
        safe_ch = [
            ("ch01.txt", "昨晚八点，陈默在城南码头吹风。他今年10岁时就见过这条河。"),
            ("ch02.txt", "今晚八点，陈默在城北酒店吃饭。"),
        ]
        self.assertEqual(semantic_v3.detect_semantic_conflicts(safe_ch, known_characters=["陈默"]), [])

        # Alias-linked simultaneous dual location ("陈默" / "灰鸦") MUST be caught
        alias_ch = [
            ("ch01.txt", "陈默，江湖人称“灰鸦”。当晚八点半，陈默在城南码头现身。"),
            ("ch02.txt", "当晚八点半，灰鸦在城北茶楼喝茶。"),
        ]
        v3_alias = semantic_v3.analyze_semantic_v3(alias_ch, {"entities": {"characters": [{"name": "陈默"}]}}, None)
        self.assertTrue(any(c["type"] == "simultaneous_dual_location" for c in v3_alias["semantic_conflicts"]))

        # Negated intact statement ("并不完好无损") must NOT trigger contradictory_event_version
        neg_ch = [
            ("ch01.txt", "陈默亲手烧毁了那本账本。"),
            ("ch02.txt", "他知道那本账本并不完好无损。"),
        ]
        self.assertEqual(semantic_v3.detect_semantic_conflicts(neg_ch, known_characters=["陈默"]), [])

        # Figurative KILL_ACTION_RE ("寒光杀死了夜色" / "悲伤杀死了...") must NOT mark character deceased
        fig_kill = [
            ("ch01.txt", "林霜像死了一样瘫在椅子上，那一瞬间恐惧杀死了林霜的理智。"),
            ("ch02.txt", "次日清晨，林霜推门走进警局，倒了杯热水。"),
        ]
        _, st_fig = self._build_real_state(fig_kill)
        self.assertEqual([a for a in st_fig.get("advisories", []) if a.get("type") == "deceased_character_active"], [])

    def test_14_narrative_state_v2_edge_case_regressions(self):
        # Quoted dialogue elapsed years & flashback lines must NOT corrupt age math
        age_safe = [
            ("ch01.txt", '林霜今年24岁。她笑道：“十年后我肯定退休了。”'),
            ("ch02.txt", "回忆起十年前林霜才14岁。次日林霜24岁生日照常值班。"),
        ]
        self.assertEqual(narrative_state_v2.audit_age_timeline_consistency(age_safe), [])

        # Cross-chapter causal explanation in Ch1 tail prevents false uncaused_relationship_flip
        causal_cross = [
            ("ch01.txt", "陈默与周衡结为生死之交。\n当夜周衡暗中背叛并出卖了情报。"),
            ("ch02.txt", "陈默与周衡反目成仇，彼此不再来往。"),
        ]
        self.assertEqual(narrative_state_v2.audit_causal_chains(causal_cross), [])

        # Unanchored foreshadowing skipped; anchored setup resolved in same paragraph
        fs_res = narrative_state_v2.track_foreshadowing_payoffs([
            ("ch01.txt", "他暗暗记下终有一天会派上用场。\n她悄悄藏起青铜怀表，留待日后。"),
            ("ch02.txt", "真相大白，他掏出那枚青铜怀表放在桌上。"),
        ])
        self.assertEqual(len(fs_res["setups"]), 1)
        self.assertEqual(len(fs_res["dangling_advisories"]), 0)

    def test_15_model_reliability_v2_edge_cases_and_text_render(self):
        # 1. None model entry must not crash; ea == 0 returns None (not 0.0); verdict-only records skip evidence alarm
        verdict_only = [
            {"case_id": "v1", "gold_verdict": "pass", "models": {"m1": {"verdict": "pass"}, "m2": {"verdict": "pass"}}},
            {"case_id": "v2", "gold_verdict": "pass", "models": {"m1": {"verdict": "pass"}, "m2": None}},
        ]
        rep = model_reliability.analyze_model_reliability(verdict_only)
        cond = rep["reliability_v2"]["conditional_error_matrix"][0]
        self.assertIsNone(cond["p_err_b_given_err_a"])
        self.assertIsNone(cond["p_err_a_given_err_b"])
        self.assertEqual(rep["reliability_v2"]["conflict_and_uncertainty"]["uncertain_case_count"], 0)

        # 2. Text report renders Reliability 2.0 block
        txt = model_reliability._format_text_report(rep)
        self.assertIn("Reliability 2.0", txt)

        # 3. Co-occurring uncertainty reasons are all preserved in `reasons`, and n_eff=None is not coerced
        cu = model_reliability.detect_model_conflicts_and_uncertainty(
            ["m1", "m2"],
            [{"case_id": "c_both", "models": {"m1": {"verdict": "pass", "quote": ""}, "m2": {"verdict": "revise", "quote": ""}}}],
            {"effective_independent_models": None},
        )
        self.assertEqual(cu["uncertain_case_count"], 1)
        reasons = cu["uncertain_cases"][0]["reasons"]
        self.assertIn("model_opinion_conflict", reasons)
        self.assertIn("missing_verifiable_evidence", reasons)
        self.assertNotIn("low_effective_independence", reasons)


if __name__ == "__main__":
    unittest.main()
