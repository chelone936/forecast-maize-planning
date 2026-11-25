# Findings

Dated notes from the data checks. Add a new bullet when a check finds something worth remembering. Newest entries go at the top.

- 2026-11-25 — Earth Engine collection `UCSB-CHG/CHIRPS/DAILY` lists band `precipitation` in mm/d, pixel size 5566 m, and one image per day from 1981-01-01. A summary sentence ends the series on 2025-09-30; the availability line ends it on 2026-09-30. Both cover 1986–2024. `ee.Initialize` failed: the saved login is not accepted, and `config/local.yaml` has no `gee_project`. No Earth Engine download was run. The official-file method stays available as `--method files`.
- 2026-11-25 — CHIRPS at the nearest 0.05° cell (lat −1.575, lon 37.225) versus the gauge, 1986–1988. Seasonal totals are +14% to +88% in 1986–87 and −12% to −16% in 1988. CHIRPS has fewer rain days than the gauge in every season. Rain still comes from CHIRPS. This is a stated limitation, not a correction.
- 2026-11-25 — The APSIM Katumani soil has 9 layers, 1700 mm deep, and 221 mm of usable water. Bulk density is 1.35 g/cm³ in the top 300 mm and 1.40 below that. SoilGrids (one cached query) puts bulk density at 1.31–1.32 g/cm³, surface clay near 35%, sand near 54%, and organic carbon near 19 g/kg in the top 5 cm, declining with depth.
- 2026-11-25 — NASA POWER is warmer than the Katumani gauge over 1986–1988 (1096 days, no missing values). Maximum temperature is 3.2 °C higher on average, minimum temperature 2.1 °C higher. That is more than 1 °C. The POWER cell elevation reported by the API is 1328 m; the site setting is 1600 m. Daily radiation is about 1.3 MJ/m² higher in POWER. POWER rain matched the gauge in some seasons and missed badly in the dry 1987 long rains (292 mm versus 119 mm), which is why rain in the weather file comes from CHIRPS.
- 2026-11-25 — The Katumani gauge, 1986–1988, has two wet seasons: a long-rains peak around April, and short rains in November–December. October itself averages only about 12 mm. June to September are dry. 1987 was a dry year (333 mm) beside 1986 (696 mm) and 1988 (796 mm).
- 2026-11-25 — The CHIRPS address in the task (`products/CHIRPS-2.0/...`) returns HTTP 404. The Climate Hazards Center moved version 2 in late 2026 to `products/CHIRPS/v2.0/...`. The 1986 daily 0.05° file at the new address is 1,048,703,228 bytes. Downloads use that new address.
- 2026-11-25 — Project skeleton created. No data checks yet.

