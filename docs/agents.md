# Planning agents

The agents plan one Katumani short-rains season. They see the 1 September forecast and satellite dates from before that day. They do not see the real October–December weather. That weather is only for `scripts/score_run.py`, after the plan is locked.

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

Runs the locked candidate plan in APSIM across the 25 bias-corrected SEAS5 member weather files (real weather to 31 August, forecast from 1 September). It returns the yield distribution: median, p10 (a bad year), and p90. This is still a stub. The current numbers are a fixed function of density, not a crop run. The real call will use apsimNGpy, `data/raw/apsim/katumani_base.apsimx`, and the 25 member files.

## Coordinator (code)

Calls the steps in order: climate, planner, rule check, expert, simulator. It sends violations or concerns back to the planner. It locks the plan when the rules pass, the expert approves, and the simulated p10 yield is not unacceptably low (that threshold is still TODO). Otherwise it revises, for at most 3 rounds, then locks the best plan that passed the rules and records why. Every message is saved in the RunRecord.

`FakeLLMClient` returns canned JSON in these shapes. With no flags, the expert first rejects a density that is high for a season that is not clearly wet, and the planner revises to 3.5 plants/m². `revise_density=True` (the `--demo-revision` flag) instead proposes 6.0, fails the rule check, then revises to 4.0. `expert_approved=False` rejects every review so the coordinator stops after 3 rounds.

## Flow

```mermaid
flowchart TD
    coord[Coordinator]
    climate[Climate agent]
    planner[Planner]
    rules[Rule check]
    expert[Expert]
    sim[Simulator stub]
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
