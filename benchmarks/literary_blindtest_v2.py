#!/usr/bin/env python3
"""WRITSEAL v2.22.0 Literary Blindtest v2 Protocol (220-Case Scaffold, Dual-Blind & Hardened Seal).

Pure Python >= 3.10 standard library, zero external dependencies.
Implements the complete P2 literary blindtest governance lifecycle:
  - 12 required literary & adversarial categories (target >= 210, current scaffold 220 cases)
  - Canonical classical vs. modern genre & author_id mapping
  - Hardened cryptographic sealing (`seal_sha256` covering `source_ref`, raw `file_sha256`,
    `text_sha256`, `status`, `human_verified`, `final_label`, `populated_cases`,
    `pending_collection_slots`, and `cohens_kappa`)
  - Path-traversal-safe disk verification separating `scaffold_seal_valid` from `ready_for_benchmark_gate`
  - CWE-1236 CSV formula-injection neutralization (including leading whitespace/newline bypasses)
  - Hardened `adjudicate`, atomic `ingest-wave2`, and populated-only `apply-adjudication`
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_fixed.config_loader import get_package_version  # noqa: E402

_ZH_RE = re.compile(r"[\u4e00-\u9fff]")

REQUIRED_12_CATEGORIES: Tuple[Tuple[str, str, int], ...] = (
    ("modern_literature", "现代文学", 20),
    ("webnovel", "网文", 20),
    ("wuxia", "武侠", 15),
    ("scifi", "科幻", 15),
    ("suspense", "悬疑", 15),
    ("historical", "历史", 20),
    ("minimalist_sketch", "极简白描", 15),
    ("psychological", "心理描写", 15),
    ("dialogue_heavy", "对话密集文本", 15),
    ("human_imitation_ai", "人工仿 AI 文风", 15),
    ("ai_human_deep_rewrite", "AI 深度人工改写", 20),
    ("multi_model_ai", "多模型生成文本", 25),
)

# v3.3 pure paired training uses zero public-domain works; keep legacy excluded work guard
TRAIN_EXCLUDED_WORKS: Set[str] = {"penggongan_tanmeng"}

ALLOWED_LABELS: Set[str] = {"human", "ai", "hybrid_rewrite", "unsure"}

_CANONICAL_WORK_META: Dict[str, Tuple[str, str, str]] = {
    "hongloumeng": ("historical", "author_caoxueqin", "hongloumeng"),
    "shuihuzhuan": ("historical", "author_shinaian", "shuihuzhuan"),
    "rulinwaishi": ("historical", "author_wujingzi", "rulinwaishi"),
    "laocanyouji": ("historical", "author_liue", "laocanyouji"),
    "fushengliuji": ("historical", "author_shenfu", "fushengliuji"),
    "xiyouji": ("historical", "author_wuchengen", "xiyouji"),
    "sanguoyanyi": ("historical", "author_luoguanzhong", "sanguoyanyi"),
    "guanchang": ("historical", "author_libaojia", "guanchangxianxingji"),
    "ershinian": ("historical", "author_wujianren", "ershinianmuduzhiguaixianzhuang"),
    "dongzhou": ("historical", "author_fengmenglong", "dongzhoulieguozhi"),
    "suiyantang": ("historical", "author_churen_hu", "suitangyanyi"),
    "niehaihua": ("historical", "author_zengpu", "niehaihua"),
    "sanxiawuyi": ("historical", "author_shiyukun", "sanxiawuyi"),
    "shiwuguan": ("historical", "author_fengmenglong", "shiwuguan"),
    "liaozhai_huapi": ("historical", "author_pusongling", "liaozhaizhiyi_huapi"),
    "fengshen": ("historical", "author_xuzhonglin", "fengshenyanyi"),
    "xingshihengyan": ("historical", "author_fengmenglong", "xingshihengyan"),
    "jingshitongyan": ("historical", "author_fengmenglong", "jingshitongyan"),
    "jinghuayuan": ("historical", "author_liruzhen", "jinghuayuan"),
    "ernvyingxiong": ("historical", "author_wenkang", "ernvyingxiongzhuan"),
    "beiying": ("modern_literature", "author_zhuziqing", "beiying"),
    "hetang_yuese": ("modern_literature", "author_zhuziqing", "hetangyuese"),
    "gudu_qiu": ("modern_literature", "author_yudafu", "gududeqiu"),
    "chenlun": ("modern_literature", "author_yudafu", "chenlun"),
    "chenlun_yudafu": ("modern_literature", "author_yudafu", "chenlun"),
    "guxiang": ("modern_literature", "author_luxun", "guxiang"),
    "shexi": ("modern_literature", "author_luxun", "shexi"),
    "shangshi": ("modern_literature", "author_luxun", "shangshi"),
    "kuangren": ("modern_literature", "author_luxun", "kuangrenriji"),
    "zhufu": ("modern_literature", "author_luxun", "zhufu"),
    "nahan_luxun": ("modern_literature", "author_luxun", "nahan"),
    "panghuang_luxun": ("modern_literature", "author_luxun", "panghuang"),
    "zhaohuaxishi_luxun": ("modern_literature", "author_luxun", "zhaohuaxishi"),
    "yecao_luxun": ("modern_literature", "author_luxun", "yecao"),
    "hulanhe": ("modern_literature", "author_xiaohong", "hulanhezhuan"),
}

_CSV_FORMULA_CHARS = ("=", "+", "-", "@")
_CSV_UNSAFE_FIRST = ("=", "+", "-", "@", "\t", "\r", "\n")


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize CWE-1236 formula injection (including leading whitespace/newline prefixes)."""
    if not isinstance(value, str) or not value:
        return value
    if value[0] in _CSV_UNSAFE_FIRST or value.lstrip(" \t\r\n").startswith(_CSV_FORMULA_CHARS):
        return "'" + value
    return value


def _safe_repo_path(repo_root: Path, rel_ref: str) -> Path:
    """Resolve rel_ref strictly inside repo_root; reject absolute paths and '..' traversal."""
    ref_str = (rel_ref or "").strip()
    if not ref_str:
        raise ValueError("source_ref 不能为空。")
    ref_p = Path(ref_str)
    if ref_p.is_absolute() or ".." in ref_p.parts:
        raise ValueError(f"非法 source_ref 路径（禁止绝对路径或目录穿越）: {ref_str!r}")
    root_res = repo_root.resolve()
    target = (root_res / ref_p).resolve()
    if not target.is_relative_to(root_res):
        raise ValueError(f"source_ref 越界逃逸仓库根目录: {ref_str!r}")
    return target


def norm_cjk_sha256(text: str) -> str:
    return hashlib.sha256("".join(_ZH_RE.findall(text or "")).encode("utf-8")).hexdigest()


def raw_text_sha256(text: str) -> str:
    return hashlib.sha256((text or "").replace("\r\n", "\n").encode("utf-8")).hexdigest()


def cjk_shingles(text: str, k: int = 8, stride: int = 4) -> Set[str]:
    zh = "".join(_ZH_RE.findall(text or ""))
    if len(zh) < k:
        return {zh} if zh else set()
    return {zh[i:i + k] for i in range(0, len(zh) - k + 1, stride)}


def jaccard_sim(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / float(len(a) + len(b) - inter)


def _resolve_canonical_meta(stem: str, default_cat: str) -> Tuple[str, str, str]:
    """Resolve canonical (category, author_id, work_id) from filename stem."""
    if stem in _CANONICAL_WORK_META:
        return _CANONICAL_WORK_META[stem]
    parts = stem.split("_", 1)
    if len(parts) == 2 and parts[1] in _CANONICAL_WORK_META:
        return _CANONICAL_WORK_META[parts[1]]
    return default_cat, f"author_{stem}", stem


def _work_hits_train_excluded(work_id: str, author_id: str = "") -> bool:
    haystack = f"{work_id or ''} {author_id or ''}".lower()
    return any(ex in haystack for ex in TRAIN_EXCLUDED_WORKS)


def detect_near_duplicates(
    records: Sequence[Dict[str, Any]],
    jaccard_threshold: float = 0.25,
) -> List[Dict[str, Any]]:
    """Detect exact SHA-256 and local-overlap shingle near-duplicates across blindtest records."""
    seen_sha: Dict[str, str] = {}
    shingle_list: List[Tuple[str, Set[str]]] = []
    findings: List[Dict[str, Any]] = []

    for rec in records:
        rid = str(rec["case_id"])
        sha = str(rec.get("text_sha256") or norm_cjk_sha256(rec.get("text", "")))
        if sha in seen_sha:
            findings.append({"type": "exact_sha256", "case_a": seen_sha[sha], "case_b": rid, "similarity": 1.0})
            continue
        seen_sha[sha] = rid
        txt = rec.get("text", "")
        if not txt:
            continue
        sh = cjk_shingles(txt, k=8, stride=4)
        for prev_id, prev_sh in shingle_list:
            sim = jaccard_sim(sh, prev_sh)
            if sim >= jaccard_threshold:
                findings.append({"type": "near_duplicate_shingle", "case_a": prev_id, "case_b": rid, "similarity": round(sim, 4)})
                break
        shingle_list.append((rid, sh))
    return findings


def compute_cohens_kappa(labels_a: Sequence[str], labels_b: Sequence[str]) -> Dict[str, Any]:
    """Compute exact unweighted Cohen's Kappa; honestly flag degenerate pe==1.0 (zero variance)."""
    if len(labels_a) != len(labels_b):
        raise ValueError("两位标注员的样本数量不一致。")
    n = len(labels_a)
    if n == 0:
        return {"n": 0, "observed_agreement": 0.0, "expected_agreement": 0.0, "kappa": None, "degenerate_pe_one": False, "disagreements": 0}
    agree = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    po = agree / float(n)
    ca = collections.Counter(labels_a)
    cb = collections.Counter(labels_b)
    cats = set(ca.keys()) | set(cb.keys())
    pe = sum((ca[c] / float(n)) * (cb[c] / float(n)) for c in cats)
    degenerate = abs(1.0 - pe) < 1e-12
    kappa: Optional[float] = None if degenerate else round((po - pe) / (1.0 - pe), 4)
    return {
        "n": n, "observed_agreement": round(po, 4), "expected_agreement": round(pe, 4),
        "kappa": kappa, "degenerate_pe_one": degenerate, "disagreements": n - agree,
    }


def adjudicate_annotations(
    ann_a: Dict[str, str],
    ann_b: Dict[str, str],
    arb_c: Optional[Dict[str, str]] = None,
    valid_case_ids: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Combine dual-blind annotations with populated-case ID checks, double-unsure routing & Kappa."""
    if valid_case_ids is not None:
        unknown_a = sorted(set(ann_a.keys()) - valid_case_ids)
        unknown_b = sorted(set(ann_b.keys()) - valid_case_ids)
        unknown_c = sorted(set((arb_c or {}).keys()) - valid_case_ids)
        if unknown_a or unknown_b or unknown_c:
            raise ValueError(f"存在无效或未填充槽位的 case_id: A={unknown_a[:5]}, B={unknown_b[:5]}, C={unknown_c[:5]}")

    only_a = sorted(set(ann_a.keys()) - set(ann_b.keys()))
    only_b = sorted(set(ann_b.keys()) - set(ann_a.keys()))
    shared_ids = sorted(set(ann_a.keys()) & set(ann_b.keys()))
    kappa_stats = compute_cohens_kappa([ann_a[i] for i in shared_ids], [ann_b[i] for i in shared_ids])
    arb = arb_c or {}
    resolved: Dict[str, str] = {}
    pending_arbitration: List[str] = []
    double_unsure_ids: List[str] = []

    for cid in shared_ids:
        la, lb = ann_a[cid], ann_b[cid]
        if la == lb and la != "unsure":
            resolved[cid] = la
        elif cid in arb and arb[cid] != "unsure":
            resolved[cid] = arb[cid]
        else:
            if la == "unsure" and lb == "unsure":
                double_unsure_ids.append(cid)
            pending_arbitration.append(cid)

    kv = kappa_stats["kappa"]
    gate_ok = (
        len(resolved) >= 200 and kv is not None and kv >= 0.80
        and len(pending_arbitration) == 0 and len(only_a) == 0 and len(only_b) == 0
    )
    return {
        "shared_cases": len(shared_ids),
        "only_in_annotator_a": only_a,
        "only_in_annotator_b": only_b,
        "double_unsure_routed_to_arbitration": double_unsure_ids,
        "cohens_kappa": kappa_stats,
        "resolved_count": len(resolved),
        "pending_arbitration_count": len(pending_arbitration),
        "pending_arbitration_ids": pending_arbitration,
        "gate_passed": gate_ok,
        "resolved_labels": resolved,
    }


def compute_seal_sha256(
    cases: Sequence[Dict[str, Any]],
    human_verified: int = 0,
    cohens_kappa: Any = None,
    populated_cases: Optional[int] = None,
    pending_collection_slots: Optional[int] = None,
) -> str:
    """Seal all case metadata, source_ref, raw file_sha256, cjk text_sha256, status, labels & counts."""
    pop_n = populated_cases if populated_cases is not None else sum(1 for c in cases if c.get("source_ref"))
    pend_n = pending_collection_slots if pending_collection_slots is not None else sum(
        1 for c in cases if c.get("status") == "awaiting_external_collection"
    )
    payload = json.dumps(
        {
            "populated_cases": pop_n,
            "pending_collection_slots": pend_n,
            "human_verified": human_verified,
            "cohens_kappa": cohens_kappa,
            "cases": [
                (
                    c["case_id"], c["category"], c["author_id"], c["work_id"],
                    c.get("source_ref"), c.get("file_sha256"), c["text_sha256"],
                    c.get("status"), bool(c.get("human_verified", False)), c.get("final_label"),
                )
                for c in cases
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_manifest_seal(manifest: Dict[str, Any], repo_root: Path = REPO_ROOT) -> Dict[str, Any]:
    """Verify cryptographic seal, recompute all counts from cases, and verify raw+CJK disk hashes."""
    cases = manifest.get("cases") or []
    live_pop = sum(1 for c in cases if c.get("source_ref"))
    live_pend = sum(1 for c in cases if c.get("status") == "awaiting_external_collection")
    live_hv = sum(1 for c in cases if c.get("human_verified") is True and c.get("source_ref"))
    live_seal = compute_seal_sha256(
        cases, human_verified=live_hv, cohens_kappa=manifest.get("cohens_kappa"),
        populated_cases=live_pop, pending_collection_slots=live_pend,
    )
    seal_match = (
        live_seal == manifest.get("seal_sha256")
        and live_pop == manifest.get("populated_cases")
        and live_pend == manifest.get("pending_collection_slots")
        and live_hv == manifest.get("human_verified")
    )
    disk_checked = 0
    disk_mismatches: List[str] = []
    train_overlaps = [
        c["case_id"] for c in cases
        if _work_hits_train_excluded(str(c.get("work_id") or ""), str(c.get("author_id") or ""))
    ]

    for c in cases:
        status = c.get("status")
        src_ref = c.get("source_ref")
        if status != "awaiting_external_collection" and not src_ref:
            disk_mismatches.append(f"missing_source_ref:{c['case_id']}")
            continue
        if src_ref:
            try:
                fp = _safe_repo_path(repo_root, str(src_ref))
            except ValueError:
                disk_mismatches.append(f"unsafe_path:{c['case_id']}")
                continue
            if not fp.is_file():
                disk_mismatches.append(f"missing:{c['case_id']}:{src_ref}")
                continue
            disk_checked += 1
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            if norm_cjk_sha256(txt) != c.get("text_sha256") or raw_text_sha256(txt) != c.get("file_sha256"):
                disk_mismatches.append(f"hash_mismatch:{c['case_id']}")

    scaffold_valid = (
        seal_match and len(cases) >= 200 and len(manifest.get("category_coverage") or {}) == 12
        and len(train_overlaps) == 0 and len(disk_mismatches) == 0
    )
    kappa_obj = manifest.get("cohens_kappa")
    kv_raw = kappa_obj.get("kappa") if isinstance(kappa_obj, dict) else kappa_obj
    try:
        kv = float(kv_raw) if kv_raw is not None else None
    except (TypeError, ValueError):
        kv = None
    ready_for_gate = bool(scaffold_valid and live_pend == 0 and live_hv >= 200 and kv is not None and kv >= 0.80)
    return {
        "ok": scaffold_valid,
        "scaffold_seal_valid": scaffold_valid,
        "ready_for_benchmark_gate": ready_for_gate,
        "seal_match": seal_match,
        "disk_files_verified": disk_checked,
        "disk_mismatches": disk_mismatches,
        "train_work_overlaps": train_overlaps,
        "total_cases": len(cases),
        "populated_cases": live_pop,
        "pending_collection_slots": live_pend,
        "human_verified": live_hv,
    }


def build_scaffold_manifest(repo_root: Path = REPO_ROOT) -> Dict[str, Any]:
    """Build the author/work-isolated literary blindtest v2 manifest (220 cases: 110 populated + 110 slots)."""
    cases: List[Dict[str, Any]] = []
    cat_counts: collections.Counter[str] = collections.Counter()

    folder_map = [
        ("blindtest/human", "modern_literature", "sealed_human_literary"),
        ("blindtest/human_chapters_20", "historical", "sealed_human_chapters"),
        ("blindtest/guard_webnovel", "webnovel", "sealed_guard_webnovel"),
        ("blindtest/guard_v800/wuxia", "wuxia", "sealed_guard_wuxia"),
        ("blindtest/guard_v800/hemingway_minimalist", "minimalist_sketch", "sealed_guard_minimalist"),
        ("blindtest/guard_v800/objective_scene", "dialogue_heavy", "sealed_guard_objective"),
        ("blindtest/ai", "multi_model_ai", "sealed_ai_pool"),
    ]
    for rel_dir, default_cat, origin in folder_map:
        d = repo_root / rel_dir
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.txt")):
            txt = p.read_text(encoding="utf-8", errors="ignore")
            cat, author_id, work_id = _resolve_canonical_meta(p.stem, default_cat)
            cases.append({
                "case_id": f"lbv2_{len(cases) + 1:03d}",
                "category": cat, "origin": origin, "source_ref": f"{rel_dir}/{p.name}",
                "author_id": author_id, "work_id": work_id,
                "cjk_chars": len(_ZH_RE.findall(txt)),
                "file_sha256": raw_text_sha256(txt),
                "text_sha256": norm_cjk_sha256(txt),
                "status": "populated_awaiting_dual_blind_annotation",
                "human_verified": False, "final_label": None, "text": txt,
            })
            cat_counts[cat] += 1

    for cat, _, target_n in REQUIRED_12_CATEGORIES:
        while cat_counts[cat] < target_n:
            idx = cat_counts[cat] + 1
            cases.append({
                "case_id": f"lbv2_{len(cases) + 1:03d}",
                "category": cat, "origin": "pending_collection_slot", "source_ref": None,
                "author_id": f"pending_author_{cat}_{idx:02d}", "work_id": f"pending_work_{cat}_{idx:02d}",
                "cjk_chars": 0, "file_sha256": None,
                "text_sha256": hashlib.sha256(f"SLOT:{cat}:{idx:02d}".encode("utf-8")).hexdigest(),
                "status": "awaiting_external_collection",
                "human_verified": False, "final_label": None, "text": "",
            })
            cat_counts[cat] += 1

    near_dups = detect_near_duplicates(cases, jaccard_threshold=0.25)
    manifest_cases = [{k: v for k, v in c.items() if k != "text"} for c in cases]
    populated = sum(1 for c in manifest_cases if c["source_ref"])
    pending = len(manifest_cases) - populated
    train_overlap = [c["case_id"] for c in manifest_cases if _work_hits_train_excluded(c["work_id"], c["author_id"])]

    return {
        "schema_version": "2.2",
        "engine_version": get_package_version(),
        "status": "sealed_scaffold_awaiting_dual_blind_human_annotation",
        "target_cases": sum(q for _, _, q in REQUIRED_12_CATEGORIES),
        "total_cases": len(manifest_cases),
        "populated_cases": populated,
        "pending_collection_slots": pending,
        "human_verified": 0,
        "cohens_kappa": None,
        "arbitration_required_policy": "Any disagreement or double-unsure between Annotator A and B is routed to independent Arbitrator C.",
        "author_work_isolation": {
            "v3_3_training_uses_zero_public_domain_works": True,
            "train_excluded_works_checked": sorted(TRAIN_EXCLUDED_WORKS),
            "train_work_overlap_count": len(train_overlap),
        },
        "deduplication_audit": {
            "exact_sha256_duplicates": sum(1 for f in near_dups if f["type"] == "exact_sha256"),
            "near_duplicate_shingle_pairs": sum(1 for f in near_dups if f["type"] == "near_duplicate_shingle"),
            "findings": near_dups,
        },
        "category_coverage": {
            cat: {
                "label_zh": lbl, "target": tgt, "count": cat_counts[cat],
                "populated": sum(1 for c in manifest_cases if c["category"] == cat and c["source_ref"]),
            }
            for cat, lbl, tgt in REQUIRED_12_CATEGORIES
        },
        "seal_sha256": compute_seal_sha256(
            manifest_cases, human_verified=0, cohens_kappa=None,
            populated_cases=populated, pending_collection_slots=pending,
        ),
        "cases": manifest_cases,
    }


_SOP_TEXT = """# WRITSEAL 文学盲测 v2 双盲标注与第三方仲裁操作手册（Wave 1）

## 1. 严守双盲原则
- 标注员 A 与标注员 B 必须**完全独立**完成各自表格（`annotator_a_sheet.csv` / `annotator_b_sheet.csv`），严禁互相沟通、对答案或反查来源。
- 两份表格已采用不同随机种子独立乱序，且彻底剥离了题材、作者、作品名、模型名与原始路径。
- 严禁使用外部 AI 检测器辅助打标；须依据人类编辑的语言直觉与文学判断独立作答。

## 2. 标签定义（仅填写以下 4 个标准值之一）
- `human`：人类原创文学/叙事文本（含人工刻意模仿 AI 文风的人类写作）。
- `ai`：由大语言模型直接生成的中文文本。
- `hybrid_rewrite`：AI 生成后经人类深度改写，或人机混合特征明显。
- `unsure`：证据确实不足以判断（双方均填 `unsure` 将自动路由至第三方仲裁，不计入已解决样本）。

## 3. 一键计算 Cohen's Kappa、导出分歧表与回写重封
```bash
python3 benchmarks/literary_blindtest_v2.py adjudicate \
  --manifest benchmarks/literary_blindtest_v2_manifest.json \
  --ann-a annotator_a_sheet.csv \
  --ann-b annotator_b_sheet.csv \
  --out-disagreements arbitrator_c_disagreements.csv \
  --out-report adjudication_report.json

python3 benchmarks/literary_blindtest_v2.py apply-adjudication \
  --manifest benchmarks/literary_blindtest_v2_manifest.json \
  --report adjudication_report.json
```
"""


def _write_csv_rows(path: Path, fieldnames: Sequence[str], rows: Sequence[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: sanitize_csv_cell(row.get(k, "")) for k in fieldnames})


def _load_blinded_case_records(
    manifest: Dict[str, Any],
    repo_root: Path,
    include_text: bool,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    populated: List[Dict[str, Any]] = []
    pending: List[Dict[str, Any]] = []
    cat_meta = manifest.get("category_coverage") or {}
    for c in manifest.get("cases") or []:
        if c.get("status") == "populated_awaiting_dual_blind_annotation" and c.get("source_ref"):
            txt = ""
            if include_text:
                fp = _safe_repo_path(repo_root, str(c["source_ref"]))
                if fp.is_file():
                    txt = fp.read_text(encoding="utf-8", errors="ignore").strip()
            populated.append({
                "case_id": c["case_id"], "category_blinded": True,
                "cjk_chars": c["cjk_chars"], "text_sha256": c["text_sha256"],
                "text": txt, "label": "", "confidence": "", "notes": "",
            })
        elif c.get("status") == "awaiting_external_collection":
            cat = str(c.get("category") or "")
            pending.append({
                "case_id": c["case_id"], "category": cat,
                "category_zh": (cat_meta.get(cat) or {}).get("label_zh", cat),
                "status": c.get("status", "awaiting_external_collection"),
                "author_id_placeholder": c.get("author_id", ""),
                "work_id_placeholder": c.get("work_id", ""),
            })
    return populated, pending


def dispatch_dual_blind_packets(
    manifest: Dict[str, Any],
    out_dir: Path,
    repo_root: Path = REPO_ROOT,
    include_text: bool = True,
    seed: int = 42,
) -> Tuple[Path, Path]:
    """Emit independently shuffled Annotator A/B JSONL + sanitized CSV sheets, Arbitrator C template & SOP."""
    out_dir.mkdir(parents=True, exist_ok=True)
    populated, pending = _load_blinded_case_records(manifest, repo_root, include_text)
    csv_fields = ["blind_order", "case_id", "cjk_chars", "text_sha256", "text", "label", "confidence", "notes"]

    paths: List[Path] = []
    for suffix, rng_seed in (("a", seed), ("b", seed + 101)):
        shuffled = [dict(item) for item in populated]
        random.Random(rng_seed).shuffle(shuffled)
        jsonl_p = out_dir / f"annotator_{suffix}_packet.jsonl"
        csv_p = out_dir / f"annotator_{suffix}_sheet.csv"
        j_lines: List[str] = []
        c_rows: List[Dict[str, Any]] = []
        for idx, item in enumerate(shuffled, 1):
            rec = {"blind_order": idx, **item}
            j_lines.append(json.dumps(rec, ensure_ascii=False))
            c_rows.append({k: rec.get(k, "") for k in csv_fields})
        jsonl_p.write_text("\n".join(j_lines) + ("\n" if j_lines else ""), encoding="utf-8")
        _write_csv_rows(csv_p, csv_fields, c_rows)
        paths.append(jsonl_p)

    _write_csv_rows(
        out_dir / "arbitrator_c_template.csv",
        ["case_id", "cjk_chars", "text_sha256", "text", "annotator_a_label", "annotator_a_notes",
         "annotator_b_label", "annotator_b_notes", "final_label", "arbitration_notes"],
        [],
    )
    _write_csv_rows(
        out_dir / f"collection_slots_remaining_{len(pending)}.csv",
        ["case_id", "category", "category_zh", "status", "author_id_placeholder", "work_id_placeholder"],
        pending,
    )
    (out_dir / "BLIND_ANNOTATION_SOP.md").write_text(_SOP_TEXT.strip() + "\n", encoding="utf-8")
    return paths[0], paths[1]


def load_annotation_file(path: Path) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Load Annotator/Arbitrator labels & notes from CSV or JSONL (rejecting duplicates & invalid labels)."""
    labels: Dict[str, str] = {}
    notes: Dict[str, str] = {}
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
    else:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        cid = str(row.get("case_id") or "").strip()
        raw_lbl = str(row.get("final_label") or row.get("label") or "").strip().lower()
        if not cid or not raw_lbl:
            continue
        if cid in labels:
            raise ValueError(f"检测到重复的 case_id={cid!r}，请清理重复行后再提交。")
        if raw_lbl not in ALLOWED_LABELS:
            raise ValueError(f"非法标签 {raw_lbl!r} (case_id={cid})，允许值: {sorted(ALLOWED_LABELS)}")
        labels[cid] = raw_lbl
        notes[cid] = str(row.get("arbitration_notes") or row.get("notes") or "").strip()
    return labels, notes


def export_arbitration_disagreements(
    manifest: Dict[str, Any],
    disagreement_ids: Sequence[str],
    ann_a: Dict[str, str],
    notes_a: Dict[str, str],
    ann_b: Dict[str, str],
    notes_b: Dict[str, str],
    out_csv: Path,
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Export disagreement/double-unsure cases for independent Arbitrator C (CWE-1236 & path-safe)."""
    by_id = {c["case_id"]: c for c in manifest.get("cases") or []}
    rows: List[Dict[str, Any]] = []
    for cid in disagreement_ids:
        c = by_id.get(cid) or {}
        txt = ""
        if c.get("source_ref"):
            fp = _safe_repo_path(repo_root, str(c["source_ref"]))
            if fp.is_file():
                txt = fp.read_text(encoding="utf-8", errors="ignore").strip()
        rows.append({
            "case_id": cid, "cjk_chars": c.get("cjk_chars", 0), "text_sha256": c.get("text_sha256", ""),
            "text": txt, "annotator_a_label": ann_a.get(cid, ""), "annotator_a_notes": notes_a.get(cid, ""),
            "annotator_b_label": ann_b.get(cid, ""), "annotator_b_notes": notes_b.get(cid, ""),
            "final_label": "", "arbitration_notes": "",
        })
    _write_csv_rows(
        out_csv,
        ["case_id", "cjk_chars", "text_sha256", "text", "annotator_a_label", "annotator_a_notes",
         "annotator_b_label", "annotator_b_notes", "final_label", "arbitration_notes"],
        rows,
    )
    return out_csv


def ingest_wave2_cases(manifest: Dict[str, Any], wave2_jsonl: Path, repo_root: Path = REPO_ROOT) -> Dict[str, Any]:
    """Validate all Wave 2 records atomically (path-safe + dedup), fill slots, and re-seal manifest."""
    cases = manifest.get("cases") or []
    by_id = {c["case_id"]: c for c in cases}
    existing_hashes = {c["text_sha256"] for c in cases if c.get("source_ref")}
    staged: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    seen_cids: Set[str] = set()

    for line in wave2_jsonl.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        cid = str(rec.get("case_id") or "").strip()
        if cid not in by_id or cid in seen_cids:
            raise ValueError(f"Wave 2 记录引用了未知或重复的 case_id: {cid!r}")
        seen_cids.add(cid)
        slot = by_id[cid]
        if slot.get("status") != "awaiting_external_collection":
            raise ValueError(f"槽位 {cid} 非待征集状态: {slot.get('status')}")
        author_id = str(rec.get("author_id") or "").strip()
        work_id = str(rec.get("work_id") or "").strip()
        if not author_id or not work_id:
            raise ValueError(f"Wave 2 记录 {cid} 缺少 author_id 或 work_id。")
        if _work_hits_train_excluded(work_id, author_id):
            raise ValueError(f"作品 {work_id} 命中训练排除名单，禁止写入盲测集。")
        src_ref = str(rec.get("source_ref") or "").strip()
        fp = _safe_repo_path(repo_root, src_ref)
        if not fp.is_file():
            raise FileNotFoundError(f"Wave 2 文本文件不存在: {fp}")
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        cjk_n = len(_ZH_RE.findall(txt))
        if cjk_n < 20:
            raise ValueError(f"Wave 2 文本 {cid} 有效中文字数不足 ({cjk_n} < 20)。")
        cjk_sha = norm_cjk_sha256(txt)
        if cjk_sha in existing_hashes:
            raise ValueError(f"Wave 2 文本 {cid} 与现有盲测样本精确重复 (SHA-256 碰撞)。")
        existing_hashes.add(cjk_sha)
        staged.append((slot, {
            "origin": str(rec.get("origin") or "wave2_external_collection"),
            "source_ref": src_ref, "author_id": author_id, "work_id": work_id,
            "cjk_chars": cjk_n, "file_sha256": raw_text_sha256(txt),
            "text_sha256": cjk_sha, "status": "populated_awaiting_dual_blind_annotation",
        }))

    for slot, updates in staged:
        slot.update(updates)
    pop_n = sum(1 for c in cases if c.get("source_ref"))
    pend_n = sum(1 for c in cases if c.get("status") == "awaiting_external_collection")
    manifest["populated_cases"] = pop_n
    manifest["pending_collection_slots"] = pend_n
    for cat, meta in (manifest.get("category_coverage") or {}).items():
        meta["populated"] = sum(1 for c in cases if c.get("category") == cat and c.get("source_ref"))
    manifest["seal_sha256"] = compute_seal_sha256(
        cases, human_verified=int(manifest.get("human_verified") or 0),
        cohens_kappa=manifest.get("cohens_kappa"), populated_cases=pop_n, pending_collection_slots=pend_n,
    )
    return {"filled": len(staged), "populated_cases": pop_n, "pending_collection_slots": pend_n}


def apply_adjudication_to_manifest(manifest: Dict[str, Any], report: Dict[str, Any]) -> Dict[str, Any]:
    """Write resolved labels strictly to populated cases, update human_verified & cohens_kappa, and re-seal."""
    resolved: Dict[str, str] = report.get("resolved_labels") or {}
    cases = manifest.get("cases") or []
    by_id = {c["case_id"]: c for c in cases}
    for cid, lbl in resolved.items():
        if cid not in by_id:
            raise ValueError(f"仲裁报告包含未知 case_id: {cid}")
        slot = by_id[cid]
        if not slot.get("source_ref") or slot.get("status") == "awaiting_external_collection":
            raise ValueError(f"禁止对未填充占位槽位 {cid} 写入人工核验标签。")
        if lbl not in ALLOWED_LABELS or lbl == "unsure":
            raise ValueError(f"无法将无效/未决标签 {lbl!r} 写入已核验清单 (case_id={cid})")

    for cid, lbl in resolved.items():
        by_id[cid]["final_label"] = lbl
        by_id[cid]["human_verified"] = True
        by_id[cid]["status"] = "human_verified_sealed"

    hv = sum(1 for c in cases if c.get("human_verified") is True and c.get("source_ref"))
    pop_n = sum(1 for c in cases if c.get("source_ref"))
    pend_n = sum(1 for c in cases if c.get("status") == "awaiting_external_collection")
    manifest["human_verified"] = hv
    manifest["cohens_kappa"] = report.get("cohens_kappa")
    if report.get("gate_passed") and pend_n == 0 and hv >= 200:
        manifest["status"] = "sealed_human_verified_ready"
    manifest["seal_sha256"] = compute_seal_sha256(
        cases, human_verified=hv, cohens_kappa=manifest["cohens_kappa"],
        populated_cases=pop_n, pending_collection_slots=pend_n,
    )
    return {"updated": len(resolved), "human_verified": hv, "status": manifest["status"], "seal_sha256": manifest["seal_sha256"]}


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="WRITSEAL Literary Blindtest v2 Protocol.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_b = sub.add_parser("build-manifest")
    p_b.add_argument("--out", default=str(REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"))
    p_v = sub.add_parser("verify-seal")
    p_v.add_argument("--manifest", default=str(REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"))
    p_d = sub.add_parser("dispatch-packets")
    p_d.add_argument("--manifest", default=str(REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"))
    p_d.add_argument("--out-dir", required=True)
    p_d.add_argument("--seed", type=int, default=42)
    p_a = sub.add_parser("adjudicate")
    p_a.add_argument("--manifest", default=str(REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"))
    p_a.add_argument("--ann-a", required=True)
    p_a.add_argument("--ann-b", required=True)
    p_a.add_argument("--arb-c", default=None)
    p_a.add_argument("--out-disagreements", default=None)
    p_a.add_argument("--out-report", default=None)
    p_w = sub.add_parser("ingest-wave2")
    p_w.add_argument("--manifest", default=str(REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"))
    p_w.add_argument("--wave2-jsonl", required=True)
    p_ap = sub.add_parser("apply-adjudication")
    p_ap.add_argument("--manifest", default=str(REPO_ROOT / "benchmarks" / "literary_blindtest_v2_manifest.json"))
    p_ap.add_argument("--report", required=True)
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "build-manifest":
        man = build_scaffold_manifest(REPO_ROOT)
        Path(args.out).write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in man.items() if k != "cases"}, ensure_ascii=False, indent=2))
        return 0

    man_path = Path(args.manifest)
    man = json.loads(man_path.read_text(encoding="utf-8"))
    if args.cmd == "dispatch-packets":
        pa, pb = dispatch_dual_blind_packets(man, Path(args.out_dir), repo_root=REPO_ROOT, seed=args.seed)
        print(json.dumps({
            "ok": True, "populated_dispatched": man.get("populated_cases", 0),
            "pending_collection_slots": man.get("pending_collection_slots", 0),
            "annotator_a_packet": str(pa), "annotator_b_packet": str(pb),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "adjudicate":
        la, na = load_annotation_file(Path(args.ann_a))
        lb, nb = load_annotation_file(Path(args.ann_b))
        lc, _ = load_annotation_file(Path(args.arb_c)) if args.arb_c else ({}, {})
        valid_ids = {
            c["case_id"] for c in man.get("cases") or []
            if c.get("source_ref") and c.get("status") != "awaiting_external_collection"
        }
        res = adjudicate_annotations(la, lb, lc if args.arb_c else None, valid_case_ids=valid_ids)
        if args.out_disagreements:
            export_arbitration_disagreements(man, res["pending_arbitration_ids"], la, na, lb, nb, Path(args.out_disagreements), REPO_ROOT)
        if args.out_report:
            Path(args.out_report).write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in res.items() if k != "resolved_labels"}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "ingest-wave2":
        summary = ingest_wave2_cases(man, Path(args.wave2_jsonl), REPO_ROOT)
        man_path.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "apply-adjudication":
        rep = json.loads(Path(args.report).read_text(encoding="utf-8"))
        summary = apply_adjudication_to_manifest(man, rep)
        man_path.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    vres = verify_manifest_seal(man, REPO_ROOT)
    print(json.dumps(vres, ensure_ascii=False, indent=2))
    return 0 if vres["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
