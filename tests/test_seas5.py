"""Leave-one-out corrections must ignore the year they are correcting."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from agrisage_data.seas5 import (
    chances,
    coverage_and_units,
    issue_date_problem,
    joules_to_mj_per_day,
    katumani_area,
    kelvin_to_celsius,
    leave_one_out_offset,
    leave_one_out_scale,
    metres_to_mm_per_day,
    require_cds_key,
    run_queue,
    running_to_daily,
    stitch_member,
    summary,
    tercile_edges,
)


def test_changing_this_year_does_not_change_its_correction():
    real = pd.Series({2001: 100.0, 2002: 200.0, 2003: 300.0, 2004: 400.0})
    forecast = pd.DataFrame(
        {
            0: {2001: 80.0, 2002: 120.0, 2003: 160.0, 2004: 200.0},
            1: {2001: 90.0, 2002: 140.0, 2003: 180.0, 2004: 220.0},
        }
    )
    scale = leave_one_out_scale(real, forecast)
    edges = tercile_edges(real)
    means = forecast.mean(axis=1)
    offset = leave_one_out_offset(real, means)

    changed = real.copy()
    changed.loc[2003] = 9999.0
    scale2 = leave_one_out_scale(changed, forecast)
    edges2 = tercile_edges(changed)
    offset2 = leave_one_out_offset(changed, means)

    assert scale.loc[2003] == scale2.loc[2003]
    assert offset.loc[2003] == offset2.loc[2003]
    assert edges.loc[2003].tolist() == edges2.loc[2003].tolist()
    # The same change is allowed to move a different year's correction.
    assert scale.loc[2001] != scale2.loc[2001]
    assert edges.loc[2001].tolist() != edges2.loc[2001].tolist()


def test_daily_rain_is_never_negative():
    daily = running_to_daily([1.0, 1.2, 1.1, 3.0])
    assert daily[0] == 1.0
    assert daily[2] == 0.0
    assert (daily >= 0).all()


def test_chances_sum_to_one():
    probs = chances([100, 200, 300, 400], low=150, high=350)
    assert probs["chance_dry"] + probs["chance_normal"] + probs["chance_wet"] == 1


def test_member_file_covers_the_year():
    from agrisage_data.seas5 import stitch_member_season

    dates = pd.date_range("2015-01-01", "2015-12-31", freq="D")
    real = pd.DataFrame({"radn": 18.0, "maxt": 26.0, "mint": 14.0, "rain": 1.0}, index=dates)
    member = real.copy()
    member["rain"] = 2.0
    stitched = stitch_member(real, member, 2015)
    assert stitched.index.min() == pd.Timestamp("2015-01-01")
    assert stitched.index.max() == pd.Timestamp("2015-12-31")
    assert len(stitched) == 365
    assert stitched.loc[pd.Timestamp("2015-01-15"), "rain"] == 1.0
    assert stitched.loc[pd.Timestamp("2015-09-15"), "rain"] == 2.0
    tail = pd.date_range("2016-01-01", "2016-03-31", freq="D")
    clim = pd.DataFrame({"radn": 17.0, "maxt": 25.0, "mint": 13.0, "rain": 0.5}, index=tail)
    season = stitch_member_season(real, member, 2015, clim)
    assert season.index.max() == pd.Timestamp("2016-03-31")
    assert season.loc[pd.Timestamp("2016-02-01"), "rain"] == 0.5
    assert np.isfinite(stitched.to_numpy()).all()


def test_missing_cds_key_names_the_file(monkeypatch, tmp_path):
    monkeypatch.setattr("agrisage_data.seas5.Path.home", lambda: tmp_path)
    with pytest.raises(RuntimeError, match="cdsapirc"):
        require_cds_key()


def test_units_become_mm_celsius_and_megajoules():
    rain = metres_to_mm_per_day([0.001, 0.004])
    assert rain.tolist() == [1.0, 3.0]
    assert kelvin_to_celsius([300.15]).tolist() == [27.0]
    assert joules_to_mj_per_day([1_000_000, 3_000_000]).tolist() == [1.0, 2.0]


def test_forecast_check_catches_the_calendar_the_members_and_the_units():
    assert issue_date_problem(["2017-09-01", "2017-09-01"], 2017) is None
    assert issue_date_problem(np.datetime64("2017-09-01"), 2017) is None
    assert "2017-09-02" in issue_date_problem(["2017-09-02"], 2017)
    dates = pd.date_range("2017-10-01", "2017-12-31", freq="D")
    rows = []
    for member in range(25):
        for date in dates:
            rows.append({"date": date, "member": member, "rain": 5.0, "maxt": 28.0, "mint": 16.0, "radn": 20.0})
    clean = pd.DataFrame(rows)
    assert coverage_and_units(clean, 2017) == []
    short = clean[clean["member"] < 10]
    assert any("members" in item for item in coverage_and_units(short, 2017))
    metres = clean.copy()
    metres["rain"] = 0.01
    assert any("metres" in item for item in coverage_and_units(metres, 2017))
    kelvin = clean.copy()
    kelvin["maxt"] = 301.0
    assert any("kelvin" in item for item in coverage_and_units(kelvin, 2017))
    joules = clean.copy()
    joules["radn"] = 2_000_000.0
    assert any("joules" in item for item in coverage_and_units(joules, 2017))


def test_area_is_one_degree_around_the_site():
    assert katumani_area({"lat": -1.58, "lon": 37.24}) == [-1.08, 36.74, -2.08, 37.74]


class _Remote:
    def __init__(self, request_id, store):
        self.request_id = request_id
        self._store = store

    @property
    def status(self):
        return self._store[self.request_id]["status"]

    def download(self, target):
        Path(target).write_bytes(b"g" * 2000)

    def error_message(self):
        return self._store[self.request_id].get("error", "")


class _Client:
    def __init__(self):
        self.store = {}
        self.submitted = []

    def submit(self, collection, request):
        request_id = f"{request['year'][0]}-{request['system']}-{len(self.submitted)}"
        self.store[request_id] = {"status": "accepted"}
        self.submitted.append(request_id)
        return _Remote(request_id, self.store)

    def get_remote(self, request_id):
        return _Remote(request_id, self.store)


def test_a_restart_keeps_a_finished_file_and_does_not_submit_it_again(tmp_path):
    client = _Client()
    area = [-1.08, 36.74, -2.08, 37.74]
    first = run_queue(client, [2017, 2018], tmp_path, area=area, once=True)
    assert first["submitted"] == 2
    assert len(client.submitted) == 2
    saved = json.loads((tmp_path / "requests.json").read_text(encoding="utf-8"))
    assert [row["request_id"] for row in saved["requests"]] == client.submitted
    client.store[client.submitted[0]]["status"] = "successful"
    second = run_queue(client, [2017, 2018], tmp_path, area=area, once=True)
    assert second["downloaded"] == 1
    assert (tmp_path / "seas5_2017_09.grib").stat().st_size == 2000
    assert len(client.submitted) == 2
    third = run_queue(client, [2017, 2018], tmp_path, area=area, once=True)
    assert third["by_year"]["2017"] == "downloaded"
    assert len(client.submitted) == 2
    assert (tmp_path / "seas5_2017_09.grib").is_file()


def test_a_failed_system_51_request_is_sent_once_as_system_5(tmp_path):
    client = _Client()
    area = [-1.08, 36.74, -2.08, 37.74]
    run_queue(client, [2019], tmp_path, area=area, once=True)
    client.store[client.submitted[0]]["status"] = "failed"
    run_queue(client, [2019], tmp_path, area=area, once=True)
    assert len(client.submitted) == 2
    assert client.submitted[1].split("-")[1] == "5"
    again = run_queue(client, [2019], tmp_path, area=area, once=True)
    assert again["by_year"]["2019"] == "accepted"
    assert len(client.submitted) == 2


def test_a_full_queue_is_retried_as_system_51_one_year_at_a_time(tmp_path):
    client = _Client()
    area = [-1.08, 36.74, -2.08, 37.74]
    first = run_queue(client, [2017, 2018], tmp_path, area=area, once=True, one_at_a_time=True)
    assert first["submitted"] == 1
    client.store[client.submitted[0]]["status"] = "rejected"
    client.store[client.submitted[0]]["error"] = (
        "Maximum number queued requests for this dataset has been reached"
    )
    second = run_queue(client, [2017, 2018], tmp_path, area=area, once=True, one_at_a_time=True)
    assert len(client.submitted) == 2
    assert client.submitted[1].split("-")[1] == "51"
    assert second["by_year"]["2018"] == "missing"


def test_a_queue_rejection_waits_while_another_year_is_open(tmp_path):
    client = _Client()
    area = [-1.08, 36.74, -2.08, 37.74]
    (tmp_path / "requests.json").write_text(json.dumps({"requests": [
        {"year": 2017, "request_id": "open-2017", "system": "51", "status": "accepted", "target": "seas5_2017_09.grib", "error": "", "check": []},
        {"year": 2018, "request_id": "old-2018", "system": "5", "status": "rejected", "target": "seas5_2018_09.grib", "error": "Maximum number queued requests", "check": []},
    ]}), encoding="utf-8")
    client.store["open-2017"] = {"status": "accepted"}
    held = run_queue(client, [2017, 2018], tmp_path, area=area, once=True, one_at_a_time=True)
    assert held["waiting"] >= 1
    assert client.submitted == []
    client.store["open-2017"]["status"] = "successful"
    saved = run_queue(client, [2017, 2018], tmp_path, area=area, once=True, one_at_a_time=True)
    assert saved["downloaded"] == 1
    assert saved["waiting"] >= 1
    assert client.submitted == []
    nxt = run_queue(client, [2017, 2018], tmp_path, area=area, once=True, one_at_a_time=True)
    assert nxt["submitted"] == 1
    assert client.submitted[0].split("-")[1] == "51"


def test_monthly_summary_leaves_target_year_out_of_years_used():
    import pandas as pd

    from agrisage_data.seas5 import build_evaluation_summary, daily_path, list_daily_years, observed_by_year

    years = list_daily_years()
    if len(years) < 2:
        return
    observed = observed_by_year([y for y in range(2017, 2026) if y != 2026])
    daily_by_year = {y: pd.read_csv(daily_path(y), parse_dates=["date"]) for y in years}
    target = years[0]
    payload = build_evaluation_summary(target, daily_by_year, observed)
    assert target not in payload["years_used"]


def test_summary_labels_the_forecast_seas5(tmp_path, monkeypatch):
    monkeypatch.setattr("agrisage_data.seas5.summary_path", lambda year: tmp_path / f"seas5_{year}.json")
    real = pd.Series({2014: 200.0, 2015: 300.0, 2016: 400.0})
    dates = pd.date_range("2015-10-01", "2015-12-31", freq="D")
    rows = []
    for member in range(3):
        for date in dates:
            rows.append({"date": date, "member": member, "rain": 1.0})
    payload = summary(2015, real, pd.DataFrame(rows), "51")
    assert payload["source"] == "seas5"
    assert Path(tmp_path / "seas5_2015.json").is_file()
