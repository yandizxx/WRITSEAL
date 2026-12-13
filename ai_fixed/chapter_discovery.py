#!/usr/bin/env python3
"""Shared chapter file discovery for WRITSEAL (os.scandir, natural sort, bracket-safe)."""

import os
import re
from typing import List

CHAPTER_EXTENSIONS = (".txt", ".md")

IGNORED_NON_CHAPTER_NAMES = frozenset({
    "readme.md",
    "changelog.md",
    "license.md",
    "contributing.md",
    "security.md",
    "selection.md",
    "compatibility.md",
})


def natural_path_key(path_str: str) -> List[object]:
    """Natural numeric sort key on basename so ch10 sorts after ch2."""
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", os.path.basename(path_str))]


def discover_chapters(chapters_dir: str, require_non_empty: bool = True) -> List[str]:
    """Return naturally sorted .txt/.md chapter paths in chapters_dir.

    Uses os.scandir (safe for bracketed directory names like '[终稿]chapters'),
    skips hidden dotfiles and common repository documentation files (e.g. README.md),
    and raises FileNotFoundError when require_non_empty=True and no chapters are found.
    """
    if not os.path.isdir(chapters_dir):
        raise FileNotFoundError(f"章节目录不存在或不是目录: {chapters_dir}")
    files: List[str] = []
    with os.scandir(chapters_dir) as it:
        for entry in it:
            if not entry.is_file():
                continue
            low = entry.name.lower()
            if entry.name.startswith(".") or low in IGNORED_NON_CHAPTER_NAMES:
                continue
            if low.endswith(CHAPTER_EXTENSIONS):
                files.append(entry.path)
    files.sort(key=natural_path_key)
    if require_non_empty and not files:
        raise FileNotFoundError(f"目录内未找到有效章节文件（.txt/.md，已排除说明文档）: {chapters_dir}")
    return files


_INVISIBLE_CHARS_RE = re.compile(r"[\s\u200b\u200c\u200d\ufeff]+")


def count_visible_chars(text: str) -> int:
    """Count characters excluding whitespace and zero-width invisible characters."""
    return len(_INVISIBLE_CHARS_RE.sub("", text))
