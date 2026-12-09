"""Verify that every tool RoboMind needs is installed and working.

Usage:  python scripts/check_env.py
Exit code 0 = all checks passed.
"""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from robomind import config  # noqa: E402

PY_PACKAGES = ["owlready2", "rdflib", "pgmpy", "skfuzzy", "pyperplan", "fastapi", "numpy", "pandas", "yaml"]


def check(name: str, ok: bool, detail: str) -> bool:
    print(f"[{'OK ' if ok else 'FAIL'}] {name:<12} {detail}")
    return ok


def main() -> int:
    results = [check("python", sys.version_info[:2] >= (3, 10), sys.version.split()[0])]

    for pkg in PY_PACKAGES:
        try:
            mod = importlib.import_module(pkg)
            results.append(check(pkg, True, str(getattr(mod, "__version__", getattr(mod, "VERSION", "")))))
        except ImportError as exc:
            results.append(check(pkg, False, str(exc)))

    swipl = config.swipl_path()
    if swipl:
        out = subprocess.run([swipl, "--version"], capture_output=True, text=True)
        results.append(check("swipl", out.returncode == 0, out.stdout.strip()))
    else:
        results.append(check("swipl", False, "not found - see README Installation"))

    java = config.java_path()
    if java:
        out = subprocess.run([java, "-version"], capture_output=True, text=True)
        results.append(check("java", out.returncode == 0, (out.stderr or out.stdout).splitlines()[0]))
    else:
        results.append(check("java", False, "not found - install Protégé into tools/ or a JDK"))

    print("\nAll checks passed." if all(results) else "\nSome checks failed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
