# Agri-SAGE Kenya — data setup

Agents will later plan a maize season at **Katumani** (eastern Kenya) using only a seasonal forecast issued on **1 September**. This repository is the data side: download weather and forecasts, clean them, and check them against the real Katumani station record. Crop simulations and the planning agents are not part of this setup.

Rain comes from CHIRPS. Sunlight and temperature come from NASA POWER. Seasonal forecasts come from ECMWF SEAS5. Real weather for a target year is never used to build that year's forecast products (leave-one-out).

## Setup (once)

From the project folder, in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

`pip install -e .` makes the `agrisage_data` package importable from `src/` (editable install via `pyproject.toml`). The Copernicus key stays in `C:\Users\<you>\.cdsapirc` and is never stored in this repo.

## How to run

Scripts are added one phase at a time. Run them from the project folder with the virtual environment active. Each download script accepts `--start` and `--end` so a single year can be tried before the full range.

| Order | Script | What it does | Status |
|---|---|---|---|
| 1 | `scripts/explore_station.py` | Read the Katumani station file and save a rain chart | not written yet |
| 2 | `scripts/check_power.py` | Download NASA POWER and compare it with the station | not written yet |
| 3 | `scripts/check_chirps.py` | Download CHIRPS rain and compare it with the station | not written yet |
| 4 | `scripts/make_met.py` | Join POWER and CHIRPS into an APSIM weather file | not written yet |
| 5 | `scripts/check_soil.py` | Read the Katumani soil profile and query SoilGrids | not written yet |
| 6 | `scripts/check_seas5.py` | Download SEAS5, bias-correct it, and check the forecast | not written yet |
| 7 | `scripts/look_at_trials.py` | List the field-trial spreadsheets | not written yet |
| 8 | `scripts/run_all_checks.py` | Re-run every check and write one summary | not written yet |

Outputs:

- downloads → `data/raw/` (not committed)
- cleaned tables and weather files → `data/processed/` (not committed)
- check tables, charts, and notes → `outputs/checks/` (not committed)

Run the tests with:

```powershell
pytest
```
