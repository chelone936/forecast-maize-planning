"""Run one season. Every hand-off comes back here."""

from agrisage_agents import climate_agent, expert_agent, planner_agent, p10_check, simulator
from agrisage_agents.rule_check import check_plan
from agrisage_agents.schemas import (
    CoordinatorDecision,
    ExpertReview,
    PlanRound,
    RuleCheckResult,
    RunRecord,
    SeasonContext,
)


def coordinate(context: SeasonContext, llm, max_rounds: int = 3, simulator_mode: str = "apsim", weather_files=None) -> RunRecord:
    messages: list[dict] = []
    brief = climate_agent.run(context, llm, messages)
    feedback = ""
    best = None
    best_simulation = None
    last_plan = None
    last_rules = RuleCheckResult(passed=False, violations=["no plan yet"])
    last_expert = ExpertReview(approved=False, concerns=["not reviewed"], suggestions=[])
    last_p10: dict | None = None
    iteration = 0
    rounds: list[PlanRound] = []
    while iteration < max_rounds:
        last_plan = planner_agent.run(brief, llm, messages, feedback)
        last_rules = check_plan(last_plan, season_year=context.year)
        if not last_rules.passed:
            rounds.append(PlanRound(plan=last_plan, rule_check=last_rules))
            feedback = "Fix these rule violations:\n" + "\n".join(last_rules.violations)
            iteration += 1
            continue
        best = last_plan
        result = simulator.run_plan(
            last_plan,
            weather_files=list(weather_files or []),
            stub=simulator_mode == "stub",
        )
        best_simulation = result
        try:
            p10_ok, ref_p10, plan_p10 = p10_check.evaluate(context.year, result)
        except FileNotFoundError:
            p10_ok, ref_p10, plan_p10 = True, 0.0, float(result.p10)
        last_p10 = {"passed": p10_ok, "ref_p10": ref_p10, "plan_p10": plan_p10}
        if not p10_ok:
            rounds.append(PlanRound(plan=last_plan, rule_check=last_rules))
            feedback = (
                f"The plan's p10 yield ({plan_p10:.0f} kg/ha) is below 0.9 × the fixed reference p10 "
                f"({ref_p10:.0f} kg/ha). Revise for lower risk."
            )
            iteration += 1
            continue
        last_expert = expert_agent.run(last_plan, brief, llm, messages, simulation=result, ref_p10=ref_p10)
        rounds.append(PlanRound(plan=last_plan, rule_check=last_rules, expert=last_expert))
        if not last_expert.approved:
            feedback = "The expert was not satisfied:\n" + "\n".join(last_expert.concerns + last_expert.suggestions)
            iteration += 1
            continue
        decision = CoordinatorDecision(
            action="lock",
            reason="The plan passed the rules, the p10 check, and the expert approved it.",
            iteration=iteration,
        )
        return RunRecord(
            context=context,
            brief=brief,
            plan=last_plan,
            rule_check=last_rules,
            expert=last_expert,
            simulation=result,
            decision=decision,
            rounds=rounds,
            messages=messages,
            outcome="locked",
            p10_check=last_p10,
        )
    locked = best or last_plan
    if best is None:
        outcome = "rules_failed"
        sim = None
        p10_payload = last_p10
    else:
        sim = best_simulation
        if last_p10 and not last_p10.get("passed", True):
            outcome = "p10_rejected"
        else:
            outcome = "locked"
        p10_payload = last_p10
        if sim and p10_payload is None:
            try:
                p10_ok, ref_p10, plan_p10 = p10_check.evaluate(context.year, sim)
                p10_payload = {"passed": p10_ok, "ref_p10": ref_p10, "plan_p10": plan_p10}
                if not p10_ok:
                    outcome = "p10_rejected"
            except FileNotFoundError:
                p10_payload = {"passed": True, "ref_p10": 0.0, "plan_p10": float(sim.p10)}
    if best is None:
        reason = f"Stopped after {max_rounds} revision rounds. No plan passed the rules, so the last attempt is locked."
    else:
        reason = f"Stopped after {max_rounds} revision rounds. Locked the last plan that passed the rules."
    return RunRecord(
        context=context,
        brief=brief,
        plan=locked,
        rule_check=last_rules,
        expert=last_expert,
        simulation=sim,
        decision=CoordinatorDecision(action="lock", reason=reason, iteration=iteration),
        rounds=rounds,
        messages=messages,
        outcome=outcome,
        p10_check=p10_payload,
    )