#!/usr/bin/env python3
"""兼容入口：`python3 run.py` 等同于 `python3 run`。"""
from __future__ import annotations

import importlib.machinery
import importlib.util
from pathlib import Path

_RUN_PATH = Path(__file__).resolve().parent / "run"
_LOADER = importlib.machinery.SourceFileLoader("adaptive_memory_run", str(_RUN_PATH))
_SPEC = importlib.util.spec_from_loader("adaptive_memory_run", _LOADER)
assert _SPEC is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(_MOD)

if __name__ == "__main__":
    raise SystemExit(_MOD.main())
