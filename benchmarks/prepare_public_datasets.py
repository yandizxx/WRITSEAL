#!/usr/bin/env python3
"""WRITSEAL v2.22.0 Public Corpus Downloader & Converter (Pure Python Stdlib).

Downloads and stages the three open-licensed external corpora used for Layer 1.5 v3.3
pure same-domain paired training and zero-touch external OOD evaluation:
  1. WUJUNCHAO/DetectRL-X (MIT License, ACL 2026) -> `detectrl_x_zh_paired.jsonl`
     https://huggingface.co/datasets/WUJUNCHAO/DetectRL-X
  2. AnxForever/chinese-ai-detection-dataset (MIT License) -> `test.csv` (external OOD test)
     https://huggingface.co/datasets/AnxForever/chinese-ai-detection-dataset
  3. wdndev/webnovel-chinese (Apache-2.0 License) -> `webnovel_example.jsonl` (external OOD human test)
     https://huggingface.co/datasets/wdndev/webnovel-chinese

Safety guards:
  - Rejects `--out-dir` inside the git repository to prevent accidental corpus commits.
  - Uses atomic `.tmp` -> `.replace()` writes and propagates download failures via exit code 1.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
DETECTRL_X_DOMAINS: Tuple[str, ...] = ("Novel", "News", "Academic", "SEO", "Webtext", "Wiki")
DETECTRL_X_SPLITS: Tuple[str, ...] = ("train", "test")

HF_BASE = "https://huggingface.co/datasets"
STATIC_FILES: Dict[str, str] = {
    "test.csv": f"{HF_BASE}/AnxForever/chinese-ai-detection-dataset/resolve/main/test.csv",
    "webnovel_example.jsonl": f"{HF_BASE}/wdndev/webnovel-chinese/resolve/main/webnovel_example.jsonl",
}


def _atomic_download(url: str, dst: Path, timeout: int = 60) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "WRITSEAL-Dataset-Preparer/2.22.0"})
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as fh:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            fh.write(chunk)
    tmp.replace(dst)


def convert_detectrlx_files(raw_dir: Path, out_jsonl: Path) -> Dict[str, int]:
    """Convert downloaded DetectRL-X Chinese domain JSON files into normalized paired JSONL."""
    written = 0
    skipped = 0
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_jsonl.with_suffix(".jsonl.tmp")
    with tmp_out.open("w", encoding="utf-8") as out_fh:
        for dom in DETECTRL_X_DOMAINS:
            for split in DETECTRL_X_SPLITS:
                src = raw_dir / f"zh_{dom}_{split}.json"
                if not src.is_file():
                    continue
                payload = json.loads(src.read_text(encoding="utf-8"))
                rows: List[Dict[str, str]] = payload if isinstance(payload, list) else payload.get("data", [])
                for item in rows:
                    ht = (item.get("human_written_text") or item.get("human_text") or "").strip()
                    at = (item.get("llm_generated_text") or item.get("ai_text") or "").strip()
                    if not ht or not at:
                        skipped += 1
                        continue
                    rec = {
                        "human_written_text": ht,
                        "llm_generated_text": at,
                        "domain": dom,
                        "model": str(item.get("model") or item.get("llm_model") or "unknown").strip(),
                        "split": split,
                    }
                    out_fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    written += 1
    tmp_out.replace(out_jsonl)
    return {"written_pairs": written, "skipped_rows": skipped}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Download & prepare open-licensed public corpora for WRITSEAL.")
    ap.add_argument("--out-dir", required=True, help="External directory (outside git repo) to store corpora.")
    ap.add_argument("--skip-download", action="store_true", help="Only print dataset URLs and expected layout.")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    if out_dir.is_relative_to(REPO_ROOT.resolve()):
        print(f"[ERROR] --out-dir must be outside the WRITSEAL git repository: {out_dir}", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "out_dir": str(out_dir),
        "datasets": [
            {"name": "WUJUNCHAO/DetectRL-X", "license": "MIT", "url": f"{HF_BASE}/WUJUNCHAO/DetectRL-X",
             "expected_output": str(out_dir / "detectrl_x_zh_paired.jsonl"), "domains": list(DETECTRL_X_DOMAINS)},
            {"name": "AnxForever/chinese-ai-detection-dataset", "license": "MIT",
             "url": f"{HF_BASE}/AnxForever/chinese-ai-detection-dataset", "expected_output": str(out_dir / "test.csv")},
            {"name": "wdndev/webnovel-chinese", "license": "Apache-2.0",
             "url": f"{HF_BASE}/wdndev/webnovel-chinese", "expected_output": str(out_dir / "webnovel_example.jsonl")},
        ],
    }
    if args.skip_download:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    downloaded: List[str] = []
    failed: List[str] = []
    for fname, url in STATIC_FILES.items():
        dst = out_dir / fname
        if not dst.is_file():
            try:
                _atomic_download(url, dst)
                downloaded.append(fname)
            except Exception as exc:  # noqa: BLE001
                failed.append(f"{fname}: {exc}")

    raw_dir = out_dir / "detectrl_x_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for dom in DETECTRL_X_DOMAINS:
        for split in DETECTRL_X_SPLITS:
            dst = raw_dir / f"zh_{dom}_{split}.json"
            if dst.is_file():
                continue
            url = f"{HF_BASE}/WUJUNCHAO/DetectRL-X/resolve/main/Chinese/{dom}/{split}.json"
            try:
                _atomic_download(url, dst)
                downloaded.append(dst.name)
            except Exception as exc:  # noqa: BLE001
                failed.append(f"{dst.name}: {exc}")

    conv = convert_detectrlx_files(raw_dir, out_dir / "detectrl_x_zh_paired.jsonl")
    print(json.dumps({"downloaded": downloaded, "failed": failed, "detectrl_x_conversion": conv}, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
