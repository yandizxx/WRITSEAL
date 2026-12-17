#!/usr/bin/env python3
"""Deterministic release-tree hygiene audit and GitHub ZIP consistency verifier."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import stat
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EXCLUDED_DIRS = frozenset({
    ".git",
    "__pycache__",
    "build",
    "dist",
    ".venv",
    "venv",
    ".pytest_cache",
    ".vscode",
    ".idea",
    "artifacts",
})

EXCLUDED_FILE_PATTERNS = (
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*$py.class",
    "*.egg",
    ".installed.cfg",
    ".DS_Store",
    "Thumbs.db",
    "*.swp",
    "*.swo",
    # Note: .env* intentionally NOT excluded here so audit_source_tree catches leaked secrets
    "ab_live_results.json",
    "ab_live_summary.md",
    "blind_review_key.json",
    "blind_review_quiz.md",
)

FORBIDDEN_EXTS = frozenset({".html", ".htm"})
SECRET_FILENAMES = frozenset({".env", "id_rsa", "id_ed25519", "credentials.json"})


def _is_excluded_dir(name: str) -> bool:
    return name in EXCLUDED_DIRS or name.endswith(".egg-info")


def _is_excluded_file(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pat) for pat in EXCLUDED_FILE_PATTERNS)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def collect_release_files(root: Path) -> List[Path]:
    """Return deterministically sorted release files under root matching GitHub source tree."""
    root_resolved = root.resolve()
    files: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = sorted(d for d in dirnames if not _is_excluded_dir(d))
        base = Path(dirpath)
        for fname in sorted(filenames):
            if _is_excluded_file(fname):
                continue
            full = base / fname
            try:
                st = full.lstat()
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            files.append(full)
    files.sort(key=lambda p: p.relative_to(root_resolved).as_posix())
    return files


def compute_tree_manifest(root: Path) -> Tuple[Dict[str, str], str]:
    """Compute {rel_posix_path: sha256} map and overall deterministic manifest SHA-256."""
    root_resolved = root.resolve()
    manifest: Dict[str, str] = {}
    for fpath in collect_release_files(root_resolved):
        rel = fpath.relative_to(root_resolved).as_posix()
        manifest[rel] = _sha256_bytes(fpath.read_bytes())
    digest_lines = "".join(f"{k}\t{manifest[k]}\n" for k in sorted(manifest))
    return manifest, _sha256_bytes(digest_lines.encode("utf-8"))


def audit_source_tree(root: Path) -> Dict[str, Any]:
    """Audit source tree for forbidden HTML files, leaked secret files, and manifest digest."""
    manifest, manifest_sha = compute_tree_manifest(root)
    html_files: List[str] = []
    secret_files: List[str] = []
    for rel in manifest:
        low = rel.lower()
        name = rel.rsplit("/", 1)[-1].lower()
        if any(low.endswith(ext) for ext in FORBIDDEN_EXTS):
            html_files.append(rel)
        if name in SECRET_FILENAMES or name.startswith(".env.") or name.endswith(".pem") or name.endswith(".key"):
            secret_files.append(rel)
    ok = not html_files and not secret_files and len(manifest) > 0
    return {
        "ok": ok,
        "file_count": len(manifest),
        "manifest_sha256": manifest_sha,
        "html_files": html_files,
        "secret_files": secret_files,
    }


def verify_release_zip(root: Path, zip_path: Path, prefix: str = "WRITSEAL") -> Dict[str, Any]:
    """Verify a release ZIP matches the source tree 1-to-1 in file set and SHA-256 bytes."""
    tree_manifest, tree_sha = compute_tree_manifest(root)
    zip_manifest: Dict[str, str] = {}
    prefix_slash = f"{prefix.rstrip('/')}/" if prefix else ""

    bad_prefix: List[str] = []
    duplicate_entries: List[str] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if prefix_slash:
                if not name.startswith(prefix_slash):
                    bad_prefix.append(name)
                    continue
                rel = name[len(prefix_slash):]
            else:
                rel = name
            if rel in zip_manifest:
                duplicate_entries.append(rel)
                continue
            zip_manifest[rel] = _sha256_bytes(zf.read(info))

    missing = sorted(set(tree_manifest) - set(zip_manifest))
    extra = sorted((set(zip_manifest) - set(tree_manifest)) | set(bad_prefix))
    mismatched = sorted(
        k for k in (set(tree_manifest) & set(zip_manifest)) if tree_manifest[k] != zip_manifest[k]
    )
    zip_digest = _sha256_bytes(
        "".join(f"{k}\t{zip_manifest[k]}\n" for k in sorted(zip_manifest)).encode("utf-8")
    )
    ok = not missing and not extra and not mismatched and not duplicate_entries and tree_sha == zip_digest
    return {
        "ok": ok,
        "tree_files": len(tree_manifest),
        "zip_files": len(zip_manifest),
        "tree_manifest_sha256": tree_sha,
        "zip_manifest_sha256": zip_digest,
        "missing_in_zip": missing,
        "extra_in_zip": extra,
        "sha_mismatches": mismatched,
        "duplicate_entries": sorted(set(duplicate_entries)),
    }


def build_release_zip(root: Path, zip_path: Path, prefix: str = "WRITSEAL") -> Dict[str, Any]:
    """Build a deterministic release ZIP from root and verify byte-level manifest parity."""
    root_resolved = root.resolve()
    files = collect_release_files(root_resolved)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    prefix_clean = prefix.strip("/")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fpath in files:
            rel = fpath.relative_to(root_resolved).as_posix()
            arcname = f"{prefix_clean}/{rel}" if prefix_clean else rel
            zinfo = zipfile.ZipInfo(filename=arcname, date_time=(2026, 1, 1, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.external_attr = (0o755 if rel.endswith(".sh") else 0o644) << 16
            zf.writestr(zinfo, fpath.read_bytes())
    return verify_release_zip(root_resolved, zip_path, prefix=prefix_clean)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="WRITSEAL release tree & ZIP consistency auditor")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--check-tree", action="store_true", help="Audit source tree hygiene and print manifest SHA-256")
    parser.add_argument("--verify-zip", default="", help="Verify existing release ZIP matches source tree 1-to-1")
    parser.add_argument("--build-zip", default="", help="Build deterministic release ZIP and verify 1-to-1 parity")
    parser.add_argument("--prefix", default="WRITSEAL", help="Top-level directory prefix inside release ZIP")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if args.build_zip:
        report = build_release_zip(root, Path(args.build_zip), prefix=args.prefix)
    elif args.verify_zip:
        report = verify_release_zip(root, Path(args.verify_zip), prefix=args.prefix)
    else:
        report = audit_source_tree(root)

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "OK" if report["ok"] else "FAIL"
        if "zip_files" in report:
            print(
                f"RELEASE ZIP AUDIT {status} | files={report['zip_files']}/{report['tree_files']} "
                f"| manifest_sha256={report['zip_manifest_sha256'][:16]} "
                f"| missing={len(report['missing_in_zip'])} extra={len(report['extra_in_zip'])} "
                f"mismatch={len(report['sha_mismatches'])}"
            )
        else:
            print(
                f"RELEASE TREE AUDIT {status} | files={report['file_count']} "
                f"| html={len(report['html_files'])} secrets={len(report['secret_files'])} "
                f"| manifest_sha256={report['manifest_sha256'][:16]}"
            )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
