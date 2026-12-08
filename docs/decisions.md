# Decisions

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
