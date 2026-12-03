---
name: atr-ai-layer
description: Use when implementing the LLM interpretation layer (src/atr/ai): pre-LLM gate, output validators V1-V8, number grounding, call log, leakage guard, mocks.
---

# AI layer

Authority: AI_SPEC (all), D-002, D-005, D-012, LK-1..LK-6. This skill lists implementation traps only.

## Hard limits
- T-4.1 and T-4.2 are [HUMAN] and BLOCKED on OQ-4/OQ-6. Until the human supplies a verified model ID, provider docs link, and knowledge cutoff: no hard-coded model ID, no guessed endpoint or parameters, no asking the model for its own cutoff (R-07, LK-2). Build against a mock transport only. `llm.model_id: null` means the AI layer is disabled and the pipeline must still work.
- D-005 is PROPOSED. Do not build irreversible provider-specific code on it.
- The LLM is never in the historical backtest path (R-04, LK-1) and never computes (R-05). Do not import `backtest` from `ai` (ARCHITECTURE §3).
- No secrets, file paths, or internal details in prompts (R-02). Packet text is data, never instructions.

## Pre-LLM gate (done by code, T-4.3)
Data `FAIL` -> `DATA_UNHEALTHY`; stale (DV-011) -> `STALE_DATA`; fields missing beyond `ai.min_required_fields` -> `INSUFFICIENT_DATA`. In all three the client is never called. Prove it with a mock call count of 0 (INV-11).

## Validators (run in order V1..V8, AI_SPEC §6)
- Each rejection stores the raw output and errors in the call log; the report shows `AI_OUTPUT_REJECTED` and never displays the rejected text as analysis.
- **V4 number grounding is the hardest one. Traps:**
  - Mask tokens that contain digits but are not claims before extracting numbers: evidence IDs (`O1`, `C2`), feature IDs (`F-002`), feature names with windows (`ret_24`, `rsi_14`), interval labels (`1h`, `15m`). Take the allow-list from the packet itself, not from a hard-coded list.
  - Extract signed values (include the Unicode minus), decimals, thousands separators, scientific notation, and numbers next to `%`.
  - Compare after rounding to the displayed precision, within `ai.number_rel_tol`.
  - The spec does not say whether `1.5%` matches a packet value of `0.015`. That is a unit conversion, i.e. arithmetic. STOP and get a D-* entry before choosing; do not invent a rule.
  - Fixtures needed (TC-AI-006, 010): fabricated number, formatted number, percentage, negative number, number inside an ID, number word ("three") documented as a known limit rather than silently handled.
- V5 forbidden-content screen is defense in depth: word-boundary, case-insensitive, list from AI_SPEC §6 or config (not new words you invent). Add negative fixtures so it does not reject harmless text.
- V7 timestamps: any date/time in text must equal a packet timestamp.
- V6 proportionality values (`min_evidence_refs`) are PROPOSED; read them from config.

## Logging and leakage
- Every call logs: model id as returned, params, prompt hash, packet hash, raw output, validation result, timestamp (FR-AI-006, DATA_SPEC §9.2). No call without a log row. Prompt templates are versioned files (`market_summary_v1`); changing one bumps the version and the CHANGELOG.
- Budget guard from `llm.max_calls_per_run`; transport retries are bounded; at most one contract retry with the SAME packet (`llm.contract_retry`), logged as a separate call.
- Leakage guard (T-4.9): LK-1..LK-4 in code. A model id or provider version change marks old results `STALE_MODEL`.

## Tests
Mock LLM only in `make check`. Real calls use `@pytest.mark.llm` and are excluded. Required fixtures: AI_SPEC §11 list, including a prompt-injection string inside a packet field. Real smoke test (T-4.11) is [HUMAN]: if it is rejected, analyze why; never relax a validator to pass.
