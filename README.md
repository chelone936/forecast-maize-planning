# Agri-SAGE Kenya — data setup

Agents will later plan a maize season at **Katumani** (eastern Kenya) using only a seasonal forecast issued on **1 September**. This repository downloads the weather and forecasts, cleans them, and checks them against the real Katumani station record. It does not run the planning agents or APSIM.

Rain comes from CHIRPS. Sunlight and temperature come from NASA POWER. Seasonal forecasts come from ECMWF SEAS5. A correction or a climatology for year Y never uses year Y (leave-one-out).

## Setup (once)

From the project folder, in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

`pip install -e .` uses `pyproject.toml` so Python can import `agrisage_data` from `src/`. The Copernicus key stays in `C:\Users\<you>\.cdsapirc` and is never stored in this repo.

`cfgrib` imported successfully in this Windows virtual environment (with the `eccodes` package already installed). A conda install is not required on this machine.

## How to run

Run these from the project folder, with the virtual environment active. Every script accepts `--start` and `--end` (years). Try a short span before a long one.

```powershell
python scripts/explore_station.py --start 1986 --end 1988
python scripts/check_power.py --start 1986 --end 1988
python scripts/check_power.py --start 2001 --end 2024
python scripts/check_chirps.py --start 1986 --end 1988
python scripts/check_chirps.py --start 2001 --end 2024
python scripts/make_met.py --start 2001 --end 2024
python scripts/check_soil.py --start 2001 --end 2024
python scripts/check_seas5.py --start 2015 --end 2015
python scripts/check_seas5.py --start 2001 --end 2024
python scripts/look_at_trials.py --start 2009 --end 2017
python scripts/run_all_checks.py --start 1986 --end 2024
pytest
```

CHIRPS also accepts `--res p25` for the smaller 0.25° files. The default is `p05` (0.05°).

Each 0.05° CHIRPS year is about 1.0 GB. The big file is deleted after the single grid cell is saved, so disk use stays small, but the download is about 3 GB for 1986–1988 and about 25 GB for 2001–2024. A finished year is skipped if you run the script again.

Outputs:

- downloads → `data/raw/` (not committed)
- cleaned tables and weather files → `data/processed/` (not committed)
- check tables, charts, and notes → `outputs/checks/` (not committed)

## What each dataset is

- **Katumani station file** — daily gauge weather for late 1985 to mid-1989, used only to check the other products.
- **NASA POWER** — daily sunlight, maximum temperature, and minimum temperature on a grid cell at the site.
- **CHIRPS** — daily satellite-gauge rainfall on the nearest 0.05° cell. This is the rain in the APSIM weather file.
- **APSIM soil profile** — the nine Katumani layers already stored in `Maize.apsimx`.
- **SoilGrids** — an independent soil map, saved once and reused.
- **SEAS5** — the 1 September seasonal forecast. Not downloaded until a Copernicus key exists.
- **Field trials** — spreadsheets you place in `data/raw/trials`. The folder is empty until then.

## Known limitations

- The POWER cell is at **1328 m**, not the 1600 m in `config/site.yaml`. Over 1986–1988, POWER maximum temperature averaged **3.2 °C** warmer than the gauge and minimum temperature **2.1 °C** warmer. Both are more than 1 °C. See `config/findings.md`.
- POWER rainfall is not used. In the dry 1987 long rains it was 292 mm against 119 mm at the gauge.
- CHIRPS seasonal totals for 1986–1988 differ from the gauge by about −16% to +30% in the wetter years, and by +88% in the dry 1987 long rains (225 mm versus 119 mm). CHIRPS also has fewer days above 1 mm. The nearest cell is latitude −1.575, longitude 37.225. The old folder `products/CHIRPS-2.0/` returns 404; the files are now under `products/CHIRPS/v2.0/`.
- SEAS5 needs `C:\Users\<you>\.cdsapirc` and an accepted licence for `seasonal-original-single-levels`. Without that file the forecast step stops and says so.
- Field-trial workbooks are not in `data/raw/trials` yet, so there is nothing to compare with APSIM.
