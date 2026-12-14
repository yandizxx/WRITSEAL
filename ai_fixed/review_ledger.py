#!/usr/bin/env python3
"""Reproducible Review Manifest & Human Arbitration Loop for WRITSEAL (v2.4.1).

Pure Python >= 3.10 standard library, offline-first, zero external dependencies.
Provides:
  1. Deterministic reproducible review manifests (`source_sha256`, `prompt_sha256`,
     `manifest_id`, provider statuses, and stable per-issue `issue_id` hashes).
  2. Persistent human arbitration ledger (`accept` | `dismiss` | `intentional`) with
     atomic writes, symlink defense, and non-destructive exemption replay.
  3. Live calibration statistics (`accepted`, `dismissed`, `intentional`, `precision_estimate`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

if __package__:
    from .chapter_discovery import ensure_no_symlink_in_path
    from .config_loader import get_package_version
else:
    from chapter_discovery import ensure_no_symlink_in_path  # type: ignore
    from config_loader import get_package_version  # type: ignore

APP_VERSION: str = f"v{get_package_version()}"
MANIFEST_SCHEMA_VERSION: str = "1.0"
LEDGER_SCHEMA_VERSION: str = "1.0"
VALID_DECISIONS = frozenset({"accept", "dismiss", "intentional"})


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    ensure_no_symlink_in_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".writseal_ledger_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
        os.replace(tmp_name, path)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def compute_issue_id(category: str, quote: str) -> str:
    """Return a deterministic 12-hex-char fingerprint for a (category, quote) finding."""
    norm_q = re.sub(r"\s+", " ", str(quote)).strip()
    norm = f"{str(category).strip().lower()}||{norm_q}"
    return _sha256_text(norm)[:12]


def _stamp_issues(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    stamped: List[Dict[str, Any]] = []
    for item in items:
        copy = dict(item)
        copy["issue_id"] = compute_issue_id(str(copy.get("category", "")), str(copy.get("quote", "")))
        stamped.append(copy)
    return stamped


def build_review_manifest(
    source_text: str,
    aggregated_report: Dict[str, Any],
    prompt_text: str = "",
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a reproducible review snapshot binding source, prompt, models, and findings."""
    source_sha = _sha256_text(source_text)
    prompt_sha = _sha256_text(prompt_text) if prompt_text else ""
    confirmed = _stamp_issues(list(aggregated_report.get("confirmed_issues") or []))
    potential = _stamp_issues(list(aggregated_report.get("potential_issues") or []))
    disagreements = list(aggregated_report.get("model_disagreements") or [])
    providers = list(aggregated_report.get("provider_statuses") or [])

    verdict_val = str(aggregated_report.get("verdict", "PASS"))
    inconclusive_val = bool(aggregated_report.get("inconclusive", False))
    provider_sig = sorted((str(p.get("model_id", "")), str(p.get("status", ""))) for p in providers if isinstance(p, dict))
    fingerprint_payload = json.dumps(
        {
            "source_sha256": source_sha,
            "prompt_sha256": prompt_sha,
            "verdict": verdict_val,
            "inconclusive": inconclusive_val,
            "providers": provider_sig,
            "confirmed_ids": sorted(x["issue_id"] for x in confirmed),
            "potential_ids": sorted(x["issue_id"] for x in potential),
        },
        sort_keys=True,
    )
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "version": APP_VERSION,
        "manifest_id": _sha256_text(fingerprint_payload)[:16],
        "created_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_sha256": source_sha,
        "prompt_sha256": prompt_sha,
        "verdict": verdict_val,
        "inconclusive": bool(aggregated_report.get("inconclusive", False)),
        "inconclusive_reason": str(aggregated_report.get("inconclusive_reason", "")),
        "provider_statuses": providers,
        "confirmed_issues": confirmed,
        "potential_issues": potential,
        "model_disagreements": disagreements,
        "metadata": dict(metadata or {}),
    }


def save_review_manifest(manifest: Dict[str, Any], out_path: str) -> None:
    _atomic_write_json(Path(out_path), manifest)


def load_review_manifest(path: str) -> Dict[str, Any]:
    target = Path(path)
    ensure_no_symlink_in_path(target)
    if not target.is_file():
        raise FileNotFoundError(f"审校记录文件不存在: {path}")
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "manifest_id" not in data or "source_sha256" not in data:
        raise ValueError("审校记录 JSON 缺少必要字段（manifest_id / source_sha256）")
    return data


def load_arbitration_ledger(ledger_path: str) -> Dict[str, Any]:
    target = Path(ledger_path)
    ensure_no_symlink_in_path(target)
    if not target.is_file():
        return {
            "schema_version": LEDGER_SCHEMA_VERSION,
            "version": APP_VERSION,
            "decisions": {},
        }
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("decisions"), dict):
        raise ValueError("人工仲裁台账 JSON 结构非法（缺少 decisions 对象）")
    return data


def record_arbitration(
    ledger_path: str,
    issue_id: str,
    decision: str,
    quote: str = "",
    category: str = "",
    reason: str = "",
) -> Dict[str, Any]:
    """Record a human arbitration decision (`accept` | `dismiss` | `intentional`) atomically."""
    dec = str(decision).strip().lower()
    if dec not in VALID_DECISIONS:
        raise ValueError(f"非法仲裁决定: {decision!r}（仅允许 accept / dismiss / intentional）")
    iid = str(issue_id).strip().lower()
    if not iid:
        raise ValueError("issue_id 不能为空")

    ledger = load_arbitration_ledger(ledger_path)
    ledger["version"] = APP_VERSION
    ledger["decisions"][iid] = {
        "issue_id": iid,
        "decision": dec,
        "category": str(category).strip(),
        "quote": str(quote).strip(),
        "reason": str(reason).strip(),
        "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _atomic_write_json(Path(ledger_path), ledger)
    return ledger


def compute_calibration_stats(ledger: Dict[str, Any]) -> Dict[str, Any]:
    raw_dec = ledger.get("decisions") if isinstance(ledger, dict) else {}
    decisions = raw_dec if isinstance(raw_dec, dict) else {}
    accepted = sum(1 for d in decisions.values() if isinstance(d, dict) and d.get("decision") == "accept")
    dismissed = sum(1 for d in decisions.values() if isinstance(d, dict) and d.get("decision") == "dismiss")
    intentional = sum(1 for d in decisions.values() if isinstance(d, dict) and d.get("decision") == "intentional")
    total = accepted + dismissed + intentional
    denom = accepted + dismissed
    precision = round(accepted / float(denom), 4) if denom > 0 else None
    return {
        "total_arbitrated": total,
        "accepted": accepted,
        "dismissed": dismissed,
        "intentional": intentional,
        "precision_estimate": precision,
    }


def apply_arbitration_ledger(
    aggregated_report: Dict[str, Any],
    ledger: Dict[str, Any],
) -> Dict[str, Any]:
    """Replay human arbitration decisions onto an aggregated review report without deleting audit trails."""
    decisions = ledger.get("decisions") or {}
    out = dict(aggregated_report)
    exemptions: List[Dict[str, Any]] = []

    def _partition(items: List[Dict[str, Any]], source_bucket: str) -> List[Dict[str, Any]]:
        kept: List[Dict[str, Any]] = []
        for raw in items:
            item = dict(raw)
            raw_iid = str(item.get("issue_id") or "").strip().lower()
            iid = raw_iid or compute_issue_id(str(item.get("category", "")), str(item.get("quote", "")))
            item["issue_id"] = iid
            rec = decisions.get(iid)
            if isinstance(rec, dict) and rec.get("decision") in {"dismiss", "intentional"}:
                exemptions.append({
                    **item,
                    "original_bucket": source_bucket,
                    "arbitration_decision": rec["decision"],
                    "arbitration_reason": rec.get("reason", ""),
                })
                continue
            if isinstance(rec, dict) and rec.get("decision") == "accept":
                item["arbitration_decision"] = "accept"
            kept.append(item)
        return kept

    kept_confirmed = _partition(list(aggregated_report.get("confirmed_issues") or []), "confirmed_issues")
    kept_potential = _partition(list(aggregated_report.get("potential_issues") or []), "potential_issues")
    out["confirmed_issues"] = kept_confirmed
    out["potential_issues"] = kept_potential
    out["arbitrated_exemptions"] = exemptions
    out["exempted_count"] = len(exemptions)
    out["calibration_stats"] = compute_calibration_stats(ledger)

    if out.get("verdict") == "REVISE" and not out.get("inconclusive") and not kept_confirmed and not kept_potential and exemptions:
        out["verdict"] = "PASS"
        out["verdict_adjusted_by_arbitration"] = True
    else:
        out["verdict_adjusted_by_arbitration"] = False
    return out


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=f"WRITSEAL {APP_VERSION} human arbitration ledger CLI")
    parser.add_argument("--version", action="version", version=f"writseal-ledger {APP_VERSION}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_arb = sub.add_parser("arbitrate", help="Record a human arbitration decision")
    p_arb.add_argument("--ledger", required=True)
    p_arb.add_argument("--issue-id", required=True)
    p_arb.add_argument("--decision", required=True, choices=["accept", "dismiss", "intentional"])
    p_arb.add_argument("--category", default="")
    p_arb.add_argument("--quote", default="")
    p_arb.add_argument("--reason", default="")

    p_stats = sub.add_parser("stats", help="Print calibration statistics from an arbitration ledger")
    p_stats.add_argument("--ledger", required=True)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "arbitrate":
            ledger = record_arbitration(
                args.ledger, args.issue_id, args.decision, quote=args.quote, category=args.category, reason=args.reason
            )
            print(json.dumps(compute_calibration_stats(ledger), ensure_ascii=False, indent=2))
            return 0
        ledger = load_arbitration_ledger(args.ledger)
        print(json.dumps(compute_calibration_stats(ledger), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"仲裁台账错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
