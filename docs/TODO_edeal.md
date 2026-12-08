# Supervisor and PI review list

## 1. Approve or change

- **Evaluation soil** (`docs/decisions.md` 2026-12-08 — Evaluation soil) — Confirm the evaluation soil with Dr. Alsamhi.
- **Option list** (`docs/decisions.md` 2026-12-08 — Planning options) — Approve the option list. A later-maturing cultivar is not added because the APSIM file does not say which cultivar matures later.
- **p10 rule** (`docs/decisions.md` 2026-12-08 — SEAS5 summaries and member weather) — Approve or change the p10 rejection rule (0.9 × fixed reference).
- **SEAS5 bias set** (`docs/decisions.md` 2026-12-08 — SEAS5 summaries and member weather) — Approve leave-one-out monthly correction; optional expansion to 1993–2016 hindcasts.
- **Sentinel** (`docs/decisions.md` 2026-12-08 — Sentinel in prompts) — Confirm how Sentinel is used (context for the climate agent only).

## 2. For Dr. Alsamhi

- Evaluation soil scenario (depleted profile in `config/soil_scenario.yaml`).
- APSIM yield as the score instead of field trials.
- Sentinel use (climate context only).
- Small leave-one-out SEAS5 reference set (monthly bias; optional 1993–2016 hindcasts).
- Option list and sowing window (see decisions 2026-12-08 — Planning options).

## 3. Not done

- **SEAS5 2025–2026 daily** — Keep one process: `.\.venv\Scripts\python.exe -u scripts\get_seas5.py` until daily CSV exists; then `.\.venv\Scripts\python.exe scripts\build_forecast_summaries.py` and `.\.venv\Scripts\python.exe scripts\check_forecast_inputs.py`.
- **Reference year 2025** — After 2025 forecast passes checks: `.\.venv\Scripts\python.exe scripts\build_reference_scores.py --year 2025` then `scripts\check_reference_scores.py`.
- **Qwen / Ollama** — Install Ollama, `ollama pull qwen2.5:3b`, re-run `scripts\run_season.py --year 2017 --llm qwen --repeat 1 --out outputs\runs\2017_qwen_r1.json` and finish Qwen batch repeats.
- **Evaluation batch completion** — `.\.venv\Scripts\python.exe -u scripts\run_evaluation_batch.py --repeats 3 --models gemini,qwen` (resumable; log `outputs/runs/evaluation_batch.log`).
- **Audit and results** — `scripts\audit_runs.py`, `scripts\build_results.py`, `scripts\check_results_doc.py`, `scripts\build_meeting_brief.py`.
- **Claude** — Implement provider + key; add to batch with `--models gemini,qwen,claude`.