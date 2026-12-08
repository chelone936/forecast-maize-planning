# Meeting brief — Agri-SAGE Kenya
*Final — 2026-12-08*

## What the system does

LLM agents plan one Katumani short-rains season from a 1 September SEAS5 forecast and pre-season satellite context only. After lock-in, APSIM scores yield on observed weather. Agents never see rain from 1 September onward.

## What was run

Evaluation years 2017–2025; **Gemini only** (Qwen and Claude on hold). **24** scored runs (2017–2024 × 3 repeats); **2025** agent runs await SEAS5. Evaluation soil; 25-member APSIM for planning; p10 gate vs fixed reference.

## Main results (yield; primary net return in full doc)

| Model | Mean % best (yield) | Mean % best (net) | Outcomes |
| --- | ---: | ---: | --- |
| gemini | 42.18 | 48.36 | locked=22, p10_rejected=2 |

Fixed N0 mean % of best: 40.4.

**Gemini 2017 (repeat 1):** SEAS5 median **316 mm**, low confidence; locked **2017-10-15, 2.18, N0**; **p10_rejected** (plan p10 **146** vs ref **258** kg/ha); observed score **3006.9 kg/ha**. Prompts give qualitative N/water advice only (no KES prices).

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
