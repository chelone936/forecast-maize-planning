"""Run planning + scoring repeats for evaluation years. Resumable; logs to outputs/runs/."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from agrisage_agents.provenance import hashes_match
from agrisage_data.site import ROOT

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EVAL_YEARS = list(range(2017, 2026))
DEFAULT_MODELS = ("gemini",)

_ready_years: set[int] | None = None


def evaluation_years_ready() -> set[int]:
    global _ready_years
    if _ready_years is None:
        from scripts.check_forecast_inputs import ready_evaluation_years

        _ready_years = ready_evaluation_years(EVAL_YEARS)
    return _ready_years


def discover_scored_models(scores_dir: Path | None = None) -> list[str]:
    """Model names from agent score files like 2017_gemini_r1.json."""
    folder = scores_dir or ROOT / "outputs" / "scores"
    models: set[str] = set()
    for path in folder.glob("*_r*.json"):
        parts = path.stem.split("_")
        if len(parts) < 3:
            continue
        if parts[-1].startswith("r") and parts[-1][1:].isdigit():
            models.add("_".join(parts[1:-1]))
    return sorted(models)
PY = ROOT / ".venv" / "Scripts" / "python.exe"
LOG = ROOT / "outputs" / "runs" / "evaluation_batch.log"
GEMINI_PAUSE_DEFAULT = 900


def run_path(year: int, model: str, repeat: int) -> Path:
    return ROOT / "outputs" / "runs" / f"{year}_{model}_r{repeat}.json"


def score_path(year: int, model: str, repeat: int) -> Path:
    return ROOT / "outputs" / "scores" / f"{year}_{model}_r{repeat}.json"


def score_valid(path: Path, year: int) -> bool:
    if not path.is_file():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    if payload.get("year") != year or payload.get("year") == 2026:
        return False
    if "yield_kg_ha" not in payload or "input_hashes" not in payload:
        return False
    return hashes_match(payload.get("input_hashes") or {}, year)


def append_log(line: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def run_job(year: int, model: str, repeat: int, timeout: int) -> tuple[bool, str]:
    out_run = run_path(year, model, repeat)
    out_score = score_path(year, model, repeat)
    if score_valid(out_score, year):
        return True, "skipped (valid score)"
    if out_run.is_file() and not score_valid(out_score, year):
        proc = subprocess.run(
            [str(PY), "scripts/score_run.py", "--run", str(out_run), "--out", str(out_score)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=600,
        )
        if proc.returncode == 0 and score_valid(out_score, year):
            return True, "scored existing run"
        return False, proc.stderr[-400:] if proc.stderr else "score failed"

    env = os.environ.copy()
    env.setdefault("AGRISAGE_APSIM_WORKERS", "1")
    cmd = [
        str(PY),
        "scripts/run_season.py",
        "--year",
        str(year),
        "--llm",
        model,
        "--simulator",
        "apsim",
        "--repeat",
        str(repeat),
        "--out",
        str(out_run),
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout, env=env)
    if proc.returncode != 0:
        err = proc.stderr or proc.stdout or ""
        if model == "gemini" and ("429" in err or "quota" in err.lower() or "rate limit" in err.lower()):
            return False, "gemini_quota"
        return False, err[-500:]
    score = subprocess.run(
        [str(PY), "scripts/score_run.py", "--run", str(out_run), "--out", str(out_score)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=600,
    )
    if score.returncode != 0:
        return False, score.stderr[-400:] if score.stderr else "score failed"
    return True, "ok"


def parse_retry_seconds(message: str) -> int | None:
    match = re.search(r"retry(?:.?after)?[^\d]*(\d+)", message.lower())
    if match:
        return int(match.group(1))
    return None


def job_order(
    models: list[str],
    repeats: int,
    *,
    ready_years: set[int] | None = None,
) -> list[tuple[int, str, int]]:
    ready = ready_years if ready_years is not None else evaluation_years_ready()
    order = []
    for repeat in range(1, repeats + 1):
        for year in EVAL_YEARS:
            if year not in ready:
                continue
            for model in models:
                order.append((year, model, repeat))
    return order


def pending_year_jobs(models: list[str], repeats: int, *, ready_years: set[int] | None = None) -> list[tuple[int, int]]:
    ready = ready_years if ready_years is not None else evaluation_years_ready()
    pending = []
    for repeat in range(1, repeats + 1):
        for year in EVAL_YEARS:
            if year not in ready:
                pending.append((year, repeat))
    return pending


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args(argv)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    ready = evaluation_years_ready()
    for year, repeat in pending_year_jobs(models, args.repeats, ready_years=ready):
        append_log(f"PENDING {year} forecast not ready (repeat {repeat})")
    jobs = job_order(models, args.repeats, ready_years=ready)
    deferred: list[tuple[int, str, int]] = []
    failures: list[str] = []
    gemini_paused_until = 0.0

    for year, model, repeat in jobs:
        key = f"{year} {model} r{repeat}"
        try:
            if score_valid(score_path(year, model, repeat), year):
                append_log(f"SKIP {key} valid score")
                continue
            if model == "gemini" and time.time() < gemini_paused_until:
                deferred.append((year, model, repeat))
                continue
            ok = False
            reason = ""
            for attempt in range(2):
                try:
                    ok, reason = run_job(year, model, repeat, args.timeout)
                except subprocess.TimeoutExpired:
                    ok, reason = False, "timeout"
                if ok:
                    break
                if reason == "gemini_quota":
                    delay = parse_retry_seconds(reason) or GEMINI_PAUSE_DEFAULT
                    gemini_paused_until = time.time() + delay
                    deferred.append((year, model, repeat))
                    append_log(f"PAUSE gemini {delay}s after {key}")
                    break
                if attempt == 0:
                    append_log(f"RETRY {key}: {reason}")
                    continue
                failures.append(f"{key}: {reason}")
                append_log(f"FAIL {key}: {reason}")
            if ok:
                append_log(f"OK {key} at {datetime.now().isoformat(timespec='seconds')} ({reason})")
        except Exception as exc:
            failures.append(f"{key}: {exc}")
            append_log(f"FAIL {key}: {exc}")

    while deferred:
        if time.time() < gemini_paused_until:
            time.sleep(min(60, gemini_paused_until - time.time()))
            continue
        year, model, repeat = deferred.pop(0)
        key = f"{year} {model} r{repeat}"
        ok = False
        for attempt in range(2):
            try:
                ok, reason = run_job(year, model, repeat, args.timeout)
            except subprocess.TimeoutExpired:
                ok, reason = False, "timeout"
            if ok:
                append_log(f"OK {key} (deferred) at {datetime.now().isoformat(timespec='seconds')}")
                break
            if reason == "gemini_quota":
                delay = GEMINI_PAUSE_DEFAULT
                gemini_paused_until = time.time() + delay
                deferred.append((year, model, repeat))
                break
            if attempt == 0:
                continue
            failures.append(f"{key}: {reason}")
            append_log(f"FAIL {key}: {reason}")

    if failures:
        print("Failures:", file=sys.stderr)
        for item in failures:
            print(f"  {item}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())