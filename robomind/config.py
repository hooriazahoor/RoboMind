"""Central configuration: project paths, external tool locations and the global seed.

Tool lookup order (first hit wins):
  1. environment variable (ROBOMIND_SWIPL, ROBOMIND_JAVA)
  2. project-local install under tools/ (see README "Installation")
  3. the system PATH
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
ONTOLOGY_DIR = ROOT / "ontology"
KG_DIR = ROOT / "knowledge_graph"
RULES_DIR = ROOT / "rules"
PLANNING_DIR = ROOT / "planning"
SCENARIO_DIR = ROOT / "scenarios"
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
RUNS_DIR = ROOT / "runs"  # git-ignored cache of reasoner/planner runs

_EXE = ".exe" if os.name == "nt" else ""


def _find_tool(env_var: str, local_candidates: list[Path], path_name: str) -> str | None:
    value = os.environ.get(env_var)
    if value and Path(value).exists():
        return value
    for candidate in local_candidates:
        if candidate.exists():
            return str(candidate)
    return shutil.which(path_name)


def swipl_path() -> str | None:
    """Path to the SWI-Prolog executable, or None if it is not installed."""
    return _find_tool(
        "ROBOMIND_SWIPL",
        [ROOT / "tools" / "swipl" / "bin" / f"swipl{_EXE}"],
        "swipl",
    )


def java_path() -> str | None:
    """Path to a Java runtime for HermiT/Pellet. Protégé's bundled JRE is preferred."""
    return _find_tool(
        "ROBOMIND_JAVA",
        sorted((ROOT / "tools").glob(f"Protege-*/jre/bin/java{_EXE}")),
        "java",
    )


def load_settings() -> dict:
    """Load config/settings.yaml (seed, thresholds, physical constants)."""
    with open(CONFIG_DIR / "settings.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def global_seed() -> int:
    return int(load_settings()["seed"])
