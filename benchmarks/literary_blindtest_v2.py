#!/usr/bin/env python3
"""WRITSEAL v2.19.0 Literary Blindtest v2 Protocol (200+ Cases, Dual-Blind, Adjudication & Cohen's Kappa).

Pure Python >= 3.10 standard library, zero external dependencies.
Implements the complete P2 literary blindtest governance lifecycle:
  - 12 required literary & adversarial categories (>= 200 total cases)
  - Author-level & work-level isolation against training corpora
  - Exact SHA-256 deduplication + 8-char CJK shingle local-overlap near-duplicate detection
  - Cryptographic sealing (`seal_sha256`) to prevent post-hoc blindtest tampering
  - Dual-annotator independent packet dispatch + 3rd-party adjudication + exact Cohen's Kappa
  - Strict anti-fabrication policy: `human_verified` stays 0 until real dual-blind annotations are ingested.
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

TRAIN_EXCLUDED_WORKS: Set[str] = {"penggongan_tanmeng", "suitang_churenhu"}


def norm_cjk_sha256(text: str) -> str:
    return hashlib.sha256("".join(_ZH_RE.findall(text or "")).encode("utf-8")).hexdigest()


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
    """Compute exact unweighted Cohen's Kappa between two independent annotators."""
    if len(labels_a) != len(labels_b):
        raise ValueError("两位标注员的样本数量不一致。")
    n = len(labels_a)
    if n == 0:
        return {"n": 0, "observed_agreement": 0.0, "expected_agreement": 0.0, "kappa": 0.0, "disagreements": 0}
    agree = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    po = agree / float(n)
    ca = collections.Counter(labels_a)
    cb = collections.Counter(labels_b)
    cats = set(ca.keys()) | set(cb.keys())
    pe = sum((ca[c] / float(n)) * (cb[c] / float(n)) for c in cats)
    kappa = 1.0 if abs(1.0 - pe) < 1e-12 else (po - pe) / (1.0 - pe)
    return {
        "n": n,
        "observed_agreement": round(po, 4),
        "expected_agreement": round(pe, 4),
        "kappa": round(kappa, 4),
        "disagreements": n - agree,
    }


def adjudicate_annotations(
    ann_a: Dict[str, str],
    ann_b: Dict[str, str],
    arb_c: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Combine dual-blind annotations with optional 3rd-party adjudication and compute Cohen's Kappa."""
    shared_ids = sorted(set(ann_a.keys()) & set(ann_b.keys()))
    kappa_stats = compute_cohens_kappa([ann_a[i] for i in shared_ids], [ann_b[i] for i in shared_ids])
    arb = arb_c or {}
    resolved: Dict[str, str] = {}
    pending_arbitration: List[str] = []
    for cid in shared_ids:
        if ann_a[cid] == ann_b[cid]:
            resolved[cid] = ann_a[cid]
        elif cid in arb:
            resolved[cid] = arb[cid]
        else:
            pending_arbitration.append(cid)
    return {
        "shared_cases": len(shared_ids),
        "cohens_kappa": kappa_stats,
        "resolved_count": len(resolved),
        "pending_arbitration_count": len(pending_arbitration),
        "pending_arbitration_ids": pending_arbitration,
        "gate_passed": len(resolved) >= 200 and kappa_stats["kappa"] >= 0.80 and len(pending_arbitration) == 0,
        "resolved_labels": resolved,
    }


def compute_seal_sha256(cases: Sequence[Dict[str, Any]]) -> str:
    payload = json.dumps(
        [(c["case_id"], c["category"], c["author_id"], c["work_id"], c["text_sha256"]) for c in cases],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_scaffold_manifest(repo_root: Path = REPO_ROOT) -> Dict[str, Any]:
    """Build a 210-case author/work-isolated literary blindtest v2 manifest from sealed repo assets + slots."""
    cases: List[Dict[str, Any]] = []
    cat_counts: collections.Counter[str] = collections.Counter()

    # Map existing sealed blindtest/ files into their exact literary categories (read-only sealing)
    folder_map = [
        ("blindtest/human", "modern_literature", "sealed_human_literary"),
        ("blindtest/human_chapters_20", "historical", "sealed_human_chapters"),
        ("blindtest/guard_webnovel", "webnovel", "sealed_guard_webnovel"),
        ("blindtest/guard_v800/wuxia", "wuxia", "sealed_guard_wuxia"),
        ("blindtest/guard_v800/hemingway_minimalist", "minimalist_sketch", "sealed_guard_minimalist"),
        ("blindtest/guard_v800/objective_scene", "dialogue_heavy", "sealed_guard_objective"),
        ("blindtest/ai", "multi_model_ai", "sealed_ai_pool"),
    ]
    for rel_dir, cat, origin in folder_map:
        d = repo_root / rel_dir
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.txt")):
            txt = p.read_text(encoding="utf-8", errors="ignore")
            stem = p.stem
            work_id = stem
            author_id = f"author_{stem.split('_')[0]}"
            cases.append({
                "case_id": f"lbv2_{len(cases) + 1:03d}",
                "category": cat,
                "origin": origin,
                "source_ref": f"{rel_dir}/{p.name}",
                "author_id": author_id,
                "work_id": work_id,
                "cjk_chars": len(_ZH_RE.findall(txt)),
                "text_sha256": norm_cjk_sha256(txt),
                "status": "populated_awaiting_dual_blind_annotation",
                "human_verified": False,
                "text": txt,
            })
            cat_counts[cat] += 1

    # Add explicit empty collection slots so all 12 categories meet the >= 210 target quota honestly
    for cat, label_zh, target_n in REQUIRED_12_CATEGORIES:
        while cat_counts[cat] < target_n:
            idx = cat_counts[cat] + 1
            cases.append({
                "case_id": f"lbv2_{len(cases) + 1:03d}",
                "category": cat,
                "origin": "pending_collection_slot",
                "source_ref": None,
                "author_id": f"pending_author_{cat}_{idx:02d}",
                "work_id": f"pending_work_{cat}_{idx:02d}",
                "cjk_chars": 0,
                "text_sha256": hashlib.sha256(f"SLOT:{cat}:{idx:02d}".encode("utf-8")).hexdigest(),
                "status": "awaiting_external_collection",
                "human_verified": False,
                "text": "",
            })
            cat_counts[cat] += 1

    near_dups = detect_near_duplicates(cases, jaccard_threshold=0.25)
    # Strip raw text from persisted manifest (keep metadata + hashes only)
    manifest_cases = [{k: v for k, v in c.items() if k != "text"} for c in cases]
    populated = sum(1 for c in manifest_cases if c["status"] == "populated_awaiting_dual_blind_annotation")
    train_overlap = [c["case_id"] for c in manifest_cases if c["work_id"] in TRAIN_EXCLUDED_WORKS]

    return {
        "schema_version": "2.0",
        "engine_version": "2.19.0",
        "status": "sealed_scaffold_awaiting_dual_blind_human_annotation",
        "target_cases": sum(q for _, _, q in REQUIRED_12_CATEGORIES),
        "total_cases": len(manifest_cases),
        "populated_cases": populated,
        "pending_collection_slots": len(manifest_cases) - populated,
        "human_verified": 0,
        "cohens_kappa": None,
        "arbitration_required_policy": "Any disagreement between Annotator A and Annotator B is routed to independent Arbitrator C.",
        "author_work_isolation": {
            "train_excluded_works_checked": sorted(TRAIN_EXCLUDED_WORKS),
            "train_work_overlap_count": len(train_overlap),
        },
        "deduplication_audit": {
            "exact_sha256_duplicates": sum(1 for f in near_dups if f["type"] == "exact_sha256"),
            "near_duplicate_shingle_pairs": sum(1 for f in near_dups if f["type"] == "near_duplicate_shingle"),
            "findings": near_dups,
        },
        "category_coverage": {cat: {"label_zh": lbl, "target": tgt, "count": cat_counts[cat]} for cat, lbl, tgt in REQUIRED_12_CATEGORIES},
        "seal_sha256": compute_seal_sha256(manifest_cases),
        "cases": manifest_cases,
    }


ALLOWED_LABELS: Set[str] = {"human", "ai", "hybrid_rewrite", "unsure"}

_SOP_TEXT = """# WRITSEAL 文学盲测 v2 双盲标注与第三方仲裁操作手册（Wave 1）

## 1. 严守双盲原则
- 标注员 A 与标注员 B 必须**完全独立**完成各自表格（`annotator_a_sheet.csv` / `annotator_b_sheet.csv`），严禁互相沟通、对答案或反查来源。
- 两份表格已采用不同随机种子独立乱序，且彻底剥离了题材、作者、作品名、模型名与原始路径。
- 严禁使用外部 AI 检测器辅助打标；须依据人类编辑的语言直觉与文学判断独立作答。

## 2. 标签定义（仅填写以下 4 个标准值之一）
- `human`：人类原创文学/叙事文本（含人工刻意模仿 AI 文风的人类写作）。
- `ai`：由大语言模型直接生成的中文文本。
- `hybrid_rewrite`：AI 生成后经人类深度改写，或人机混合特征明显。
- `unsure`：证据确实不足以判断（请尽量控制在 5% 以内）。

## 3. 必填列说明
- `label`：填写 `human` / `ai` / `hybrid_rewrite` / `unsure`（小写英文）。
- `confidence`：填写 `1`（低）/ `2`（中）/ `3`（高）。
- `notes`：简短写明判断依据（如句式节律、意象质感、总结腔、转折套话等）。

## 4. 一键计算 Cohen's Kappa 与导出分歧仲裁表
两位标注员完成后，运行：
```bash
python3 benchmarks/literary_blindtest_v2.py adjudicate \
  --manifest benchmarks/literary_blindtest_v2_manifest.json \
  --ann-a annotator_a_sheet.csv \
  --ann-b annotator_b_sheet.csv \
  --out-disagreements arbitrator_c_disagreements.csv
```
- 若存在分歧，将自动生成的 `arbitrator_c_disagreements.csv` 交由独立第三方仲裁员 C 裁决，再传入 `--arb-c arbitrator_c_disagreements.csv` 完成最终收口。
- 达标门槛：累计已核验 `>= 200` 篇、`Cohen's Kappa >= 0.80`、待仲裁分歧数为 `0`。
"""


def _write_csv_rows(path: Path, fieldnames: Sequence[str], rows: Sequence[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _load_blinded_case_records(
    manifest: Dict[str, Any],
    repo_root: Path,
    include_text: bool,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    populated: List[Dict[str, Any]] = []
    pending: List[Dict[str, Any]] = []
    cat_meta = manifest.get("category_coverage") or {}
    for c in manifest.get("cases") or []:
        if c.get("status") == "populated_awaiting_dual_blind_annotation":
            txt = ""
            if include_text and c.get("source_ref"):
                fp = repo_root / str(c["source_ref"])
                if fp.is_file():
                    txt = fp.read_text(encoding="utf-8", errors="ignore").strip()
            populated.append({
                "case_id": c["case_id"],
                "category_blinded": True,
                "cjk_chars": c["cjk_chars"],
                "text_sha256": c["text_sha256"],
                "text": txt,
                "label": "",
                "confidence": "",
                "notes": "",
            })
        else:
            cat = str(c.get("category") or "")
            pending.append({
                "case_id": c["case_id"],
                "category": cat,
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
    """Emit independently shuffled Annotator A/B JSONL + Excel-ready CSV sheets, Arbitrator C template & SOP."""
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
        out_dir / "collection_slots_remaining_105.csv",
        ["case_id", "category", "category_zh", "status", "author_id_placeholder", "work_id_placeholder"],
        pending,
    )
    (out_dir / "BLIND_ANNOTATION_SOP.md").write_text(_SOP_TEXT.strip() + "\n", encoding="utf-8")
    return paths[0], paths[1]


def load_annotation_file(path: Path) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Load Annotator/Arbitrator labels & notes from CSV or JSONL (strictly validating ALLOWED_LABELS)."""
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
    """Export only disagreement cases (with blinded text & A/B rationales) for independent Arbitrator C."""
    by_id = {c["case_id"]: c for c in manifest.get("cases") or []}
    rows: List[Dict[str, Any]] = []
    for cid in disagreement_ids:
        c = by_id.get(cid) or {}
        txt = ""
        if c.get("source_ref"):
            fp = repo_root / str(c["source_ref"])
            if fp.is_file():
                txt = fp.read_text(encoding="utf-8", errors="ignore").strip()
        rows.append({
            "case_id": cid,
            "cjk_chars": c.get("cjk_chars", 0),
            "text_sha256": c.get("text_sha256", ""),
            "text": txt,
            "annotator_a_label": ann_a.get(cid, ""),
            "annotator_a_notes": notes_a.get(cid, ""),
            "annotator_b_label": ann_b.get(cid, ""),
            "annotator_b_notes": notes_b.get(cid, ""),
            "final_label": "",
            "arbitration_notes": "",
        })
    _write_csv_rows(
        out_csv,
        ["case_id", "cjk_chars", "text_sha256", "text", "annotator_a_label", "annotator_a_notes",
         "annotator_b_label", "annotator_b_notes", "final_label", "arbitration_notes"],
        rows,
    )
    return out_csv


def main(argv: Optional[Sequence[str]] = None) -> int:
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
    args = ap.parse_args(argv)

    if args.cmd == "build-manifest":
        man = build_scaffold_manifest(REPO_ROOT)
        out_p = Path(args.out)
        out_p.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in man.items() if k != "cases"}, ensure_ascii=False, indent=2))
        return 0

    man = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    if args.cmd == "dispatch-packets":
        pa, pb = dispatch_dual_blind_packets(man, Path(args.out_dir), repo_root=REPO_ROOT, seed=args.seed)
        print(json.dumps({
            "ok": True,
            "populated_dispatched": man.get("populated_cases", 0),
            "pending_collection_slots": man.get("pending_collection_slots", 0),
            "annotator_a_packet": str(pa),
            "annotator_b_packet": str(pb),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "adjudicate":
        la, na = load_annotation_file(Path(args.ann_a))
        lb, nb = load_annotation_file(Path(args.ann_b))
        lc, _ = load_annotation_file(Path(args.arb_c)) if args.arb_c else ({}, {})
        res = adjudicate_annotations(la, lb, lc if args.arb_c else None)
        if args.out_disagreements and res["pending_arbitration_ids"]:
            export_arbitration_disagreements(
                man, res["pending_arbitration_ids"], la, na, lb, nb, Path(args.out_disagreements), REPO_ROOT
            )
        if args.out_report:
            Path(args.out_report).write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in res.items() if k != "resolved_labels"}, ensure_ascii=False, indent=2))
        return 0

    live_seal = compute_seal_sha256(man.get("cases") or [])
    ok = (
        live_seal == man.get("seal_sha256")
        and len(man.get("cases") or []) >= 200
        and len(man.get("category_coverage") or {}) == 12
        and (man.get("author_work_isolation") or {}).get("train_work_overlap_count") == 0
    )
    print(json.dumps({"ok": ok, "seal_match": live_seal == man.get("seal_sha256"), "total_cases": len(man.get("cases") or [])}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
