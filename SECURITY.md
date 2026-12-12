# Security Policy

## Privacy & Offline Execution Guarantee

- `sepia-lint` / `ai-fixed` and `novel-memory` run **100% locally with zero network calls and zero external dependencies**. Your manuscripts are never uploaded or logged externally.
- `ab_eval.py` only makes outbound HTTP/HTTPS requests when explicitly invoked without `--dry-run` against a user-supplied API endpoint (`--base-url` strictly restricts schemes to `http://` and `https://`, blocking `file://` and local path traversal in `--prompts`).

## Supported Versions

| Version | Supported |
| --- | --- |
| `8.2.x` | Yes |
| `< 8.2.0` | No |

## Reporting a Vulnerability

Please open a private GitHub Security Advisory (or email the repository maintainer listed in GitHub profile) with reproduction steps, Python version, and CLI arguments. Do not include private API keys or copyrighted manuscripts in public issues.
