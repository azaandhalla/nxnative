"""Import UnityPy without its native accelerator.

UnityPy ships a C extension (UnityPyBoost) that parses type trees and object data. With
UnityPy 1.26.2 on Python 3.14 / macOS arm64 it crashes the interpreter (segmentation fault, no
traceback) on synthetic bundles and, intermittently, on some game bundles; the same code runs
cleanly without the extension. The cause is open: it was not root-caused inside UnityPyBoost, so
this is a workaround. Tools here load UnityPy through this module: it makes the extension fail
to import, and UnityPy falls back to its pure-Python code (slower, same results). Remove it when
the cause is found or fixed. docs/reference/packing.md has the entry.
Import this module before anything from UnityPy.
"""
from __future__ import annotations

import sys

if 'UnityPy' not in sys.modules:
    sys.modules['UnityPy.UnityPyBoost'] = None   # type: ignore[assignment]  # makes "from .UnityPyBoost import ..." raise ImportError

import UnityPy   # noqa: E402

if getattr(UnityPy, 'UnityPyBoost', None) is not None:   # pragma: no cover - UnityPy was imported before us
    raise RuntimeError('UnityPy was imported before unitypy_safe; import unitypy_safe first')

__all__ = ['UnityPy']
