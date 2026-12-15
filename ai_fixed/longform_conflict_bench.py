#!/usr/bin/env python3
"""WRITSEAL 30-Chapter Synthetic Regression, Multi-Genre & Hard-Negative Benchmark (`writseal longform-bench`)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from . import chapter_discovery, novel_state_core
    from .config_loader import get_package_version
else:
    import chapter_discovery  # type: ignore[no-redef]
    import novel_state_core  # type: ignore[no-redef]
    from config_loader import get_package_version  # type: ignore[no-redef]


def build_clean_30ch_corpus() -> List[Tuple[str, str]]:
    """Deterministic 30-chapter clean control manuscript (zero cross-chapter conflicts)."""
    chapters: List[Tuple[str, str]] = []
    for idx in range(1, 31):
        body = (
            f"第{idx}章：2024年5月{idx:02d}日，清晨风吹过青禾巷的青石板。"
            f"沈砚推开木门，清点柜台上的{idx}本旧账簿后出门散步。"
        )
        chapters.append((f"ch_{idx:02d}.txt", body))
    return chapters


def build_injected_30ch_corpus() -> Tuple[List[Tuple[str, str]], List[str]]:
    """30-chapter synthetic corpus injecting 4 long-range cross-chapter conflicts."""
    chapters = build_clean_30ch_corpus()
    chapters[1] = ("ch_02.txt", "第2章：2024年5月02日，林晚舟推开柜门，记下青禾面坊第8家直营店开业。")
    chapters[24] = ("ch_25.txt", "第25章：2024年5月26日，沈砚清点当月入账。")
    chapters[25] = ("ch_26.txt", "第26章：2024年5月18日，林晚州推开木门，核对旧账。")
    chapters[26] = ("ch_27.txt", "第27章：2024年5月20日，账本盘点写着青禾面坊原本5家直营店。")
    chapters[28] = (
        "ch_29.txt",
        "第29章：2024年5月29日，青禾面坊的第8家直营店仍在筹备中、尚未开业，同一份简报却写着8家直营店在营运转。",
    )
    expected_types = [
        "name_variant",
        "store_ledger_regression",
        "store_status_conflict",
        "timeline_conflict",
    ]
    return chapters, expected_types


def build_multigenre_30ch_suite() -> Tuple[List[Tuple[str, str]], List[str]]:
    """30-chapter multi-genre suite (xianxia, urban, mystery, sci-fi, historical) with long-range conflicts."""
    chapters = build_clean_30ch_corpus()
    chapters[0] = ("ch_01.txt", "第1章：2024年5月01日，[仙侠]顾清河在山门外身亡，再无生息。")
    chapters[9] = ("ch_10.txt", "第10章：2024年5月10日，[都市]陆沉舟推开事务所玻璃门，此时顾清河竟走进会议室递来茶杯。")
    chapters[14] = ("ch_15.txt", "第15章：2024年5月15日，[悬疑]档案室停电，陆沉洲推开铁门检查旧仓库。")
    chapters[19] = ("ch_20.txt", "第20章：2024年5月20日，[科幻]轨道站记录：星图密钥尚待解密。")
    chapters[27] = ("ch_28.txt", "第28章：2024年5月12日，[历史]驿站核对文书，时间倒退回半月前。")
    expected = ["deceased_character_active", "name_variant", "timeline_conflict"]
    return chapters, expected


def _build_xianxia_30ch() -> Dict[str, Any]:
    chapters = [
        (f"xianxia_{i:02d}.txt", f"第{i}章：2024年6月{i:02d}日，谢云深推开青冥殿木门，清点{i}柄灵剑后御风巡山。")
        for i in range(1, 31)
    ]
    chapters[2] = ("xianxia_03.txt", "第3章：2024年6月03日，顾清河在断魂崖外身亡，再无生息。")
    chapters[9] = ("xianxia_10.txt", "第10章：2024年6月10日，壁画上绘着十年前的古剑阵，弟子们只觉仿佛置身旧梦。")
    chapters[17] = ("xianxia_18.txt", "第18章：2024年6月18日，谢云森推开木门，翻阅藏经阁典籍。")
    chapters[23] = ("xianxia_24.txt", "第24章：2024年6月24日，此时顾清河竟走进议事殿递来灵茶。")
    chapters[26] = ("xianxia_27.txt", "第27章：2024年6月12日，山门驿报记录日期突然倒退。")
    return {
        "genre": "xianxia",
        "label": "仙侠宗门",
        "chapters": chapters,
        "targets": [(18, "name_variant"), (24, "deceased_character_active"), (26, "timeline_conflict")],
    }


def _build_mystery_30ch() -> Dict[str, Any]:
    chapters = [
        (f"mystery_{i:02d}.txt", f"第{i}章：2024年7月{i:02d}日，陈默推开档案室铁门，核对{i}份物证编号。")
        for i in range(1, 31)
    ]
    chapters[3] = ("mystery_04.txt", "第4章：2024年7月04日，周凛在码头仓库火灾中身亡，再无生息。")
    chapters[5] = ("mystery_06.txt", "第6章：2024年7月06日，当晚八点，林知夏在旧仓库里勘验脚印。")
    chapters[21] = ("mystery_22.txt", "第22章：2024年7月22日，当晚八点，林知夏在档案室里调取监控。")
    chapters[24] = ("mystery_25.txt", "第25章：2024年7月15日，法医室封存袋上的时间倒退回十天前。")
    chapters[27] = ("mystery_28.txt", "第28章：2024年7月28日，此时周凛竟走进审讯室推开铁门。")
    return {
        "genre": "mystery",
        "label": "悬疑刑侦",
        "chapters": chapters,
        "targets": [(22, "simultaneous_dual_location"), (24, "timeline_conflict"), (28, "deceased_character_active")],
    }


def _build_scifi_30ch() -> Dict[str, Any]:
    chapters = [
        (f"scifi_{i:02d}.txt", f"第{i}章：2024年8月{i:02d}日，陆沉舟推开观测舱气密门，核对{i}组轨道参数。")
        for i in range(1, 31)
    ]
    chapters[4] = ("scifi_05.txt", "第5章：2024年8月05日，当晚八点，沈星河在实验室里校准星图。")
    chapters[13] = ("scifi_14.txt", "第14章：2024年8月14日，陆沉洲推开气闸舱门，检查密封圈。")
    chapters[19] = ("scifi_20.txt", "第20章：2024年8月20日，当晚八点，沈星河在档案室里检修阀门。")
    chapters[25] = ("scifi_26.txt", "第26章：2024年8月11日，航行日志显示时间倒退。")
    return {
        "genre": "scifi",
        "label": "科幻星际",
        "chapters": chapters,
        "targets": [(14, "name_variant"), (20, "simultaneous_dual_location"), (25, "timeline_conflict")],
    }


def _build_historical_30ch() -> Dict[str, Any]:
    chapters = [
        (f"hist_{i:02d}.txt", f"第{i}章：2024年9月{i:02d}日，裴景行推开朔风驿木门，批阅{i}卷军报。")
        for i in range(1, 31)
    ]
    chapters[4] = ("hist_05.txt", "第5章：2024年9月05日，韩烈在北岭关外身亡，再无生息。")
    chapters[15] = ("hist_16.txt", "第16章：2024年9月16日，裴景衡推开粮仓木门，清点军粮簿册。")
    chapters[24] = ("hist_25.txt", "第25章：2024年9月12日，驿站文书日期倒退。")
    chapters[25] = ("hist_26.txt", "第26章：2024年9月26日，此时韩烈竟走进军帐端起酒碗。")
    return {
        "genre": "historical",
        "label": "历史权谋",
        "chapters": chapters,
        "targets": [(16, "name_variant"), (24, "timeline_conflict"), (26, "deceased_character_active")],
    }



def _build_family_ethics_30ch() -> Dict[str, Any]:
    chapters = [
        (f"fam_{i:02d}.txt", f"第{i}章：2024年10月{i:02d}日，沈砚推开老宅木门，陪母亲在院里晒被子。")
        for i in range(1, 31)
    ]
    chapters[1] = ("fam_02.txt", "第2章：2024年10月02日，沈砚今年20岁，在老街茶馆帮忙记账。")
    chapters[2] = ("fam_03.txt", "第3章：2024年10月03日，沈砚与林晚舟结为生死之交，共同照料老屋。")
    chapters[3] = ("fam_04.txt", "第4章：2024年10月04日，沈砚悄悄藏起那枚银戒，留作后手。")
    chapters[11] = ("fam_12.txt", "第12章：2024年10月12日，十年过去了，老街的梧桐树长高了不少。")
    chapters[23] = ("fam_24.txt", "第24章：2024年10月24日，沈砚与林晚舟反目成仇。")
    chapters[24] = ("fam_25.txt", "第25章：2024年10月25日，沈砚今年25岁，独自坐在堂屋喝茶。")
    return {
        "genre": "family_ethics",
        "label": "家庭伦理",
        "chapters": chapters,
        "targets": [(4, "unresolved_foreshadowing"), (24, "causal_chain_gap"), (25, "age_timeline_conflict")],
    }


def _build_multi_pov_30ch() -> Dict[str, Any]:
    chapters = [
        (f"pov_{i:02d}.txt", f"第{i}章：2024年11月{i:02d}日，[视角A]陈默推开窗棂，记下当天的巡街见闻。")
        for i in range(1, 31)
    ]
    chapters[4] = ("pov_05.txt", "第5章：2024年11月05日，当晚八点，顾清河在咖啡馆里等人。")
    chapters[6] = ("pov_07.txt", "第7章：2024年11月07日，陈默当场烧毁了那本账簿。")
    chapters[21] = ("pov_22.txt", "第22章：2024年11月22日，[视角B]当晚八点，顾清河在图书馆里看书。")
    chapters[25] = ("pov_26.txt", "第26章：2024年11月26日，[视角B]账簿一直完好无损。")
    chapters[27] = ("pov_28.txt", "第28章：2024年11月15日，[视角B]驿站记事日期倒退。")
    return {
        "genre": "multi_pov",
        "label": "多视角叙事",
        "chapters": chapters,
        "targets": [(22, "simultaneous_dual_location"), (26, "contradictory_event_version"), (27, "timeline_conflict")],
    }


def _build_unreliable_narrator_30ch() -> Dict[str, Any]:
    chapters = [
        (f"unrel_{i:02d}.txt", f"第{i}章：2024年12月{i:02d}日，[不可靠叙述]我推开阁楼木门，翻看旧日记本里的第{i}页记录。")
        for i in range(1, 31)
    ]
    chapters[2] = ("unrel_03.txt", "第3章：2024年12月03日，周凛在码头火场身亡，再无生息。")
    chapters[3] = ("unrel_04.txt", "第4章：2024年12月04日，周凛亲手撕毁了那封遗书。")
    chapters[5] = ("unrel_06.txt", "第6章：2024年12月06日，我把那把铜钥匙藏在柜底，此事埋下伏笔。")
    chapters[22] = ("unrel_23.txt", "第23章：2024年12月23日，周凛从未见过那封遗书。")
    chapters[26] = ("unrel_27.txt", "第27章：2024年12月27日，此时周凛竟走进客厅倒水。")
    return {
        "genre": "unreliable_narrator",
        "label": "不可靠叙述者",
        "chapters": chapters,
        "targets": [(6, "unresolved_foreshadowing"), (23, "contradictory_event_version"), (27, "deceased_character_active")],
    }


def build_multigenre_regression_cases() -> List[Dict[str, Any]]:
    """Build 8 independent 30-chapter genre/mode-native longform regression cases (240 chapters total)."""
    urban_chapters, _ = build_injected_30ch_corpus()
    urban_case = {
        "genre": "urban_realism",
        "label": "都市商战",
        "chapters": urban_chapters,
        "targets": [
            (25, "timeline_conflict"),
            (26, "name_variant"),
            (27, "store_ledger_regression"),
            (29, "store_status_conflict"),
        ],
    }
    return [
        _build_xianxia_30ch(),
        urban_case,
        _build_mystery_30ch(),
        _build_scifi_30ch(),
        _build_historical_30ch(),
        _build_family_ethics_30ch(),
        _build_multi_pov_30ch(),
        _build_unreliable_narrator_30ch(),
    ]


def build_hard_negative_30ch_suite() -> List[Tuple[str, str]]:
    """30-chapter hard-negative corpus (flashbacks, figurative idioms, intentional irony -> 0 alerts)."""
    chapters = build_clean_30ch_corpus()
    chapters[4] = ("ch_05.txt", "第5章：2024年5月05日，回忆起五年前的旧事，她当时像幽灵一样穿过走廊，心如死灰。")
    chapters[11] = ("ch_12.txt", "第12章：2024年5月12日，倒叙镜头里仿佛回到十年前的冬天，老钟楼的雪落了一地。")
    chapters[18] = ("ch_19.txt", "第19章：2024年5月19日，他嘴上说着一切照旧，眼神却像冷铁一样硬。")
    return chapters


def _audit_chapters(chapters_data: Sequence[Tuple[str, str]]) -> Dict[str, Any]:
    """Delegate continuity/state audit to the unified Novel State Core."""
    u = novel_state_core.audit_chapters_unified(chapters_data)
    ns1_cnt = int(u.get("narrative_state", {}).get("advisory_count", 0))
    ns2_cnt = int(u["narrative_state_v2"]["advisory_count"])
    sem3_cnt = int(u["semantic_v3"]["conflict_count"])
    nm_cnt = int(u["novel_memory"]["issue_count"])
    total_alerts = nm_cnt + ns1_cnt + ns2_cnt + sem3_cnt
    return {
        "chapter_count": u["chapter_count"],
        "novel_memory_issue_count": nm_cnt,
        "novel_memory_error_count": u["novel_memory"]["error_count"],
        "narrative_state_advisory_count": ns1_cnt,
        "narrative_state_v2_advisory_count": ns2_cnt,
        "semantic_v3_conflict_count": sem3_cnt,
        "total_alerts": total_alerts,
        "unified_finding_count": u.get("unified_finding_count", 0),
        "unified_findings": u.get("unified_findings", []),
        "detected_types": u["detected_types"],
    }


def _match_targeted_recall(
    findings: Sequence[Dict[str, Any]],
    targets: Sequence[Tuple[int, str]],
) -> Tuple[List[str], float]:
    observed = {
        (int((f.get("evidence") or {}).get("chapter_index") or 0), str(f.get("conflict_type") or ""))
        for f in findings
    }
    hits = sorted({ctype for ch_idx, ctype in targets if (ch_idx, ctype) in observed})
    recall = round(len(hits) / float(len(targets)), 4) if targets else 1.0
    return hits, recall


def _run_multigenre_regression_suite(window_size: int) -> Dict[str, Any]:
    """Evaluate 8 genre/mode-native 30-chapter corpora (240 chapters) for recall, precision & FPR."""
    cases = build_multigenre_regression_cases()
    per_genre: Dict[str, Dict[str, Any]] = {}
    total_chapters = 0
    total_targets = 0
    total_hits = 0
    for case in cases:
        chapters = case["chapters"]
        targets = case["targets"]
        res = _audit_chapters(chapters)
        hits, recall = _match_targeted_recall(res["unified_findings"], targets)
        win_res = _audit_chapters(chapters[-window_size:])
        exp_set = {ctype for _, ctype in targets}
        win_hits = sorted(exp_set & set(win_res["detected_types"]))
        win_recall = round(len(win_hits) / float(len(exp_set)), 4) if exp_set else 1.0
        total_chapters += len(chapters)
        total_targets += len(targets)
        total_hits += len(hits)
        observed_cnt = int(res["unified_finding_count"])
        unexpected_cnt = max(0, observed_cnt - len(hits))
        precision = round(len(hits) / float(observed_cnt), 4) if observed_cnt > 0 else 1.0
        fpr_per_chapter = round(unexpected_cnt / float(len(chapters)), 4)
        per_genre[case["genre"]] = {
            "label": case["label"],
            "chapter_count": len(chapters),
            "expected_types": sorted(exp_set),
            "matched_types": hits,
            "recall": recall,
            "precision": precision,
            "unexpected_findings": unexpected_cnt,
            "fpr_per_chapter": fpr_per_chapter,
            "sliding_window_recall": win_recall,
            "recall_advantage": round(recall - win_recall, 4),
            "unified_finding_count": observed_cnt,
            "detected_types": res["detected_types"],
        }
    macro_recall = round(sum(g["recall"] for g in per_genre.values()) / float(len(per_genre)), 4)
    micro_recall = round(total_hits / float(total_targets), 4) if total_targets else 1.0
    macro_precision = round(sum(g["precision"] for g in per_genre.values()) / float(len(per_genre)), 4)
    all_passed = all(g["recall"] == 1.0 and g["unexpected_findings"] == 0 for g in per_genre.values())
    return {
        "ok": all_passed,
        "genre_count": len(per_genre),
        "total_chapters": total_chapters,
        "total_targets": total_targets,
        "total_hits": total_hits,
        "macro_recall": macro_recall,
        "micro_recall": micro_recall,
        "macro_precision": macro_precision,
        "per_genre": per_genre,
    }


def run_30ch_benchmark(
    *,
    window_size: int = 5,
    chapters_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run synthetic 30-chapter clean, conflict-injection, 8-genre 240ch regression, and hard-negative suites."""
    if window_size < 1:
        raise ValueError(f"window_size must be >= 1, got {window_size}")
    t0 = time.perf_counter()

    clean_corpus = build_clean_30ch_corpus()
    clean_res = _audit_chapters(clean_corpus)
    clean_total_alerts = clean_res["total_alerts"]
    clean_fpr = round(clean_total_alerts / float(len(clean_corpus)), 4)

    inj_corpus, expected_types = build_injected_30ch_corpus()
    writseal_res = _audit_chapters(inj_corpus)
    inj_targets = [
        (26, "name_variant"),
        (27, "store_ledger_regression"),
        (29, "store_status_conflict"),
        (25, "timeline_conflict"),
    ]
    ws_hits, ws_recall = _match_targeted_recall(writseal_res["unified_findings"], inj_targets)

    win_res = _audit_chapters(inj_corpus[-window_size:])
    expected_set = set(expected_types)
    win_hits = sorted(expected_set & set(win_res["detected_types"]))
    win_recall = round(len(win_hits) / float(len(expected_set)), 4)

    mg_corpus, mg_expected = build_multigenre_30ch_suite()
    mg_res = _audit_chapters(mg_corpus)
    mg_targets = [
        (10, "deceased_character_active"),
        (15, "name_variant"),
        (27, "timeline_conflict"),
    ]
    mg_hits, mg_recall = _match_targeted_recall(mg_res["unified_findings"], mg_targets)

    mg_suite = _run_multigenre_regression_suite(window_size)

    hn_corpus = build_hard_negative_30ch_suite()
    hn_res = _audit_chapters(hn_corpus)
    hn_fpr = round(hn_res["total_alerts"] / float(len(hn_corpus)), 4)

    external_audit: Optional[Dict[str, Any]] = None
    if chapters_dir is not None:
        files = chapter_discovery.discover_chapters(str(chapters_dir))
        ext_data = [(os.path.basename(p), chapter_discovery.read_chapter_text(p)) for p in files]
        external_audit = _audit_chapters(ext_data)

    window_advantage_ok = (ws_recall > win_recall) if window_size < len(inj_corpus) else (ws_recall >= win_recall)
    gate_ok = (
        (clean_total_alerts == 0)
        and (ws_recall == 1.0)
        and window_advantage_ok
        and (mg_recall == 1.0)
        and bool(mg_suite["ok"])
        and (hn_fpr == 0.0)
    )

    def _compact(res: Dict[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in res.items() if k != "unified_findings"}

    return {
        "schema_version": "1.3",
        "benchmark_kind": "synthetic_regression_smoke",
        "version": get_package_version(),
        "ok": gate_ok,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "clean_30ch": {**_compact(clean_res), "fpr_per_chapter": clean_fpr},
        "injected_30ch": {
            "expected_types": expected_types,
            "writseal_full_book": {**_compact(writseal_res), "matched_types": ws_hits, "recall": ws_recall},
            "sliding_window_baseline": {"window_size": window_size, **_compact(win_res), "matched_types": win_hits, "recall": win_recall},
            "recall_advantage": round(ws_recall - win_recall, 4),
        },
        "multigenre_30ch": {**_compact(mg_res), "expected_types": mg_expected, "matched_types": mg_hits, "genres": ["xianxia", "urban_realism", "mystery", "sci_fi", "historical"], "recall": mg_recall},
        "multigenre_regression_suite": mg_suite,
        "hard_negative_30ch": {**_compact(hn_res), "fpr_per_chapter": hn_fpr},
        "external_chapters_audit": _compact(external_audit) if external_audit is not None else None,
    }


def add_longform_bench_subparser(subparsers: Any) -> None:
    """Register `writseal longform-bench` CLI subcommand."""
    p = subparsers.add_parser(
        "longform-bench",
        help="Run the 30-chapter synthetic regression, 8-genre 240ch & hard-negative benchmark.",
    )
    p.add_argument("--window-size", type=int, default=5, help="Sliding-window baseline chapter count (default: 5).")
    p.add_argument("--chapters-dir", help="Optional external multi-chapter directory to audit.")
    p.add_argument("--check-gate", action="store_true", help="Exit non-zero if 30ch benchmark gate fails.")
    p.add_argument("--out-json", help="Optional output JSON report path.")
    p.set_defaults(func=cmd_longform_bench)


def cmd_longform_bench(args: argparse.Namespace) -> int:
    chapter_discovery.configure_utf8_stdio()
    try:
        ext_dir = Path(args.chapters_dir) if getattr(args, "chapters_dir", None) else None
        rep = run_30ch_benchmark(window_size=int(args.window_size), chapters_dir=ext_dir)
        rendered = json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False)
        if getattr(args, "out_json", None):
            out_p = Path(args.out_json)
            chapter_discovery.ensure_no_symlink_in_path(str(out_p))
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(rendered + "\n", encoding="utf-8")
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    print(rendered)
    if getattr(args, "check_gate", False) and not rep["ok"]:
        return 1
    return 0
