"""Run planning + scoring repeats for evaluation years. Logs failures; continues."""

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from agrisage_data.seas5 import summary_path
from agrisage_data.site import ROOT

EVAL_YEARS = list(range(2017, 2026))
MODELS = ("gemini", "qwen")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--models", default=",".join(MODELS))
    args = parser.parse_args(argv)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    log = ROOT / "outputs" / "runs" / "evaluation_batch.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    failures = []
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    for year in EVAL_YEARS:
        if not summary_path(year).is_file():
            failures.append((year, "missing forecast summary"))
            continue
        for model in models:
            for repeat in range(args.repeats):
                stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
                line = f"{year} {model} repeat={repeat + 1}/{args.repeats}"
                try:
                    proc = subprocess.run(
                        [str(py), "scripts/run_season.py", "--year", str(year), "--llm", model, "--simulator", "apsim"],
                        cwd=str(ROOT),
                        capture_output=True,
                        text=True,
                        timeout=3600,
                    )
                    if proc.returncode != 0:
                        failures.append((line, proc.stderr[-400:]))
                        log.write_text(log.read_text(encoding="utf-8") + f"FAIL {line}\n{proc.stderr}\n", encoding="utf-8") if log.is_file() else log.write_text(f"FAIL {line}\n{proc.stderr}\n", encoding="utf-8")
                        continue
                    run_name = [p for p in (proc.stdout or "").split() if p.endswith(".json")]
                    if not run_name:
                        failures.append((line, "no run json in output"))
                        continue
                    run_path = ROOT / "outputs" / "runs" / run_name[-1]
                    score = subprocess.run(
                        [str(py), "scripts/score_run.py", "--run", str(run_path)],
                        cwd=str(ROOT),
                        capture_output=True,
                        text=True,
                        timeout=600,
                    )
                    if score.returncode != 0:
                        failures.append((line, score.stderr[-400:]))
                except Exception as exc:
                    failures.append((line, str(exc)))
                with log.open("a", encoding="utf-8") as handle:
                    handle.write(f"OK {line} at {stamp}\n")
    if failures:
        print("Failures:", file=sys.stderr)
        for item, reason in failures:
            print(f"  {item}: {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())