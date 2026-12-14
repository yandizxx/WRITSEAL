#!/usr/bin/env python3
"""Anonymous Human Double-Blind Head-to-Head Evaluation Suite (`writseal blind-pack` / `blind-score`).

Zero external dependencies. Supports:
  1. `blind-pack`: Shuffles candidate outputs per task with a deterministic seed, strips system/author
     identifiers, and emits a CWE-1236-safe CSV + readable Markdown blind packet + sealed `key.json`.
  2. `blind-score`: Aggregates 1+ real human reviewer score sheets against `key.json`, computes the
     6-axis weighted composite score, head-to-head win/tie/loss matrix, and inter-rater agreement
     (Quadratic Weighted Cohen's Kappa when >= 2 reviewers submit).

STRICT INTEGRITY RULE: Never fabricates human scores or marks `human_blind_review_completed=True`
without real human-submitted CSV/JSON files.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__:
    from .chapter_discovery import configure_utf8_stdio
    from .config_loader import get_package_version
else:
    from chapter_discovery import configure_utf8_stdio  # type: ignore[no-redef]
    from config_loader import get_package_version  # type: ignore[no-redef]

RUBRIC_WEIGHTS: Dict[str, Tuple[str, float]] = {
    "literary_quality": ("文学质量", 0.25),
    "consistency": ("情节与人物一致性", 0.20),
    "naturalness_zh": ("中文语言自然度", 0.20),
    "style_control": ("风格控制", 0.15),
    "defect_detection": ("质量检测能力", 0.10),
    "engineering_stability": ("工程稳定性", 0.10),
}
SCORE_DIMS: Tuple[str, ...] = tuple(RUBRIC_WEIGHTS.keys())


def _sanitize_csv_cell(val: Any) -> str:
    """Neutralize spreadsheet formula injection (CWE-1236)."""
    s = "" if val is None else str(val)
    stripped = s.lstrip(" \t\r\n")
    if stripped and stripped[0] in ("=", "+", "-", "@"):
        return "'" + s
    return s


def _load_tasks_jsonl(path: Path) -> List[Dict[str, Any]]:
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError(f"Empty blind-pack input file: {path}")
    if raw.startswith("["):
        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError("JSON root must be a list of task objects")
        return data
    tasks: List[Dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if line:
            tasks.append(json.loads(line))
    return tasks


def build_builtin_demo_tasks() -> List[Dict[str, Any]]:
    """5-genre clean synthetic demonstration tasks (zero blindtest/ leakage) for workflow verification."""
    return [
        {
            "task_id": "T01_guyan",
            "genre": "古言宅斗",
            "prompt": "侯府家宴上嫡庶暗流涌动，借器物与群像反应写出冷暖。",
            "candidates": {
                "llm_baseline": "家族宴会非常奢华，嫡母看着庶女，眼底闪过一丝不易察觉的冷意，空气仿佛凝固了。庶女深吸一口气，终于明白只能靠自己。",
                "writseal_v2280": "刚摆上蟹粉狮子头，廊下便传来笑声。二奶奶把玩着蜜蜡十八子福了一福，大太太只抿嘴把白玉箸往里挪了半寸；末席五姑娘面前那碗燕窝早已凉得结了一层薄皮，满屋劝酒声正高，窗外檐角忽落下一截残雪。",
            },
        },
        {
            "task_id": "T02_romance",
            "genre": "都市言情",
            "prompt": "旧情人茶馆重逢试探各自退路。",
            "candidates": {
                "llm_baseline": "他们相爱却因为现实不得不分开，两人都感到无比痛苦。他眼底闪过深情，空气仿佛凝固了。",
                "writseal_v2280": "吊扇有气无力地转着，他拨弄着瓷杯盖问起下个月房租是不是又要涨三成。她把褪了镀金的腕表往袖口推了推，拿手帕按了按唇角留下一抹极淡的胭脂印；出门时街灯刚亮，谁也没提送谁回家。",
            },
        },
        {
            "task_id": "T03_horror",
            "genre": "哥特恐怖",
            "prompt": "密闭房间地板下传来持续异常声响。",
            "candidates": {
                "llm_baseline": "房间里非常阴森恐怖，他后背发凉，深吸一口气觉得自己快崩溃了。",
                "writseal_v2280": "我再说一遍——我并不发疯。地板早已钉死，灰尘也扫得干干净净。可偏偏就是那声音，起初像棉絮里包着老怀表，嗒、嗒、嗒往脚底板钻；客人还在笑着谈论天气，我把椅子腿重重压在地板缝上，那声音反倒沉了半度。",
            },
        },
        {
            "task_id": "T04_wuxia",
            "genre": "诗化武侠",
            "prompt": "风雪客栈里两位剑客一招分胜负。",
            "candidates": {
                "llm_baseline": "两位绝世高手剑气纵横打得难解难分，空气仿佛凝固了，主角最终击败对手。",
                "writseal_v2280": "风很冷，酒很劣，油灯只剩半寸灯芯。青衫客抿了一口烧刀子，窗外枯叶掠过，灯花爆了一下。「叮」的一声轻响，黑衣人的铁剑断成两截钉进门框；青衫客放下一块碎银推门走进风雪，桌上那碗酒连一滴都没洒。",
            },
        },
        {
            "task_id": "T05_scifi",
            "genre": "抒情科幻",
            "prompt": "废弃火星殖民镇清晨的无人面包房。",
            "candidates": {
                "llm_baseline": "火星城市高科技发达，主角看着沙漠心里感到无比孤独，终于明白不能忘记故乡。",
                "writseal_v2280": "火星运河上的风带着干燥尘土味，镇口全自动面包房依然在清晨六点准时吐出两片烤吐司，黄油在热气里慢慢融化，尽管整条街的木门廊都已空了三个礼拜。老陈攥着铁皮口琴在干涸河床边坐下，只有一扇没关严的纱窗被风轻轻推开又合上。",
            },
        },
    ]


def generate_blind_pack(
    tasks: Sequence[Dict[str, Any]],
    *,
    out_csv: Path,
    out_md: Optional[Path],
    key_out: Path,
    seed: int = 20261214,
) -> Dict[str, Any]:
    """Shuffle candidates per task, strip system identities, and write blind sheet + sealed key."""
    if not tasks:
        raise ValueError("tasks must be non-empty")
    rng = random.Random(seed)
    blind_rows: List[Dict[str, str]] = []
    key_map: Dict[str, Dict[str, Any]] = {}
    seen_task_ids: set[str] = set()

    for t_idx, task in enumerate(tasks, 1):
        task_id = str(task.get("task_id") or f"T{t_idx:02d}")
        if task_id in seen_task_ids:
            raise ValueError(f"Duplicate task_id: {task_id}")
        seen_task_ids.add(task_id)
        genre = str(task.get("genre") or "未分类")
        prompt = str(task.get("prompt") or "")
        cands = task.get("candidates")
        if not isinstance(cands, dict) or len(cands) < 2:
            raise ValueError(f"Task {task_id} must provide >= 2 candidates")
        sys_items = list(cands.items())
        rng.shuffle(sys_items)
        for c_idx, (sys_name, text) in enumerate(sys_items):
            letter = chr(ord("A") + c_idx)
            sample_id = f"SAMPLE_{t_idx:02d}_{letter}"
            blind_rows.append({
                "sample_id": sample_id,
                "task_id": task_id,
                "genre": genre,
                "prompt": prompt,
                "excerpt": str(text).strip(),
                **{dim: "" for dim in SCORE_DIMS},
                "reviewer_notes": "",
            })
            key_map[sample_id] = {
                "task_id": task_id,
                "genre": genre,
                "system": str(sys_name),
            }

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["sample_id", "task_id", "genre", "prompt", "excerpt", *SCORE_DIMS, "reviewer_notes"]
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in blind_rows:
            writer.writerow({k: _sanitize_csv_cell(v) for k, v in row.items()})

    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "# 匿名双盲评测卷",
            "",
            "> 请对每份匿名样本的 6 个维度打 **1–5 整数分**（5 为最佳），填回 CSV 对应列。",
            "> 权重：文学质量 25%｜一致性 20%｜中文自然度 20%｜风格控制 15%｜质量检测 10%｜工程稳定性 10%。",
            "",
        ]
        for row in blind_rows:
            lines.extend([
                f"## {row['sample_id']}（{row['genre']}）",
                f"- **题目要求**：{row['prompt']}",
                "",
                row["excerpt"],
                "",
            ])
        out_md.write_text("\n".join(lines), encoding="utf-8")

    key_payload = {
        "schema_version": "1.0",
        "version": get_package_version(),
        "seed": seed,
        "task_count": len(tasks),
        "sample_count": len(blind_rows),
        "rubric_weights": {k: w for k, (_, w) in RUBRIC_WEIGHTS.items()},
        "mapping": key_map,
    }
    key_out.parent.mkdir(parents=True, exist_ok=True)
    key_out.write_text(json.dumps(key_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    key_sha = hashlib.sha256(key_out.read_bytes()).hexdigest()[:16]
    return {
        "ok": True,
        "task_count": len(tasks),
        "sample_count": len(blind_rows),
        "out_csv": str(out_csv),
        "out_md": str(out_md) if out_md else None,
        "key_out": str(key_out),
        "key_sha256": key_sha,
    }


def _parse_reviewer_csv(csv_path: Path, expected_ids: Sequence[str]) -> Dict[str, Dict[str, float]]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    parsed: Dict[str, Dict[str, float]] = {}
    for row in rows:
        sid = str(row.get("sample_id") or "").strip()
        if not sid:
            continue
        if sid in parsed:
            raise ValueError(f"Duplicate sample_id {sid} in {csv_path}")
        dims: Dict[str, float] = {}
        for dim in SCORE_DIMS:
            raw_v = str(row.get(dim) or "").strip()
            if not raw_v:
                raise ValueError(f"Missing human score `{dim}` for {sid} in {csv_path}")
            val = float(raw_v)
            if not (1.0 <= val <= 5.0):
                raise ValueError(f"Score `{dim}` for {sid} out of [1, 5]: {val}")
            dims[dim] = val
        parsed[sid] = dims
    missing = sorted(set(expected_ids) - set(parsed.keys()))
    if missing:
        raise ValueError(f"{csv_path} missing sample_ids: {missing[:5]}")
    return parsed


def _quadratic_weighted_kappa(seq_a: Sequence[int], seq_b: Sequence[int], lo: int = 1, hi: int = 5) -> float:
    k = hi - lo + 1
    n = len(seq_a)
    obs = [[0] * k for _ in range(k)]
    ha = [0] * k
    hb = [0] * k
    for a, b in zip(seq_a, seq_b):
        ia, ib = max(0, min(k - 1, a - lo)), max(0, min(k - 1, b - lo))
        obs[ia][ib] += 1
        ha[ia] += 1
        hb[ib] += 1
    num = 0.0
    den = 0.0
    denom_sq = float((k - 1) ** 2) if k > 1 else 1.0
    for i in range(k):
        for j in range(k):
            w = ((i - j) ** 2) / denom_sq
            exp = (ha[i] * hb[j]) / float(n)
            num += w * obs[i][j]
            den += w * exp
    return 1.0 if den == 0.0 else round(1.0 - (num / den), 4)


def score_blind_submissions(key_path: Path, score_csvs: Sequence[Path]) -> Dict[str, Any]:
    """Aggregate real human reviewer scores against `key.json` and compute win/tie/loss + kappa_w."""
    if not score_csvs:
        raise ValueError("At least one reviewer CSV is required")
    key_data = json.loads(key_path.read_text(encoding="utf-8"))
    mapping: Dict[str, Dict[str, Any]] = key_data["mapping"]
    expected_ids = sorted(mapping.keys())
    reviewers = [_parse_reviewer_csv(p, expected_ids) for p in score_csvs]

    sys_totals: Dict[str, List[float]] = {}
    sys_dims: Dict[str, Dict[str, List[float]]] = {}
    task_sys_scores: Dict[str, Dict[str, float]] = {}

    for sid in expected_ids:
        meta = mapping[sid]
        sys_name = str(meta["system"])
        task_id = str(meta["task_id"])
        weighted_per_rev: List[float] = []
        for rev in reviewers:
            w_score = sum(rev[sid][d] * RUBRIC_WEIGHTS[d][1] for d in SCORE_DIMS)
            weighted_per_rev.append(w_score)
            for d in SCORE_DIMS:
                sys_dims.setdefault(sys_name, {}).setdefault(d, []).append(rev[sid][d])
        mean_w = sum(weighted_per_rev) / len(weighted_per_rev)
        sys_totals.setdefault(sys_name, []).append(mean_w)
        task_sys_scores.setdefault(task_id, {})[sys_name] = mean_w

    summary: Dict[str, Any] = {}
    for sys_name, vals in sorted(sys_totals.items()):
        summary[sys_name] = {
            "weighted_mean": round(sum(vals) / len(vals), 4),
            "sample_count": len(vals),
            "dimension_means": {
                d: round(sum(sys_dims[sys_name][d]) / len(sys_dims[sys_name][d]), 4)
                for d in SCORE_DIMS
            },
        }

    # Pairwise win / tie / loss across shared tasks
    systems = sorted(sys_totals.keys())
    pairwise: Dict[str, Dict[str, Dict[str, int]]] = {s: {} for s in systems}
    for sa in systems:
        for sb in systems:
            if sa == sb:
                continue
            w, t, l = 0, 0, 0
            for tmap in task_sys_scores.values():
                if sa in tmap and sb in tmap:
                    diff = tmap[sa] - tmap[sb]
                    if diff > 1e-6:
                        w += 1
                    elif diff < -1e-6:
                        l += 1
                    else:
                        t += 1
            pairwise[sa][sb] = {"win": w, "tie": t, "loss": l}

    kappa_w: Optional[float] = None
    if len(reviewers) >= 2:
        rounded_vecs = [
            [round(sum(rev[sid][d] * RUBRIC_WEIGHTS[d][1] for d in SCORE_DIMS)) for sid in expected_ids]
            for rev in reviewers
        ]
        pair_kappas = [
            _quadratic_weighted_kappa(rounded_vecs[i], rounded_vecs[j])
            for i in range(len(rounded_vecs))
            for j in range(i + 1, len(rounded_vecs))
        ]
        kappa_w = round(sum(pair_kappas) / len(pair_kappas), 4)

    return {
        "schema_version": "1.0",
        "version": get_package_version(),
        "human_blind_review_completed": True,
        "reviewers_submitted": len(reviewers),
        "task_count": len(task_sys_scores),
        "sample_count": len(expected_ids),
        "inter_rater_kappa_w": kappa_w,
        "systems": summary,
        "pairwise_win_tie_loss": pairwise,
        "key_sha256": hashlib.sha256(key_path.read_bytes()).hexdigest()[:16],
    }


def add_blind_eval_subparsers(subparsers: Any) -> None:
    """Register `writseal blind-pack` and `writseal blind-score` subcommands."""
    p_pack = subparsers.add_parser(
        "blind-pack",
        help="Generate an anonymous double-blind evaluation packet (CSV + MD) and sealed key.json.",
    )
    src_grp = p_pack.add_mutually_exclusive_group(required=True)
    src_grp.add_argument("--input", help="Path to tasks JSON/JSONL file.")
    src_grp.add_argument("--use-builtin-demo", action="store_true", help="Use built-in 5-genre synthetic demo tasks.")
    p_pack.add_argument("--out-csv", required=True, help="Output anonymous reviewer CSV path.")
    p_pack.add_argument("--out-md", help="Optional output Markdown reading packet path.")
    p_pack.add_argument("--key-out", required=True, help="Output sealed key.json path.")
    p_pack.add_argument("--seed", type=int, default=20261214, help="Deterministic shuffle seed.")
    p_pack.set_defaults(func=cmd_blind_pack)

    p_score = subparsers.add_parser(
        "blind-score",
        help="Score real human reviewer CSVs against key.json (weighted 6-axis + win/tie/loss + kappa_w).",
    )
    p_score.add_argument("--key", required=True, help="Path to sealed key.json.")
    p_score.add_argument("--scores", nargs="+", required=True, help="One or more reviewer CSV paths.")
    p_score.add_argument("--out-json", help="Optional output JSON report path.")
    p_score.set_defaults(func=cmd_blind_score)


def cmd_blind_pack(args: argparse.Namespace) -> int:
    configure_utf8_stdio()
    tasks = build_builtin_demo_tasks() if args.use_builtin_demo else _load_tasks_jsonl(Path(args.input))
    rep = generate_blind_pack(
        tasks,
        out_csv=Path(args.out_csv),
        out_md=Path(args.out_md) if getattr(args, "out_md", None) else None,
        key_out=Path(args.key_out),
        seed=int(args.seed),
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


def cmd_blind_score(args: argparse.Namespace) -> int:
    configure_utf8_stdio()
    rep = score_blind_submissions(Path(args.key), [Path(p) for p in args.scores])
    rendered = json.dumps(rep, ensure_ascii=False, indent=2)
    if getattr(args, "out_json", None):
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0
