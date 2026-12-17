#!/usr/bin/env python3
"""Shared chapter file discovery & safe I/O helpers for WRITSEAL (os.scandir, natural sort, symlink-safe)."""

import os
import stat
import re
import sys
from pathlib import Path
from typing import List


def configure_utf8_stdio() -> None:
    """Reconfigure stdout/stderr to UTF-8 with replacement so Windows cp1252 consoles never crash."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass

CHAPTER_EXTENSIONS = (".txt", ".md")
MAX_SAFE_FILE_BYTES = 10 * 1024 * 1024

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


OS_ROOT_SYMLINKS = frozenset({"/tmp", "/var", "/etc", "/bin", "/sbin", "/lib", "/lib64"})


def _check_ancestors_no_symlink(base: Path) -> None:
    cur = base
    while True:
        s = str(cur)
        if s in OS_ROOT_SYMLINKS:
            break
        if os.path.islink(s) or (hasattr(os.path, "isjunction") and os.path.isjunction(s)):
            raise ValueError(f"Refusing to access symlink path component: {cur}")
        parent = cur.parent
        if parent == cur:
            break
        cur = parent


def ensure_no_symlink_in_path(path: Path) -> None:
    """Reject symlinks on every raw component before '..' collapse and all user-space ancestors."""
    p = Path(path)
    if p.is_absolute():
        cur = Path(p.anchor)
        parts = p.parts[1:]
    else:
        cur = Path(os.getcwd())
        _check_ancestors_no_symlink(cur)
        parts = p.parts
    for seg in parts:
        if seg in ("", "."):
            continue
        if seg == "..":
            cur = cur.parent
        else:
            cur = cur / seg
        s = str(cur)
        if s not in OS_ROOT_SYMLINKS and (os.path.islink(s) or (hasattr(os.path, "isjunction") and os.path.isjunction(s))):
            raise ValueError(f"Refusing to access symlink path component: {cur}")
    _check_ancestors_no_symlink(cur.parent)


def read_chapter_text(path: str, max_bytes: int = MAX_SAFE_FILE_BYTES) -> str:
    """Safely read a regular text file (no symlinks, non-blocking FIFO guard, size cap, UTF-8-SIG/GB18030)."""
    ensure_no_symlink_in_path(path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"目标路径不是普通文件: {path}")
        if st.st_size > max_bytes:
            raise ValueError(f"文件体积超过上限（{st.st_size} > {max_bytes} 字节）: {path}")
        buf = bytearray()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise ValueError(f"文件体积超过上限（>{max_bytes} 字节）: {path}")
    finally:
        os.close(fd)
    raw = bytes(buf)
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", raw, 0, min(len(raw), 1), f"无法按 UTF-8 或 GB18030 解码文件: {path}")


def write_safe_utf8(path: str | Path, text: str) -> None:
    """Safely write UTF-8 text without following symlinks (blocks dangling symlinks and parent symlinks)."""
    p = Path(path)
    ensure_no_symlink_in_path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    ensure_no_symlink_in_path(p)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(str(p), flags, 0o644)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"拒绝写入非普通文件目标: {p}")
        data = text.encode("utf-8")
        view = memoryview(data)
        written = 0
        while written < len(data):
            written += os.write(fd, view[written:])
    finally:
        os.close(fd)


def discover_chapters(chapters_dir: str, require_non_empty: bool = True) -> List[str]:
    """Return naturally sorted .txt/.md chapter paths in chapters_dir.

    Uses os.scandir (safe for bracketed directory names like '[终稿]chapters'),
    skips symlinks, hidden dotfiles and common repository documentation files (e.g. README.md),
    and raises FileNotFoundError when require_non_empty=True and no chapters are found.
    """
    ensure_no_symlink_in_path(Path(chapters_dir))
    if not os.path.isdir(chapters_dir):
        raise FileNotFoundError(f"章节目录不存在或不是目录: {chapters_dir}")
    files: List[str] = []
    with os.scandir(chapters_dir) as it:
        for entry in it:
            if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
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
