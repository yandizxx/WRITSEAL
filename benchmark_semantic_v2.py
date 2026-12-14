#!/usr/bin/env python3
"""Root CLI wrapper for WRITSEAL Semantic Benchmark 2.0 validator & evaluator."""

from __future__ import annotations

import sys
from pathlib import Path

from ai_fixed import benchmark_v2

DEFAULT_SEED = str(Path(__file__).resolve().parent / "benchmarks" / "semantic_v2" / "starter_seed.jsonl")


def main() -> int:
    argv = list(sys.argv[1:])
    has_ds = any(a == "--dataset" or a.startswith("--dataset=") for a in argv)
    if not has_ds and "-h" not in argv and "--help" not in argv and "--version" not in argv:
        argv = ["--dataset", DEFAULT_SEED, *argv]
    return benchmark_v2.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
