"""The forecast cut, cloud mask, and the message when Earth Engine is not set up."""

import pandas as pd

from agrisage_data.sentinel import (
    S2_COLUMNS,
    _year_bounds,
    as_sentinel_table,
    available_to_agents,
    cloud_image_counts,
    issue_date,
    pixel_is_clear,
    readme_text,
    table_from_properties,
)
from scripts.get_sentinel import main as sentinel_main


def test_available_to_agents_drops_the_issue_date_and_after():
    frame = pd.DataFrame({
        "date": ["2015-08-31", "2015-09-01", "2015-10-15"],
        "ndvi": [0.2, 0.4, 0.6],
    })
    kept = available_to_agents(frame, 2015)
    assert list(pd.to_datetime(kept["date"]).dt.strftime("%Y-%m-%d")) == ["2015-08-31"]


def test_issue_date_and_year_bounds():
    assert issue_date(2015) == pd.Timestamp("2015-09-01")
    first, last_exclusive = _year_bounds(2015, "2015-10-01", "2015-12-31")
    assert first == "2015-10-01"
    assert last_exclusive == "2016-01-01"


def test_cloud_mask_keeps_clear_pixels_and_counts_dropped_images():
    assert pixel_is_clear(4) and pixel_is_clear(5) and pixel_is_clear(6)
    assert not pixel_is_clear(3)
    assert not pixel_is_clear(9)
    counts = cloud_image_counts([10, 80, 81, None])
    assert counts == {"images_seen": 4, "images_kept": 2, "images_dropped": 2}


def test_missing_ndvi_stays_on_its_own_date():
    table = table_from_properties(
        [
            {"date": "2019-01-01", "ndvi": None, "cloud_free_fraction": 0.0},
            {"date": "2019-01-06", "ndvi": 0.4, "cloud_free_fraction": 0.8},
        ],
        S2_COLUMNS,
    )
    assert list(table["date"]) == ["2019-01-01", "2019-01-06"]
    assert pd.isna(table.loc[0, "ndvi"])
    assert table.loc[1, "ndvi"] == 0.4


def test_ndvi_table_and_readme_name_the_source():
    frame = pd.DataFrame({
        "date": ["2015-10-02", "2015-10-01"],
        "ndvi": [0.4, 0.2],
        "cloud_free_fraction": [0.9, 0.8],
        "extra": [1, 1],
    })
    table = as_sentinel_table(frame, S2_COLUMNS)
    assert list(table.columns) == S2_COLUMNS
    assert str(table["date"].iloc[0].date()) == "2015-10-01"
    text = readme_text(
        "2015-10-01",
        "2015-12-31",
        2000,
        {"images_seen": 4, "images_kept": 2, "images_dropped": 2},
        3,
        "ASCENDING",
    )
    assert "COPERNICUS/S2_SR_HARMONIZED" in text
    assert "2015-10-01" in text and "2015-12-31" in text
    assert "Dropped for cloud: 2" in text
    assert "NDVI = (B8 - B4) / (B8 + B4)" in text


def test_sentinel_script_stops_without_a_project(capsys, monkeypatch):
    monkeypatch.setattr("agrisage_data.sentinel.load_local", lambda: {})
    assert sentinel_main(["--start", "2015-10-01", "--end", "2015-12-31"]) == 1
    assert "config/local.yaml" in capsys.readouterr().out
