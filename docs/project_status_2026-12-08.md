# Project status — thread handoff (8 December 2026)

This document summarizes work done in the Cursor thread that ran from early December 2026 through the yield investigation, and records **where the repo stands on 8 December 2026** on this machine. Older detail lives in companion files; this page is the entry point.

| Document | Role |
| --- | --- |
| [`docs/decisions.md`](decisions.md) | Locked evaluation and methodology choices |
| [`docs/agent_report.md`](agent_report.md) | 6 Dec handoff (partially stale — see **Stale notes** below) |
| [`docs/season_weather_apsim_report.md`](season_weather_apsim_report.md) | Season `.met` builder + 2017 reference APSIM run |
| [`docs/yield_check_2026-12-06.md`](yield_check_2026-12-06.md) | Why ~5 t/ha at 0 N in 2017; stress runs; proposals (not applied) |

`data/` and `outputs/` are gitignored. Paths below are on disk here unless noted.

---

## What the project is

**Agri-SAGE Kenya** — `forecast-maize-planning` at `D:\Research Projects\Maize Planning`, branch `main`, remote `https://github.com/chelone936/forecast-maize-planning.git`.

LLM agents plan one **Katumani** short-rains maize season per evaluation year. They may use only a **1 September** seasonal forecast. After the plan is locked, it is scored in **APSIM** against **observed** weather (CHIRPS rain, bias-corrected NASA POWER for temperature and radiation). Agents must not see weather or satellite on or after 1 September of the target year.

Site (`config/site.yaml`): lat −1.58, lon 37.24, elev 1600 m. Evaluation years **2017–2025** are in `docs/decisions.md` and `EVALUATION_YEARS` in `src/agrisage_data/seas5.py`.

**Environment:** Python 3.11+, `.venv`, tests `.\.venv\Scripts\python.exe -m pytest -q`. PowerShell — do not chain with `&&`.

---

## Work completed in this thread (chronological)

### 1. SEAS5 download resume fix (code only, uncommitted)

**Problem:** `scripts/get_seas5.py` stopped after saving 2017: `issue_date_problem` failed on scalar `numpy.datetime64`; queue-limit rows were treated as `failed` instead of `waiting`, so the loop exited without submitting the next year.

**Fix (local, not pushed):** `src/agrisage_data/seas5.py` — `np.atleast_1d` on issue time; queue-limit returns `waiting` when this pass cannot submit. `tests/test_seas5.py` updated.

**Outcome:** Downloader was run again; as of the last log line (`outputs/checks/seas5_combined.log`, **2026-12-07 01:05** local): **6 years downloaded**, **4 waiting**, **0 failed**.

### 2. Project handoff (`docs/agent_report.md`)

Written **6 December 2026** for the next agent: rules, data inventory, SEAS5 state at that time, gaps. Several sections are now **out of date** (met files, APSIM, SEAS5 counts) — use **this file** and the linked reports for current facts.

### 3. APSIM and Gemini local setup

- APSIM **2026.11** path set in gitignored `config/local.yaml` (forward slashes); `Models.exe` runs from repo scripts when configured.
- `src/agrisage_agents/llm.py`: `gemini_api_key()` reads `GEMINI_API_KEY` from the environment or `.env` / `config/.env` (not committed).

Real Gemini and real APSIM were used when explicitly needed for setup checks and the reference run; tests still mock network.

### 4. Season weather files + reference APSIM run (tasks 8–10)

Documented in [`docs/season_weather_apsim_report.md`](season_weather_apsim_report.md).

| Area | Change |
| --- | --- |
| `scripts/make_met.py` | `season_span`: **1 Jan Y → 31 Mar Y+1**; `--from-disk --start/--end` |
| `src/agrisage_data/weather.py` | CHIRPS `gee/chirps_YYYY.csv`; POWER glob; timestamp ranges |
| `src/agrisage_data/met.py` | Round daily values to 3 dp so `tav`/`amp` match checks |
| `src/agrisage_agents/simulator.py` | Clock end **Y+1-03-31**; strip **PostSimulationTools** / **ExcelInput** from copied DataStore so `Models.exe` does not fail on missing `MaizeObservations.xlsx` |

**Built on disk:** `data/processed/met/katumani_2017.met` … `katumani_2025.met` (+ legacy `katumani_2001.met`).

**Reference run:** `outputs/apsim/katumani_2017-10-15.apsimx` + `.db` — Katumani, sow **2017-10-15**, 4.22 plants/m², **0 kg N/ha**, weather `katumani_2017.met`. **5035 kg/ha** (`GrainWt` 503.49 g/m² × 10), harvest **2018-02-06**. Recorded in `docs/decisions.md` **2026-12-06**.

**Tests:** `tests/test_met.py` — season coverage, CHIRPS Oct–Dec sums, offset band, optional real-DB yield band **500–5500 kg/ha** if `.db` present.

### 5. Yield investigation (report only)

Documented in [`docs/yield_check_2026-12-06.md`](yield_check_2026-12-06.md).

**Question:** Why ~**5 t/ha** with **0 kg N/ha** and only **~223 mm** Oct–Dec rain in 2017?

**Method:** Copies under `outputs/apsim/yield_check/` only (`run_yield_investigation.py`, `summarize_dbs.py`). No changes to `data/raw/apsim/Maize.apsimx`, pipeline initial conditions, `options.csv`, or test bands.

**Findings (short):**

- **`[Maize].Leaf.Fn` ≈ 1.0** every post-sow day — **N stress does not limit** growth at 0 N.
- **~104 kg N/ha** mineral NO₃ at sowing (`sum([NO3].kgha)`), up from **~39** on 2017-01-01 — pre-season mineralization + experiment residue/organic matter.
- **120 kg N/ha** → **5479 kg/ha** (+444 kg/ha); planner N will show a **small** APSIM spread unless soil/clock/fallow changes.
- Water: mild **Fw** stress in 2017/2022; **2019** wet season had **lower** yield — water alone does not explain high 2017 yield.
- **Hypothesis (generous inherited soil N + Jan–Oct clock)** — **supported**.

**Blocked on review:** Proposed soil N, residue, or clock adjustments are **not applied**.

### 6. Full test suite (8 December 2026)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

**Result:** **61 passed** (no skips).

---

## Current state snapshot

### Git

| Item | State |
| --- | --- |
| **HEAD** | `4016309` — *Describe the 2017-2025 evaluation, Gemini, and APSIM* (2026-12-02) |
| **Committed since HEAD** | Nothing from this thread |
| **Modified (uncommitted)** | `.gitignore`, `docs/decisions.md`, `scripts/make_met.py`, `src/agrisage_agents/llm.py`, `simulator.py`, `src/agrisage_data/chirps.py`, `met.py`, `seas5.py`, `weather.py`, multiple `tests/*` |
| **Untracked docs** | `docs/agent_report.md`, `docs/season_weather_apsim_report.md`, `docs/yield_check_2026-12-06.md`, **this file** |

Do **not** push or commit unless the user asks.

### SEAS5 (evaluation forecast)

| Year | Combined GRIB on disk | Daily CSV | Latest row in `requests.json` |
| ---: | --- | --- | --- |
| 2017–2022 | `seas5_YYYY_09.grib` (~2.94 MB each) | `seas5_YYYY_daily.csv` | `downloaded`, system 51, `checked: true` |
| 2023 | not yet | not yet | `submitted`, system 51 |
| 2024–2026 | not yet | not yet | earlier queue rejects; retry via same script |

**Continue (one process):**

```powershell
.\.venv\Scripts\python.exe -u scripts\get_seas5.py
```

Do not start a second downloader. Do not delete finished GRIBs or re-request years already on disk.

**Not built yet:** `seas5_<year>.json` tercile/summary per season; `run_season.py` still labels forecast **`demo`** until those exist.

### Observed weather

| Source | Coverage (evaluation-relevant) |
| --- | --- |
| CHIRPS GEE point | `data/raw/chirps/gee/chirps_2017.csv` … `chirps_2025.csv` (annual files) |
| NASA POWER | Extended file through **2026** used for 2025 season met (see season report) |
| APSIM `.met` | `katumani_2017.met` … `katumani_2025.met` (455–456 days each) |

Rain in `.met` files is CHIRPS; `maxt`/`mint`/`radn` are offset-corrected POWER; header lat **−1.58**.

### APSIM evaluation plumbing

| Item | Status |
| --- | --- |
| `write_plan_file` / `run_plan` | Copies **JMW2Katumani** only; one sow + one `Fertiliser.Apply`; clock Jan 1 → **Mar 31** next year |
| Yield | Last `HarvestReport.GrainWt` × **10** → kg/ha (g/m² confirmed on reference `.db`) |
| Reference output | `outputs/apsim/katumani_2017-10-15.db` |
| Yield check artifacts | **19 files** under `outputs/apsim/yield_check/` (investigation scripts, `.apsimx`, `.db`, `y2017_presow_daily.csv`) |
| `config/options.csv` | Still **empty** allowed values — rule check only enforces density ≤ 4.5 |
| `config/options.proposed.csv` | Draft: Katumani only, sow 15 Oct–30 Nov, density 1.1/2.18/4.22, N 0 or 120 |
| `scripts/score_run.py` | **TODO** — not wired into coordinator |
| p10 yield rejection threshold | **Unset** |

### Sentinel and other data

Unchanged from [`docs/agent_report.md`](agent_report.md): processed NDVI/S1 tables through **2026-12-02**; supervisor figures under `outputs/meeting/`. SEAS5 rain figure may still reflect only early years — redraw when 2017–2025 daily files are complete.

### Agent pipeline

- Default: **canned** LLM + **stub** or real APSIM via flags on `scripts/run_season.py`.
- Coordinator: climate → planner → rules → expert → simulator (≤3 revision rounds).
- Saved runs under `outputs/runs/` are still **2015** demo JSONs, not 2017–2025 evaluation runs.

---

## Open issues and review queue

1. **Yield realism for scoring** — 0 N gives ~5 t/ha because inherited soil fertility and Jan–Oct spin-up dominate; see yield check doc. Supervisor should approve any change to initial N, organic/residue, or clock start before evaluation runs.
2. **Test yield cap** — `test_real_apsim_2017_yield_and_harvest_date` allows **5500** kg/ha; written sanity note mentioned 4000 — policy choice.
3. **SEAS5** — Finish **2023–2026** download; build per-year JSON summaries; refresh meeting figures.
4. **options.csv** — Copy from proposed draft after sign-off.
5. **score_run.py** — Implement yield-based scoring; set p10 threshold after yield distribution is trusted.
6. **Supervisor confirmation** — APSIM-only judging vs trials; sowing window; accept ~5 t/ha reference or recalibrate soil.
7. **Commit** — Substantial local diff (SEAS5, met, simulator, tests, decisions) is **uncommitted**.

---

## Stale notes (do not trust without re-checking)

| Source | Stale claim | Current fact |
| --- | --- | --- |
| `docs/agent_report.md` | No `katumani_2017.met`; APSIM never run | Nine season mets built; reference `.db` exists |
| `docs/agent_report.md` | SEAS5 only 2017–2018 on disk | **2017–2022** GRIBs + daily CSVs; 2023 submitted |
| `docs/agent_report.md` | 56 passed, met test skipped | **61 passed**, met season tests active |
| `outputs/checks/seas5.md` | SEAS5 not downloaded | Ignore; use log + disk |
| `config/findings.md` (top bullet) | Earth Engine login failed | GEE works with project in `config/local.yaml` |

---

## Rules for continued work

- Do not print `config/local.yaml`, `.cdsapirc`, or API keys.
- Do not edit `data/raw/apsim/Maize.apsimx` or `KATUMANI.MET` for experiments — use copies under `outputs/apsim/`.
- Do not restart `scripts/get_seas5.py` casually if another instance is polling CDS.
- Do not call Gemini in tests; real calls only when the user asks.
- `docs/decisions.md` (2026-12-02) stands unless the user reopens a topic.

---

## Reproduce key artifacts

**Tests:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

**Season met (2017–2025):**

```powershell
.\.venv\Scripts\python.exe scripts\make_met.py --from-disk --start 2017 --end 2025
```

**Reference APSIM 2017 plan (requires `apsim_bin`):**

```powershell
.\.venv\Scripts\python.exe -c "from agrisage_agents.schemas import Plan; from agrisage_agents.simulator import run_plan; from agrisage_data.site import ROOT; p=Plan(variety='Katumani', sowing_date='2017-10-15', density_per_m2=4.22, fertilizer_n_kg_ha=0, rationale='ref'); print(run_plan(p, weather_files=[str(ROOT/'data/processed/met/katumani_2017.met')]))"
```

**Yield investigation:**

```powershell
.\.venv\Scripts\python.exe outputs\apsim\yield_check\run_yield_investigation.py
.\.venv\Scripts\python.exe outputs\apsim\yield_check\summarize_dbs.py
```

**SEAS5 resume:**

```powershell
.\.venv\Scripts\python.exe -u scripts\get_seas5.py
```

---

## Summary one-liner

The pipeline can build **season-length APSIM weather**, run **real APSIM** with confirmed **g/m² → kg/ha** scaling, and the **2017 reference yield (~5 t/ha at 0 N)** is explained by **non-limiting soil N at sowing**; **evaluation is not ready** until SEAS5 **2023–2026**, forecast JSONs, **options/scoring**, and likely **soil initial-condition** decisions are settled after supervisor review.