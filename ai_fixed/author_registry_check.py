"""Single-Source-of-Truth Author Registry Validator (`writseal author-check`).

Verifies that every author registered in `ai_fixed/data/authors_config.json`
satisfies all structural, disk-asset, copyright, and CLI smoke invariants so
adding a new author requires only:
  1. One skill folder (`03-进阶Skills完整版/<skill_dir>/SKILL.md`)
  2. One registry entry across the tables in `ai_fixed/data/authors_config.json`
  3. One copy-paste card file referenced in `author_metadata.<author>.card_file`
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

if __package__:
    from . import config_loader, outline_recommender, sepia_lint
    from .chapter_discovery import configure_utf8_stdio
else:
    import config_loader  # type: ignore[no-redef]
    import outline_recommender  # type: ignore[no-redef]
    import sepia_lint  # type: ignore[no-redef]
    from chapter_discovery import configure_utf8_stdio  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parent.parent
VALID_COPYRIGHT_STATUS = frozenset({"public_domain", "in_copyright"})
VALID_CORPUS_MODE = frozenset({"pd_original", "technique_only"})


def _check_table_parity(cfg: Dict[str, Any]) -> List[str]:
    """Ensure all 5 author-keyed tables in authors_config share the exact same key set."""
    errors: List[str] = []
    tables = (
        "author_prompt_tier",
        "author_profiles",
        "author_traits",
        "author_exemptions",
        "author_metadata",
    )
    base_keys = set((cfg.get("author_profiles") or {}).keys())
    if not base_keys:
        return ["`author_profiles` is empty"]
    for tname in tables:
        tbl = cfg.get(tname)
        if not isinstance(tbl, dict):
            errors.append(f"Missing or non-dict table `{tname}`")
            continue
        keys = set(tbl.keys())
        missing = sorted(base_keys - keys)
        extra = sorted(keys - base_keys)
        if missing:
            errors.append(f"`{tname}` missing registered authors: {missing}")
        if extra:
            errors.append(f"`{tname}` has unregistered orphan authors: {extra}")
    return errors


def _check_single_author_assets(
    author: str,
    meta: Dict[str, Any],
    repo_root: Path,
    lint_cfg: config_loader.LintConfig,
) -> List[str]:
    """Validate disk assets, copyright policy, and CLI smoke resolution for one author."""
    errs: List[str] = []
    skill_dir = str(meta.get("skill_dir") or "").strip()
    card_file = str(meta.get("card_file") or "").strip()
    cp_status = str(meta.get("copyright_status") or "").strip()
    corpus_mode = str(meta.get("corpus_mode") or "").strip()

    skill_md = repo_root / "03-进阶Skills完整版" / skill_dir / "SKILL.md"
    if not skill_dir or not skill_md.is_file():
        errs.append(f"[{author}] missing SKILL.md at 03-进阶Skills完整版/{skill_dir}/SKILL.md")
    else:
        raw = skill_md.read_text(encoding="utf-8", errors="replace")
        if not raw.startswith("---") or "name:" not in raw[:600]:
            errs.append(f"[{author}] SKILL.md missing valid YAML frontmatter")

    if not card_file or not (repo_root / card_file).is_file():
        errs.append(f"[{author}] missing card_file: {card_file}")

    if cp_status not in VALID_COPYRIGHT_STATUS:
        errs.append(f"[{author}] invalid copyright_status: {cp_status!r}")
    if corpus_mode not in VALID_CORPUS_MODE:
        errs.append(f"[{author}] invalid corpus_mode: {corpus_mode!r}")
    if cp_status == "in_copyright" and corpus_mode != "technique_only":
        errs.append(f"[{author}] copyrighted author MUST use corpus_mode='technique_only'")

    try:
        ex = outline_recommender._get_author_exemption(author)
        if not ex.get("exempt_layer") or not ex.get("non_exempt"):
            errs.append(f"[{author}] incomplete author_exemptions entry")
    except Exception as exc:
        errs.append(f"[{author}] outline exemption lookup failed: {exc}")

    try:
        sepia_lint.resolve_style_guidance(author, lint_cfg)
    except Exception as exc:
        errs.append(f"[{author}] --style resolution failed: {exc}")
    return errs


def _check_recipe_examples(repo_root: Path) -> List[str]:
    """Optional check: verify bundled recipe examples pass default sepia-lint density gate."""
    errs: List[str] = []
    rec_dir = repo_root / "examples" / "recipes"
    if not rec_dir.is_dir():
        return errs
    for fp in sorted(rec_dir.glob("*.txt")):
        res = sepia_lint.compute_score(fp.read_text(encoding="utf-8", errors="replace"))
        if res.get("review_recommended") or res.get("gate_status") == "review":
            errs.append(f"[example:{fp.name}] triggered density review (hits={res.get('hit_count')})")
    return errs


def run_author_check(
    repo_root: Optional[Path] = None,
    *,
    check_examples: bool = False,
    authors_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run all SSOT author registry checks and return a structured audit report."""
    root = Path(repo_root).resolve() if repo_root is not None else REPO_ROOT
    cfg = authors_cfg if authors_cfg is not None else config_loader.load_authors_config()
    lint_cfg = config_loader.build_lint_config()
    errors: List[str] = _check_table_parity(cfg)

    meta_map = cfg.get("author_metadata") if isinstance(cfg.get("author_metadata"), dict) else {}
    authors = sorted((cfg.get("author_profiles") or {}).keys())
    for author in authors:
        meta = meta_map.get(author)
        if not isinstance(meta, dict):
            errors.append(f"[{author}] missing author_metadata object")
            continue
        errors.extend(_check_single_author_assets(author, meta, root, lint_cfg))

    if check_examples:
        errors.extend(_check_recipe_examples(root))

    pd_count = sum(1 for a in authors if (meta_map.get(a) or {}).get("copyright_status") == "public_domain")
    cp_count = sum(1 for a in authors if (meta_map.get(a) or {}).get("copyright_status") == "in_copyright")
    shipped_pd_corpus_count = sum(1 for a in authors if (meta_map.get(a) or {}).get("corpus_mode") == "pd_original")
    technique_only_count = sum(1 for a in authors if (meta_map.get(a) or {}).get("corpus_mode") == "technique_only")
    return {
        "schema_version": "1.0",
        "version": config_loader.get_package_version(),
        "ok": len(errors) == 0,
        "author_count": len(authors),
        "public_domain_count": pd_count,
        "in_copyright_count": cp_count,
        "shipped_pd_corpus_count": shipped_pd_corpus_count,
        "technique_only_count": technique_only_count,
        "error_count": len(errors),
        "errors": errors,
    }


def cmd_author_check(args: argparse.Namespace) -> int:
    """CLI handler for `writseal author-check`."""
    rep = run_author_check(check_examples=bool(getattr(args, "check_examples", False)))
    if getattr(args, "json", False):
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        status = "OK" if rep["ok"] else "FAILED"
        print(
            f"AUTHOR REGISTRY CHECK {status} (v{rep['version']}): "
            f"authors={rep['author_count']} (pd_corpus={rep['shipped_pd_corpus_count']}, "
            f"technique_only={rep['technique_only_count']}; raw_pd={rep['public_domain_count']}, "
            f"in_copyright={rep['in_copyright_count']}) | errors={rep['error_count']}"
        )
        for err in rep["errors"]:
            print(f"  - {err}")
    if getattr(args, "strict", False) and not rep["ok"]:
        return 1
    return 0


def add_author_check_subparser(subparsers: Any) -> None:
    """Register `writseal author-check` on the unified CLI parser."""
    p = subparsers.add_parser(
        "author-check",
        help="Validate single-source author registry parity, SKILL.md/card assets, copyright policy, and CLI routing.",
    )
    p.add_argument("--json", action="store_true", help="Emit structured JSON report.")
    p.add_argument("--strict", action="store_true", help="Return exit code 1 if any check fails.")
    p.add_argument("--check-examples", action="store_true", help="Also verify examples/recipes/*.txt pass sepia-lint.")
    p.set_defaults(func=cmd_author_check)


def main(argv: Optional[List[str]] = None) -> int:
    configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="WRITSEAL Single-Source Author Registry Validator")
    ap.add_argument("--json", action="store_true", help="Emit structured JSON report.")
    ap.add_argument("--strict", action="store_true", help="Return exit code 1 if any check fails.")
    ap.add_argument("--check-examples", action="store_true", help="Also verify examples/recipes/*.txt pass sepia-lint.")
    return cmd_author_check(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
