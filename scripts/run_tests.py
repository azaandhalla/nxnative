#!/usr/bin/env python3
"""Run the repository's Python tests (unittest) with the tool venv.

    scripts/run_tests.py dm/tools/tests/test_docs.py [more test files ...]
    scripts/run_tests.py            # every dm/tools/tests/test_*.py

The tests need the tool venv's packages (UnityPy, Pillow, ...), so this re-runs itself under the venv's
Python: DM_VENV if set, else the first `.venv` or `venv` folder found beside the checkout or above it (the shared
`<drive>/venv` of AGENTS.md). Exits with unittest's status (non-zero when a test fails).
"""
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def venv_python():
    env = os.environ.get('DM_VENV')
    if env:
        return Path(env) / 'bin' / 'python'
    for base in [REPO, *REPO.parents]:
        for cand in (base / '.venv', base / 'venv', base / 'games' / 'venv'):
            py = cand / 'bin' / 'python'
            if py.exists():
                return py
    return None


def main(argv):
    paths = [os.path.normpath(a) for a in argv] or sorted(
        str(p.relative_to(REPO)) for p in (REPO / 'dm/tools/tests').glob('test_*.py'))
    py = venv_python()
    if py is None:
        print('[RED] no tool venv found: set DM_VENV to it', file=sys.stderr)
        return 2
    cmd = [str(py), '-X', 'faulthandler', '-m', 'unittest', '-v', *paths]
    return subprocess.call(cmd, cwd=REPO)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
