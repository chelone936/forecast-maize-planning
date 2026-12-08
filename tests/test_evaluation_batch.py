"""Evaluation batch ordering and skip logic."""

import json
from pathlib import Path

import pytest

from agrisage_agents.provenance import sha256_file
from agrisage_data.site import ROOT
from scripts.run_evaluation_batch import job_order, score_valid


def test_job_order_repeat_outer_then_years_then_models():
    models = ["gemini", "qwen"]
    order = job_order(models, repeats=2)
    assert order[0] == (2017, "gemini", 1)
    assert order[1] == (2017, "qwen", 1)
    assert order[2][2] == 1
    repeats = [r for _, _, r in order]
    assert repeats.index(2) > repeats.index(1)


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