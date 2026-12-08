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

- Claude provider and Claude evaluation runs — add key, implement provider, run phase 8 for Claude.
- SEAS5 years still missing on disk — keep `.\.venv\Scripts\python.exe -u scripts\get_seas5.py` running until `data/processed/forecasts/seas5_<year>_daily.csv` exists for each target year.