# Agri-SAGE Kenya — full evaluation report (8 December 2026)

Consolidated status after the evaluation implementation push: what changed in code, what was run on disk, what passed checks, and what is still open. Locked policy choices remain in [decisions.md](decisions.md). Day-to-day commands are in [README.md](../README.md) and [TODO_edeal.md](TODO_edeal.md).

---

## Executive summary


| Area                         | Status                                                                                                     |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------- |
| **Tests**                    | **91 passed** (`.\.venv\Scripts\python.exe -m pytest -q`) at last full run                                 |
| **Git (local)**              | `main` at `623e4dd`; evaluation commits `e370efc`, `42f0556`, `623e4dd`; **not pushed**                    |
| **Step 1 — traceability**    | **Complete**                                                                                               |
| **Step 2 — forecast inputs** | **Partial** — PASS **2017–2024**; **2025–2026** daily CSV not on disk (CDS queue)                          |
| **Step 3 — reference grid**  | **Partial** — **192/216** cells (years **2017–2024**); CSVs + per-cell JSON; checks **FAIL** until 2025    |
| **Step 4 — pilots**          | **Gemini 2017** done; **Qwen** blocked (no Ollama on PATH)                                                 |
| **Step 5 — batch**           | **Started, not complete** — resumable; only **1** scored agent run so far (`2017_gemini_r1`)               |
| **Steps 6–8**                | **Scripts in repo**; **audit / results / brief** not run to completion                                     |
| **Audit**                    | No final `audit.md` pass                                                                                   |
| **Results doc**              | [results_2026-12-08.md](results_2026-12-08.md) is **stale** (pre-grid); regenerate with `build_results.py` |
| **Meeting brief**            | **Not generated** (`build_meeting_brief.py` after results)                                                 |


---



## Evaluation pipeline

```mermaid
flowchart LR
  subgraph done [Done on disk]
    S1[Traceability]
    F24[Forecasts 2017-2024]
    G192[Reference grid 192 cells]
    P1[Gemini pilot 2017]
  end
  subgraph open [Open]
    CDS[SEAS5 2025-2026 CDS]
    G25[Grid year 2025]
    BATCH[54 agent runs]
    AUD[Audit and results]
  end
  S1 --> F24
  F24 --> G192
  CDS --> F26[Build 2025-2026 summaries]
  F26 --> G25
  G192 --> G25
  G25 --> BATCH
  BATCH --> AUD
```



---



## Git commits (this push)


| Commit    | Summary                                                                         |
| --------- | ------------------------------------------------------------------------------- |
| `e370efc` | Step 1: provenance, APSIM score paths, coordinator outcomes, LLM seeds          |
| `42f0556` | Forecast/reference/batch/audit/results scripts; bug fixes (rules, lock, caches) |
| `623e4dd` | Docs + batch resilience; progress final summary                                 |


Earlier evaluation base: `7bffdf2` (scoring, SEAS5 summaries, batch stub), `53e0352` (evaluation soil), `ef4f61c` (options).

---



## Code and behaviour changes



### New module


| Path                                                                      | Role                                                                                                                                  |
| ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| [src/agrisage_agents/provenance.py](../src/agrisage_agents/provenance.py) | `git rev-parse HEAD`, SHA-256 of season/member mets, `seas5_<year>.json`, `options.csv`, `soil_scenario.yaml`; `run_provenance(year)` |




### Major fixes (documented in [decisions.md](decisions.md))

1. **APSIM database naming** — Scores no longer read `katumani_{date}.db` while Models.exe writes member-specific files. Stem includes sowing date, density, N, soil scenario, member tag. `score_locked_plan` verifies DB yield matches `run_plan`.
2. **Sowing year in rule check** — `check_plan(..., season_year=context.year)` rejects e.g. `2024-11-30` for a 2017 season (previously broke APSIM / weather alignment).
3. **Invalid sowing strings** — `11-30` without year is a rule violation, not a crash.
4. **APSIM global lock** — `outputs/apsim/.models.lock` serializes `Models.exe` (reference grid + agent seasons on Windows).
5. **Member cache validity** — `reference_fixed_members_<year>.json` rejected if any member yield ≤ 0 or hashes/soil missing; stale parallel-run caches rebuilt.
6. **Coordinator outcomes** — `locked` / `p10_rejected` / `rules_failed`; simulation kept on max rounds when a plan had passed rules.



### Extended run / score records

`RunRecord` and score JSON now carry: `soil_scenario`, `apsim_version`, `git_commit`, `input_hashes`, `generation_settings` (incl. `seed`, `seed_honoured`), `outcome`, `elapsed_seconds`, `repeat`, `p10_check`.

### LLM repeats

- `run_season.py`: `--repeat`, `--out`; seed = repeat index; Gemini `generationConfig.seed`, Ollama `options.seed`.
- Default `AGRISAGE_APSIM_WORKERS=1` in `run_season.py` and reference build.



### New scripts


| Script                                                                    | Purpose                                                                               |
| ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| [scripts/check_forecast_inputs.py](../scripts/check_forecast_inputs.py)   | Leakage, climatology, 25 members, physical rain → `outputs/checks/forecast_inputs.md` |
| [scripts/check_reference_scores.py](../scripts/check_reference_scores.py) | 216 cells, N120 vs N0, correlations, re-score sample → `reference_checks.md`          |
| [scripts/audit_runs.py](../scripts/audit_runs.py)                         | Per-run audit + 10% re-score → `outputs/checks/audit.md`                              |
| [scripts/check_results_doc.py](../scripts/check_results_doc.py)           | Numbers in results doc vs `summary.json`                                              |
| [scripts/build_meeting_brief.py](../scripts/build_meeting_brief.py)       | One-page brief from `summary.json`                                                    |




### Updated scripts


| Script                                                                | Change                                                                                                                             |
| --------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| [build_forecast_summaries.py](../scripts/build_forecast_summaries.py) | Skip year when JSON + 25 member mets already valid                                                                                 |
| [build_reference_scores.py](../scripts/build_reference_scores.py)     | Per-cell JSON under `outputs/scores/grid/` and `fixed/`; resumable; `reference_fixed_members_*` with provenance; optional `--year` |
| [run_evaluation_batch.py](../scripts/run_evaluation_batch.py)         | Order: repeat → year → gemini then qwen; skip valid scores; Gemini quota pause; deterministic paths `{year}_{model}_r{n}.json`     |
| [build_results.py](../scripts/build_results.py)                       | Figures, `summary.json`, model tables from score files only                                                                        |
| [run_season.py](../scripts/run_season.py)                             | Provenance stamped on save                                                                                                         |
| [score_run.py](../scripts/score_run.py)                               | Provenance on score; active soil from run record                                                                                   |




### New / extended tests

`tests/test_provenance.py`, `tests/test_forecast_checks.py`, `tests/test_evaluation_batch.py`, plus updates to `test_agents.py`, `test_llm.py`, `test_scoring.py` (indirect). **91** tests total.

---



## On-disk artifacts (not in git)


| Item                     | Location                                                                         | Count / note                                                                                                                                                                                                                    |
| ------------------------ | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| SEAS5 daily CSV          | `data/processed/forecasts/seas5_*_daily.csv`                                     | **2017–2024**                                                                                                                                                                                                                   |
| SEAS5 JSON + member mets | `data/processed/forecasts/`, `data/processed/met/seas5/<year>/`                  | **2017–2024** (25 members each)                                                                                                                                                                                                 |
| Forecast checks          | [outputs/checks/forecast_inputs.md](../outputs/checks/forecast_inputs.md)        | PASS 8 years; FAIL 2025–2026 missing                                                                                                                                                                                            |
| Reference fixed JSON     | `outputs/scores/fixed/fixed_<year>.json`                                         | **2017–2024** (eval + experiment rows in CSV)                                                                                                                                                                                   |
| Reference grid JSON      | `outputs/scores/grid/*.json`                                                     | **192** (8 × 24)                                                                                                                                                                                                                |
| Reference CSV            | `outputs/scores/reference_fixed.csv`, `reference_grid.csv`, `reference_best.csv` | Built; best through **2024**                                                                                                                                                                                                    |
| Reference checks         | [outputs/checks/reference_checks.md](../outputs/checks/reference_checks.md)      | **FAIL** (216 cells; missing 2025; 19 N120≤N0 ties at 1.1 density — listed in file)                                                                                                                                             |
| Member p10 caches        | `outputs/scores/reference_fixed_members_<year>.json`                             | Rebuilt with provenance for years grid used                                                                                                                                                                                     |
| Agent run                | `outputs/runs/2017_gemini_r1.json`                                               | `outcome=p10_rejected`, `elapsed_seconds≈305`                                                                                                                                                                                   |
| Agent score              | `outputs/scores/2017_gemini_r1.json`                                             | **3006.88** kg/ha observed-met score; re-score match                                                                                                                                                                            |
| Batch log                | `outputs/runs/evaluation_batch.log`                                              | Early `FAIL` on invalid sowing `MM-DD` (before `rule_check` season-year fix); then **SKIP** `2017_gemini_r1` (valid score); **FAIL** `2017_qwen_r1` (Ollama not on PATH) — batch needs restart to continue past 2017 if stopped |
| CDS download             | `get_seas5.py`                                                                   | One venv process; **2025** request **accepted** in `data/raw/seas5/requests.json` (awaiting file)                                                                                                                               |
| Audit                    | `outputs/checks/audit.md`                                                        | **Not written** (or not final)                                                                                                                                                                                                  |
| Results figures          | `outputs/results/*.png`                                                          | **Not regenerated** after grid                                                                                                                                                                                                  |


---



## Reference yields (evaluation soil, from `reference_fixed.csv` / `reference_best.csv`)

Fixed plan: Katumani, sow **15 Oct**, **4.22** plants/m², **0** N. Yields in **kg/ha** from APSIM on observed `katumani_<year>.met`.


| Year | Fixed yield | Best grid yield                                                   |
| ---- | ----------- | ----------------------------------------------------------------- |
| 2017 | 3429.36     | 6255.01                                                           |
| 2018 | 1383.54     | 6008.23                                                           |
| 2019 | 2345.69     | 5989.35                                                           |
| 2020 | 1794.60     | 5599.07                                                           |
| 2021 | 2918.54     | 5792.00                                                           |
| 2022 | 3062.97     | 6173.52                                                           |
| 2023 | 2817.31     | 5728.02                                                           |
| 2024 | 1215.56     | 5841.23                                                           |
| 2025 | —           | — (no grid until forecast + `build_reference_scores --year 2025`) |


Year **2025** evaluation season met may exist; **no** scored reference row yet because the **2025 SEAS5 member stack** is missing.

---



## Agent evaluation (so far)


| Run              | Model                     | Repeat | Locked plan          | Planning outcome                       | Observed-met yield (kg/ha) |
| ---------------- | ------------------------- | ------ | -------------------- | -------------------------------------- | -------------------------- |
| `2017_gemini_r1` | `models/gemini-2.5-flash` | 1      | 2017-10-15, 2.18, N0 | `p10_rejected` (expert/revision limit) | **3006.88**                |


- Forecast in run: `source=seas5`.
- Re-score side file `2017_gemini_r1_rescore.json`: **exact** match on yield and harvest date.
- **Qwen 2017**: not run — `Ollama was not found on PATH`.
- **Target batch**: 3 repeats × 9 years × 2 models = **54** runs (2025 included only after step 2 passes for 2025; **2026 never scored**).

---



## Eight-step plan vs status


| Step | Requirement                                    | Status                                                               |
| ---- | ---------------------------------------------- | -------------------------------------------------------------------- |
| 1    | Traceability on every run/score + tests        | **Done**                                                             |
| 2    | Forecasts 2017–2026 built and checked          | **2017–2024 PASS**; **2025–2026** waiting on CDS                     |
| 3    | 216 reference cells + checks                   | **192 done**; checks **FAIL**; re-score sample passes when run alone |
| 4    | Gemini + Qwen 2017 pilots, manual verification | **Gemini done**; **Qwen blocked**                                    |
| 5    | Full batch, resumable, scored                  | **In progress** (resume safe)                                        |
| 6    | `audit_runs.py` all pass                       | **Not done**                                                         |
| 7    | `build_results.py` + number check              | **Not done** (stale results doc)                                     |
| 8    | `meeting_brief.md`, doc sync, pytest, commit   | **Partial** (docs updated; brief/results pending)                    |


---



## Remaining work (commands)

Run from repo root in PowerShell (`.\.venv\Scripts\python.exe`). **One** CDS process: `.\.venv\Scripts\python.exe -u scripts\get_seas5.py` (log `outputs/logs/get_seas5.log`).

1. When `seas5_2025_daily.csv` and `seas5_2026_daily.csv` exist:
  - `scripts\build_forecast_summaries.py`
  - `scripts\check_forecast_inputs.py` → must **PASS** through 2026 (2026 summary/members only; never score 2026).
2. `scripts\build_reference_scores.py --year 2025` then full `check_reference_scores.py` → **216** cells, overall **PASS**.
3. Install **Ollama** + Qwen model; pilot `run_season.py --year 2017 --llm qwen --repeat 1 --out outputs\runs\2017_qwen_r1.json` and score.
4. `python -u scripts\run_evaluation_batch.py --repeats 3 --models gemini,qwen` until log shows OK/SKIP/FAIL for all intended jobs.
5. `scripts\audit_runs.py` → fix failures, repeat until pass or documented.
6. `scripts\build_results.py` → `scripts\check_results_doc.py` → `scripts\build_meeting_brief.py`.
7. Final `pytest -q` and local commit (do not push secrets or `data/` / `outputs/`).

---



## Unchanged by policy (supervisor)

Still in [TODO_edeal.md](TODO_edeal.md) §1–2: evaluation soil, option list, p10 rule (0.9× fixed), SEAS5 bias set, Sentinel use, APSIM-only scoring, etc. No change to `options.csv`, bias correction logic, prompts, or p10 threshold during this push.

---



## Risks and operational notes

- **CDS queue** — Only one `get_seas5.py` at a time; duplicate processes were killed when found. 2025/2026 may take hours.
- **APSIM runtime** — Global lock + `AGRISAGE_APSIM_WORKERS=1` makes batch + reference sequential; expect long wall times.
- **Gemini quota** — Batch pauses Gemini on 429 and continues Qwen when Ollama is available.
- **N120 = N0 at 1.1 density** — Reference check lists **19** cells where N fertilizer does not increase yield (APSIM behaviour at very low density); documented in `reference_checks.md`, not a script bug.
- **Do not commit** — `config/local.yaml`, `.env`, `.cdsapirc`, `data/`, `outputs/`.

---



## Related documents


| Document                                                           | Role                                   |
| ------------------------------------------------------------------ | -------------------------------------- |
| [evaluation_report_2026-12-08.md](evaluation_report_2026-12-08.md) | Shorter consolidated report            |
| [progress_2026-12-08.md](progress_2026-12-08.md)                   | Phase log + final summary table        |
| [decisions.md](decisions.md)                                       | Locked decisions (append-only)         |
| [TODO_edeal.md](TODO_edeal.md)                                     | Supervisor checklist + finish commands |


*Report generated 8 December 2026 from repo state, checks under* `outputs/checks/`*, and score files under* `outputs/scores/`*.*