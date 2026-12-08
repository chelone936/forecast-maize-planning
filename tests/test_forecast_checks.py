"""Forecast input check helpers."""

import json
from pathlib import Path

import pandas as pd
import pytest

from agrisage_data.seas5 import summary_path


def test_summary_json_excludes_target_from_years_used():
    for year in range(2017, 2025):
        path = summary_path(year)
        if not path.is_file():
            pytest.skip(f"no seas5_{year}.json")
        payload = json.loads(path.read_text(encoding="utf-8"))
        forecast = payload.get("forecast", payload)
        years_used = forecast.get("years_used") or []
        assert year not in years_used


def test_member_folder_has_25_files():
    folder = Path("data/processed/met/seas5/2017")
    if not folder.is_dir():
        pytest.skip("no 2017 member mets")
    assert len(list(folder.glob("member_*.met"))) == 25