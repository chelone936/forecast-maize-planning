"""Read the Katumani soil profile and the cached SoilGrids query."""

import argparse
import logging

import pandas as pd

from agrisage_data.site import ROOT
from agrisage_data.soil import query_soilgrids, read_katumani_profile

log = logging.getLogger("check_soil")


def main():
    parser = argparse.ArgumentParser(description="Compare the APSIM soil profile with SoilGrids")
    parser.add_argument("--start", type=int, default=2001, help="Unused. Accepted so every script has a date range.")
    parser.add_argument("--end", type=int, default=2024, help="Unused. Accepted so every script has a date range.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    del args

    profile = read_katumani_profile()
    grids = query_soilgrids()
    checks = ROOT / "outputs" / "checks"
    checks.mkdir(parents=True, exist_ok=True)
    profile.to_csv(checks / "soil_profile.csv", index=False)
    log.info("APSIM profile\n%s", profile.to_string(index=False))
    log.info(
        "Layers %d, depth %d mm, usable water %.1f mm",
        len(profile),
        profile["thickness_mm"].sum(),
        profile["usable_water_mm"].sum(),
    )

    lines = [
        "# Katumani soil",
        "",
        "Usable water in a layer is (DUL − LL15) × thickness. DUL is the water content after drainage. LL15 is the water the crop cannot extract.",
        "",
        profile.round(2).to_string(index=False),
        "",
        f"Total depth {profile['thickness_mm'].sum():.0f} mm. Total usable water {profile['usable_water_mm'].sum():.1f} mm.",
        f"Bulk density in the APSIM profile is {profile['bd'].min():.2f}–{profile['bd'].max():.2f} g/cm³.",
        "",
    ]
    if grids is None:
        lines.append("SoilGrids did not respond. The profile table above is from the APSIM file only.")
    else:
        grids.to_csv(checks / "soilgrids.csv", index=False)
        wide = grids.pivot(index="depth", columns="property", values="value")
        log.info("SoilGrids\n%s", wide.round(2).to_string())
        bd = grids.loc[grids["property"] == "bdod", "value"]
        lines += [
            "SoilGrids values are the service mean divided by that layer's d_factor.",
            "",
            wide.round(2).to_string(),
            "",
            f"SoilGrids bulk density is {bd.min():.2f}–{bd.max():.2f} g/cm³ (the APSIM profile uses 1.35–1.40).",
            "",
        ]
    (checks / "soil.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
