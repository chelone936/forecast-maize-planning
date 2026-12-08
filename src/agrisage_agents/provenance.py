"""Git commit and SHA-256 hashes for evaluation traceability."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from agrisage_agents.p10_check import member_weather_paths
from agrisage_agents.simulator import models_exe
from agrisage_agents.soil_scenario import active_scenario_name
from agrisage_data.seas5 import summary_path
from agrisage_data.site import ROOT


def apsim_version() -> str:
    try:
        completed = subprocess.run(
            [str(models_exe()), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if completed.returncode == 0:
            return (completed.stdout or completed.stderr or "").strip().splitlines()[0]
    except Exception:
        pass
    return "unknown"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if completed.returncode == 0:
            return completed.stdout.strip()
    except Exception:
        pass
    return "unknown"


def input_hashes_for_year(year: int) -> dict[str, str]:
    """Hashes of every file listed for run/score provenance."""
    hashes: dict[str, str] = {}
    season_met = ROOT / "data" / "processed" / "met" / f"katumani_{year}.met"
    if season_met.is_file():
        rel = season_met.relative_to(ROOT).as_posix()
        hashes[rel] = sha256_file(season_met)
    forecast = summary_path(year)
    if forecast.is_file():
        rel = forecast.relative_to(ROOT).as_posix()
        hashes[rel] = sha256_file(forecast)
    try:
        for member in member_weather_paths(year):
            rel = member.relative_to(ROOT).as_posix()
            hashes[rel] = sha256_file(member)
    except FileNotFoundError:
        pass
    for config_name in ("options.csv", "soil_scenario.yaml"):
        config = ROOT / "config" / config_name
        if config.is_file():
            rel = config.relative_to(ROOT).as_posix()
            hashes[rel] = sha256_file(config)
    return hashes


def run_provenance(year: int) -> dict:
    return {
        "soil_scenario": active_scenario_name(),
        "apsim_version": apsim_version(),
        "git_commit": git_commit(),
        "input_hashes": input_hashes_for_year(year),
    }


def hashes_match(stored: dict[str, str], year: int) -> bool:
    if not stored:
        return False
    current = input_hashes_for_year(year)
    return stored == current