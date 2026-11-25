"""Comparisons used by the check scripts."""

import numpy as np
import pandas as pd


def year_slice(series: pd.Series, year: int) -> pd.Series:
    start = pd.Timestamp(int(year), 1, 1)
    end = pd.Timestamp(int(year), 12, 31)
    return series.loc[start:end]


def month_sum(series: pd.Series, year: int, month: int) -> float:
    start = pd.Timestamp(int(year), int(month), 1)
    end = start + pd.offsets.MonthEnd(0)
    return float(series.loc[start:end].sum())


def season_sum(series: pd.Series, year: int, months) -> float:
    return float(sum(month_sum(series, year, m) for m in months))


def round_mm(value: float) -> int:
    """Nearest millimetre, with halves rounded away from zero (338.5 -> 339)."""
    return int(np.floor(float(value) + 0.5)) if value >= 0 else int(np.ceil(float(value) - 0.5))


def bias_and_mae(model: pd.Series, observed: pd.Series) -> tuple[float, float]:
    """Mean (model - observed) and mean absolute difference, on shared dates."""
    both = pd.concat({"model": model, "observed": observed}, axis=1).dropna()
    diff = both["model"] - both["observed"]
    return float(diff.mean()), float(diff.abs().mean())
