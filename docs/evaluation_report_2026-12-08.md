# Agri-SAGE Kenya — evaluation report (8 December 2026)

Single reference for **decisions**, **code changes**, **progress**, **TODOs**, and **results** from the 8 December 2026 evaluation push. Detailed runbooks remain in [`README.md`](../README.md); locked choices are also in [`decisions.md`](decisions.md).

---

## Executive summary

| Item | Status |
| --- | --- |
| **Pytest** | **91 passed** (`.\.venv\Scripts\python.exe -m pytest -q`) |
| **Evaluation years** | 2017–2025 scored; **2026** forecast-only, never scored |
| **Planning APSIM soil** | `evaluation` (depleted) via `config/soil_scenario.yaml` |
| **Scoring APSIM weather** | Observed season `data/processed/met/katumani_<year>.met` (post-lock only) |
| **SEAS5 daily on disk** | 2017–2024; **2025–2026** pending CDS (`get_seas5.py`, one venv process) |
| **Member weather (25)** | 2017–2024; build via `build_forecast_summaries.py` after each new daily CSV |
| **Forecast checks** | `outputs/checks/forecast_inputs.md` PASS 2017–2024 |
| **Reference grid / best** | **192/216** cells (2017–2024); finish 2025 after forecast — `reference_checks.md` |
| **Agent evaluation** | Batch **running** / resumable — `run_evaluation_batch.py`; Gemini pilot 2017 scored |
| **Qwen** | Needs **Ollama on PATH** |
| **Traceability** | Run/score JSON: git commit, input hashes, soil, APSIM version, seed, outcome |
| **Local git** | Commits through `42f0556`; **not pushed** |

---

## Pipeline (what runs when)

```mermaid
flowchart LR
  subgraph agents [Agents see only pre 1 Sep]
    S5[seas5_YEAR.json]
    Sen[Sentinel summary]
    S5 --> Climate
    Sen --> Climate
    Climate --> Planner
    Planner --> Rules
    Rules --> APSIM25[25 member APSIM]
    APSIM25 --> P10[p10 vs fixed ref]
    P10 --> Expert
    Expert --> Lock[Lock plan]
  end
  Lock --> Score[score_run.py observed met]
  Score --> JSON[outputs/scores/RUN.json]
```

**Leakage rule:** No observed rain/satellite/weather on or after **1 September** of the target year in agent inputs. Tests enforce this for SEAS5 correction years, member `.met` files, and Sentinel.

---

## Decisions (8 December 2026 and earlier)

### Evaluation soil (2026-12-08)

| Topic | Choice |
| --- | --- |
| Mechanism | `config/soil_scenario.yaml` → `write_plan_file` on **copies** only; `experiment` unchanged; `evaluation` active |
| Parameters | Residue **0** kg/ha, FOM **0**, organic C **×0.28**; inherited NO₃/NH₄ ppm |
| Clock | **1 Jan Y → 31 Mar Y+1** (not shortened) |
| Calibration | **Assumed** depleted smallholder fertility — **not** fit to field yields |
| Ladder | R0, F0, C50, R0F0C50, R0F0C30N failed both targets; **R0F0C×0.28** met avg N0 **1500–3000** and N120 **≥30%** above N0 |

Soil ladder (Katumani, 4.22 plants/m², sow 15 Oct):

| Tag | Avg N0 (kg/ha) | Avg N120/N0 | Met both targets? |
| --- | ---: | ---: | --- |
| R0 | 4426 | 1.10 | no |
| F0 | 4383 | 1.11 | no |
| C50 | 3301 | 1.62 | N0 high |
| R0F0C50 | 3392 | 1.59 | N0 high |
| R0F0C30N | 956 | 4.4 | N0 low |
| **R0F0C28** | **2946** | **1.74** | **yes** |

### Planning options (2026-12-08)

| Option | Allowed |
| --- | --- |
| Variety | **Katumani** only |
| Sowing | **15 Oct – 30 Nov** (`10-15` … `11-30` month-day, any year) |
| Density | **1.1, 2.18, 4.22** plants/m² (hard cap **4.5**) |
| Nitrogen | **0, 120** kg N/ha (numeric match: `0` = `0.0`) |
| Later cultivar | **Not added** — APSIM file does not identify a later-maturing name |

### SEAS5 summaries and member weather (2026-12-08)

| Topic | Choice |
| --- | --- |
| Bias correction | Leave-one-out by **calendar month** (Sep–Dec); rain **×** (obs/fc mean daily rain); temp **+** offset; radn only if mean \|offset\| **> 1.0 MJ/m²/day** (`radn_corrected` in JSON) |
| Reference years | Other years with daily SEAS5 + observed weather; target year **not** in `years_used` |
| Hindcasts | 1993–2016 **optional later** (small reference set today) |
| Member `.met` | Jan–Aug **observed**; Sep–Dec **corrected member**; Jan–Mar Y+1 **climatology** (exclude Y, Y+1 from donors) |
| **p10 rule** | Reject if plan **p10 < 0.9 ×** fixed-reference **p10** (same 25 members); cache under `outputs/scores/reference_fixed_members_<year>.json` |
| Fixed reference plan | Katumani, **4.22**, **0** N, sow **15 October** |

### Sentinel (2026-12-08)

| Topic | Choice |
| --- | --- |
| Agent input | **Compact summary** only: latest NDVI before 1 Sep vs other years; Jun–Aug S1 VV/VH vs other years |
| Filter | `available_to_agents` — no rows on/after 1 Sep of target year |

### Models (2026-12-08)

| Provider | Behaviour |
| --- | --- |
| **canned** | Default tests / demo |
| **gemini** | Real API; T=**0.2**; `responseMimeType: application/json` |
| **qwen** | Ollama chat, `format: json`, T=**0.2** |
| **claude** | `NotImplementedError("Claude API not configured yet")` |

### Earlier locked choices (unchanged)

- **2017–2025** evaluation seasons; **2026** not scored.
- **25** SEAS5 members (first 25).
- **Scoring:** APSIM yield on **observed** CHIRPS + offset POWER (trials not used for now — supervisor confirm).
- **Yield:** `GrainWt` (g/m²) × **10** → kg/ha.
- **Season `.met`:** 1 Jan Y → 31 Mar Y+1; rain CHIRPS; T/radn POWER + 1986–88 offsets.

---

## Code and config changes (by area)

### Config

| File | Change |
| --- | --- |
| [`config/soil_scenario.yaml`](../config/soil_scenario.yaml) | `active: evaluation`; `experiment` / `evaluation` scenarios |
| [`config/options.csv`](../config/options.csv) | Katumani option list (from proposed) |
| [`config/site.yaml`](../config/site.yaml) | `study_years: [2017, 2025]` |

### New modules

| Path | Role |
| --- | --- |
| [`src/agrisage_agents/soil_scenario.py`](../src/agrisage_agents/soil_scenario.py) | Apply soil scenario in `write_plan_file` |
| [`src/agrisage_agents/scoring.py`](../src/agrisage_agents/scoring.py) | Score locked plan (not imported by coordinator) |
| [`src/agrisage_agents/p10_check.py`](../src/agrisage_agents/p10_check.py) | p10 vs fixed reference; member path helper |
| [`src/agrisage_agents/sentinel_summary.py`](../src/agrisage_agents/sentinel_summary.py) | Compact NDVI / S1 text for climate context |

### Major edits

| Path | Change |
| --- | --- |
| [`src/agrisage_agents/simulator.py`](../src/agrisage_agents/simulator.py) | Soil scenario; multi-member APSIM (thread pool); harvest report |
| [`src/agrisage_agents/coordinator.py`](../src/agrisage_agents/coordinator.py) | Sim → p10 → expert order |
| [`src/agrisage_agents/rule_check.py`](../src/agrisage_agents/rule_check.py) | Month-day sowing; numeric fertilizer/density |
| [`src/agrisage_agents/llm.py`](../src/agrisage_agents/llm.py) | Gemini JSON mode; Ollama; Claude stub; T=0.2 |
| [`src/agrisage_agents/data_access.py`](../src/agrisage_agents/data_access.py) | Load `seas5_<year>.json`; sentinel summary |
| [`src/agrisage_agents/schemas.py`](../src/agrisage_agents/schemas.py) | Extended `ForecastSummary`; `generation_settings` on run record |
| [`src/agrisage_data/seas5.py`](../src/agrisage_data/seas5.py) | Monthly LOO bias; evaluation JSON; season member stitch + climatology |

### Scripts

| Script | Purpose |
| --- | --- |
| [`scripts/score_run.py`](../scripts/score_run.py) | Score saved run → `outputs/scores/<id>.json`; refuses 2026 |
| [`scripts/build_reference_scores.py`](../scripts/build_reference_scores.py) | Fixed + 24-cell grid → `reference_*.csv` |
| [`scripts/build_forecast_summaries.py`](../scripts/build_forecast_summaries.py) | `seas5_<year>.json` + member mets |
| [`scripts/run_soil_ladder.py`](../scripts/run_soil_ladder.py) | APSIM soil candidate sweep |
| [`scripts/run_evaluation_batch.py`](../scripts/run_evaluation_batch.py) | Multi-year gemini/qwen + score |
| [`scripts/build_results.py`](../scripts/build_results.py) | `docs/results_2026-12-08.md` + figure |

### Tests added

`tests/test_soil_scenario.py`, `tests/test_scoring.py`, `tests/test_p10.py`; extensions in `test_agents.py`, `test_seas5.py`, `test_llm.py`.

### Docs touched

| Doc | Role |
| --- | --- |
| [`docs/decisions.md`](decisions.md) | Canonical decisions (append-only) |
| [`docs/TODO_edeal.md`](TODO_edeal.md) | Supervisor / PI checklist |
| [`docs/progress_2026-12-08.md`](progress_2026-12-08.md) | Phase notes |
| [`docs/results_2026-12-08.md`](results_2026-12-08.md) | Results table (reference yields so far) |
| [`docs/agent_report.md`](agent_report.md) | Marked **superseded** |
| [`README.md`](../README.md) | Reproduce phases 3–9 |
| [`config/findings.md`](../config/findings.md) | GEE CHIRPS note updated |

---

## Git commits (this evaluation push)

| Commit | Summary |
| --- | --- |
| `f742520` | SEAS5 queue resume fix |
| `59199d1` | Season met builder + simulator strip Excel tools |
| `d924548` | Gemini key loading |
| `606e0a5` | Handoff docs (status, yield check, season weather) |
| `53e0352` | Evaluation soil scenario + ladder |
| `ef4f61c` | Options + rule check |
| `7bffdf2` | Scoring, SEAS5 summaries, 25-member APSIM, models, batch |
| `67dbcef` | Initial results table |

---

## Results snapshot (reference only)

From [`results_2026-12-08.md`](results_2026-12-08.md). **Best grid** columns empty until `reference_best.csv` exists. Yields are **evaluation soil**, observed weather.

| Year | Oct–Dec rain (mm) | Fixed plan yield (kg/ha) |
| ---: | ---: | ---: |
| 2017 | 223 | 3429 |
| 2018 | 325 | 1384 |
| 2019 | 695 | 2346 |
| 2020 | 233 | 1795 |
| 2021 | 307 | 2919 |
| 2022 | 226 | 3063 |
| 2023 | 433 | 2817 |
| 2024 | 318 | 1216 |
| 2025 | 286 | 2635 |

Also in `reference_fixed.csv`: **experiment soil sensitivity** rows (`tag=fixed_experiment_sensitivity`) per year.

**Agent models:** no `outputs/scores/<run>_<time>.json` from batch yet.

---

## Approve or change (your checklist)

From [`TODO_edeal.md`](TODO_edeal.md):

1. **Evaluation soil** — Confirm with Dr. Alsamhi (`decisions.md` 2026-12-08 Evaluation soil).
2. **Option list** — Sowing window and densities (`decisions.md` Planning options).
3. **p10 rule** — 0.9 × fixed-reference p10 (`decisions.md` SEAS5 summaries).
4. **SEAS5 bias** — Monthly leave-one-out set; optional 1993–2016 hindcasts later.
5. **Sentinel** — Climate context only (`decisions.md` Sentinel).

---

## For Dr. Alsamhi (discussion topics)

- Evaluation soil as **assumed** fertility, not calibrated to trials.
- **APSIM-only** scoring vs field trials.
- Option list and **15 Oct – 30 Nov** sowing window.
- Sentinel limited to **pre-season context**.
- **Small** LOO reference set for bias correction (≤8 years).

---

## Open work (not done / rerun)

| Item | Command or step |
| --- | --- |
| **SEAS5 2025–2026** daily + JSON | One process: `.\.venv\Scripts\python.exe -u scripts\get_seas5.py`; then `scripts\build_forecast_summaries.py` |
| **2024** summary + member mets | Rerun `build_forecast_summaries.py` (2024 daily exists; JSON may be missing) |
| **Reference grid** | `.\.venv\Scripts\python.exe scripts\build_reference_scores.py` (long; 216 APSIM runs); check `outputs/scores/build_grid.log` |
| **Gemini / Qwen evaluation** | `.\.venv\Scripts\python.exe scripts\run_evaluation_batch.py --repeats 1 --models gemini,qwen` |
| **Claude** | Implement provider + key; then batch with `claude` |
| **Refresh results** | After scores exist: `scripts\build_results.py` |

---

## Reproduce (minimal)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\build_forecast_summaries.py
.\.venv\Scripts\python.exe scripts\build_reference_scores.py
.\.venv\Scripts\python.exe scripts\run_season.py --year 2017 --llm gemini
.\.venv\Scripts\python.exe scripts\score_run.py --run outputs\runs\<file>.json
.\.venv\Scripts\python.exe scripts\run_evaluation_batch.py --repeats 1 --models gemini
.\.venv\Scripts\python.exe scripts\build_results.py
```

---

## Related files (do not commit secrets)

| Item | Location |
| --- | --- |
| APSIM path | `config/local.yaml` → `apsim_bin` |
| Gemini key | `GEMINI_API_KEY` or `config/.env` |
| CDS key | `%USERPROFILE%\.cdsapirc` |
| Gitignored outputs | `outputs/scores/`, `outputs/runs/`, `outputs/apsim/` |

---

*Generated as the consolidated 8 December 2026 evaluation report. Update after grid completion, SEAS5 2025–2026, and agent batch scoring.*