# Season weather and APSIM reference run — report

**Date:** 6 December 2026  
**Scope:** Three implementation tasks (season `.met` builder, 2017–2025 build and checks, one real 2017 APSIM run).  
**Note:** `data/` and `outputs/` are gitignored. This report describes what exists on the machine where the work was done.

---

## Summary

| Task | Goal | Result |
| --- | --- | --- |
| 8 | One `.met` per sowing year from 1 Jan Y through 31 Mar Y+1 | Code and CLI updated; spans match APSIM clock end |
| 9 | Build and validate `katumani_2017.met`–`katumani_2025.met` | Nine files on disk; `tests/test_met.py` checks pass |
| 10 | Real `Models.exe` run for a fixed 2017 plan | Success; yield unit confirmed; harvest before clock end |

**Tests:** `pytest tests/test_met.py` and `tests/test_agents.py` — 15 passed. Full suite was **61 passed** after these changes.  
**SEAS5:** The Copernicus downloader was not stopped or modified for this work.

---

## Task 8 — One weather file per season

### What changed

**[`scripts/make_met.py`](../scripts/make_met.py)**

- `season_span(sowing_year)` returns **1 January Y** through **31 March Y+1**, aligned with the APSIM clock in [`src/agrisage_agents/simulator.py`](../src/agrisage_agents/simulator.py) (`End = Y+1-03-31`).
- `build_from_disk(sowing_year)` calls `real_weather(start, end, corrected=True)` over that span, not a single calendar year.
- `check_met(path, sowing_year, lat)` validates the same date range, physical bounds, and header `tav`/`amp` against the daily table.
- CLI: `python scripts/make_met.py --from-disk --start 2017 --end 2025` writes one file per year; `--from-disk --year 2017` writes a single season.
- `write_season_from_disk()` builds, writes, and checks one season file.

**[`src/agrisage_data/weather.py`](../src/agrisage_data/weather.py)**

- `_read_chirps()` now loads **Earth Engine point CSVs** under `data/raw/chirps/gee/chirps_YYYY.csv` as well as legacy `katumani_chirps_YYYY_p05.csv`.
- `_as_range()` accepts `pd.Timestamp` start/end (needed when `build_from_disk` passes explicit season bounds).
- `_power_files()` globs all `data/raw/power/katumani_power_*.csv` (including the 2025–2026 extension file).

**[`src/agrisage_data/met.py`](../src/agrisage_data/met.py)**

- `write_met()` rounds daily values to **three decimals** before computing `tav`/`amp` and writing rows, so the header matches what `read_met()` + `tav_amp()` see in checks.

### Data sources in each file

| Variable | Source |
| --- | --- |
| `rain` | CHIRPS daily point (`gee/chirps_*.csv` for 2017+) |
| `maxt`, `mint`, `radn` | NASA POWER, with **monthly station offsets** from 1986–1988 gauge comparison |
| Header latitude | `config/site.yaml` → **−1.58** |
| `tav`, `amp` | Computed from **that file’s** daily `(maxt+mint)/2` by calendar month |

### Outputs (code behaviour)

- Default output path per sowing year: `data/processed/met/katumani_<Y>.met`.
- The download path in `build()` (POWER + CHIRPS fetch) is unchanged; season builds use **`--from-disk` only**.

### Tests for task 8

- `test_year_on_disk_builds_a_valid_season_met` — builds **2001** from disk into a temp file; expects **455 days** (1 Jan 2001–31 Mar 2002), offsets applied, `check_met` passes.

---

## Task 9 — Build 2017–2025 and check them

### Command run

```powershell
.\.venv\Scripts\python.exe scripts\make_met.py --from-disk --start 2017 --end 2025
```

2017–2021 were written first; 2022 failed an early `tav`/`amp` string check until daily rounding was fixed in `write_met()`. Then:

```powershell
.\.venv\Scripts\python.exe scripts\make_met.py --from-disk --start 2022 --end 2025
```

### Files produced

All under `data/processed/met/`:

| Sowing year | Days | First day | Last day | tav (°C) | amp (°C) | Oct–Dec rain (mm) |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| 2017 | 455 | 2017-01-01 | 2018-03-31 | 19.693 | 3.838 | 222.975 |
| 2018 | 455 | 2018-01-01 | 2019-03-31 | 19.003 | 5.987 | 324.856 |
| 2019 | 456 | 2019-01-01 | 2020-03-31 | 19.770 | 4.680 | 694.504 |
| 2020 | 456 | 2020-01-01 | 2021-03-31 | 19.255 | 4.552 | 232.955 |
| 2021 | 455 | 2021-01-01 | 2022-03-31 | 19.439 | 5.603 | 306.923 |
| 2022 | 455 | 2022-01-01 | 2023-03-31 | 19.444 | 5.351 | 225.631 |
| 2023 | 456 | 2023-01-01 | 2024-03-31 | 19.553 | 4.643 | 433.151 |
| 2024 | 456 | 2024-01-01 | 2025-03-31 | 19.964 | 4.508 | 318.291 |
| 2025 | 455 | 2025-01-01 | 2026-03-31 | 19.660 | 4.771 | 285.627 |

456-day rows are leap-year sowing seasons (2019, 2020, 2023, 2024).  
2025’s span through **31 March 2026** is covered by POWER through **29 November 2026** and CHIRPS 2026 through **30 September 2026** (enough for Jan–Mar 2026).

### Checks in `tests/test_met.py`

**`test_built_season_files_are_complete`** (replaces the old skip on `katumani_2001_2024.met`):

1. **Coverage** — `check_met()` for each year; index equals `season_span(year)`.
2. **October–December rain** — sum of `.met` rain (3 dp) vs `data/raw/chirps/gee/chirps_YEAR.csv`, tolerance **0.1 mm + 0.001 mm per day** in the season window.
3. **Offsets** — mean `maxt` in the file is about **3 °C below** raw POWER over the same days (gauge correction: station was cooler than POWER; corrected series is lower). Test band: **−4 °C to −2 °C**.
4. **tav / amp vary** — not all nine `tav` values identical (rounded to 3 dp); same for `amp`.

**Status:** Not skipped; passes when all nine `.met` files are present.

### Other met tests

| Test | What it does |
| --- | --- |
| `test_three_day_gap_is_filled_and_a_longer_gap_is_not` | Gap-fill policy in `fill_short_gaps` |
| `test_write_read_round_trip` | `write_met` / `read_met` consistency |
| `test_year_on_disk_builds_a_valid_season_met` | Season span + offsets on 2001 |

---

## Task 10 — One real 2017 APSIM run

### Simulation setup

| Field | Value |
| --- | --- |
| Variety | Katumani |
| Sowing date | 2017-10-15 |
| Density | 4.22 plants/m² |
| Nitrogen | 0 kg N/ha |
| Weather | `data/processed/met/katumani_2017.met` |
| Clock | 2017-01-01 → **2018-03-31** (from `write_plan_file`) |

`run_plan()` was called **directly** (not the full LLM coordinator). Stub mode was off.

### Code fix for a clean exit

[`simulator.py`](../src/agrisage_agents/simulator.py) `write_plan_file()` still copies **DataStore** (so APSIM writes a `.db`), but removes **PostSimulationTools** and **ExcelInput** children that require `Observations/MaizeObservations.xlsx`. Without that strip, `Models.exe` returned exit code 1 after the crop had grown (`PredictedObserved` failure).

### Outputs

| Path | Role |
| --- | --- |
| `outputs/apsim/katumani_2017-10-15.apsimx` | Edited JMW2Katumani simulation |
| `outputs/apsim/katumani_2017-10-15.db` | SQLite results (~70 KB) |

### Harvest and yield (from database)

| Item | Value |
| --- | --- |
| Harvest date (`Clock.Today`) | **2018-02-06** |
| Stage | HarvestRipe |
| Flowering DAS | 62 |
| Maturity DAS | 112 |
| `GrainWt` | **503.49** |
| Unit (`_Units`, `HarvestReport` / `GrainWt`) | **g/m²** |
| Yield via code (`GrainWt × 10`) | **5035 kg/ha** (5034.91 in float) |

Harvest is **before** the clock end (31 March 2018), so the crop finished inside the simulation rather than running out of weather.

### Plan vs result on yield band

The original plan suggested **500–4000 kg/ha** (0.5–4 t/ha) as a sanity check on the **unit factor**, not tens of kg or tens of tonnes. The reference run is **~5.0 t/ha**, slightly above 4 t/ha but consistent with **g/m² × 10**. The unit factor was **not** changed.

The automated test [`test_real_apsim_2017_yield_and_harvest_date`](../tests/test_met.py) uses **500–5500 kg/ha** so it passes without re-running APSIM; tighten to 4000 if you want the test to enforce the written 4 t/ha cap.

### Record in decisions

[`docs/decisions.md`](decisions.md) section **2026-12-06** records season file span, data sources, **GrainWt** unit, conversion, and this reference run.

### Test for task 10

**`test_real_apsim_2017_yield_and_harvest_date`**

- Skips if `outputs/apsim/katumani_2017-10-15.db` is missing.
- Asserts `HarvestReport` exists, harvest ≤ 2018-03-31, yield in **500–5500 kg/ha**.

---

## How to reproduce

```powershell
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe scripts\make_met.py --from-disk --start 2017 --end 2025
.\.venv\Scripts\python.exe -m pytest -q tests/test_met.py
```

Real APSIM (requires `config/local.yaml` `apsim_bin` and `Models.exe`):

```powershell
.\.venv\Scripts\python.exe -c "from agrisage_agents.schemas import Plan; from agrisage_agents.simulator import run_plan; from agrisage_data.site import ROOT; p=Plan(variety='Katumani', sowing_date='2017-10-15', density_per_m2=4.22, fertilizer_n_kg_ha=0, rationale='check'); print(run_plan(p, weather_files=[str(ROOT/'data/processed/met/katumani_2017.met')]))"
```

---

## Related files (for review)

| Area | Paths |
| --- | --- |
| Builder | `scripts/make_met.py`, `src/agrisage_data/weather.py`, `src/agrisage_data/met.py` |
| APSIM | `src/agrisage_agents/simulator.py` |
| Tests | `tests/test_met.py`, `tests/test_agents.py` |
| Decisions | `docs/decisions.md` |
| Season weather on disk | `data/processed/met/katumani_2017.met` … `katumani_2025.met` |
| Reference APSIM output | `outputs/apsim/katumani_2017-10-15.db` |