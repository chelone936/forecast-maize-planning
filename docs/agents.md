# Planning agents

The agents plan one Katumani short-rains season. Evaluation years are 2017–2025 (`docs/decisions.md`). They see the 1 September forecast and satellite dates from before that day. They do not see the real October–December weather. That weather is only for `scripts/score_run.py`, after the plan is locked.

`python scripts/run_season.py --year 2017` uses canned replies and APSIM. `--llm gemini` calls Gemini with `GEMINI_API_KEY` and records the flash model the key can use. `--simulator stub` is the only way to skip APSIM. Qwen and Claude are not connected.

The coordinator is the only place that calls the next step. Agents do not call each other. Instructions for the three model agents are in `src/agrisage_agents/prompts/`.

## Climate agent

Reads the SEAS5 summary and any Sentinel NDVI or VV/VH rows dated before 1 September. It names the most likely season (dry, normal, or wet), sets confidence from the chances (high at 50% or more, medium at 40–50%, low if nothing exceeds 40%), compares October–December rain with about 300 mm, and notes that November and December carry the rain. It returns a ClimateBrief.

## Planner

Chooses variety, sowing date, density, and nitrogen only from `config/options.csv`. Early Katumani is the safer variety unless the outlook is wet with medium or high confidence. Density stays at or below 4.5 plants/m², and lower when the outlook is dry. It must answer every violation or concern it is sent. It returns a Plan.

## Rule check (code, not a prompt)

`rule_check.py` checks the Plan against `options.csv`. Variety must be in the list, the sowing date must sit in the window, density must be at most 4.5 plants/m² and in the allowed values, and fertilizer must be an allowed value. It returns every violation as a clear sentence. It makes no judgement, only rules. Empty cells in `options.csv` are not enforced yet. The 4.5 plants/m² cap always is.

## Expert

An agronomist for dry, mid-altitude eastern Kenya. The rule check has already been done, so this review is about practical sense: fit to the forecast, sowing timing, whether fertilizer and density belong together, smallholder risk, and `config/expert_notes.md`. At most three concerns, each tied to the inputs. It returns an ExpertReview.

## Simulator (tool)

Writes the locked plan into a copy of the Katumani simulation in `data/raw/apsim/Maize.apsimx`: variety, sowing date, density, nitrogen, and the season `.met` file. It runs `Models.exe` from `apsim_bin` in `config/local.yaml` and reads `GrainWt` from the output database. `GrainWt` is grams per square metre, so the reported yield is that value times 10, in kg/ha. If `apsim_bin` is missing, the run stops and names that setting.

`--simulator stub` keeps the old fixed numbers, which are a function of density and are not yields. The run output says which one was used. The p10 yield for rejecting a plan is not set until real APSIM runs exist.

## Coordinator (code)

Calls the steps in order: climate, planner, rule check, expert, simulator. It sends violations or concerns back to the planner. It locks the plan when the rules pass and the expert approves. The p10 yield is not used to reject a plan until real APSIM runs exist and a threshold is set. Otherwise it revises, for at most 3 rounds, then locks the best plan that passed the rules and records why. Every prompt and raw reply is saved in the RunRecord, with the model name.

`python scripts/run_season.py --year 2015 --simulator stub` uses canned replies. The expert first rejects a density that is high for a season that is not clearly wet, and the planner revises to 3.5 plants/m². `expert_approved=False` rejects every review so the coordinator stops after 3 rounds.

## Flow

```mermaid
flowchart TD
    coord[Coordinator]
    climate[Climate agent]
    planner[Planner]
    rules[Rule check]
    expert[Expert]
    sim[Simulator]
    coord --> climate
    climate --> coord
    coord --> planner
    planner --> coord
    coord --> rules
    rules --> coord
    coord --> expert
    expert --> coord
    coord --> sim
    sim --> coord
```

## Leakage rule

Satellite rows and weather dated on or after 1 September of the target year must not be passed to the agents for that year. `sentinel.available_to_agents` drops those rows. Real October–December weather is refused by `data_access.real_season_weather`. Scoring with that weather happens later, in `scripts/score_run.py`, which the coordinator does not import.
