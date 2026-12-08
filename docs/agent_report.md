# Project status for review — 6 December 2026

**Superseded (8 December 2026):** use [`docs/project_status_2026-12-08.md`](project_status_2026-12-08.md), [`docs/progress_2026-12-08.md`](progress_2026-12-08.md), and [`docs/decisions.md`](decisions.md).

This file replaces the 28 November stub that used to live here. It is a handoff for another agent. It describes the repo as checked on 6 December 2026. Data under `data/` and `outputs/` is gitignored, so a clone does not contain it. The facts below were read from this machine.

## What the project is

Agri-SAGE Kenya. Repository `https://github.com/chelone936/forecast-maize-planning.git`, branch `main`, folder `D:\Research Projects\Maize Planning`.

LLM agents plan one Katumani maize season for the short rains (October–December). The only forecast they may use is issued on 1 September. After the plan is locked, it is meant to be judged in APSIM against observed weather. The agents must not see weather or satellite data on or after 1 September of the target year.

Site, from `config/site.yaml`: latitude −1.58, longitude 37.24, elevation 1600 m. `study_years` in that file is still `[2001, 2024]`. The evaluation seasons are not stored there. They are in `docs/decisions.md` and in `EVALUATION_YEARS` in `src/agrisage_data/seas5.py`.

Python is at least 3.11. The virtual environment is `.venv`. Tests: `.\.venv\Scripts\python.exe -m pytest -q`. The shell is PowerShell. Do not chain commands with `&&`.

## Rules for the next agent

- Do not push. Do not change git remotes or git config.
- Do not commit unless the user asks. The SEAS5 fix below is still uncommitted on purpose.
- Do not write keys, tokens, `config/local.yaml`, or `.cdsapirc` into the repo, logs, committed outputs, or chat. The Copernicus key is only in `C:\Users\HP\.cdsapirc`. The Earth Engine project id is only in `config/local.yaml` (`gee_project`). Gemini uses `GEMINI_API_KEY` from the environment.
- Do not call the real Gemini API. Do not run `Models.exe`. The user is installing APSIM and setting the Gemini key, and has not said either is ready.
- Do not invent data, delete a finished GRIB, or re-request a year whose combined file is already on disk.
- Do not start a second `scripts/get_seas5.py` while one is running. None is running now.
- `scripts/score_run.py` is a stub. The coordinator must not import it.
- `docs/decisions.md` dated 2026-12-02 is the record of evaluation choices. Do not reopen those choices unless the user asks.

## Decisions already made (2026-12-02)

- Evaluation seasons are the short rains of 2017–2025. 2026 is downloaded and is not scored until its short rains end.
- SEAS5 uses the first 25 ensemble members every year.
- The first live model is Gemini. Qwen, via local Ollama, is next. Claude is used only if access is provided. Canned replies stay the default.
- Field trials are not used for now. A plan is judged by APSIM yield under observed weather: CHIRPS rain, and NASA POWER temperature with monthly offsets. This is still to be confirmed with the supervisor. Trials are not a blocker in `scripts/run_all_checks.py` or the README.
- The p10 yield that would reject a plan is not set until real APSIM runs exist.
- The Sentinel-2 cloud cut stays at 80 percent.

## Git

HEAD is `4016309717697ab946fb04d73110d0eace32b61a` (2026-12-02 12:38 +0300), “Describe the 2017-2025 evaluation, Gemini, and APSIM.”

Recent commits, newest first:

- `4016309` Describe the 2017-2025 evaluation, Gemini, and APSIM.
- `80e3b15` Call Gemini or APSIM only when asked.
- `4b23115` Retry a full SEAS5 queue as one system-51 request.
- `9388fbc` Add the supervisor figures for Sentinel and SEAS5 rain.
- `029c42c` Propose Katumani options from the APSIM file.
- `99673cd` Download each SEAS5 year in one resumable request.
- `318ac8f` Check Sentinel dates, NDVI range, and October–February gaps.
- `ffe08b5` Record the 2017–2025 evaluation choices.
- `57ebf71` Keep a missing Sentinel NDVI on its own date.
- `cedad07` Build one APSIM weather file from POWER and CHIRPS already on disk.
- `639c700` Record whether a season used SEAS5 or the labelled demo forecast.
- `485e26e` Stop Sentinel cleanly without Earth Engine, and redo a partial CHIRPS year.

Working tree on 6 December 2026:

- Modified, not committed: `src/agrisage_data/seas5.py`, `tests/test_seas5.py`. This is the resume fix described under SEAS5. Diff is 26 insertions and 1 deletion.
- Untracked: this file, `docs/agent_report.md`.

Last full pytest, run on 4 December 2026 after that fix: 56 passed, 1 skipped. The skip is `tests/test_met.py`, because `data/processed/met/katumani_2001_2024.met` has never been built. Pytest was not re-run on 6 December. The code has not changed since that run.

## What already works

Packages are `agrisage_data` and `agrisage_agents` under `src/`. Agents do not call each other. `src/agrisage_agents/coordinator.py` calls climate, planner, rule check, expert, then the simulator. At most 3 revision rounds. Prompts live in `src/agrisage_agents/prompts/`.

Leakage: `sentinel.available_to_agents` drops rows on or after 1 September. `data_access.real_season_weather` refuses real season weather. Scoring is reserved for `scripts/score_run.py`, which only prints a TODO.

`scripts/run_season.py` defaults to canned replies and APSIM. `--llm gemini` and `--simulator stub` are explicit. A missing `GEMINI_API_KEY` raises before any network call. The Gemini client (`src/agrisage_agents/llm.py`) lists models at runtime, picks a flash model, sends the key in the `x-goog-api-key` header, and retries 429/500/503. Tests mock the transport. The real API has not been called.

The APSIM editor (`src/agrisage_agents/simulator.py`) copies only the `JMW2Katumani` simulation, sets the weather file, sets the clock from 1 January of the sowing year through 30 June of the next year, and writes one sow and one `Fertiliser.Apply` of NH4NO3N. Yield is the last `HarvestReport.GrainWt` times 10, on the assumption that GrainWt is g/m². That factor has not been checked against a real APSIM database. A dry-run edit was written to `outputs/apsim/check_edit.apsimx`. `Models.exe` has not been run. `apsim_bin` in `config/local.yaml` may be `Models.exe` or its folder. Do not print that file.

`config/options.csv` still has empty allowed values. The rule check enforces only the density cap of 4.5 plants/m² until those cells are filled. Fertilizer is compared as an exact string, so `"0"` and `"0.0"` are different. The draft to review is `config/options.proposed.csv`, and it has not been copied over `options.csv`:

- Variety: Katumani only. `B_110` and `sc401` are not in the APSIM file. Other sow-command names are Dekalb_XL82, GH_5009, GH_5019WX, Hycorn_40, Hycorn_53, Laila, Pioneer_3153, Pioneer_34K77, Pioneer_39G12, Pioneer_39V43. The file does not say which matures later, so none was added.
- Sowing window: 15 October to 30 November. This is a reason from the gauge (October about 12 mm; short rains in November–December), not a published window.
- Density: 1.1, 2.18, 4.22 plants/m². 6.2 and 7.3 exist in the experiment and were left out because they are above 4.5.
- Fertilizer: 0 or 120 kg N/ha. The N120 factor applies 60 plus 60 of NH4NO3N.

Saved season runs under `outputs/runs/` are year 2015 only, from canned replies and the stub. The newest is `2015_20261204T005140.json`. They are not evaluation runs.

## Data on disk

### SEAS5 (the open task)

One combined request per year for total precipitation, maximum temperature, minimum temperature, and downward solar radiation. Dataset `seasonal-original-single-levels`. Lead hours 24 through 122×24, step 24, so 1 September through 31 December. Area `[N, W, S, E]` = `[-1.08, 36.74, -2.08, 37.74]`. System 51 is requested first. System 5 is used only when system 51 fails for a reason other than the queue limit. CDS allows one queued request for this dataset. The script therefore submits one new year only when nothing else is in progress, then polls every 120 seconds.

Units after `to_daily`: accumulated precipitation in metres becomes mm/day (`running_to_daily` × 1000); accumulated radiation in J/m² becomes MJ/m²/day (`running_to_daily` / 1e6); temperature in K becomes °C. The weather day is valid time minus 1 day. The first 25 members are kept. A download is written to `.grib.part` and replaces the target only if it is at least 1000 bytes. `data/raw/seas5/requests.json` is the resume file.

Checked on 6 December 2026:

| Year | Latest local status | File |
| --- | --- | --- |
| 2017 | downloaded, system 51, check passed (empty problem list) | `seas5_2017_09.grib`, 2,936,784 bytes. Also keep `seas5_2017_09_tp.grib`, 833,748 bytes. That older rain-only file must not be deleted or requested again. |
| 2018 | downloaded, system 51, check passed | `seas5_2018_09.grib`, 2,936,784 bytes |
| 2019 | local row still says `accepted`, system 51. CDS status checked live on 6 December 2026 is `successful`. The GRIB is not on disk. | no `seas5_2019_09.grib` |
| 2020–2026 | latest row is `rejected`, system 5, because the first burst hit “Maximum number queued requests”. Those rows are retryable. The fixed script sends the next one as system 51. | no combined GRIB |

Daily tables exist only for the two finished years: `data/processed/forecasts/seas5_2017_daily.csv` and `seas5_2018_daily.csv`. Each has 3,050 rows, members 0–24, dates 1 September through 31 December, columns `date, member, rain, maxt, mint, radn`. There is no `seas5_<year>.json` summary yet, so a season run still falls back to the labelled demo forecast.

Both finished files opened as 51 members, 122 steps, one latitude and one longitude, variables `tp`, `mx2t24`, `mn2t24`, and `ssrd`. The automatic check stored no problems for 2017 or 2018.

The downloader is not running. The last process was `.\.venv\Scripts\python.exe -u scripts\get_seas5.py`, started 4 December 2026 at 00:52 local. It saved 2017, submitted and saved 2018, submitted 2019, then kept polling. The last log line, at 01:36 local, is `SEAS5 downloaded 2, waiting 8, failed 0`. The process then ended with Windows exit code 1073807364 (0x40010004) and no Python traceback. That is the terminal being closed, not a CDS rejection. Log: `outputs/checks/seas5_combined.log`.

`outputs/checks/seas5.md` is stale. It still says SEAS5 was not downloaded. Ignore it.

Why an earlier run stopped after 2017, and what the uncommitted fix does:

- `issue_date_problem` called `list()` on the issue time. In the combined GRIB that time is a 0-d `numpy.datetime64`, so the 2017 check crashed with `'numpy.datetime64' object is not iterable`. It now uses `np.atleast_1d`.
- On the pass that saved 2017, the other years were not submitted, because one request was already open. The queue-limit rows were returned as `failed`, `waiting` stayed 0, and the loop exited. A queue-limit row is now returned as `waiting` when this pass is not allowed to submit, so the next pass submits it as system 51.
- The 2017 row’s `checked` flag was cleared before the 4 December restart, the check ran again, and it passed. Do not clear it again.

To continue: from the repo, with one process only,

```powershell
.\.venv\Scripts\python.exe -u scripts\get_seas5.py
```

That process should download the finished 2019 result, check it, and only then submit 2020 as system 51. It should not request 2017 or 2018 again. Leave it running. Years are slow because CDS queues them, not because the files are large. Each combined GRIB so far is about 2.9 MB.

### Observed weather

- CHIRPS via Earth Engine, one point per year, `data/raw/chirps/gee/chirps_YEAR.csv` for 2017–2025. Each file covers 1 January through 31 December. The 2017 cell is latitude −1.575, longitude 37.225. There is no 2026 CHIRPS file. Rain in the APSIM `.met` is CHIRPS, not POWER.
- A leftover global download, `data/raw/chirps/chirps-v2.0.2004.days_p05.nc.part` (204,472,320 bytes), is incomplete. The evaluation series is the Earth Engine point files.
- NASA POWER: `data/raw/power/katumani_power_20010101_20241231.csv` covers 2001-01-01 through 2024-12-31 (8,766 rows). A second file covers 1986–1988 for the gauge comparison. There is no POWER file for 2025 or 2026, so a 2025 season cannot yet be given temperature or radiation.
- The POWER cell is at 1328 m, not the site’s 1600 m. Over 1986–1988, POWER maximum temperature averaged 3.2 °C warmer than the gauge and minimum 2.1 °C warmer. Monthly offsets are required. See `config/findings.md`. The top bullet in that file still says Earth Engine login failed. That bullet is out of date. Earth Engine works with the project id in `config/local.yaml`.
- APSIM weather built so far: only `data/processed/met/katumani_2001.met`. There is no `katumani_2017.met` and no `katumani_2001_2024.met`. A short-rains crop in the runner is clocked through 30 June of the next year, so a 2017 season needs weather into 2018. That file does not exist. `scripts/make_met.py --from-disk` can build a year only when both POWER and CHIRPS for that year are already on disk.

### Sentinel

Downloaded 2017-01-01 through 2026-12-02. Processed tables:

- `data/processed/sentinel/s2_ndvi_2017-01-01_2026-12-02.csv`: 1,010 rows, 2017-01-19 to 2026-11-30. NDVI outside −1..1: 0. Missing NDVI: 76, kept on their own dates (2019: 11, 2020: 12, 2021: 9, 2022: 9, 2023: 8, 2024: 5, 2025: 11, 2026: 11). Duplicate dates: 451. October–February gaps longer than 30 days: 2017-10-16 to 2017-12-10 (55 days), 2018-11-05 to 2018-12-15 (40 days).
- Cloud counts from the yearly sidecars, seen / kept / dropped: 2017 10/10/0, 2018 23/22/1, 2019 146/122/24, 2020 146/113/33, 2021 146/117/29, 2022 142/104/38, 2023 144/104/40, 2024 144/116/28, 2025 199/158/41, 2026 184/144/40. Totals 1,284 / 1,010 / 274. The 80% cut drops a scene when `CLOUDY_PIXEL_PERCENTAGE` is missing or above 80. NDVI uses SCL 4, 5, and 6.
- Sentinel-1: 294 ascending rows, 2017-01-02 to 2026-11-30, columns `date, vv_db, vh_db, orbit`. No missing VV or VH, no duplicate dates, no October–February gap longer than 30 days.

Do not delete the missing NDVI rows or the duplicate dates to make the tables look clean. They are reported, not treated as a failed download.

### Other files

- APSIM example: `data/raw/apsim/Maize.apsimx` (about 3.3 MB), plus `KATUMANI.MET`, `Maize.json`, and a `Maize.db`. The station `.met` has latitude −1 and a shifted units line. The reader copes. New `.met` files use −1.58. Leave `KATUMANI.MET` alone. The database next to the example was not produced by `scripts/run_season.py`.
- SoilGrids cache: `data/raw/soil/soilgrids_katumani.json`.
- Supervisor figures: `outputs/meeting/short_rains_2017.png` through `short_rains_2025.png`, `sentinel2_scenes_by_season.csv`, and `seas5_ond_rain.png`. The SEAS5 figure was drawn when only 2017 was on disk. It has not been redrawn for 2018. An older folder `outputs/meeting/2026-11-25/` holds the POWER and CHIRPS comparison plots.

## What is not done

1. SEAS5 years 2019–2026 are not on disk. 2019 is ready at CDS and only needs to be collected. 2020–2026 still have to be submitted, one at a time, as system 51. The resume fix is uncommitted.
2. No corrected forecast, no tercile summary, and no `data/processed/forecasts/seas5_<year>.json`. Until those exist, `run_season.py` labels the forecast as `demo`.
3. No APSIM `.met` for an evaluation season. POWER stops at 2024-12-31, so 2025 temperature and radiation are missing. The runner’s clock runs to 30 June of the year after sowing, which the current one-calendar-year `.met` does not cover.
4. `scripts/score_run.py` is still a TODO. Nothing has been scored. 2026 must not be scored.
5. `config/options.csv` is still empty, so the live rule check only enforces the 4.5 plants/m² cap. `options.proposed.csv` is a draft.
6. The p10 yield threshold is unset. `GrainWt × 10` has not been confirmed on a real APSIM database.
7. Gemini has not been called. APSIM `Models.exe` has not been run.
8. `config/site.yaml` `study_years` is still 2001–2024. Evaluation years live in `docs/decisions.md`.
9. `config/findings.md` and `outputs/checks/seas5.md` contain stale statements about Earth Engine and about SEAS5 not being downloaded.

## Review questions worth answering

- Is judging plans by APSIM yield, with CHIRPS rain and bias-corrected POWER temperature, acceptable in place of field trials?
- Is the proposed sowing window (15 October–30 November) and the Katumani-only variety list acceptable, given that the APSIM file does not name a later cultivar?
- Should `GrainWt × 10` be confirmed on one real `Models.exe` run before any yield is reported?
- After 2019–2025 are downloaded, should `scripts/meeting_figures.py` be run again so `seas5_ond_rain.png` includes those years?
