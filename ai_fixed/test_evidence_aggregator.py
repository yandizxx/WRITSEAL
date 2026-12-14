#!/usr/bin/env python3
"""Unit tests for WRITSEAL v8.12.0 Multi-Model Evidence Aggregator & Optional --providers Review."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from ai_fixed import evaluator, evidence_aggregator


SAMPLE_TEXT = (
    "林深推开老街茶馆的木门，把那只铜怀表放在柜台上，低声问陈明账本在哪里。\n"
    "其实在这一刻，林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意。\n"
    "陈明没有抬头，只是把滚烫的茶水倒进瓷杯，蒸汽模糊了他眼角的疤痕。\n"
)


class TestMultiModelEvidenceAggregatorV812(unittest.TestCase):
    """Verify verbatim quote anti-hallucination, span dedup, disagreements, partial outage & CLI."""

    def test_01_hallucinated_quotes_dropped_and_overlapping_spans_confirmed(self) -> None:
        model_results = [
            {
                "model_id": "openai:gpt-4o",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {
                        "category": "intrusive_narration",
                        "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意",
                        "diagnosis": "旁白直接点破主题与情绪",
                        "fix": "删去解释句，改用动作承接",
                    },
                    {
                        "category": "antagonist_flat",
                        "quote": "这是一段完全捏造的原文不存在的幻觉引文片段",
                        "diagnosis": "幻觉捏造",
                        "fix": "应被系统丢弃",
                    },
                ],
            },
            {
                "model_id": "anthropic:claude-3-5-sonnet",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {
                        "category": "intrusive_narration",
                        "quote": "其实在这一刻，林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意。",
                        "diagnosis": "越界旁白提前泄压",
                        "fix": "改为沉默或动作留白",
                    }
                ],
            },
        ]
        agg = evidence_aggregator.aggregate_reviews(SAMPLE_TEXT, model_results)
        self.assertEqual(agg["verdict"], "REVISE")
        self.assertFalse(agg["inconclusive"])
        self.assertEqual(agg["dropped_count"], 1)
        self.assertEqual(len(agg["confirmed_issues"]), 1)
        self.assertEqual(agg["confirmed_issues"][0]["agreement_count"], 2)
        self.assertEqual(
            agg["confirmed_issues"][0]["supported_by"],
            ["anthropic:claude-3-5-sonnet", "openai:gpt-4o"],
        )

    def test_02_partial_outage_degrades_gracefully_and_single_model_potential(self) -> None:
        model_results = [
            {"model_id": "openai:gpt-4o", "status": "error", "error": "TimeoutError: timed out"},
            {
                "model_id": "gemini:gemini-2.5-pro",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {
                        "category": "intrusive_narration",
                        "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意",
                        "diagnosis": "旁白总结过满",
                        "fix": "删去总结句",
                    }
                ],
            },
        ]
        agg = evidence_aggregator.aggregate_reviews(SAMPLE_TEXT, model_results)
        self.assertEqual(agg["provider_count"], 2)
        self.assertEqual(agg["succeeded_count"], 1)
        self.assertEqual(agg["failed_count"], 1)
        self.assertEqual(len(agg["potential_issues"]), 1)
        self.assertEqual(agg["verdict"], "REVISE")
        self.assertFalse(agg["inconclusive"])

    def test_03_category_and_verdict_disagreements_trigger_inconclusive_when_unconfirmed(self) -> None:
        model_results = [
            {
                "model_id": "openai:gpt-4o",
                "status": "ok",
                "verdict": "REVISE",
                "findings": [
                    {
                        "category": "intrusive_narration",
                        "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意",
                        "diagnosis": "越界旁白",
                        "fix": "删改",
                    }
                ],
            },
            {
                "model_id": "anthropic:claude-3-5-sonnet",
                "status": "ok",
                "verdict": "PASS",
                "findings": [
                    {
                        "category": "protagonist_cost",
                        "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意",
                        "diagnosis": "分类分歧",
                        "fix": "保留观察",
                    }
                ],
            },
        ]
        agg = evidence_aggregator.aggregate_reviews(SAMPLE_TEXT, model_results)
        self.assertTrue(agg["inconclusive"])
        self.assertEqual(agg["verdict"], "INCONCLUSIVE")
        dis_types = {d["type"] for d in agg["model_disagreements"]}
        self.assertIn("category_conflict", dis_types)
        self.assertIn("verdict_conflict", dis_types)

    def test_04_all_providers_failed_returns_inconclusive(self) -> None:
        agg = evidence_aggregator.aggregate_reviews(
            SAMPLE_TEXT,
            [
                {"model_id": "openai:gpt-4o", "status": "error", "error": "URLError"},
                {"model_id": "gemini:gemini-2.5-pro", "status": "error", "error": "TimeoutError"},
            ],
        )
        self.assertTrue(agg["inconclusive"])
        self.assertEqual(agg["verdict"], "INCONCLUSIVE")
        self.assertEqual(agg["inconclusive_reason"], "all_providers_failed")

    def test_05_evaluate_multi_provider_mocked_offline_end_to_end(self) -> None:
        def fake_call(provider, model, prompt, base_url=None, timeout=60, allow_proxy=False):
            if provider == "anthropic":
                raise RuntimeError("simulated provider outage")
            return json.dumps({
                "verdict": "REVISE",
                "is_transition_chapter": False,
                "summary": "存在越界旁白",
                "findings": [
                    {
                        "category": "intrusive_narration",
                        "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意",
                        "diagnosis": "越界旁白",
                        "fix": "删去解释句",
                    }
                ],
            }, ensure_ascii=False)

        with mock.patch.object(evaluator, "_call_provider_api", side_effect=fake_call):
            res = evaluator.evaluate_multi_provider(
                SAMPLE_TEXT,
                providers="openai:gpt-4o,anthropic:claude-3-5-sonnet,gemini:gemini-2.5-pro",
            )
        self.assertEqual(res["mode"], "multi_live")
        self.assertEqual(res["succeeded_count"], 2)
        self.assertEqual(res["failed_count"], 1)
        self.assertEqual(res["verdict"], "REVISE")
        self.assertEqual(len(res["confirmed_issues"]), 1)
        self.assertEqual(res["confirmed_issues"][0]["agreement_count"], 2)



    def test_06_distinct_verified_revise_single_model_multicat_and_hetero_base_url(self) -> None:
        # Both models say REVISE on distinct verified quotes -> REVISE (not PASS)
        agg1 = evidence_aggregator.aggregate_reviews(
            SAMPLE_TEXT,
            [
                {
                    "model_id": "openai:gpt-4o",
                    "status": "ok",
                    "verdict": "REVISE",
                    "findings": [{
                        "category": "intrusive_narration",
                        "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意",
                        "diagnosis": "越界旁白",
                        "fix": "删改",
                    }],
                },
                {
                    "model_id": "gemini:gemini-2.5-pro",
                    "status": "ok",
                    "verdict": "REVISE",
                    "findings": [{
                        "category": "protagonist_cost",
                        "quote": "陈明没有抬头，只是把滚烫的茶水倒进瓷杯，蒸汽模糊了他眼角的疤痕",
                        "diagnosis": "代价偏轻",
                        "fix": "加强冲突",
                    }],
                },
            ],
        )
        self.assertEqual(agg1["verdict"], "REVISE")
        self.assertEqual(len(agg1["potential_issues"]), 2)

        # Unverified hallucinated REVISE -> INCONCLUSIVE
        agg_hall = evidence_aggregator.aggregate_reviews(
            SAMPLE_TEXT,
            [
                {
                    "model_id": "openai:gpt-4o",
                    "status": "ok",
                    "verdict": "REVISE",
                    "findings": [{"category": "intrusive_narration", "quote": "完全捏造不存在的原文片段测试", "diagnosis": "假", "fix": "无"}],
                },
            ],
        )
        self.assertEqual(agg_hall["verdict"], "INCONCLUSIVE")
        self.assertEqual(agg_hall["inconclusive_reason"], "revise_without_verified_findings")

        # Single model emitting 2 categories on same span must NOT become cross-model disagreement
        agg2 = evidence_aggregator.aggregate_reviews(
            SAMPLE_TEXT,
            [
                {
                    "model_id": "openai:gpt-4o",
                    "status": "ok",
                    "verdict": "REVISE",
                    "findings": [
                        {"category": "intrusive_narration", "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意", "diagnosis": "d1", "fix": "f1"},
                        {"category": "protagonist_cost", "quote": "林深终于明白了信任比金钱更重要，心中涌起一股释然的暖意", "diagnosis": "d2", "fix": "f2"},
                    ],
                },
            ],
        )
        self.assertEqual(agg2["model_disagreements"], [])
        self.assertEqual(len(agg2["potential_issues"]), 2)

        # Heterogeneous providers with single --base-url rejected
        with self.assertRaises(ValueError):
            evaluator.evaluate_multi_provider(
                SAMPLE_TEXT,
                providers="openai:gpt-4o,anthropic:claude-3-5-sonnet",
                base_url="https://example.com/v1",
            )

    def test_07_two_vs_one_consensus_duplicate_id_pass_contradiction_and_cli_text(self) -> None:
        source = "林深走进公证处，把铜怀表放在桌上。这意味着他彻底成长了。"
        # 2v1 category conflict preserves majority confirmed issue AND records disagreement
        res_2v1 = [
            {
                "model_id": "m1", "status": "ok", "verdict": "REVISE",
                "findings": [{"category": "intrusive_narration", "quote": "这意味着他彻底成长了。", "diagnosis": "说教", "fix": "删"}],
            },
            {
                "model_id": "m2", "status": "ok", "verdict": "REVISE",
                "findings": [{"category": "intrusive_narration", "quote": "这意味着他彻底成长了。", "diagnosis": "旁白总结", "fix": "改动作"}],
            },
            {
                "model_id": "m3", "status": "ok", "verdict": "REVISE",
                "findings": [{"category": "protagonist_cost", "quote": "这意味着他彻底成长了。", "diagnosis": "代价不足", "fix": "加代价"}],
            },
        ]
        agg = evidence_aggregator.aggregate_reviews(source, res_2v1)
        self.assertEqual(agg["verdict"], "REVISE")
        self.assertEqual(len(agg["confirmed_issues"]), 1)
        self.assertEqual(agg["confirmed_issues"][0]["category"], "intrusive_narration")
        self.assertTrue(any(d["type"] == "category_conflict" for d in agg["model_disagreements"]))

        # Duplicate model_id with conflicting verdicts must NOT overwrite
        res_dup = [
            {
                "model_id": "openai:gpt-4o", "status": "ok", "verdict": "REVISE",
                "findings": [{"category": "intrusive_narration", "quote": "这意味着他彻底成长了。", "diagnosis": "说教", "fix": "删"}],
            },
            {"model_id": "openai:gpt-4o", "status": "ok", "verdict": "PASS", "findings": []},
        ]
        agg_dup = evidence_aggregator.aggregate_reviews(source, res_dup)
        self.assertEqual(agg_dup["verdict"], "INCONCLUSIVE")
        self.assertTrue(any(d["type"] == "verdict_conflict" for d in agg_dup["model_disagreements"]))

        # PASS with verified findings must escalate to INCONCLUSIVE
        res_pass_bug = [
            {
                "model_id": "m1", "status": "ok", "verdict": "PASS",
                "findings": [{"category": "intrusive_narration", "quote": "这意味着他彻底成长了。", "diagnosis": "说教", "fix": "删"}],
            },
            {
                "model_id": "m2", "status": "ok", "verdict": "PASS",
                "findings": [{"category": "intrusive_narration", "quote": "这意味着他彻底成长了。", "diagnosis": "说教", "fix": "删"}],
            },
        ]
        agg_pass = evidence_aggregator.aggregate_reviews(source, res_pass_bug)
        self.assertEqual(agg_pass["verdict"], "INCONCLUSIVE")
        self.assertEqual(agg_pass["inconclusive_reason"], "pass_with_verified_findings")

        # Per-finding deterministic_backed promotes single-model finding
        res_det = [
            {
                "model_id": "m1", "status": "ok", "verdict": "REVISE",
                "findings": [{"category": "intrusive_narration", "quote": "这意味着他彻底成长了。", "diagnosis": "说教", "fix": "删", "deterministic_backed": True}],
            },
        ]
        agg_det = evidence_aggregator.aggregate_reviews(source, res_det)
        self.assertEqual(len(agg_det["confirmed_issues"]), 1)

        # CLI multi-provider text mode renders confirmed issues & exits 1 under --strict
        import argparse, contextlib, io
        from unittest import mock
        fake_reply = json.dumps({
            "verdict": "REVISE",
            "is_transition_chapter": False,
            "summary": "有旁白说教",
            "findings": [{"category": "intrusive_narration", "quote": "这意味着他彻底成长了。", "diagnosis": "说教", "fix": "删"}],
        }, ensure_ascii=False)
        args = argparse.Namespace(
            file=None, text=source, config=None, memory=None, style=None,
            dry_run=False, provider=None, providers="openai:gpt-4o,gemini:gemini-2.5-pro",
            model=None, base_url=None, allow_proxy=False, strict=True, json=False,
        )
        buf = io.StringIO()
        with mock.patch.object(evaluator, "_call_provider_api", return_value=fake_reply):
            with contextlib.redirect_stdout(buf):
                rc = evaluator.cmd_evaluate(args)
        self.assertEqual(rc, 1)
        self.assertIn("[CONFIRMED-1]", buf.getvalue())

    def test_08_category_aware_backing_pass_dropped_self_corroboration_and_cli_flags(self) -> None:
        source = "他嘴角勾起一抹冷笑，不由自主地退后半步，随即签下了这份漏洞百出的收购协议。"
        # Duplicate model_id must NOT self-corroborate into confirmed_issues
        dup_same = [
            {"model_id": "openai:gpt-4o", "status": "ok", "verdict": "REVISE", "findings": [{"category": "antagonist_flat", "quote": "随即签下了这份漏洞百出的收购协议。", "diagnosis": "反派工具化", "fix": "补动机"}]},
            {"model_id": "openai:gpt-4o", "status": "ok", "verdict": "REVISE", "findings": [{"category": "antagonist_flat", "quote": "随即签下了这份漏洞百出的收购协议。", "diagnosis": "反派工具化", "fix": "补动机"}]},
        ]
        agg_dup = evidence_aggregator.aggregate_reviews(source, dup_same)
        self.assertEqual(len(agg_dup["confirmed_issues"]), 0)
        self.assertEqual(len(agg_dup["potential_issues"]), 1)

        # PASS with hallucinated/dropped finding must escalate to INCONCLUSIVE
        pass_drop = [
            {"model_id": "m1", "status": "ok", "verdict": "PASS", "findings": [{"category": "intrusive_narration", "quote": "根本不存在于原文的幻觉引文", "diagnosis": "x", "fix": "y"}]},
        ]
        agg_pd = evidence_aggregator.aggregate_reviews(source, pass_drop)
        self.assertEqual(agg_pd["verdict"], "INCONCLUSIVE")
        self.assertEqual(agg_pd["inconclusive_reason"], "pass_with_dropped_findings")

        # Category-blind cliche hit must NOT back unrelated antagonist_flat in evaluate_multi_provider
        import argparse, contextlib, io
        from unittest import mock
        fake_unrelated = json.dumps({
            "verdict": "REVISE", "is_transition_chapter": False, "summary": "ok",
            "findings": [{"category": "antagonist_flat", "quote": source, "diagnosis": "反派扁平", "fix": "加动机"}],
        }, ensure_ascii=False)
        with mock.patch.object(evaluator, "_call_provider_api", return_value=fake_unrelated):
            res_u = evaluator.evaluate_multi_provider(source, "openai:gpt-4o")
        self.assertEqual(len(res_u["confirmed_issues"]), 0)
        self.assertEqual(len(res_u["potential_issues"]), 1)

        # --provider and --providers together must exit 2; --providers --dry-run must preserve providers list
        args_conflict = argparse.Namespace(
            file=None, text=source, config=None, memory=None, style=None,
            dry_run=False, provider="openai", providers="openai:gpt-4o",
            model=None, base_url=None, allow_proxy=False, strict=False, json=True,
        )
        self.assertEqual(evaluator.cmd_evaluate(args_conflict), 2)

        args_dry = argparse.Namespace(
            file=None, text=source, config=None, memory=None, style=None,
            dry_run=True, provider=None, providers="openai:gpt-4o,gemini:gemini-2.5-pro",
            model=None, base_url=None, allow_proxy=False, strict=False, json=True,
        )
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_dry = evaluator.cmd_evaluate(args_dry)
        self.assertEqual(rc_dry, 0)
        dry_payload = json.loads(buf.getvalue())
        self.assertEqual(dry_payload["providers"], ["openai:gpt-4o", "gemini:gemini-2.5-pro"])

if __name__ == "__main__":
    unittest.main()
