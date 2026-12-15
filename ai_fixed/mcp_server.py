#!/usr/bin/env python3
"""WRITSEAL Local MCP (Model Context Protocol) JSON-RPC 2.0 Stdio Server (v3.2.6).

Pure Python >= 3.10 standard library, zero external dependencies, 100% local & offline.
Exposes 7 deterministic manuscript QA & continuity tools over standard MCP stdio transport:
  1. writseal_check               — Unified pipeline check on a chapters directory
  2. writseal_scan_text           — Fast inline passage scan (Core + Layer 1.5 + Voice)
  3. writseal_chapter_snapshot    — Point-in-time Narrative State 2.0 snapshot & continuity guards
  4. writseal_style_profile       — Build 6D author style baseline or compare draft vs baseline
  5. writseal_local_ml_perplexity — Loopback-only local Ollama/llama.cpp perplexity & burstiness
  6. writseal_brief               — Zero-future-leakage pre-write context compiler for Chapter N
  7. writseal_detect              — Unified multi-layer AI detector (L1 + L1.5 19-feat + optional L2 + hotspots)
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, Dict, List, Optional, TextIO

if __package__:
    from . import (
        ai_detector,
        brief_compiler,
        flat_sketch_classifier,
        local_ml_perplexity,
        pipeline,
        semantic_memory,
        sepia_lint,
        style_profile,
    )
    from .config_loader import ConfigValidationError, get_package_version
else:
    import ai_detector  # type: ignore
    import brief_compiler  # type: ignore
    import flat_sketch_classifier  # type: ignore
    import local_ml_perplexity  # type: ignore
    import pipeline  # type: ignore
    import semantic_memory  # type: ignore
    import sepia_lint  # type: ignore
    import style_profile  # type: ignore
    from config_loader import ConfigValidationError, get_package_version  # type: ignore

SUPPORTED_PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2024-11-05"

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "writseal_check",
        "description": "Run the unified WRITSEAL deterministic quality pipeline (Core 22 rules, Layer 1.5 explainable flat-sketch classifier, novel memory, optional semantic graph & Narrative State 2.0) on a local chapters directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Local directory containing .txt/.md chapter files."},
                "style": {"type": "string", "description": "Optional style track or author name."},
                "semantic_dry_run": {"type": "boolean", "default": False},
                "state_check": {"type": "boolean", "default": False},
                "author_profile": {"type": "string", "description": "Optional path to author_profile.json."},
                "strict_ledgers": {"type": "boolean", "default": False},
                "unreliable_chapters": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Optional 1-based chapter numbers marked as unreliable narrator.",
                },
            },
            "required": ["dir"],
        },
    },
    {
        "name": "writseal_scan_text",
        "description": "Scan an inline Chinese fiction passage with Core 22 rules, Layer 1.5 explainable statistical flat-sketch classifier (advisory), and author voice preservation signals without writing temp files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Inline Chinese text to analyze."},
                "style": {"type": "string", "description": "Optional style track or author name."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "writseal_chapter_snapshot",
        "description": "Extract point-in-time Narrative State 2.0 chapter snapshots, deceased/destroyed forbidden lists, dangling foreshadowing, and Top-K semantic context from a chapters directory for pre-write continuity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Local directory containing .txt/.md chapter files."},
                "top_k": {"type": "integer", "default": 8, "minimum": 1},
                "unreliable_chapters": {
                    "type": "array",
                    "items": {"type": "integer"},
                },
            },
            "required": ["dir"],
        },
    },
    {
        "name": "writseal_style_profile",
        "description": "Build a 6-dimensional author style baseline from reference chapters (`dir`), or compare an inline `text` against a saved `baseline_path`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Reference chapters directory to build a 6D profile."},
                "text": {"type": "string", "description": "Inline draft text to compare against baseline_path."},
                "baseline_path": {"type": "string", "description": "Path to saved author_profile.json."},
            },
        },
    },
    {
        "name": "writseal_local_ml_perplexity",
        "description": "Optional local-ml perplexity & sentence-level burstiness analyzer connecting ONLY to loopback Ollama/llama.cpp (127.0.0.1/localhost/::1) or replaying offline logprobs JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Inline Chinese text to evaluate via local loopback Ollama/llama.cpp."},
                "logprobs_json": {"type": "string", "description": "Optional path to saved token-logprobs JSON for deterministic offline replay."},
                "url": {"type": "string", "default": "http://127.0.0.1:11434"},
                "model": {"type": "string", "default": "qwen2.5:7b"},
                "backend": {"type": "string", "default": "auto"},
            },
        },
    },
    {
        "name": "writseal_brief",
        "description": "Compile a deterministic, zero-future-leakage pre-write context brief (Markdown + structured JSON) for Chapter N from Chapters 1..(N-1), including deceased/unusable forbidden guards, dangling foreshadowing, Top-K semantic context, continuity bridge, and optional style lock.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dir": {"type": "string", "description": "Local directory containing .txt/.md chapter files."},
                "next_chapter": {"type": "integer", "minimum": 1, "description": "Target 1-based chapter number N to write next (default: len(chapters)+1)."},
                "focus": {"type": "string", "description": "Optional character/plot keywords to prioritize in Top-K semantic context."},
                "top_k": {"type": "integer", "default": 8, "minimum": 1},
                "tail_chars": {"type": "integer", "default": 240, "minimum": 0},
                "author_profile": {"type": "string", "description": "Optional path to saved author_profile.json."},
                "style": {"type": "string", "description": "Optional style track or master author name."},
                "scene_mode": {
                    "type": "string",
                    "enum": ["balanced", "transition", "dialogue", "action", "climax"],
                    "default": "balanced",
                    "description": "Scene style intensity dial to prevent over-styled transitions.",
                },
                "unreliable_chapters": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["dir"],
        },
    },
    {
        "name": "writseal_detect",
        "description": "Unified multi-layer AI prose detector fusing Layer 1 Core 22 rules, Layer 1.5 v2.0 19-feature stylometric+zlib classifier, optional loopback Layer 2 local-ml perplexity, and paragraph-level hotspot localization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Inline Chinese text to detect."},
                "use_local_ml": {"type": "boolean", "default": False},
                "logprobs_json": {"type": "string", "description": "Optional offline token-logprobs JSON path."},
                "calibration": {"type": "string", "description": "Optional local_ml_calibration.json path."},
                "url": {"type": "string", "default": "http://127.0.0.1:11434"},
                "model": {"type": "string", "default": "qwen2.5:7b"},
                "backend": {"type": "string", "default": "auto"},
            },
            "required": ["text"],
        },
    },
]


def _tool_check(args: Dict[str, Any]) -> Dict[str, Any]:
    chapters_dir = str(args.get("dir") or "").strip()
    if not chapters_dir:
        raise ValueError("参数 `dir` 不能为空。")
    raw_unrel = args.get("unreliable_chapters")
    unrel: Optional[List[int]] = None
    if isinstance(raw_unrel, list) and raw_unrel:
        unrel = [int(x) for x in raw_unrel]
    return pipeline.run_pipeline_check(
        chapters_dir=chapters_dir,
        style=args.get("style"),
        semantic_dry_run=bool(args.get("semantic_dry_run", False)),
        state_check=bool(args.get("state_check", False)),
        author_profile=args.get("author_profile"),
        strict_ledgers=bool(args.get("strict_ledgers", False)),
        unreliable_chapters=unrel,
    )


def _tool_scan_text(args: Dict[str, Any]) -> Dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("参数 `text` 必须为非空字符串。")
    cfg = sepia_lint.load_runtime_config(None)
    sc = sepia_lint.compute_score(text, config=cfg)
    style_guidance = sepia_lint.resolve_style_guidance(args.get("style"), config=cfg)
    l15 = flat_sketch_classifier.score_flat_sketch(text)
    voice = style_profile.extract_voice_preservation_signals(text)
    out: Dict[str, Any] = {
        "version": f"v{get_package_version()}",
        "core": {
            "hit_count": len(sc.get("hits") or []),
            "meter": sc.get("meter") or {},
            "hits": sc.get("hits") or [],
            "brand_advisory": sepia_lint.scan_lifestyle_brand_advisory(text, config=cfg),
        },
        "flat_sketch_v15": l15,
        "voice_signals": voice,
    }
    if style_guidance is not None:
        out["style_guidance"] = style_guidance
    return out


def _tool_chapter_snapshot(args: Dict[str, Any]) -> Dict[str, Any]:
    chapters_dir = str(args.get("dir") or "").strip()
    if not chapters_dir:
        raise ValueError("参数 `dir` 不能为空。")
    raw_unrel = args.get("unreliable_chapters")
    unrel = [int(x) for x in raw_unrel] if isinstance(raw_unrel, list) and raw_unrel else None
    brief = brief_compiler.compile_prewrite_brief(
        chapters_dir=chapters_dir,
        top_k=int(args.get("top_k", semantic_memory.DEFAULT_TOP_K)),
        unreliable_chapters=unrel,
    )
    bridge = brief["recent_chapter_bridge"]
    return {
        "version": brief["version"],
        "chapter_count": brief["included_chapters"],
        "latest_snapshot": {
            "chapter": bridge["chapter_index"],
            "chapter_name": bridge["chapter_name"],
            "char_count": bridge["char_count"],
            "character_statuses": brief["character_statuses"],
            "item_statuses": brief["item_statuses"],
        },
        "forbidden_deceased_characters": brief["forbidden_deceased_characters"],
        "forbidden_unusable_items": brief["forbidden_unusable_items"],
        "dangling_foreshadowing": brief["dangling_foreshadowing"],
        "semantic_context": brief["semantic_context"],
        "active_state_advisories": brief["active_state_advisories"],
    }


def _tool_style_profile(args: Dict[str, Any]) -> Dict[str, Any]:
    ref_dir = str(args.get("dir") or "").strip()
    baseline_path = str(args.get("baseline_path") or "").strip()
    text = args.get("text")
    if ref_dir:
        return style_profile.build_profile_from_dir(ref_dir)
    if isinstance(text, str) and text.strip() and baseline_path:
        base = style_profile.load_style_profile(baseline_path)
        return style_profile.compare_against_author_baseline(text, base)
    raise ValueError("必须提供 `dir`（构建作者基线），或同时提供 `text` 与 `baseline_path`（基线比对）。")


def _tool_local_ml(args: Dict[str, Any]) -> Dict[str, Any]:
    lp_path = str(args.get("logprobs_json") or "").strip()
    if lp_path:
        return local_ml_perplexity.analyze_logprobs_file(lp_path)
    text = str(args.get("text") or "").strip()
    if not text:
        raise ValueError("必须提供 `text` 或 `logprobs_json`。")
    return local_ml_perplexity.query_local_perplexity(
        text=text,
        base_url=str(args.get("url") or local_ml_perplexity.DEFAULT_OLLAMA_URL),
        model=str(args.get("model") or local_ml_perplexity.DEFAULT_MODEL),
        backend=str(args.get("backend") or "auto"),
    )


def _opt_str_arg(args: Dict[str, Any], key: str) -> Optional[str]:
    val = args.get(key)
    if val is None:
        return None
    if not isinstance(val, str):
        raise ValueError(f"参数 `{key}` 必须为字符串，实际为: {type(val).__name__}")
    return val


def _opt_int_arg(args: Dict[str, Any], key: str, default: Optional[int] = None) -> Optional[int]:
    val = args.get(key)
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"参数 `{key}` 必须为整数，实际为: {val!r}")
    return val


def _tool_brief(args: Dict[str, Any]) -> Dict[str, Any]:
    raw_dir = _opt_str_arg(args, "dir")
    chapters_dir = (raw_dir or "").strip()
    if not chapters_dir:
        raise ValueError("参数 `dir` 不能为空。")
    raw_unrel = args.get("unreliable_chapters")
    unrel: Optional[List[int]] = None
    if raw_unrel is not None:
        if not isinstance(raw_unrel, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in raw_unrel):
            raise ValueError("参数 `unreliable_chapters` 必须为整数列表。")
        unrel = list(raw_unrel) if raw_unrel else None
    return brief_compiler.compile_prewrite_brief(
        chapters_dir=chapters_dir,
        next_chapter=_opt_int_arg(args, "next_chapter", None),
        focus=_opt_str_arg(args, "focus"),
        top_k=_opt_int_arg(args, "top_k", semantic_memory.DEFAULT_TOP_K) or semantic_memory.DEFAULT_TOP_K,
        tail_chars=_opt_int_arg(args, "tail_chars", brief_compiler.DEFAULT_TAIL_CHARS) if args.get("tail_chars") is not None else brief_compiler.DEFAULT_TAIL_CHARS,
        author_profile=_opt_str_arg(args, "author_profile"),
        style=_opt_str_arg(args, "style"),
        unreliable_chapters=unrel,
        scene_mode=_opt_str_arg(args, "scene_mode"),
    )


def _tool_detect(args: Dict[str, Any]) -> Dict[str, Any]:
    text = str(args.get("text") or "").strip()
    if not text:
        raise ValueError("参数 `text` 必须为非空字符串。")
    return ai_detector.detect_ai_prose(
        text=text,
        use_local_ml=bool(args.get("use_local_ml", False)),
        logprobs_json=args.get("logprobs_json"),
        calibration_path=args.get("calibration"),
        base_url=str(args.get("url") or local_ml_perplexity.DEFAULT_OLLAMA_URL),
        model=str(args.get("model") or local_ml_perplexity.DEFAULT_MODEL),
        backend=str(args.get("backend") or "auto"),
    )


_TOOL_DISPATCH: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "writseal_check": _tool_check,
    "writseal_scan_text": _tool_scan_text,
    "writseal_chapter_snapshot": _tool_chapter_snapshot,
    "writseal_style_profile": _tool_style_profile,
    "writseal_local_ml_perplexity": _tool_local_ml,
    "writseal_brief": _tool_brief,
    "writseal_detect": _tool_detect,
}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _handle_tool_call(req_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
    name = str(params.get("name") or "").strip()
    arguments = params.get("arguments")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return _jsonrpc_error(req_id, -32602, "Tool `arguments` must be a JSON object.")
    handler = _TOOL_DISPATCH.get(name)
    if handler is None:
        return _jsonrpc_error(req_id, -32602, f"Unknown tool: {name}")
    try:
        payload = handler(arguments)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                "structuredContent": payload,
                "isError": False,
            },
        }
    except (FileNotFoundError, ValueError, TypeError, ConnectionError, ConfigValidationError, OSError, UnicodeDecodeError) as exc:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": f"WRITSEAL MCP 工具执行错误：{exc}"}],
                "isError": True,
            },
        }


def handle_jsonrpc_message(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Process a single MCP JSON-RPC 2.0 request/notification dict and return a response dict (or None)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _jsonrpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid JSON-RPC 2.0 request.")
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if req_id is None:
        return None
    if method == "initialize":
        client_ver = str(params.get("protocolVersion") or "")
        negotiated = client_ver if client_ver in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "writseal-mcp", "version": get_package_version()},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOL_DEFINITIONS}}
    if method == "tools/call":
        return _handle_tool_call(req_id, params)
    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


def get_mcp_client_config() -> Dict[str, Any]:
    """Return copy-pasteable MCP client configuration for Claude Code / Cursor / Windsurf."""
    return {
        "mcpServers": {
            "writseal": {
                "command": "writseal",
                "args": ["mcp"],
            }
        }
    }


def serve_stdio(in_stream: Optional[TextIO] = None, out_stream: Optional[TextIO] = None) -> int:
    """Run newline-delimited JSON-RPC 2.0 MCP server loop over stdio."""
    reader = in_stream if in_stream is not None else sys.stdin
    writer = out_stream if out_stream is not None else sys.stdout
    for raw_line in reader:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp: Optional[Dict[str, Any]] = _jsonrpc_error(None, -32700, f"Parse error: {exc}")
        else:
            resp = handle_jsonrpc_message(msg)
        if resp is not None:
            writer.write(json.dumps(resp, ensure_ascii=False) + "\n")
            writer.flush()
    return 0
