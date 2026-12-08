"""Net return from config/economics.yaml."""

import pytest

from agrisage_agents.economics import (
    break_even_extra_yield_kg_ha,
    load_config,
    net_return_all_scenarios,
    net_return_kes_ha,
    scenario_names,
)


def test_can_and_maize_prices_from_sources():
    cfg = load_config()
    primary = cfg["scenarios"]["primary"]
    assert round(4950 / 13, 2) == primary["n_cost_per_kg_n"]
    assert round(4000 / 90, 2) == primary["maize_price_per_kg"]
    assert round(2000 / 13, 2) == cfg["scenarios"]["subsidised_n"]["n_cost_per_kg_n"]
    assert round(3200 / 90, 2) == cfg["scenarios"]["low_maize"]["maize_price_per_kg"]
    assert round(4500 / 90, 2) == cfg["scenarios"]["high_maize"]["maize_price_per_kg"]


def test_loads_every_scenario():
    names = scenario_names()
    assert set(names) == {"primary", "subsidised_n", "low_maize", "high_maize"}
    for name in names:
        net_return_kes_ha(3000, 120, name)


def test_net_return_formula_primary():
    # yield 1000, N0 -> revenue only
    assert net_return_kes_ha(1000, 0, "primary") == round(1000 * 44.44, 2)
    # yield 5000, N120
    expected = round(5000 * 44.44 - 120 * 380.77, 2)
    assert net_return_kes_ha(5000, 120, "primary") == expected


def test_break_even_primary_gt_subsidised():
    primary = break_even_extra_yield_kg_ha(120, "primary")
    subsidised = break_even_extra_yield_kg_ha(120, "subsidised_n")
    assert primary > subsidised


def test_attach_in_scoring():
    from agrisage_agents.scoring import attach_economics

    payload = attach_economics(
        {
            "yield_kg_ha": 3000.0,
            "plan": {"fertilizer_n_kg_ha": 0},
        }
    )
    assert payload["net_return_primary"] == net_return_kes_ha(3000, 0, "primary")