"""Net return from yield and nitrogen (config/economics.yaml). Not part of APSIM input hashes."""

from __future__ import annotations

from pathlib import Path

import yaml

from agrisage_data.site import ROOT


def config_path() -> Path:
    return ROOT / "config" / "economics.yaml"


def load_config(path: Path | None = None) -> dict:
    path = path or config_path()
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must be a mapping")
    return data


def scenario_names(path: Path | None = None) -> list[str]:
    scenarios = load_config(path).get("scenarios") or {}
    return list(scenarios.keys())


def break_even_extra_yield_kg_ha(n_kg_ha: float, scenario: str, path: Path | None = None) -> float:
    cfg = load_config(path)
    row = (cfg.get("scenarios") or {})[scenario]
    maize = float(row["maize_price_per_kg"])
    n_cost = float(row["n_cost_per_kg_n"])
    return round(float(n_kg_ha) * n_cost / maize, 2)


def net_return_kes_ha(yield_kg_ha: float, n_kg_ha: float, scenario: str, path: Path | None = None) -> float:
    cfg = load_config(path)
    row = (cfg.get("scenarios") or {})[scenario]
    maize = float(row["maize_price_per_kg"])
    n_cost = float(row["n_cost_per_kg_n"])
    return round(float(yield_kg_ha) * maize - float(n_kg_ha) * n_cost, 2)


def net_return_all_scenarios(yield_kg_ha: float, n_kg_ha: float, path: Path | None = None) -> dict[str, float]:
    return {name: net_return_kes_ha(yield_kg_ha, n_kg_ha, name, path) for name in scenario_names(path)}