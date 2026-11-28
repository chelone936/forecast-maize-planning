"""The only door agents have to data. Real in-season weather is refused."""

import json

import pandas as pd

from agrisage_data.sentinel import available_to_agents
from agrisage_data.site import ROOT
from agrisage_agents.schemas import ForecastSummary, SeasonContext


def real_season_weather(year: int):
    """Agents must not receive October–December observations for the target year."""
    raise RuntimeError(
        f"Real October–December weather for {year} cannot be given to agents. "
        "Use it only in scripts/score_run.py after the season."
    )


def get_season_context(year: int) -> SeasonContext:
    path = ROOT / "data" / "processed" / "forecasts" / f"seas5_{year}.json"
    if not path.exists():
        raise FileNotFoundError(f"No forecast file at {path.name}. Agents do not fall back to real weather.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    forecast = ForecastSummary.model_validate(payload["forecast"] if "forecast" in payload else payload)
    if forecast.year != int(year):
        raise RuntimeError(f"Forecast file is for {forecast.year}, not {year}.")
    return SeasonContext(
        year=int(year),
        forecast=forecast,
        pre_season_obs=_pre_season(int(year)),
        soil_info={"source": "outputs/checks/soil.md"} if (ROOT / "outputs" / "checks" / "soil.md").exists() else None,
    )


def _pre_season(year: int) -> dict | None:
    folder = ROOT / "data" / "raw" / "sentinel"
    if not folder.exists():
        return None
    obs = {}
    for path in sorted(folder.glob("*.csv")):
        frame = pd.read_csv(path)
        if "date" not in frame.columns:
            continue
        kept = available_to_agents(frame, year)
        if kept.empty:
            continue
        obs[path.stem] = json.loads(kept.to_json(orient="records", date_format="iso"))
    return obs or None
