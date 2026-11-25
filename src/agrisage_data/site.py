"""Load site settings from config/site.yaml."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_site(path: Path | None = None) -> dict:
    path = Path(path) if path else ROOT / "config" / "site.yaml"
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)
