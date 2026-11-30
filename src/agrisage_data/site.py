"""Load site settings from config/site.yaml."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_site(path: Path | None = None) -> dict:
    path = Path(path) if path else ROOT / "config" / "site.yaml"
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def apsimx_path() -> Path:
    """The APSIM file named in config/site.yaml. Not renamed on disk."""
    rel = load_site().get("apsimx")
    if not rel:
        raise RuntimeError("config/site.yaml has no apsimx entry.")
    found = Path(rel)
    if not found.is_absolute():
        found = ROOT / found
    return found


def load_local(path: Path | None = None) -> dict:
    """Machine settings. Missing file means none are set. Never committed."""
    path = Path(path) if path else ROOT / "config" / "local.yaml"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must be a mapping")
    return data
