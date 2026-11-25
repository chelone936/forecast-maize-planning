"""Leave-one-out corrections must ignore the year they are correcting."""

import numpy as np
import pandas as pd

from agrisage_data.seas5 import (
    chances,
    leave_one_out_offset,
    leave_one_out_scale,
    running_to_daily,
    stitch_member,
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
    dates = pd.date_range("2015-01-01", "2015-12-31", freq="D")
    real = pd.DataFrame({"radn": 18.0, "maxt": 26.0, "mint": 14.0, "rain": 1.0}, index=dates)
    member = real.copy()
    member["rain"] = 2.0
    stitched = stitch_member(real, member, 2015)
    assert stitched.index.min() == pd.Timestamp("2015-01-01")
    assert stitched.index.max() == pd.Timestamp("2015-12-31")
    assert len(stitched) == 365
    # January stays the observed rain. September uses the member.
    assert stitched.loc[pd.Timestamp("2015-01-15"), "rain"] == 1.0
    assert stitched.loc[pd.Timestamp("2015-09-15"), "rain"] == 2.0
    assert np.isfinite(stitched.to_numpy()).all()
