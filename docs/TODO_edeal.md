# Supervisor and PI review list

## 1. Approve or change

- **Evaluation soil** (`docs/decisions.md` 2026-12-08 — Evaluation soil) — Confirm the evaluation soil with Dr. Alsamhi.
- **Option list** (`docs/decisions.md` 2026-12-08 — Planning options) — Approve the option list. A later-maturing cultivar is not added because the APSIM file does not say which cultivar matures later.
- **p10 rule** (`docs/decisions.md` 2026-12-08 — SEAS5 summaries and member weather) — Approve or change the p10 rejection rule (0.9 × fixed reference).
- **SEAS5 bias set** (`docs/decisions.md` 2026-12-08 — SEAS5 summaries and member weather) — Approve leave-one-out monthly correction; optional expansion to 1993–2016 hindcasts.
- **Sentinel** (`docs/decisions.md` 2026-12-08 — Sentinel in prompts) — Confirm how Sentinel is used (context for the climate agent only).

## 2. For Dr. Alsamhi

- **Ask Dr. Alsamhi whether yield or net return should be the primary score** (`config/economics.yaml`, `docs/decisions.md` 2026-12-08 — Net return).
- Evaluation soil scenario (depleted profile in `config/soil_scenario.yaml`).
- APSIM yield as the score instead of field trials.
- Sentinel use (climate context only).
- Small leave-one-out SEAS5 reference set (monthly bias; optional 1993–2016 hindcasts).
- Option list and sowing window (see decisions 2026-12-08 — Planning options).

## 3. Not done

- **SEAS5 2025–2026 daily** — Keep one process: `.\.venv\Scripts\python.exe -u scripts\get_seas5.py` until daily CSV exists; then `.\.venv\Scripts\python.exe scripts\build_forecast_summaries.py` and `.\.venv\Scripts\python.exe scripts\check_forecast_inputs.py`.
- **Reference year 2025 grid** — Observed-met grid: `build_reference_scores.py --year 2025`. Member cache when 2025 SEAS5 passes `check_forecast_inputs.py`.
- **Qwen / Claude on hold** — Providers kept for later; install Ollama + `ollama pull qwen2.5:3b` when resuming multi-model evaluation.
- **Evaluation batch completion** — `.\.venv\Scripts\python.exe -u scripts\run_evaluation_batch.py --repeats 3 --models gemini` (resumable; log `outputs/runs/evaluation_batch.log`).
- **Prompts (proposed, not changed)** — Consider adding break-even yield for 120 kg N and KES fertiliser/maize prices to expert notes so planners see economic trade-offs (`config/economics.yaml`).
- **Audit and results** — `scripts\audit_runs.py`, `scripts\build_results.py`, `scripts\check_results_doc.py`, `scripts\build_meeting_brief.py`.
- **Claude** — Implement provider + key; add to batch with `--models gemini,qwen,claude`.