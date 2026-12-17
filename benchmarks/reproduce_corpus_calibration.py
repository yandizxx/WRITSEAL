#!/usr/bin/env python3
"""Reproducible public-domain corpus calibration verifier & runner for WRITSEAL.

Provides external reviewers with two deterministic verification modes:
  1. `--verify-manifest`: Validates `benchmarks/corpus_calibration_manifest.json`
     integrity (chapter/char sums, rule config SHA-256, work metadata) and runs
     a live smoke audit on the repository's bundled `corpus/` samples.
  2. `--corpus-dir <dir>`: Executes the exact same multi-work core-lint and
     narrative-state (`deceased_character_active`) audit over a local directory
     containing `<work_id>/*.txt` chapter files and compares against the manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_fixed import chapter_discovery, config_loader, narrative_state, semantic_memory, sepia_lint  # noqa: E402

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
DEFAULT_MANIFEST = Path(__file__).resolve().parent / "corpus_calibration_manifest.json"
DEFAULT_LINT_CONFIG = ROOT / "ai_fixed" / "data" / "lint_config.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def hash_chapter_dir(work_dir: Path) -> Dict[str, Any]:
    """Compute deterministic SHA-256, chapter count, and CJK char count for a work directory."""
    files = sorted(work_dir.glob("*.txt"), key=chapter_discovery.natural_path_key)
    h = hashlib.sha256()
    cjk_chars = 0
    for f in files:
        raw = f.read_bytes().replace(b"\r\n", b"\n")
        h.update(f.name.encode("utf-8"))
        h.update(b"\0")
        h.update(raw)
        cjk_chars += len(CJK_RE.findall(raw.decode("utf-8", errors="ignore")))
    return {
        "chapters": len(files),
        "cjk_chars": cjk_chars,
        "chapters_sha256": h.hexdigest(),
    }


def _is_review_recommended(score_payload: Dict[str, Any]) -> bool:
    meter = score_payload.get("meter") or {}
    return str(meter.get("state", "")) == "review_recommended"


def audit_work_dir(work_dir: Path) -> Dict[str, Any]:
    """Run core sepia_lint + narrative_state audit on all sorted chapter files of one work."""
    files = sorted(work_dir.glob("*.txt"), key=chapter_discovery.natural_path_key)
    chapters_data: List[Tuple[str, str]] = []
    cjk_chars = 0
    review_rec = 0
    raw_hits = 0

    for f in files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        chapters_data.append((f.name, text))
        cjk_chars += len(CJK_RE.findall(text))
        sc = sepia_lint.compute_score(text)
        raw_hits += int(sc.get("total_hits", 0))
        if _is_review_recommended(sc):
            review_rec += 1

    sem = semantic_memory.build_semantic_memory(str(work_dir))
    state_res = narrative_state.build_narrative_state(chapters_data, sem)
    advisories = state_res.get("advisories") or []
    deceased_active = sum(1 for a in advisories if a.get("type") == "deceased_character_active")
    return {
        "chapters": len(files),
        "cjk_chars": cjk_chars,
        "review_recommended": review_rec,
        "raw_hits": raw_hits,
        "deceased_character_active": deceased_active,
        "total_state_advisories": len(advisories),
    }


def verify_manifest(manifest_path: Path) -> Dict[str, Any]:
    """Verify manifest integrity, config hash parity, and bundled corpus/ smoke test."""
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    works = data.get("works") or []
    errors: List[str] = []

    if len(works) == 0:
        errors.append("manifest has 0 works")

    sum_chapters = sum(int(w.get("chapters", 0)) for w in works)
    sum_cjk = sum(int(w.get("cjk_chars", 0)) for w in works)
    totals = data.get("totals") or {}
    if sum_chapters != int(totals.get("chapters", -1)):
        errors.append(f"chapters sum mismatch: {sum_chapters} != {totals.get('chapters')}")
    if sum_cjk != int(totals.get("cjk_chars", -1)):
        errors.append(f"cjk_chars sum mismatch: {sum_cjk} != {totals.get('cjk_chars')}")
    if len(works) != int(totals.get("works", -1)):
        errors.append(f"works count mismatch: {len(works)} != {totals.get('works')}")
    live_ver = config_loader.get_package_version()
    if data.get("engine_version") != live_ver:
        errors.append(f"engine_version drift: manifest={data.get('engine_version')} live={live_ver}")

    cls_sum = data.get("core_lint_summary") or {}
    sum_hits = sum(int(w.get("core_lint_raw_hits", 0)) for w in works)
    sum_rec = sum(int(w.get("core_lint_review_recommended", 0)) for w in works)
    if sum_hits != int(cls_sum.get("raw_hits", -1)):
        errors.append(f"raw_hits sum mismatch: {sum_hits} != {cls_sum.get('raw_hits')}")
    if sum_rec != int(cls_sum.get("review_recommended_chapters", -1)):
        errors.append(f"review_recommended sum mismatch: {sum_rec} != {cls_sum.get('review_recommended_chapters')}")

    genre_dec: Dict[str, int] = {}
    for w in works:
        g = str(w.get("genre", ""))
        genre_dec[g] = genre_dec.get(g, 0) + int(w.get("deceased_character_active_after", 0))
    manifest_genre = (data.get("calibration_delta") or {}).get("after_by_genre") or {}
    if manifest_genre != genre_dec:
        errors.append(f"after_by_genre mismatch: manifest={manifest_genre} computed={genre_dec}")

    live_cfg_sha = sha256_file(DEFAULT_LINT_CONFIG)
    if data.get("lint_config_sha256") != live_cfg_sha:
        errors.append(f"lint_config_sha256 drift: manifest={data.get('lint_config_sha256')} live={live_cfg_sha}")

    for w in works:
        for req in ("work_id", "title", "author", "genre", "source_url", "license", "chapters_sha256"):
            if not str(w.get(req, "")).strip():
                errors.append(f"work {w.get('work_id')} missing field: {req}")

    bundled_dir = ROOT / "corpus"
    bundled_files = sorted(bundled_dir.rglob("*.txt")) if bundled_dir.is_dir() else []
    if not bundled_files:
        errors.append("bundled corpus/ directory has 0 .txt files")
    bundled_fp = 0
    for bf in bundled_files:
        sc = sepia_lint.compute_score(bf.read_text(encoding="utf-8", errors="ignore"))
        if _is_review_recommended(sc):
            bundled_fp += 1
    if bundled_fp > 0:
        errors.append(f"bundled corpus/ smoke check had {bundled_fp} review_recommended hits")

    return {
        "mode": "verify_manifest",
        "ok": len(errors) == 0,
        "manifest": str(manifest_path),
        "works_count": len(works),
        "chapters": sum_chapters,
        "cjk_chars": sum_cjk,
        "bundled_corpus_files": len(bundled_files),
        "bundled_corpus_fp": bundled_fp,
        "lint_config_sha256": live_cfg_sha,
        "errors": errors,
    }


def run_corpus_reproduction(corpus_dir: Path, manifest_path: Path) -> Dict[str, Any]:
    """Re-run full multi-work calibration on a local chapters directory and compare with manifest."""
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    works = data.get("works") or []
    t0 = time.perf_counter()
    per_work: List[Dict[str, Any]] = []
    mismatches: List[str] = []

    tot_ch = 0
    tot_cjk = 0
    tot_rec = 0
    tot_hits = 0
    tot_dec = 0

    for w in works:
        wid = str(w["work_id"])
        wdir = corpus_dir / wid
        if not wdir.is_dir():
            mismatches.append(f"missing_work_dir:{wid}")
            continue
        hinfo = hash_chapter_dir(wdir)
        ainfo = audit_work_dir(wdir)
        tot_ch += ainfo["chapters"]
        tot_cjk += ainfo["cjk_chars"]
        tot_rec += ainfo["review_recommended"]
        tot_hits += ainfo["raw_hits"]
        tot_dec += ainfo["deceased_character_active"]

        if hinfo["chapters_sha256"] != w.get("chapters_sha256"):
            mismatches.append(f"sha256_mismatch:{wid}")
        if ainfo["deceased_character_active"] != int(w.get("deceased_character_active_after", -1)):
            mismatches.append(
                f"deceased_mismatch:{wid}({ainfo['deceased_character_active']}!={w.get('deceased_character_active_after')})"
            )
        if ainfo["raw_hits"] != int(w.get("core_lint_raw_hits", -1)):
            mismatches.append(f"raw_hits_mismatch:{wid}({ainfo['raw_hits']}!={w.get('core_lint_raw_hits')})")
        if ainfo["review_recommended"] != int(w.get("core_lint_review_recommended", -1)):
            mismatches.append(
                f"review_rec_mismatch:{wid}({ainfo['review_recommended']}!={w.get('core_lint_review_recommended')})"
            )
        per_work.append({"work_id": wid, "genre": w["genre"], **hinfo, **ainfo})

    elapsed = max(time.perf_counter() - t0, 1e-6)
    return {
        "mode": "corpus_reproduction",
        "ok": len(mismatches) == 0 and len(per_work) == len(works),
        "works_audited": len(per_work),
        "chapters": tot_ch,
        "cjk_chars": tot_cjk,
        "review_recommended": tot_rec,
        "raw_hits": tot_hits,
        "hits_per_10k_chars": round(tot_hits * 10000.0 / max(tot_cjk, 1), 3),
        "deceased_character_active": tot_dec,
        "elapsed_sec": round(elapsed, 3),
        "throughput_chars_per_sec": int(round(tot_cjk / elapsed)),
        "mismatches": mismatches,
        "works": per_work,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="WRITSEAL reproducible public-domain corpus calibration verifier.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Path to corpus calibration manifest JSON.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify-manifest", action="store_true", help="Verify manifest integrity and bundled corpus smoke test.")
    group.add_argument("--corpus-dir", type=Path, help="Run full calibration against local <work_id>/*.txt chapters dir.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    args = parser.parse_args(argv)

    res = (
        verify_manifest(args.manifest)
        if args.verify_manifest
        else run_corpus_reproduction(args.corpus_dir, args.manifest)
    )
    if args.as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        status = "OK" if res["ok"] else "FAIL"
        print(
            f"CORPUS CALIBRATION [{res['mode']}] {status} | "
            f"chapters={res['chapters']} cjk_chars={res['cjk_chars']}"
        )
        if res["mode"] == "corpus_reproduction":
            print(
                f"  review_recommended={res['review_recommended']} raw_hits={res['raw_hits']} "
                f"({res['hits_per_10k_chars']}/10k) deceased_character_active={res['deceased_character_active']} "
                f"throughput={res['throughput_chars_per_sec']} chars/s"
            )
            if res["mismatches"]:
                print("  mismatches:", ", ".join(res["mismatches"]), file=sys.stderr)
        elif res["errors"]:
            print("  errors:", "; ".join(res["errors"]), file=sys.stderr)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
