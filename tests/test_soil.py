"""Katumani soil layers stored in the APSIM file."""

import pytest

from agrisage_data.soil import read_katumani_profile


def test_profile_water():
    profile = read_katumani_profile()
    assert len(profile) == 9
    assert profile["thickness_mm"].sum() == 1700
    assert profile["usable_water_mm"].sum() == pytest.approx(221, abs=1)
