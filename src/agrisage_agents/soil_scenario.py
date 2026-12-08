"""Read and apply named soil scenarios to a copied JMW2Katumani simulation."""

from pathlib import Path

import yaml

from agrisage_data.site import ROOT


def config_path() -> Path:
    return ROOT / "config" / "soil_scenario.yaml"


def load_config(path: Path | None = None) -> dict:
    path = path or config_path()
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must be a mapping")
    return data


def active_scenario_name(path: Path | None = None) -> str:
    return str(load_config(path).get("active") or "experiment")


def scenario_settings(name: str | None = None, path: Path | None = None) -> dict:
    cfg = load_config(path)
    key = name or str(cfg.get("active") or "experiment")
    scenarios = cfg.get("scenarios") or {}
    settings = scenarios.get(key)
    if settings is None:
        raise KeyError(f"Unknown soil scenario {key!r} in {config_path().name}")
    return dict(settings)


def _scale_list(values: list, scale: float) -> list:
    return [float(v) * float(scale) for v in values]


def apply_to_simulation(simulation: dict, settings: dict | None) -> None:
    """Mutate the JMW2Katumani simulation tree. Empty settings leaves inherited values."""
    if not settings:
        return

    field = _find_name(simulation, "Field")
    if field is None:
        raise RuntimeError("Simulation has no Field node for soil scenario.")

    residue = _find_name(field, "SurfaceOrganicMatter")
    if residue is not None and "initial_residue_mass_kg_ha" in settings:
        residue["InitialResidueMass"] = float(settings["initial_residue_mass_kg_ha"])

    soil = _find_name(field, "soil")
    if soil is None:
        raise RuntimeError("Simulation has no soil node for soil scenario.")

    organic = _find_name(soil, "Organic")
    if organic is not None:
        if "carbon_scale" in settings:
            organic["Carbon"] = _scale_list(organic["Carbon"], settings["carbon_scale"])
        if "fom_scale" in settings:
            scale = float(settings["fom_scale"])
            organic["FOM"] = [0.0 if scale == 0 else float(v) * scale for v in organic["FOM"]]

    for solute in ("NO3", "NH4"):
        node = _find_name(soil, solute)
        if node is None:
            continue
        key = f"{solute.lower()}_scale"
        if key in settings:
            node["InitialValues"] = _scale_list(node["InitialValues"], settings[key])


def _find_name(node: dict, name: str) -> dict | None:
    if node.get("Name") == name:
        return node
    for child in node.get("Children") or []:
        found = _find_name(child, name)
        if found is not None:
            return found
    return None