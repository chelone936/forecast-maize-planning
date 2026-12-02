"""Messages the agents pass. The coordinator is the only one that wires them together."""

from typing import Literal

from pydantic import BaseModel, Field


class ForecastSummary(BaseModel):
    year: int
    issued: str
    chance_dry: float
    chance_normal: float
    chance_wet: float
    median_rain_mm: float
    members: int
    source: str


class SeasonContext(BaseModel):
    year: int
    forecast: ForecastSummary
    pre_season_obs: dict | None = None
    soil_info: dict | None = None


class ClimateBrief(BaseModel):
    summary: str
    key_numbers: dict
    confidence: str
    season_outlook: str = ""
    crop_risks: list[str] = Field(default_factory=list)
    satellite_note: str = ""


class Plan(BaseModel):
    variety: str
    sowing_date: str
    density_per_m2: float
    fertilizer_n_kg_ha: float
    rationale: str | dict
    changes_from_previous: str = ""


class RuleCheckResult(BaseModel):
    passed: bool
    violations: list[str] = Field(default_factory=list)


class ExpertReview(BaseModel):
    approved: bool
    concerns: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    risk_level: str = ""
    summary: str = ""


class SimulationResult(BaseModel):
    per_member_yields_kg_ha: list[float]
    median: float
    p10: float
    p90: float
    notes: str


class PlanRound(BaseModel):
    plan: Plan
    rule_check: RuleCheckResult
    expert: ExpertReview | None = None


class CoordinatorDecision(BaseModel):
    action: Literal["revise", "lock"]
    reason: str
    iteration: int


class RunRecord(BaseModel):
    context: SeasonContext
    brief: ClimateBrief
    plan: Plan
    rule_check: RuleCheckResult
    expert: ExpertReview
    simulation: SimulationResult | None = None
    decision: CoordinatorDecision
    rounds: list[PlanRound] = Field(default_factory=list)
    messages: list[dict] = Field(default_factory=list)
    model_name: str = ""
