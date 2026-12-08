# Decisions

## 2026-12-08 — Evaluation model scope (interim)

- **Gemini only** for the interim supervisor brief. **Qwen** and **Claude** providers stay in the codebase (stubs tested) and can join the batch later with `--models` only. Batch default is `gemini`.

## 2026-12-08 — Net return (second score)

- **Formula:** `net_return_kes_ha = yield_kg_ha × maize_price_per_kg − n_kg_ha × n_cost_per_kg_n` per scenario in `config/economics.yaml`.
- **Primary scenario:** maize KSh 4,000 per 90 kg bag → **44.44** KES/kg; CAN KSh 4,950 per 50 kg bag, 13 kg N → **380.77** KES/kg N.
- **Subsidised N:** fertiliser KSh 2,000 per 50 kg bag → **153.85** KES/kg N (maize price as primary).
- **Low / high maize:** KSh 3,200 and 4,500 per 90 kg bag → **35.56** and **50.00** KES/kg.
- **Sources:** USDA FAS Kenya Grain and Feed Annual KE2026-0006, 18 March 2026; Kenya News Agency subsidised fertiliser report, Vihiga, 16 September 2026.
- **Limitations:** one 2026 price set applied to seasons 2017–2025; excludes application labour, transport, and seed cost differences; prices vary by county and month.
- **Primary score:** yield (kg/ha) until the supervisor decides otherwise. `config/economics.yaml` is **not** part of APSIM provenance hashes.

## 2026-12-08 — Reference grid without SEAS5

- Fixed reference and 24-cell grid for a season run whenever observed `katumani_<year>.met` exists. `reference_fixed_members_<year>.json` is built separately when 25 SEAS5 member mets exist (p10 / planning).

## 2026-12-08 — Leave-one-out static plan ties

- For `best_static_loo`, ties on mean score across other years break by earlier sowing month-day, then lower density, then lower nitrogen.

## 2026-12-08 — Sowing date year in rule check

- Rule check now requires `plan.sowing_date` to use the same calendar year as the target season. Month-day window checks alone let models return e.g. `2024-11-30` for a 2017 run, which broke APSIM weather alignment.

## 2026-12-08 — APSIM global lock

- `Models.exe` runs acquire a lock file under `outputs/apsim/.models.lock` so reference grids and agent seasons do not run APSIM concurrently on Windows.

## 2026-12-08 — 2026 member weather cache

- `reference_fixed_members_2026.json` holds 25-member yields for the p10 rule when planning year 2026. It is built from SEAS5 member weather only. Year 2026 is not passed to `score_run` or the evaluation batch.

## 2026-12-08 — APSIM database naming (scoring bug)

- **Issue:** Observed scoring used `katumani_{sowing_date}.db` while `Models.exe` wrote `katumani_{sowing_date}_m00.db`, and filenames ignored density, nitrogen, and soil. Grid and reference yields could read the wrong database or overwrite each other.
- **Fix:** One path stem includes sowing date, density, nitrogen, soil scenario, and member tag. `score_locked_plan` verifies the database yield matches `run_plan`.
- **Action:** Rebuild all `reference_*.csv`, grid JSON, and `reference_fixed_members_*.json` after this fix. Stale caches without provenance fields are not reused.

## 2026-12-08 — Sentinel in prompts

- Agents receive a **compact pre-season summary** only (latest NDVI before 1 September vs other years; June–August Sentinel-1 VV/VH vs other years). Raw Sentinel tables are not passed to prompts. Filter: `available_to_agents` (strictly before 1 September of the target year).

## 2026-12-08 — SEAS5 summaries and member weather

- **Bias correction:** Leave-one-out by calendar month for September–December. Rain scales by the ratio of observed to forecast mean daily rain; temperature uses an additive offset; radiation is corrected only when the mean absolute monthly offset exceeds **1.0 MJ/m²/day** (record `radn_corrected` in the JSON). Reference years are those with both a daily SEAS5 CSV and observed weather; the target year is never in `years_used`. Hindcasts 1993–2016 may be added later.
- **Member weather for planning:** 1 Jan–31 Aug observed; 1 Sep–31 Dec bias-corrected SEAS5 member; 1 Jan–31 Mar **Y+1** from calendar-day climatology of season `.met` files on disk, excluding **Y** and **Y+1**. Observed weather from 1 Sep onward must not reach agents.
- **p10 rejection:** A plan fails if its linear p10 yield over 25 members is below **0.9 ×** the p10 of the fixed reference plan (Katumani, 4.22 plants/m², 0 kg N, 15 Oct) under the same member weathers. Reference member yields are cached under `outputs/scores/`.

## 2026-12-08 — Planning options

- `config/options.csv` matches the proposed Katumani list: varieties **Katumani** only; sowing **15 October–30 November** (stored as month-day `10-15` to `11-30`); densities **1.1, 2.18, 4.22** plants/m²; nitrogen **0 or 120** kg N/ha. A later-maturing cultivar is not added because `Maize.apsimx` does not identify which alternate cultivar matures later.
- Rule check compares sowing by calendar month-day, fertilizer as numeric equality (so `0` and `0.0` match), and density against the listed values, with **4.5** plants/m² as a hard cap.

## 2026-12-08 — Evaluation soil

- Named soil scenarios in `config/soil_scenario.yaml` are applied only on copies from `write_plan_file`, never on `data/raw/apsim/Maize.apsimx`. `experiment` keeps inherited JMW2Katumani values. `evaluation` is the default for APSIM scoring and planning runs.
- **Evaluation scenario:** `InitialResidueMass` 0 kg/ha, FOM pools 0, organic carbon layers multiplied by **0.28**; NO₃/NH₄ left at inherited ppm (mineral N at sowing is lower mainly through less pre-season mineralization). Clock stays 1 January through 31 March next year.
- **Why:** Inherited experiment soil gave ~5 t/ha at 0 kg N/ha and little spread between 0 and 120 kg N/ha (`docs/yield_check_2026-12-06.md`). Formal ladder candidates R0, F0, C50, R0F0C50, and R0F0C30N were run on 2017/2019/2022; none met both average N0 in 1500–3000 kg/ha and N120 ≥30% above N0. **R0F0 with carbon_scale 0.28** met both and is used. This is an **assumed depleted smallholder fertility**, not calibration to field yields. Shorter clock start was considered and rejected so season `.met` files stay aligned.
- **Alternatives considered:** Only lowering residue or only halving carbon; R0F0C30N (N0 too low); keeping experiment soil for scoring (rejected for evaluation).

## 2026-12-06

- APSIM season weather files are one per sowing year: 1 January of that year through 31 March of the next year, matching the simulation clock end.
- Rain in those files is CHIRPS. Temperature and radiation are NASA POWER with the 1986–1988 monthly station offsets. Latitude is −1.58. `tav` and `amp` are computed from each file’s own daily table.
- In the APSIM output database, `HarvestReport.GrainWt` is **g/m²** (`_Units` in the `.db`). Reported yield in kg/ha is **GrainWt × 10**. A reference run for 2017 (Katumani, 4.22 plants/m², 0 kg N/ha, sown 15 October) gave 5035 kg/ha with harvest on 6 February 2018, before the 31 March 2018 clock end.

## 2026-12-02

- Evaluation seasons are the short rains of 2017–2025. 2026 is downloaded and marked not evaluable until its short rains end. Nothing is scored for 2026.
- SEAS5 uses 25 ensemble members for every year, the first 25, so years are compared on the same basis.
- The first live model is Gemini. Qwen, run locally with Ollama, is next. Claude is used only if access is provided. Canned replies stay the default.
- Field trials are not used for now. A plan is judged by APSIM yield under the observed weather: CHIRPS rain, and NASA POWER temperature with the monthly offsets. This is to be confirmed with the supervisor. Trials are not a blocker.
- The p10 yield used to reject a plan is not set until real APSIM runs exist.
- The Sentinel-2 cloud cut stays at 80 percent for now. It is to be reviewed after the Sentinel check.
