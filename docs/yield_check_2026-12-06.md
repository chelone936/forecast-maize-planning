# Yield check — why does 0 kg N/ha give ~5 t/ha in 2017?

**Date:** 6 December 2026  
**Investigation only.** No changes were made to `Maize.apsimx`, `KATUMANI.MET`, `simulator.py` initial conditions, `options.csv`, or test yield bands.

Copies and runs live under `outputs/apsim/yield_check/`. The original reference database `outputs/apsim/katumani_2017-10-15.db` is unchanged.

---

## Short conclusion

| Question | Finding |
| --- | --- |
| Does **nitrogen** limit yield at 0 kg N/ha? | **No, during crop growth.** `[Maize].Leaf.Fn` stays at **1.0** on every post-sowing day in all runs. Mineral N in the root zone at sowing is already **~94–105 kg N/ha** (`sum([NO3].kgha)`), built up from **~39 kg N/ha on 1 January** through pre-season mineralization — not from fertiliser. Adding **120 kg N/ha** raises 2017 yield by only **444 kg/ha** (~9%), to **5479 kg/ha**. |
| Does **water** limit yield? | **Partially on drier seasons, but not enough to explain 5 t/ha at 0 N.** Mean `[Maize].Leaf.Fw` is **0.88–0.90** with **27–33 days** below 0.9 in 2017 and 2022. The wettest season (**2019**, **695 mm** Oct–Dec in CHIRPS) had **no** days with Fw &lt; 0.9 but the **lowest** yield (**3261 kg/ha**), so high yield in 2017 is **not** explained by exceptional water supply. |
| Is the hypothesis supported (generous starting N and/or water in JMW2Katumani)? | **Yes for nitrogen, with pre-season mineralization as the main amplifier.** The copied simulation keeps the experiment soil profile, **500 kg/ha** surface maize residue, and organic matter pools. January initial mineral N is modest (**~33 kg N/ha** in the profile from converted layer values), but **weather and decomposition from 1 January to 15 October** raise mineral N to **~104 kg N/ha** before the crop is sown. That matches **no N stress** and a **5 t/ha** crop without fertiliser. **Water initial content is near field capacity** (~314 mm water in the profile at start), but water stress during the crop is mild and cannot alone justify wet-year yield collapse in 2019. |

**Implication for evaluation:** nitrogen choice in the planner will show a **small** APSIM response unless starting soil N or the pre-sowing period is changed. The hypothesis about **inherited experiment fertility** is supported; fixing only fertiliser in the plan is not enough to separate good and bad N decisions.

---

## Table of runs

Stress columns use daily report variables **`[Maize].Leaf.Fw`** and **`[Maize].Leaf.Fn`**. Soil N at sowing is **`sum([NO3].kgha)`** on the sowing date from `DailyReport`. PAW is the **sum of nine** `[SoilWater].PAW` layer columns (APSIM labels them `PAW_mm(1)`…`PAW_mm(9)`; `_Units` lists unit **`mm/mm`** per layer — use as a relative wetness index, not profile mm).

| Run tag | Year | N (kg/ha) | Yield (kg/ha) | Flowering DAS | Maturity DAS | Harvest date | Soil NO₃ at sowing (kg N/ha) | Mean Fw | Mean Fn | Days Fw &lt; 0.9 | Days Fn &lt; 0.9 |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| y2017_n0 | 2017 | 0 | 5035 | 62 | 112 | 2018-02-06 | 104.4 | 0.883 | 1.000 | 33 | 0 |
| y2017_n120_single | 2017 | 120 | 5479 | 62 | 112 | 2018-02-06 | 177.0 | 0.883 | 1.000 | 33 | 0 |
| y2019_n0 | 2019 | 0 | 3261 | 67 | 123 | 2020-02-17 | 94.4 | 1.000 | 1.000 | 0 | 0 |
| y2022_n0 | 2022 | 0 | 4837 | 62 | 115 | 2023-02-09 | 103.8 | 0.898 | 1.000 | 27 | 0 |

**Notes**

- **`y2017_n120_split`** (60 + 60 kg N on sowing day, two `Fertiliser.Apply` lines) gave **identical** harvest and stress statistics to **`y2017_n120_single`** (one `Apply(120, …)` on sowing). Only the single-application row is in the table.
- **`y2017_n0`** matches the original reference run (`GrainWt` 503.49 g/m² → **5035 kg/ha** in `outputs/apsim/katumani_2017-10-15.db`).
- 2017 Oct–Dec rain in `katumani_2017.met` totals **223.0 mm** (CHIRPS gee). 2019 and 2022 Oct–Dec totals from the built met files are **694.5 mm** and **225.6 mm** respectively.

---

## Task 1 — Starting conditions in the copied JMW2Katumani file

Source file inspected: `outputs/apsim/katumani_2017-10-15.apsimx` (same structure as `outputs/apsim/yield_check/y2017_n0.apsimx`). JSON paths are under `Children[1]` = simulation **JMW2Katumani**, then **Field**.

### Surface residue

| Item | Value | Path |
| --- | --- | --- |
| `InitialResidueMass` | 500 kg/ha | `…/Field/SurfaceOrganicMatter/InitialResidueMass` |
| `InitialResidueName` / `InitialResidueType` | maize | `…/InitialResidueName`, `…/InitialResidueType` |
| `InitialCNR` | 65 | `…/InitialCNR` |
| `InitialStandingFraction` | 0 | `…/InitialStandingFraction` |

### Soil layers (depth mm per layer)

`…/Field/soil/Physical/Thickness`: **100, 100, 100, 200, 200, 200, 200, 200, 400** (total **1700 mm**).

Cumulative depth bands (from `_InitialConditions` in the run database): 0–100, 100–200, …, 1300–1700 mm.

### Initial soil water

| Item | Values | Path |
| --- | --- | --- |
| Volumetric water `InitialValues` (mm/mm) | 0.162, 0.162, 0.17, 0.178, 0.186, 0.186, 0.186, 0.186, 0.222 | `…/Field/soil/Water/InitialValues` |
| `FilledFromTop` | false (values specified per layer, not filled from top) | `…/Field/soil/Water/FilledFromTop` |
| Water in mm per layer at simulation start (APSIM-derived) | 16.2, 16.2, 17, 35.6, 37.2, 37.2, 37.2, 37.2, 79.92 → **313.72 mm** total | `_InitialConditions` rows `Field.soil.Water/InitialValuesMM` in `y2017_n0.db` |

`…/Field/soil/Physical/DUL` (drained upper limit, mm/mm): up to **0.29** in deep layers; initial values sit between `LL15` and `DUL` (not empty).

### Initial NO₃ and NH₄

| Item | Layer values (top → bottom) | Path |
| --- | --- | --- |
| NO₃ `InitialValues` (ppm in file) | 5, 7, 2, 1, 1, 0.8, 0.8, 0.9, 0.5 | `…/Field/soil/NO3/InitialValues` |
| NO₃ `InitialValuesUnits` | 0 | `…/Field/soil/NO3/InitialValuesUnits` |
| NO₃ converted to kg/ha per layer at run start | 6.75, 9.45, 2.7, 2.8, 2.8, 2.24, 2.24, 2.52, 1.4 → **32.9 kg N/ha** total | `_InitialConditions` `Field.soil.NO3/InitialValuesConverted` |
| NH₄ `InitialValues` (ppm) | 1.7, 1.8, 1.5, 1.4, 1.3, 1.2, 1.1, 1.0, 1.2 | `…/Field/soil/NH4/InitialValues` |
| NH₄ converted kg/ha (total) | **26.9 kg N/ha** (sum of converted layer values in `_InitialConditions`) | `Field.soil.NH4/InitialValuesConverted` |

### Organic carbon (initial)

`…/Field/soil/Organic/Carbon` (%): **1.2, 1.0, 0.86, 0.83, 0.58, 0.54, 0.47, 0.5, 0.5** with matching `Thickness` and `FOM` pools on `…/Field/soil/Organic`.

### Other management left in the copy

| Component | Status |
| --- | --- |
| **Sowing** | One operation on plan date: `[Maize].Sow(…)` — `…/Field/Sowing/OperationsList` |
| **NRate** | One `Fertiliser.Apply` on sowing date (0 or 120 kg N in investigation runs) — `…/Field/NRate/OperationsList` |
| **Irrigation** | Model present (`…/Field/Irrigation`), **no irrigation schedule** in `OperationsList` |
| **Harvesting** | C# manager **Harvesting** still enabled — auto `Harvest()` at `ReadyForHarvesting` (`…/Field/Harvesting`) |
| **Fertiliser** | Component enabled; only our sowing-date apply |

No extra fertiliser, residue, or irrigation operations beyond the above were added by `write_plan_file`.

---

## Task 2 — Nitrogen response (2017)

| N (kg/ha) | Yield (kg/ha) | Δ vs 0 N |
| --- | ---: | ---: |
| 0 | 5035 | — |
| 120 (single apply on sowing) | 5479 | **+444** |

Fn and Fw statistics unchanged between 0 and 120 N; only soil NO₃ at sowing on the sowing day differs after fertiliser apply (**104.4** vs **177.0** kg N/ha).

---

## Task 3 — Water response (0 N, same agronomy)

| Year | Oct–Dec rain (CHIRPS via .met) | Yield (kg/ha) | Flowering DAS | Maturity DAS | Harvest date |
| --- | ---: | ---: | ---: | ---: | --- |
| 2017 | 223.0 mm | 5035 | 62 | 112 | 2018-02-06 |
| 2019 | 694.5 mm | 3261 | 67 | 123 | 2020-02-17 |
| 2022 | 225.6 mm | 4837 | 62 | 115 | 2023-02-09 |

---

## Task 4 — Stress outputs (methods)

On investigation copies only, a **`DailyReport`** was added (`…/Field/DailyReport`) with `[Clock].DoReport` and:

| Report alias | APSIM variable |
| --- | --- |
| Fw | `[Maize].Leaf.Fw` |
| Fn | `[Maize].Leaf.Fn` |
| SoilNO3_kgha | `sum([NO3].kgha)` |
| SoilNH4_kgha | `sum([NH4].kgha)` |
| PAW_mm(1)…(9) | `[SoilWater].PAW` (per layer) |

Statistics in the table are from **sowing date through crop life** (rows where `CropAlive` is true). Post-sowing means **Fn = 1.0** everywhere: **no nitrogen stress**. **Fw** dips below 0.9 on **27–33 days** in 2017/2022 but not in 2019.

---

## Task 5 — Pre-season change (1 Jan → sowing)

Simulation clock starts **2017-01-01**; sowing **2017-10-15** (~288 days). Run **`y2017_presow`** logged **`PreSeasonDaily`** (same soil N and layer PAW sums; crop still sown so the experiment is unchanged except reports).

**`sum([NO3].kgha)`** from `PreSeasonDaily`:

| Date | Soil NO₃ (kg N/ha) | Sum of layer PAW columns |
| --- | ---: | ---: |
| 2017-01-01 | 38.7 | 0.244 |
| 2017-06-01 | 76.6 | 0.595 |
| 2017-10-01 | 101.8 | 0.423 |
| 2017-10-14 | 104.1 | 0.561 |
| 2017-10-15 (sowing) | 104.4 | 0.559 |

Full daily series: `outputs/apsim/yield_check/y2017_presow_daily.csv`.

**Interpretation:** January profile NO₃ (**~33 kg N/ha** from initial solute setup) is **not** what the crop sees at sowing. **Mineralization and residue/organic matter over the dry season** raise mineral N by **~66 kg N/ha** before sowing. Pre-season **weather dominates** the sowing-date fertility compared with the January snapshot alone.

---

## Proposed changes (not applied)

### Soil nitrogen (recommended if N choices should matter)

- **What:** Reduce initial mineral N to a smallholder-typical profile (example: **&lt; 10 kg N/ha** total `sum([NO3].kgha)` at sowing after a shorter or adjusted fallow), **or** lower organic fertility (`Organic/Carbon`, `FOM`, and/or surface `InitialResidueMass` from **500** kg/ha).
- **Where:** `…/Field/soil/NO3/InitialValues`, `…/Field/soil/NH4/InitialValues`, and/or `…/Field/soil/Organic/*`, `…/Field/SurfaceOrganicMatter/InitialResidueMass` on **copies** used for evaluation.
- **Why:** Investigation shows **~104 kg N/ha** already available at sowing and **Fn = 1** at 0 kg N/ha; fertiliser adds &lt;10% yield.

### Soil water (secondary)

- **What:** Only if profile water should reflect long dry-season drawdown: lower `…/Field/soil/Water/InitialValues` toward `LL15` for top layers **or** start clock closer to sowing (agronomic decision, not tested here).
- **Why:** Mild Fw stress exists but does not explain 5 t/ha at 0 N; 2019 was wetter with lower yield.

### Pre-season length

- **What:** Shorten clock start to **1 September** (forecast issue) instead of **1 January**, **or** run a bare fallow without accumulating mineral N from January.
- **Why:** Most N buildup occurs **before** the forecast is issued; agents do not choose management in that window today.

---

## Reproduce

From repo root (PowerShell), with APSIM configured in `config/local.yaml`:

```powershell
.\.venv\Scripts\python.exe outputs\apsim\yield_check\run_yield_investigation.py
.\.venv\Scripts\python.exe outputs\apsim\yield_check\summarize_dbs.py
```

Outputs:

- `outputs/apsim/yield_check/y2017_n0.apsimx` + `.db`
- `outputs/apsim/yield_check/y2017_n120_single.apsimx` + `.db`
- `outputs/apsim/yield_check/y2019_n0.apsimx` + `.db`
- `outputs/apsim/yield_check/y2022_n0.apsimx` + `.db`
- `outputs/apsim/yield_check/y2017_presow.apsimx` + `.db`
- `outputs/apsim/yield_check/y2017_presow_daily.csv`

Original reference (no daily report):

```powershell
.\.venv\Scripts\python.exe -c "from agrisage_agents.schemas import Plan; from agrisage_agents.simulator import run_plan; from agrisage_data.site import ROOT; p=Plan(variety='Katumani', sowing_date='2017-10-15', density_per_m2=4.22, fertilizer_n_kg_ha=0, rationale='ref'); print(run_plan(p, weather_files=[str(ROOT/'data/processed/met/katumani_2017.met')]))"
```

---

## Stop

Investigation complete. No code or experiment defaults were changed. Waiting for review before any soil or clock changes are applied to the evaluation pipeline.