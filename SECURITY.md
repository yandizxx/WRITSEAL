# Security Policy

## Privacy & Offline Execution Guarantee

- Core linting and continuity checks (`sepia-lint`, `ai-fixed`, `novel-memory`, `writseal check`, `writseal brief`, `writseal style-*`) run **100% locally with zero network calls and zero external dependencies**. Your manuscripts are never uploaded or logged externally.
- Optional BYOK / local-inference / IPC modules only communicate when explicitly invoked by the user:
  - `ab_eval.py`, `ai_fixed/llm_client.py`, `ai_fixed/evaluator.py`, `ai_fixed/draft_loop.py`: outbound HTTP/HTTPS requests only when called without `--dry-run` against a user-supplied `--base-url` (schemes strictly restricted to `http://` and `https://`, blocking `file://`, private/link-local SSRF targets unless explicitly loopback, and symlink/FIFO path traversal).
  - `ai_fixed/local_ml_perplexity.py`: loopback-only (`127.0.0.1` / `localhost`) bridge for local Ollama / llama.cpp endpoints (zero cloud upload).
  - `ai_fixed/mcp_server.py`: local JSON-RPC 2.0 `stdio` server only (no listening TCP/UDP sockets).

## Supported Versions

| Version | Supported |
| --- | --- |
| `3.3.x` | Yes |
| `< 3.3.0` | No |

## Reporting a Vulnerability

Please open a private GitHub Security Advisory (or email the repository maintainer listed in GitHub profile) with reproduction steps, Python version, and CLI arguments. Do not include private API keys or copyrighted manuscripts in public issues.
