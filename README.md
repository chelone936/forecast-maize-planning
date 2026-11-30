# Agri-SAGE Kenya

LLM agents plan one maize season at **Katumani** (eastern Kenya), the short rains of October–December, using only a seasonal forecast issued on **1 September**. The coordinator calls climate, planner, rule check, expert, then a simulator. Agents do not call each other, and they never see the real October–December weather. That weather is for scoring after the plan is locked.

The loop runs end to end on canned replies. No model provider is connected. If `data/processed/forecasts/seas5_<year>.json` is missing, the run uses a labelled demo forecast (`source=demo`). The simulator is still a stub: its yields are a fixed function of plant density, not an APSIM run.

Rain comes from CHIRPS. Sunlight and temperature come from NASA POWER. Seasonal forecasts come from ECMWF SEAS5. A correction or a climatology for year Y never uses year Y (leave-one-out).

## Setup (once)

From the project folder, in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

`pip install -e .` uses `pyproject.toml` so Python can import `agrisage_data` from `src/`. The Copernicus key stays in `C:\Users\<you>\.cdsapirc` and is never stored in this repo. The Earth Engine project id stays in `config/local.yaml` (`gee_project`). Copy `config/local.example.yaml` to create it. That file is gitignored.

`cfgrib` imported successfully in this Windows virtual environment (with the `eccodes` package already installed). A conda install is not required on this machine.

## How to run

From the project folder, with the virtual environment active.

Plan one season. Replies are canned. The saved run is `outputs/runs/<year>_<time>.json`, and the forecast source is in that file.

```powershell
python scripts/run_season.py --year 2015
```

Data checks take `--start` and `--end` (years). Try a short span before a long one.

```powershell
python scripts/explore_station.py --start 1986 --end 1988
python scripts/check_power.py --start 1986 --end 1988
python scripts/check_power.py --start 2001 --end 2024
python scripts/check_chirps.py --start 1986 --end 1988
python scripts/check_chirps.py --start 2001 --end 2024
python scripts/get_sentinel.py --start 2015-10-01 --end 2015-12-31
python scripts/make_met.py --start 2001 --end 2024
python scripts/make_met.py --from-disk --year 2001
python scripts/check_soil.py --start 2001 --end 2024
python scripts/check_seas5.py --start 2015 --end 2015
python scripts/check_seas5.py --start 2001 --end 2024
python scripts/look_at_trials.py --start 2009 --end 2017
python scripts/run_all_checks.py --start 1986 --end 2024
pytest
```

CHIRPS defaults to `--method gee`: one Earth Engine request per year for the single Katumani point. Before the first run, sign up for Earth Engine for non-commercial/research use, use a Google Cloud project registered for Earth Engine, run `earthengine authenticate`, and set `gee_project` in `config/local.yaml`.

`--method files` is the fallback. It downloads the official global daily file (about 1.0 GB at 0.05°) and keeps only the nearest cell. `--res p25` selects the smaller 0.25° files. A year whose point CSV already has every day is skipped. A short netCDF is deleted and fetched again, and a `.part` file is resumed, so the partial 2004 download is not left as if it were finished. The old folder `products/CHIRPS-2.0/` returns 404; the files are at `products/CHIRPS/v2.0/`.

`python scripts/get_sentinel.py --start 2015-10-01 --end 2015-12-31` writes Sentinel-2 NDVI and Sentinel-1 VV/VH under `data/processed/sentinel/`, with a README of the source, dates, and cloud counts. Without `gee_project` in `config/local.yaml` it stops and names that file.

`python scripts/make_met.py --from-disk --year 2001` builds one APSIM weather file from NASA POWER, with the monthly station offsets applied, and from CHIRPS rain already on disk. It does not download. 2001–2003 are the years that currently have both.

Outputs:

- downloads → `data/raw/` (not committed)
- cleaned tables and weather files → `data/processed/` (not committed)
- check tables, charts, and notes → `outputs/checks/` (not committed)

## What each dataset is

- **Katumani station file** — daily gauge weather for late 1985 to mid-1989, used only to check the other products.
- **NASA POWER** — daily sunlight, maximum temperature, and minimum temperature on a grid cell at the site.
- **CHIRPS** — daily satellite-gauge rainfall on the nearest 0.05° cell. This is the rain in the APSIM weather file.
- **APSIM soil profile** — the nine Katumani layers in the file named by `apsimx` in `config/site.yaml` (`data/raw/apsim/Maize.apsimx`).
- **SoilGrids** — an independent soil map, saved once and reused.
- **SEAS5** — the 1 September seasonal forecast. Not downloaded until a Copernicus key exists.
- **Field trials** — spreadsheets you place in `data/raw/trials`. The folder is empty until then.

## Known limits

- The POWER cell is at **1328 m**, not the 1600 m in `config/site.yaml`. Over 1986–1988, POWER maximum temperature averaged **3.2 °C** warmer than the gauge and minimum temperature **2.1 °C** warmer. Both are more than 1 °C. See `config/findings.md`.
- POWER rainfall is not used. In the dry 1987 long rains it was 292 mm against 119 mm at the gauge.
- CHIRPS seasonal totals for 1986–1988 are +14% to +88% against the gauge in 1986–87 and −12% to −16% in 1988. CHIRPS has fewer rain days than the gauge in every season. Rain still comes from CHIRPS. The nearest official cell is latitude −1.575, longitude 37.225.
- SEAS5 needs `C:\Users\<you>\.cdsapirc` and an accepted licence for `seasonal-original-single-levels`. Without that file the forecast step stops and says so.
- Field-trial workbooks are not in `data/raw/trials` yet, so there is nothing to compare with APSIM.
