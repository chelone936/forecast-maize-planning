# Agri-SAGE Kenya — project status (12 December 2026)

Status of `forecast-maize-planning` on this machine as of 12 December 2026. Locked choices stay in [decisions.md](decisions.md). Day-to-day commands stay in [README.md](../README.md). The supervisor list stays in [TODO_edeal.md](TODO_edeal.md).

This file replaces the 8 December status pages for “where things stand now.” Those pages still describe the work that finished that afternoon. They were written before the 2025 SEAS5 file arrived that evening. See [Which older docs to trust](#which-older-docs-to-trust).

---

## Executive summary

| Area | Status |
| --- | --- |
| **Code** | Local `main` at `05e495e` (8 Dec 2026, 17:32). Working tree clean aside from untracked docs. No commits since then. |
| **Tests** | **101 passed, 1 failed** (`pytest -q`, 12 Dec 2026). The failure is `tests/test_p10.py::test_member_met_has_no_observed_rain_after_issue`. On 8 Dec, before the 2025 daily file existed, the suite was **102 passed**. |
| **Reference grid** | **216/216** cells on observed weather, 2017–2025. [outputs/checks/reference_checks.md](../outputs/checks/reference_checks.md) **PASS** (written 8 Dec, 14:51). |
| **Gemini batch** | **24/24** scored runs for 2017–2024 × 3 repeats. **2025 agent runs not started.** |
| **Audit** | [outputs/checks/audit.md](../outputs/checks/audit.md) **PASS** (24 pairs, 8 Dec 17:31). |
| **Results** | [results_2026-12-08.md](results_2026-12-08.md) and [outputs/results/summary.json](../outputs/results/summary.json). Gemini mean **42.18%** of the best grid yield; fixed N0 plan **40.4%**; leave-one-out static plan **98.57%**. |
| **SEAS5** | Daily CSV **2017–2025** on disk. **2026** request is `submitted` and the downloader is **not running**. Summaries and 25 member weather files exist for **2017–2024 only**. |
| **Forecast check file** | [outputs/checks/forecast_inputs.md](../outputs/checks/forecast_inputs.md) is **stale**. It still says the 2025 and 2026 daily CSVs are missing. The 2025 file has been on disk since 8 Dec, 20:07. |
| **Qwen / Claude** | On hold. Ollama is not on PATH. Claude provider is not in the batch. |
| **GitHub** | Remote is `https://github.com/chelone936/forecast-maize-planning.git`. `main` has **no upstream**. This machine has **no** `origin` refs, so whether these commits are on GitHub was not confirmed. |

Headline: the 2017–2024 Gemini evaluation, the 2017–2025 observed reference grid, the audit, and the results note are done. The open scientific step is the **2025 forecast stack** (summary, member weather, p10 cache, three Gemini repeats), then a results rebuild. **2026 is forecast-only and is never scored.**

---

## What changed after the 8 December write-ups

Nothing in git changed after `05e495e`. The disk did.

| Time (local) | What happened |
| --- | --- |
| 8 Dec, 11:44 | Forecast summaries and 25 member `.met` files built for **2017–2024**. Leave-one-out years in those JSON files do **not** include 2025. |
| 8 Dec, 14:51 | Reference checks **PASS**, including the 2025 observed-weather grid (no SEAS5 required for that grid). |
| 8 Dec, 15:02–17:26 | Gemini repeats finished. Batch log ends with `OK 2024 gemini r3`. Three `PENDING 2025 forecast not ready` lines. |
| 8 Dec, 17:31–17:32 | Audit pass, final results, meeting brief. Last commit. |
| 8 Dec, 20:07 | `data/processed/forecasts/seas5_2025_daily.csv` written (230,613 bytes). Log: 2025 Oct–Dec member rain extracted; **downloaded 9, waiting 1, failed 0**. |
| 8 Dec, 20:09 | Last line of `outputs/logs/get_seas5_err.log`. Same counts. No later log line. |
| 9–11 Dec | No new data files, scores, or commits. |
| 12 Dec, ~01:48 | Status check ran `pytest`. One test failed (below). The same run called `build_evaluation_summary(2017)` against the live data folder and rewrote `seas5_2017.json` and `seas5_2017_corrected.csv` so that 2025 entered the leave-one-out set. Those two files were **rebuilt without the 2025 daily CSV and put back** to the 8 Dec sizes (**1003** and **244,169** bytes) and to `years_used` **2018–2024**. Their timestamps are now 12 Dec because of that restore. |

`requests.json` (updated 8 Dec 20:09): 2017–2025 `downloaded` and `checked: true`; **2026 `submitted`**. No `get_seas5.py` process is running.

---

## Evaluation results (unchanged since 8 Dec 17:30)

Source: `outputs/results/summary.json`. Yield is still the primary score. Net return uses the 2026 prices in `config/economics.yaml` on every season.

| Year | Oct–Dec rain (mm) | Fixed N0 | Best grid | LOO static | Gemini mean yield | % of best (yield) | % of best (net) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2017 | 222.98 | 3429.36 | 6255.01 | 6058.69 | 3390.62 | 54.21 | 64.87 |
| 2018 | 324.86 | 1383.54 | 6008.23 | 6008.23 | 2833.49 | 47.16 | 50.01 |
| 2019 | 694.50 | 2345.69 | 5989.35 | 5989.35 | 1039.43 | 17.35 | 20.95 |
| 2020 | 232.95 | 1794.60 | 5599.07 | 5599.07 | 1726.42 | 30.83 | 37.77 |
| 2021 | 306.92 | 2918.54 | 5792.00 | 5607.62 | 3671.33 | 63.39 | 69.87 |
| 2022 | 225.63 | 3062.97 | 6173.52 | 6173.52 | 2907.67 | 47.10 | 56.51 |
| 2023 | 433.15 | 2817.31 | 5728.02 | 5728.02 | 3344.67 | 58.39 | 63.87 |
| 2024 | 318.29 | 1215.56 | 5841.23 | 5458.40 | 1107.89 | 18.97 | 23.02 |
| 2025 | 285.63 | 2634.67 | 5912.23 | 5912.23 | — | — | — |

Yields are kg/ha. Fixed plan: Katumani, sow 15 Oct, 4.22 plants/m², 0 kg N/ha, evaluation soil, observed `katumani_<year>.met`.

- **Gemini** (24 runs): mean **42.18%** of the best grid yield, **48.36%** of the best primary net return. Outcomes: **locked 22**, **p10_rejected 2**, rules failed 0.
- **Fixed N0** mean share of the best grid yield: **40.4%**. Gemini is only a little above that fixed plan.
- **Leave-one-out static plan** (cell chosen from the other years): mean **98.57%** of the best yield. The winning cell is **30 Nov, 4.22 plants/m², 120 kg N/ha** in **6 of 9** years. Detail: [outputs/checks/grid_analysis.md](../outputs/checks/grid_analysis.md).
- Weak agent years: **2019** (all three repeats locked the same plan, **1039.43** kg/ha) and **2024** (mean **1107.89** kg/ha). Strongest: **2021** (63% of best).
- Reference check lists **22** cells at **1.1 plants/m²** where N120 yield equals N0. It treats that as expected APSIM behaviour. **0** failures at 2.18 or 4.22 plants/m².

### Scored Gemini runs

Model `models/gemini-2.5-flash`. Observed-weather yield in kg/ha. Plans that failed the p10 gate were still scored.

| Run | Outcome | Sowing | Plants/m² | N (kg/ha) | Yield |
| --- | --- | --- | ---: | ---: | ---: |
| 2017 r1 | p10_rejected | 2017-10-15 | 2.18 | 0 | 3006.88 |
| 2017 r2 | locked | 2017-11-15 | 4.22 | 0 | 3846.38 |
| 2017 r3 | locked | 2017-11-30 | 2.18 | 0 | 3318.59 |
| 2018 r1 | locked | 2018-11-30 | 4.22 | 120 | 6008.23 |
| 2018 r2 | locked | 2018-11-30 | 2.18 | 0 | 1246.12 |
| 2018 r3 | locked | 2018-11-30 | 2.18 | 0 | 1246.12 |
| 2019 r1–r3 | locked | 2019-11-30 | 2.18 | 0 | 1039.43 |
| 2020 r1–r3 | locked | 2020-11-30 | 2.18 | 0 | 1726.42 |
| 2021 r1 | locked | 2021-11-30 | 2.18 | 0 | 2648.53 |
| 2021 r2 | locked | 2021-11-30 | 4.22 | 120 | 5607.62 |
| 2021 r3 | locked | 2021-11-05 | 2.18 | 0 | 2757.85 |
| 2022 r1–r3 | locked | 2022-11-30 | 2.18 | 0 | 2907.67 |
| 2023 r1 | p10_rejected | 2023-11-01 | 4.22 | 0 | 2575.88 |
| 2023 r2 | locked | 2023-11-01 | 4.22 | 120 | 4640.83 |
| 2023 r3 | locked | 2023-10-15 | 4.22 | 0 | 2817.31 |
| 2024 r1 | locked | 2024-10-15 | 2.18 | 0 | 1167.64 |
| 2024 r2 | locked | 2024-11-30 | 2.18 | 0 | 988.40 |
| 2024 r3 | locked | 2024-10-15 | 2.18 | 0 | 1167.64 |

**21 of 24** runs chose **0 kg N/ha**. **18 of 24** chose **2.18** plants/m². **3** runs chose 120 kg N/ha (2018 r1, 2021 r2, 2023 r2). 2018 r1 matches that year’s best grid cell (**6008.23** kg/ha). Repeats 2 and 3 in 2018 fell to **1246.12**.

---

## Pipeline

```mermaid
flowchart LR
  subgraph done [Done]
    Grid[Observed grid 2017-2025]
    Gem[Gemini 2017-2024 x3]
    Audit[Audit PASS]
    Results[Results and brief]
  end
  subgraph open [Open]
    Sum[2025 summary and 25 member mets]
    Rebuild[Rebuild 2017-2024 leave-one-out with 2025]
    P10[2025 member p10 cache]
    Batch[Gemini 2025 x3]
    Y2026[SEAS5 2026 download]
  end
  Sum --> P10 --> Batch --> Results2[Rebuild results]
  Rebuild --> Sum
  Y2026 --> ForecastOnly[Forecast only, never scored]
```

| Step | State on 12 Dec |
| --- | --- |
| Traceability on runs and scores | Done for the 24 Gemini scores |
| SEAS5 daily 2017–2026 | **2017–2025 present.** **2026 submitted, not downloaded.** Downloader stopped. |
| Summaries and member weather | **2017–2024** built **before** the 2025 daily CSV. **No** `seas5_2025.json`. **No** `data/processed/met/seas5/2025/`. |
| Reference grid on observed weather | **216** JSON cells under `outputs/scores/grid/`. Checks **PASS**. |
| 2025 p10 member cache | **No** `reference_fixed_members_2025.json`. Caches exist for 2017–2024. |
| Agent batch | 2017–2024 Gemini complete. 2025 marked pending in `outputs/runs/evaluation_batch.log`. Qwen attempts in that log failed: Ollama was not on PATH. |
| Audit, results, brief | Written for the 24-run set. Brief “Next steps” still says to finish Gemini repeats 1–3. Those repeats are already done. |
| 2026 scoring | Out of scope until the short rains end. |

Observed season files `katumani_2017.met` through `katumani_2025.met` are on disk (built 6 Dec).

---

## Tests

```text
.\.venv\Scripts\python.exe -m pytest -q --tb=line
1 failed, 101 passed in 90.06s
```

Failure: `test_member_met_has_no_observed_rain_after_issue`. It rebuilds the 2017 leave-one-out correction from **every** `seas5_*_daily.csv` now on disk, including 2025, and compares 1 Sep–31 Dec 2017 rain in `data/processed/met/seas5/2017/member_00.met`. That member file was written at **11:44 on 8 Dec**, when 2025 was not in the correction. The first mismatch is **0.253** mm in the file versus **0.295** mm from a fresh correction. This is a stale member-weather file against a larger hindcast set. It is not a reading of observed rain after 1 September inside the member file from the 8 Dec build.

`tests/test_seas5.py::test_monthly_summary_leaves_target_year_out_of_years_used` calls `build_evaluation_summary` on the first real daily year and writes `data/processed/forecasts/seas5_2017.json` and the corrected CSV. That is why the status-check pytest rewrote those files. They were restored as described above. The test should write under `tmp_path` before the next full run.

Pytest also wrote, as side effects, `outputs/runs/2015_20261212T014753.json` (canned 2015 demo, `source=demo`) and a 2017 fixed-plan APSIM copy under `outputs/apsim/katumani_2017-10-15_d4p22_n0_sevaluation_m00.*`. Those are not evaluation scores.

---

## Git

| Item | State |
| --- | --- |
| HEAD | `05e495e` — Tighten final meeting brief wording after batch completion |
| Parent | `1cb7631` — Complete Gemini 2017–2024 batch; audit pass and final results |
| Branch | `main`, no upstream |
| Remote | `origin` → `https://github.com/chelone936/forecast-maize-planning.git` |
| Tracked dirt | None |
| Untracked | `docs/full_evaluation_report_2026-12-08.md` (mid-day 8 Dec snapshot: 192 grid cells, one Gemini run). This status file. |

Recent commits that the mid-day 8 Dec report does not cover: `0ac8563`, `8224953`, `1cb7631`, `05e495e` (economics, full grid, 24-run results, audit, brief).

---

## Still open

Run from the repo root with `.\.venv\Scripts\python.exe`. Keep **one** CDS process.

1. Resume the downloader until 2026 is collected. Do not start a second one.

   ```powershell
   .\.venv\Scripts\python.exe -u scripts\get_seas5.py
   ```

   Log: `outputs/logs/get_seas5_err.log` (the empty `outputs/logs/get_seas5.log` is not the live log). 2026 is forecast-only.

2. Rebuild summaries and member weather so every year that has a daily CSV, including 2025, uses the same leave-one-out set. The current 2017–2024 JSON files omit 2025, and `build_forecast_summaries.py` **skips** a year once a summary and 25 member files exist. A plain re-run will skip 2017–2024 and only add 2025. Updating the older years means rebuilding those outputs, not relying on the skip.

   ```powershell
   .\.venv\Scripts\python.exe scripts\build_forecast_summaries.py
   .\.venv\Scripts\python.exe scripts\check_forecast_inputs.py
   ```

3. After 2025 member weather exists, build the 2025 member-yield cache (p10). The observed 2025 grid is already in `reference_grid.csv`.

4. Resume the batch. It skips valid scores, so 2017–2024 stay put. 2025 runs when the forecast check can see that year.

   ```powershell
   .\.venv\Scripts\python.exe -u scripts\run_evaluation_batch.py --repeats 3 --models gemini
   ```

5. Re-run audit, results, the results-doc check, and the meeting brief so 2025 is in the tables and the brief no longer says the 2017–2024 repeats are unfinished.

6. Isolate `test_monthly_summary_leaves_target_year_out_of_years_used` from `data/processed/forecasts/` so `pytest` stops rewriting the 2017 summary.

7. Qwen needs Ollama and a pulled model. Claude needs a provider and a key. Both stay out of the batch until then (`docs/decisions.md`, evaluation model scope).

### Still waiting on the supervisor

Unchanged from [TODO_edeal.md](TODO_edeal.md): evaluation soil, option list, p10 rule (0.9 × fixed reference), SEAS5 bias set, Sentinel as climate context only, and whether **yield or net return** is the primary score. Prompts still do not include the KES break-even for 120 kg N.

---

## Which older docs to trust

| Document | Use it for |
| --- | --- |
| **This file** | Current status, 12 Dec 2026 |
| [results_2026-12-08.md](results_2026-12-08.md), [meeting_brief.md](meeting_brief.md) | Numbers for the finished 24-run Gemini set. Brief “Next steps” is leftover wording. |
| [progress_2026-12-08.md](progress_2026-12-08.md) | End-of-afternoon 8 Dec snapshot. It still says the next step is “when `seas5_2025_daily.csv` exists.” That file exists. Summaries do not. |
| [decisions.md](decisions.md) | Locked method |
| [full_evaluation_report_2026-12-08.md](full_evaluation_report_2026-12-08.md), [evaluation_report_2026-12-08.md](evaluation_report_2026-12-08.md), [project_status_2026-12-08.md](project_status_2026-12-08.md) | History of earlier the same day (192 cells, batch still running, or the morning handoff). The grid, batch, audit, and results moved past those pages before 17:32. |
| [outputs/checks/forecast_inputs.md](../outputs/checks/forecast_inputs.md) | Do not treat the 2025/2026 lines as current. Re-run `check_forecast_inputs.py` after the summary rebuild. |

---

*Checked 12 December 2026 from `git log`, `outputs/scores/`, `outputs/results/summary.json`, `outputs/checks/`, `data/processed/forecasts/`, `data/raw/seas5/requests.json`, `outputs/logs/get_seas5_err.log`, and `pytest -q`.*
