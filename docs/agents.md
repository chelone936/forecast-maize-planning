# Planning agents

The agents plan one Katumani short-rains season. They see the 1 September forecast and satellite dates from before that day. They do not see the real October–December weather. That weather is only for `scripts/score_run.py`, after the plan is locked.

The coordinator is the only place that calls the next step. Agents do not call each other.

## Components

The climate agent turns the forecast and any pre-season satellite rows into a short brief. The planner proposes a variety, sowing date, density, and fertilizer, and is told to stay inside `config/options.csv`. The rule check is ordinary code: it rejects a density above 4.5 plants/m² and, once allowed values are filled in, rejects anything outside those lists. The expert agent reads the plan against `config/expert_notes.md`. The simulator is a stub that returns a fixed yield list; the real run will use apsimNGpy, `data/raw/apsim/katumani_base.apsimx`, and the 25 SEAS5 member weather files. `data_access.get_season_context` is the only data door. Asking it for real in-season weather raises an error.

`scripts/run_season.py --year 2015 --fake` runs this loop with canned replies and writes `outputs/runs/`. A real model is not connected.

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

If the rules fail or the expert does not approve, the coordinator sends the plan back to the planner. After 3 revision rounds it locks the best plan so far and records why.

## Leakage rule

Satellite rows and weather dated on or after 1 September of the target year must not be passed to the agents for that year. `sentinel.available_to_agents` drops those rows. Real October–December weather is refused by `data_access.real_season_weather`. Scoring with that weather happens later, in `scripts/score_run.py`, which the coordinator does not import.
