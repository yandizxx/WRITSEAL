#!/usr/bin/env python3
"""Skills vs No-Skills A/B evaluation framework (v8.2.2, zero external dependencies).

Supports three workflows:
1. Default static triplet comparison (offline n=1 demo):
     python3 -B ab_eval.py [--json]
2. Live multi-sample batch A/B runner (--live / --dry-run) across 20 tasks (OpenAI / DeepSeek /
   Anthropic / OpenAI-compatible endpoints via stdlib urllib, zero pip installs):
     python3 -B ab_eval.py --live --provider deepseek --model deepseek-chat --out-dir ./ab_out
   Generates:
     - ab_live_results.json   (full metrics & outputs)
     - ab_live_summary.md     (objective surface-metric aggregate table)
     - blind_review_quiz.md   (randomized Option A/B human blind-rating sheet, zero arm leakage)
     - blind_review_key.json  (separate answer key)
3. Blind-review scorer (--score-blind) with exact two-sided binomial sign-test p-value:
     python3 -B ab_eval.py --score-blind --quiz ./ab_out/blind_review_quiz.md --key ./ab_out/blind_review_key.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "ai_fixed"))
import sepia_lint  # noqa: E402

VERSION = sepia_lint.APP_VERSION
DEFAULT_PROMPTS_FILE = ROOT / "examples" / "ab_eval" / "prompts_20.json"

PROVIDER_DEFAULTS: Dict[str, Dict[str, str]] = {
    "openai": {
        "base_url": "https://api.openai.com/v1/chat/completions",
        "api_key_env": "OPENAI_API_KEY",
        "model": "gpt-4o-mini",
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1/chat/completions",
        "api_key_env": "DEEPSEEK_API_KEY",
        "model": "deepseek-chat",
    },
    "anthropic": {
        "base_url": "https://api.anthropic.com/v1/messages",
        "api_key_env": "ANTHROPIC_API_KEY",
        "model": "claude-3-5-sonnet-20241022",
    },
    "openai_compatible": {
        "base_url": "http://127.0.0.1:11434/v1/chat/completions",
        "api_key_env": "OPENAI_API_KEY",
        "model": "qwen2.5:14b",
    },
}

CONTROL_SYSTEM_PROMPT = (
    "你是一位中文小说编辑。请将用户提供的中文小说原稿改写得更自然、更像真人写作，去掉明显 AI 味，"
    "保留核心事件与信息，字数与原稿大致相当。只输出改写后的正文，不要输出任何解释或标题。"
)

USER_REWRITE_TEMPLATE = "请改写以下中文小说片段，只输出改写后的正文：\n\n{draft}"


def _measure_text(text: str, pair: str = "camus_vs_chekhov") -> Dict[str, object]:
    sc = sepia_lint.compute_score(text)
    hits = sepia_lint.scan_text(text)
    st = sc["stats"]
    style = sepia_lint.compare_near_kin_style(text, pair=pair)
    mean_len = float(st.get("mean_len", 0.0))
    cv = math.sqrt(max(0.0, float(st.get("variance", 0.0)))) / mean_len if mean_len > 0 else 0.0
    return {
        "chars": sc["total_chars"],
        "hit_count": len(hits),
        "cliche_hits": sc["category_counts"].get("cliche", 0),
        "structure_hits": sc["category_counts"].get("sentence_structure", 0),
        "emotion_per_1k": round(float(st.get("emotion_density_per_1k", 0.0)), 2),
        "sent_len_cv": round(cv, 3),
        "reference_score": round(float(sc["total"]), 1),
        "style_pair": pair,
        "style_predicted": style["predicted_author"],
        "style_scores": style["scores"],
    }


def evaluate_triplet(
    raw_path: Path,
    no_skills_path: Path,
    with_skills_path: Path,
    pair: str = "camus_vs_chekhov",
) -> Dict[str, object]:
    entries = []
    for stage, p in (
        ("raw_draft", raw_path),
        ("without_skills", no_skills_path),
        ("with_skills", with_skills_path),
    ):
        text = sepia_lint.read_text(str(p))
        m = _measure_text(text, pair=pair)
        m["stage"] = stage
        m["file"] = str(p)
        entries.append(m)

    _, no_e, with_e = entries
    return {
        "version": VERSION,
        "mode": "offline_static_comparison",
        "live_llm_ab_status": "未验证（离线无外部 API Key，需运行 --live 接自有模型并完成 --score-blind 真人盲评）",
        "entries": entries,
        "delta_with_vs_without": {
            "hit_count_delta": int(with_e["hit_count"]) - int(no_e["hit_count"]),
            "emotion_per_1k_delta": round(float(with_e["emotion_per_1k"]) - float(no_e["emotion_per_1k"]), 2),
            "sent_len_cv_delta": round(float(with_e["sent_len_cv"]) - float(no_e["sent_len_cv"]), 3),
            "reference_score_delta": round(float(with_e["reference_score"]) - float(no_e["reference_score"]), 1),
        },
        "human_blind_rubric": [
            "1. 去套话真实感：是否删掉了翻译腔与情绪标签，而非仅替换同义词？",
            "2. 具象动作与物件：人物情绪是否落在动作、物象或潜台词上？",
            "3. 叙事结构与节奏：句长是否自然错落，是否打破原稿机械流水账？",
            "4. 风格辨识度：能否在不看标签的情况下听出目标作家的叙述腔调？",
            "5. 整体可读性：真人通读是否顺畅、不端腔、不为了避词表而写得怪异？",
        ],
    }


def render_markdown(report: Dict[str, object]) -> str:
    lines: List[str] = [
        f"### Skills vs 无 Skills 同一稿件 A/B 对照结果（{VERSION}）",
        "",
        f"- **运行模式**：静态样稿对照（在线多模型 A/B 状态：**{report['live_llm_ab_status']}**）",
        "- **防 Goodhart 提醒**：下表「参考分 <=30」仅表示未踩词表，不代表文学质量；最终胜负必须由真人盲评下表 5 项决定。",
        "",
        "| 组别 | 样本文件 | 字数 | 套话/结构命中 | 情绪词(/千字) | 句长变异 CV | 词表参考分 | 6 维风格倾向 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    label_map = {
        "raw_draft": "原稿（AI 初稿）",
        "without_skills": "对照组（无 Skills 裸改）",
        "with_skills": "实验组（装 Skills 改写）",
    }
    for e in report["entries"]:
        lines.append(
            f"| {label_map[e['stage']]} | `{Path(e['file']).name}` | {e['chars']} | "
            f"{e['hit_count']} ({e['cliche_hits']}套/{e['structure_hits']}构) | "
            f"{e['emotion_per_1k']:.2f} | {e['sent_len_cv']:.3f} | {e['reference_score']:.1f} | "
            f"{e['style_predicted']} |"
        )
    d = report["delta_with_vs_without"]
    lines.extend(
        [
            "",
            f"- **实验组 vs 对照组差值**：命中数 `{d['hit_count_delta']:+d}`｜情绪词 `{d['emotion_per_1k_delta']:+.2f}/千字`｜句长 CV `{d['sent_len_cv_delta']:+.3f}`｜参考分 `{d['reference_score_delta']:+.1f}`",
            "",
            "#### 真人盲评 5 项清单（必须人读一遍）",
        ]
    )
    for item in report["human_blind_rubric"]:
        lines.append(f"- {item}")
    return "\n".join(lines)


def _call_llm_api(
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    timeout: int = 90,
) -> Tuple[str, float]:
    t0 = time.perf_counter()
    if provider == "anthropic":
        payload = {
            "model": model,
            "max_tokens": 1200,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "User-Agent": f"AI-fixed-ab-eval/{VERSION.lstrip('v')}",
        }
    else:
        payload = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Content-Type": "application/json",
            "User-Agent": f"AI-fixed-ab-eval/{VERSION.lstrip('v')}",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

    _validate_http_url(base_url)
    req = urllib.request.Request(
        base_url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    body = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            if attempt < 2 and exc.code in (429, 500, 502, 503, 504):
                time.sleep(1.0 * (2 ** attempt))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < 2:
                time.sleep(1.0 * (2 ** attempt))
                continue
            raise

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    if provider == "anthropic":
        blocks = body.get("content", [])
        text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict)).strip()
    else:
        choices = body.get("choices", [])
        text = choices[0]["message"]["content"].strip() if choices else ""
    if not text:
        raise RuntimeError(f"Empty model response from {provider}/{model}")
    return text, elapsed_ms


def _validate_http_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"base_url must use http:// or https:// with a valid host, got {url!r}")
    return url


def _safe_repo_path(rel_path: str) -> Path:
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ValueError("task file path must be a non-empty relative path")
    p = Path(rel_path)
    if p.is_absolute():
        raise ValueError(f"absolute path is not allowed in prompts file: {rel_path!r}")
    resolved = (ROOT / p).resolve()
    root_resolved = ROOT.resolve()
    if not resolved.is_relative_to(root_resolved):
        raise ValueError(f"path escapes repository root: {rel_path!r}")
    return resolved


def _build_skill_system_prompt(task: Dict[str, str]) -> str:
    base_logic = sepia_lint.read_text(str(_safe_repo_path(task["base_logic_path"])))
    author_skill = sepia_lint.read_text(str(_safe_repo_path(task["skill_path"])))
    return (
        "你是一位严格遵循以下写作技法规范的中文小说编辑。请先遵守底层去AI味总纲，再按目标作家技法改写用户原稿；"
        "保留核心事件与信息，字数与原稿大致相当。只输出改写后的正文，不要输出任何分析、标签或说明。\n\n"
        f"=== 底层去AI味总纲 ===\n{base_logic}\n\n"
        f"=== 目标作家技法规范 ===\n{author_skill}"
    )


def _atomic_write(target: Path, content: str) -> None:
    tmp = target.parent / f".{target.name}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, target)


def _load_ab_prompts(prompts_path: str, limit: int) -> List[Dict[str, str]]:
    with open(prompts_path, encoding="utf-8") as f:
        prompt_pack = json.load(f)
    if not isinstance(prompt_pack, dict) or not isinstance(prompt_pack.get("tasks"), list):
        raise ValueError("prompts JSON must be an object containing a 'tasks' list")
    return prompt_pack["tasks"][:limit]


def _run_dry_run_preview(
    tasks: List[Dict[str, str]], provider: str, model: str, base_url: str, key_env: str, api_key: str
) -> int:
    total_sys_chars = 0
    try:
        for t in tasks:
            draft = sepia_lint.read_text(str(_safe_repo_path(t["source_file"])))
            sys_p = _build_skill_system_prompt(t)
            total_sys_chars += len(sys_p) + len(draft)
    except (OSError, UnicodeDecodeError, KeyError, ValueError) as exc:
        print(f"Error: invalid task file reference: {exc}", file=sys.stderr)
        return 2
    preview = {
        "version": VERSION,
        "mode": "dry_run",
        "provider": provider,
        "model": model,
        "base_url": base_url,
        "api_key_env": key_env,
        "api_key_present": bool(api_key),
        "task_count": len(tasks),
        "approx_total_prompt_chars": total_sys_chars,
        "first_task": tasks[0] if tasks else None,
    }
    print(json.dumps(preview, ensure_ascii=False, indent=2))
    return 0


def _load_resume_checkpoint(checkpoint_path: Path) -> Dict[str, Dict[str, object]]:
    existing_by_id: Dict[str, Dict[str, object]] = {}
    with open(checkpoint_path, encoding="utf-8") as ef:
        prev = json.load(ef)
    if not isinstance(prev, dict) or not isinstance(prev.get("records", []), list):
        raise ValueError("checkpoint JSON must be an object with a 'records' list")
    for rec in prev.get("records", []):
        if not isinstance(rec, dict) or "id" not in rec:
            raise ValueError("invalid record entry in checkpoint JSON")
        existing_by_id[rec["id"]] = rec
    return existing_by_id


def _run_single_ab_task(
    t: Dict[str, str],
    existing_by_id: Dict[str, Dict[str, object]],
    args: argparse.Namespace,
    base_url: str,
    api_key: str,
    model: str,
    rng: random.Random,
) -> Tuple[Dict[str, object], Dict[str, str], List[str]]:
    qid = t["id"]
    draft = sepia_lint.read_text(str(_safe_repo_path(t["source_file"]))).strip()
    user_prompt = USER_REWRITE_TEMPLATE.format(draft=draft)
    skill_sys = _build_skill_system_prompt(t)

    if qid in existing_by_id:
        no_text = str(existing_by_id[qid]["without_skills"]["text"])
        no_ms = float(existing_by_id[qid]["without_skills"]["latency_ms"])
        with_text = str(existing_by_id[qid]["with_skills"]["text"])
        with_ms = float(existing_by_id[qid]["with_skills"]["latency_ms"])
    else:
        no_text, no_ms = _call_llm_api(
            args.provider, base_url, api_key, model, CONTROL_SYSTEM_PROMPT, user_prompt, args.temperature
        )
        with_text, with_ms = _call_llm_api(
            args.provider, base_url, api_key, model, skill_sys, user_prompt, args.temperature
        )

    raw_m, no_m, with_m = _measure_text(draft), _measure_text(no_text), _measure_text(with_text)
    flip = rng.choice([True, False])
    opt_a, opt_b = (with_text, no_text) if flip else (no_text, with_text)
    key_entry = {
        "A": "with_skills" if flip else "without_skills",
        "B": "without_skills" if flip else "with_skills",
        "target_skill": t["target_skill"],
        "source_file": t["source_file"],
    }
    record = {
        "id": qid,
        "source_file": t["source_file"],
        "target_skill": t["target_skill"],
        "raw_metrics": raw_m,
        "without_skills": {"text": no_text, "latency_ms": no_ms, "metrics": no_m},
        "with_skills": {"text": with_text, "latency_ms": with_ms, "metrics": with_m},
    }
    quiz_block = [
        f"## {qid}", "", "### 原稿", draft, "", "### 版本 A", opt_a, "", "### 版本 B", opt_b, "", f"VERDICT[{qid}]: PENDING", "",
    ]
    return record, key_entry, quiz_block


def _build_ab_summary_and_write(
    records: List[Dict[str, object]],
    blind_key: Dict[str, Dict[str, str]],
    quiz_lines: List[str],
    out_dir: Path,
    args: argparse.Namespace,
    model: str,
) -> str:
    no_scores = [r["without_skills"]["metrics"]["reference_score"] for r in records]
    with_scores = [r["with_skills"]["metrics"]["reference_score"] for r in records]
    no_emo = [r["without_skills"]["metrics"]["emotion_per_1k"] for r in records]
    with_emo = [r["with_skills"]["metrics"]["emotion_per_1k"] for r in records]
    no_hits = [r["without_skills"]["metrics"]["hit_count"] for r in records]
    with_hits = [r["with_skills"]["metrics"]["hit_count"] for r in records]

    agg = {
        "version": VERSION,
        "mode": "live_batch",
        "provider": args.provider,
        "model": model,
        "n": len(records),
        "seed": args.seed,
        "surface_summary": {
            "without_skills_score_mean": round(statistics.mean(no_scores), 2),
            "with_skills_score_mean": round(statistics.mean(with_scores), 2),
            "without_skills_emotion_mean": round(statistics.mean(no_emo), 2),
            "with_skills_emotion_mean": round(statistics.mean(with_emo), 2),
            "without_skills_hits_mean": round(statistics.mean(no_hits), 2),
            "with_skills_hits_mean": round(statistics.mean(with_hits), 2),
            "with_skills_lower_score_rate": round(
                sum(1 for a, b in zip(with_scores, no_scores) if a < b) / len(records) * 100.0, 1
            ),
        },
        "human_blind_status": "待真人填完 blind_review_quiz.md 并运行 --score-blind",
        "records": records,
    }
    ss = agg["surface_summary"]
    summary_md = "\n".join(
        [
            f"### 在线批量 A/B 表面指标汇总（{args.provider}/{model} · N={len(records)}）",
            "",
            "> 提醒：下表仅反映词表与表面密度指标；文学质量胜率必须等真人填完 `blind_review_quiz.md` 后运行 `--score-blind` 得出。",
            "",
            "| 组别 | 样本数 | 词表参考分均值 | 命中数均值 | 情绪词密度均值(/千字) |",
            "| --- | ---: | ---: | ---: | ---: |",
            f"| 对照组（无 Skills 裸改） | {len(records)} | {ss['without_skills_score_mean']:.2f} | {ss['without_skills_hits_mean']:.2f} | {ss['without_skills_emotion_mean']:.2f} |",
            f"| 实验组（装 Skills 改写） | {len(records)} | {ss['with_skills_score_mean']:.2f} | {ss['with_skills_hits_mean']:.2f} | {ss['with_skills_emotion_mean']:.2f} |",
            "",
            f"- 实验组参考分低于对照组比例：`{ss['with_skills_lower_score_rate']:.1f}%`",
            f"- 真人盲评状态：**{agg['human_blind_status']}**",
        ]
    )
    _atomic_write(out_dir / "ab_live_results.json", json.dumps(agg, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(
        out_dir / "blind_review_key.json",
        json.dumps({"version": VERSION, "provider": args.provider, "model": model, "key": blind_key}, ensure_ascii=False, indent=2) + "\n",
    )
    _atomic_write(out_dir / "blind_review_quiz.md", "\n".join(quiz_lines))
    _atomic_write(out_dir / "ab_live_summary.md", summary_md + "\n")
    return summary_md


def run_live_batch(args: argparse.Namespace) -> int:
    if args.limit < 1:
        print(f"Error: --limit must be >= 1, got {args.limit}.", file=sys.stderr)
        return 2
    defaults = PROVIDER_DEFAULTS[args.provider]
    base_url = args.base_url or defaults["base_url"]
    try:
        _validate_http_url(base_url)
    except ValueError as exc:
        print(f"Error: invalid --base-url: {exc}", file=sys.stderr)
        return 2
    model = args.model or defaults["model"]
    key_env = args.api_key_env or defaults["api_key_env"]
    api_key = os.environ.get(key_env, "")

    try:
        tasks = _load_ab_prompts(args.prompts, args.limit)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print(f"Error: cannot load prompts file: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        return _run_dry_run_preview(tasks, args.provider, model, base_url, key_env, api_key)

    if args.provider != "openai_compatible" and not api_key:
        print(
            f"Error: environment variable {key_env} is not set. "
            f"Export {key_env} first, or pass --dry-run to preview without calling an API.",
            file=sys.stderr,
        )
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    existing_by_id: Dict[str, Dict[str, object]] = {}
    ckpt_path = out_dir / "ab_live_results.json"
    if getattr(args, "resume", False) and ckpt_path.is_file():
        try:
            existing_by_id = _load_resume_checkpoint(ckpt_path)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            print(f"Error: cannot resume from corrupted checkpoint {ckpt_path}: {exc}", file=sys.stderr)
            return 2

    records: List[Dict[str, object]] = []
    blind_key: Dict[str, Dict[str, str]] = {}
    quiz_lines: List[str] = [
        f"# Skills vs 无 Skills 真人盲评问卷（{model} · N={len(tasks)}）",
        "",
        "> 评审说明：每题的「版本 A」与「版本 B」已随机打乱，不含任何来源标签。请综合真实感、具象动作、节奏自然度与可读性，在每题末尾填入 `A`、`B` 或 `TIE`，完成后运行：",
        f"> `python3 -B ab_eval.py --score-blind --quiz {out_dir / 'blind_review_quiz.md'} --key {out_dir / 'blind_review_key.json'}`",
        "",
    ]

    for idx, t in enumerate(tasks, start=1):
        try:
            rec, key_entry, quiz_block = _run_single_ab_task(t, existing_by_id, args, base_url, api_key, model, rng)
        except (urllib.error.URLError, RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
            print(f"Error on task {t['id']}: {exc}", file=sys.stderr)
            return 1
        records.append(rec)
        blind_key[t["id"]] = key_entry
        quiz_lines.extend(quiz_block)
        no_sc = rec["without_skills"]["metrics"]["reference_score"]
        with_sc = rec["with_skills"]["metrics"]["reference_score"]
        print(f"[{idx}/{len(tasks)}] {t['id']} ({t['target_skill']}): no_skills={no_sc} vs with_skills={with_sc}", file=sys.stderr)

    summary_md = _build_ab_summary_and_write(records, blind_key, quiz_lines, out_dir, args, model)
    print(summary_md)
    return 0

def _binomial_two_sided_pvalue(k: int, n: int) -> float:
    if n <= 0:
        return 1.0
    lo = min(k, n - k)
    tail = sum(math.comb(n, i) for i in range(0, lo + 1)) / (2 ** n)
    return min(1.0, round(2.0 * tail, 6))


def score_blind_quiz(quiz_path: Path, key_path: Path) -> Dict[str, object]:
    quiz_text = sepia_lint.read_text(str(quiz_path))
    with open(key_path, encoding="utf-8") as f:
        key_doc = json.load(f)
    if not isinstance(key_doc, dict) or not isinstance(key_doc.get("key"), dict):
        raise ValueError("blind key JSON must be an object with a 'key' mapping")
    key_map: Dict[str, Dict[str, str]] = key_doc["key"]

    verdicts: Dict[str, str] = {}
    for m in re.finditer(r"VERDICT\[(Q\d+)\]\s*:\s*([A-Za-z]+)", quiz_text):
        verdicts[m.group(1)] = m.group(2).upper()

    skills_wins = 0
    no_skills_wins = 0
    ties = 0
    pending = 0
    per_item = []

    for qid, meta in sorted(key_map.items()):
        if not isinstance(meta, dict):
            raise ValueError(f"invalid blind key entry for {qid!r}")
        v = verdicts.get(qid, "PENDING")
        if v in ("A", "B"):
            winner = meta[v]
            if winner == "with_skills":
                skills_wins += 1
            elif winner == "without_skills":
                no_skills_wins += 1
            else:
                raise ValueError(f"invalid winner value {winner!r} for {qid!r}")
        elif v == "TIE":
            winner = "tie"
            ties += 1
        else:
            winner = "pending"
            pending += 1
        per_item.append({"id": qid, "target_skill": meta["target_skill"], "choice": v, "winner": winner})

    total = len(key_map)
    decided = skills_wins + no_skills_wins
    p_val = _binomial_two_sided_pvalue(skills_wins, decided)
    return {
        "version": VERSION,
        "provider": key_doc.get("provider", "unknown"),
        "model": key_doc.get("model", "unknown"),
        "total": total,
        "rated": total - pending,
        "pending": pending,
        "skills_wins": skills_wins,
        "no_skills_wins": no_skills_wins,
        "ties": ties,
        "win_rate_excluding_ties_pct": round(skills_wins / decided * 100.0, 1) if decided else 0.0,
        "win_rate_overall_pct": round(skills_wins / (total - pending) * 100.0, 1) if (total - pending) else 0.0,
        "two_sided_sign_test_p_value": p_val,
        "per_item": per_item,
    }


def render_blind_score_markdown(res: Dict[str, object]) -> str:
    return "\n".join(
        [
            f"### 真人盲评 A/B 汇总结果（{res['provider']}/{res['model']} · 已评 {res['rated']}/{res['total']}）",
            "",
            "| 指标 | 数值 |",
            "| --- | ---: |",
            f"| 装 Skills 胜 | {res['skills_wins']} |",
            f"| 无 Skills 裸改胜 | {res['no_skills_wins']} |",
            f"| 平局 (TIE) | {res['ties']} |",
            f"| 未评 (PENDING) | {res['pending']} |",
            f"| 胜率（去平局） | {res['win_rate_excluding_ties_pct']:.1f}% |",
            f"| 胜率（含平局） | {res['win_rate_overall_pct']:.1f}% |",
            f"| 双侧符号检验 p-value | {res['two_sided_sign_test_p_value']:.4f} |",
        ]
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ab_eval.py", description=f"Skills vs No-Skills A/B evaluation tool ({VERSION}).")
    p.add_argument("--raw", default=str(ROOT / "examples" / "ab_eval" / "00_raw_ai.txt"))
    p.add_argument("--no-skills", default=str(ROOT / "examples" / "ab_eval" / "01_no_skills_rewrite.txt"))
    p.add_argument("--with-skills", default=str(ROOT / "examples" / "ab_eval" / "02_with_skills_camus.txt"))
    p.add_argument("--pair", choices=["camus_vs_chekhov", "shen_vs_wang"], default="camus_vs_chekhov")
    p.add_argument("--json", action="store_true", help="Output JSON.")

    # Live batch A/B runner options
    p.add_argument("--live", action="store_true", help="Run batch A/B evaluation against a live LLM API.")
    p.add_argument("--dry-run", action="store_true", help="Preview live batch tasks & prompt sizes without API calls.")
    p.add_argument("--provider", choices=sorted(PROVIDER_DEFAULTS.keys()), default="deepseek")
    p.add_argument("--model", default="", help="Override default model name for the selected provider.")
    p.add_argument("--base-url", default="", help="Override API endpoint URL (useful for proxies or local Ollama).")
    p.add_argument("--api-key-env", default="", help="Override environment variable name holding the API key.")
    p.add_argument("--prompts", default=str(DEFAULT_PROMPTS_FILE), help="Path to prompts JSON pack (default: 20 tasks).")
    p.add_argument("--limit", type=int, default=20, help="Number of tasks to run (default: 20).")
    p.add_argument("--seed", type=int, default=42, help="Random seed for Option A/B blind shuffling.")
    p.add_argument("--temperature", type=float, default=0.7, help="Sampling temperature for both arms.")
    p.add_argument("--out-dir", default=str(ROOT / "ab_live_output"), help="Output directory for live batch results & blind quiz.")
    p.add_argument("--resume", action="store_true", help="Reuse already-completed task IDs from out-dir/ab_live_results.json.")

    # Blind review scorer options
    p.add_argument("--score-blind", action="store_true", help="Score a completed blind_review_quiz.md using its key JSON.")
    p.add_argument("--quiz", default="", help="Path to filled blind_review_quiz.md.")
    p.add_argument("--key", default="", help="Path to blind_review_key.json.")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.score_blind:
        if not args.quiz or not args.key:
            print("Error: --score-blind requires both --quiz and --key.", file=sys.stderr)
            return 2
        try:
            res = score_blind_quiz(Path(args.quiz), Path(args.key))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError) as exc:
            print(f"Error: cannot score blind review files: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else render_blind_score_markdown(res))
        return 0

    if args.live or args.dry_run:
        return run_live_batch(args)

    try:
        report = evaluate_triplet(Path(args.raw), Path(args.no_skills), Path(args.with_skills), pair=args.pair)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Error: cannot read A/B sample file: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
