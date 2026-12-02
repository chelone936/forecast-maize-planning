"""The forecast cut, cloud mask, and the message when Earth Engine is not set up."""

import pandas as pd

from agrisage_data.sentinel import (
    S2_COLUMNS,
    _year_bounds,
    as_sentinel_table,
    available_to_agents,
    cloud_counts_by_year,
    cloud_image_counts,
    issue_date,
    measurement_problems,
    pixel_is_clear,
    readme_text,
    table_from_properties,
)
from scripts.get_sentinel import main as sentinel_main
from scripts.meeting_figures import scene_table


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


def test_measurement_problems_lists_range_nans_duplicates_and_long_gaps():
    frame = pd.DataFrame({
        "date": ["2019-10-01", "2019-10-01", "2019-11-15", "2019-12-05", "2019-12-20"],
        "ndvi": [0.2, 1.4, None, -1.2, 0.5],
    })
    found = measurement_problems(frame, ["ndvi"], ["ndvi"])
    assert found["outside_range"] == [
        {"date": "2019-10-01", "column": "ndvi", "value": 1.4},
        {"date": "2019-12-05", "column": "ndvi", "value": -1.2},
    ]
    assert found["nan_dates"] == [{"date": "2019-11-15", "column": "ndvi"}]
    assert found["duplicate_dates"] == ["2019-10-01"]
    assert found["long_gaps"] == [{"start": "2019-10-01", "end": "2019-11-15", "days": 45}]


def test_a_short_october_gap_is_not_a_problem():
    frame = pd.DataFrame({
        "date": ["2019-10-01", "2019-10-20", "2019-11-10"],
        "ndvi": [0.2, 0.3, 0.4],
    })
    found = measurement_problems(frame, ["ndvi"], ["ndvi"])
    assert found["outside_range"] == []
    assert found["nan_dates"] == []
    assert found["duplicate_dates"] == []
    assert found["long_gaps"] == []


def test_a_long_gap_outside_october_to_february_is_not_listed():
    frame = pd.DataFrame({
        "date": ["2019-04-01", "2019-06-15"],
        "ndvi": [0.2, 0.3],
    })
    assert measurement_problems(frame, ["ndvi"], ["ndvi"])["long_gaps"] == []


def test_only_the_october_part_of_a_long_gap_is_counted():
    frame = pd.DataFrame({
        "date": ["2017-02-08", "2017-08-27", "2017-10-06"],
        "ndvi": [0.2, 0.3, 0.4],
    })
    gaps = measurement_problems(frame, ["ndvi"], ["ndvi"])["long_gaps"]
    assert gaps == []


def test_cloud_counts_are_read_per_year(tmp_path):
    (tmp_path / "s2_ndvi_2019.json").write_text(
        '{"images_seen": 10, "images_kept": 7, "images_dropped": 3}\n',
        encoding="utf-8",
    )
    (tmp_path / "s2_ndvi_2018.json").write_text(
        '{"images_seen": 4, "images_kept": 4, "images_dropped": 0}\n',
        encoding="utf-8",
    )
    assert cloud_counts_by_year(tmp_path) == [
        {"year": 2018, "images_seen": 4, "images_kept": 4, "images_dropped": 0},
        {"year": 2019, "images_seen": 10, "images_kept": 7, "images_dropped": 3},
    ]


def test_scene_table_keeps_october_to_december_and_labels_the_year_drop():
    frame = pd.DataFrame({
        "date": ["2019-09-30", "2019-10-02", "2019-10-02", "2019-12-31", "2020-01-05"],
        "ndvi": [0.1, 0.2, 0.3, 0.4, 0.5],
    })
    table = scene_table(
        [{"year": 2019, "images_seen": 10, "images_kept": 7, "images_dropped": 3}],
        frame,
    )
    row = table.loc[table["season"] == 2019].iloc[0]
    assert row["kept_scenes_oct_dec"] == 3
    assert row["kept_dates_oct_dec"] == 2
    assert row["calendar_year_dropped"] == 3
    assert "calendar year" in row["dropped_scope"]


def test_sentinel_script_stops_without_a_project(capsys, monkeypatch):
    monkeypatch.setattr("agrisage_data.sentinel.load_local", lambda: {})
    assert sentinel_main(["--start", "2015-10-01", "--end", "2015-12-31"]) == 1
    assert "config/local.yaml" in capsys.readouterr().out
