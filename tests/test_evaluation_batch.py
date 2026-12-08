"""Evaluation batch ordering and skip logic."""

import json
from pathlib import Path

import pytest

from agrisage_agents.provenance import sha256_file
from agrisage_data.site import ROOT
from scripts.run_evaluation_batch import discover_scored_models, job_order, pending_year_jobs, score_valid

_READY = set(range(2017, 2026))


def test_job_order_repeat_outer_then_years_then_models():
    models = ["gemini", "qwen"]
    order = job_order(models, repeats=2, ready_years=_READY)
    assert order[0] == (2017, "gemini", 1)
    assert order[1] == (2017, "qwen", 1)
    assert order[2][2] == 1
    repeats = [r for _, _, r in order]
    assert repeats.index(2) > repeats.index(1)


def test_gemini_only_order():
    order = job_order(["gemini"], repeats=2, ready_years={2017, 2018})
    assert all(m == "gemini" for _, m, _ in order)
    assert order == [(2017, "gemini", 1), (2018, "gemini", 1), (2017, "gemini", 2), (2018, "gemini", 2)]


def test_pending_years_logged_shape():
    pending = pending_year_jobs(["gemini"], repeats=1, ready_years={2017})
    assert (2025, 1) in pending


def test_discover_scored_models(tmp_path):
    scores = tmp_path / "scores"
    scores.mkdir()
    (scores / "2017_gemini_r1.json").write_text("{}\n", encoding="utf-8")
    (scores / "2017_canned_r1.json").write_text("{}\n", encoding="utf-8")
    (scores / "reference_fixed.csv").write_text("", encoding="utf-8")
    assert discover_scored_models(scores) == ["canned", "gemini"]


def test_score_valid_requires_hashes(tmp_path, monkeypatch):
    year = 2017
    hashes = {"config/options.csv": "abc"}
    path = tmp_path / "score.json"
    path.write_text(
        json.dumps({"year": year, "yield_kg_ha": 1.0, "input_hashes": hashes}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("scripts.run_evaluation_batch.hashes_match", lambda stored, y: stored == hashes)
    assert score_valid(path, year)