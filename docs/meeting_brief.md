# Interim meeting brief — Agri-SAGE Kenya
*Interim — 2026-12-08*

## What the system does

LLM agents plan one Katumani short-rains season from a 1 September SEAS5 forecast and pre-season satellite context only. After lock-in, APSIM scores yield on observed weather. Agents never see rain from 1 September onward.

## What was run

Evaluation years 2017–2025; **Gemini only** (Qwen and Claude on hold). **1** scored agent runs on disk so far; batch repeats 2–3 continue in background. Evaluation soil; 25-member APSIM for planning; p10 gate vs fixed reference.

## Main results (yield; primary net return in full doc)

| Model | Mean % best (yield) | Mean % best (net) | Outcomes |
| --- | ---: | ---: | --- |
| gemini | 48.07 | 57.53 | p10_rejected=1 |

Fixed N0 mean % of best: 40.4.

## Gemini 2017 (repeat 1, illustration)

SEAS5 (1 Sep 2017): 40% wet / 36% dry / 24% normal, median Oct–Dec rain **316 mm**, **low** confidence (no category >40%). Climate agent called a wet-leaning season with dry-spell risks; Sentinel-2 NDVI **0.26** on 27 Aug (typical pre-season). Planner rounds: (1) **2024-11-30**, 4.22, N0 → rules failed (wrong season year); (2) **2017-10-15**, 2.18, N0 → passed rules; (3) **11-30** without year → rules failed. After three revisions the coordinator locked **2017-10-15, 2.18 plants/m², 0 N**; ensemble **p10** yield **146 kg/ha** vs fixed-reference p10 **258** → **p10_rejected**. Expert did not complete a normal review (`not reviewed`). Observed-met score **3006.9 kg/ha**. Prompts give qualitative nitrogen/water trade-offs and “farmer cost/risk” wording; they do **not** include fertiliser response curves or KES prices.

## No-forecast grid

Most common best cell: ('11-30', 4.22, 120.0) wins **6/9** years. Best cell is the same in most years: **yes** (needs >4).

## Yield vs net return

Yield remains the primary score. Net return uses 2026 KES prices on all seasons (see `config/economics.yaml` and `docs/decisions.md`). **Ask Dr. Alsamhi whether yield or net return should be the primary score.**

## Decisions needing approval

See `docs/TODO_edeal.md` (soil, options, p10, SEAS5 bias, Sentinel, primary score).

## Limitations

Assumed soil fertility; APSIM not field trials; single cultivar; small leave-one-out bias set; 2026 prices for every season; 1986–1988 temperature offsets; Qwen and Claude not run.

## Next steps

Finish Gemini repeats 1–3; add 2025 when SEAS5 passes checks; audit runs; optional Qwen/Claude later.
