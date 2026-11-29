# Changelog

## 0.5.2 — Tool call optimization

- Kept the existing eight LLM Tool names and added batch recording through the existing `record_geo_clue` tool.
- Added `clues` batch input for up to 12 observations per call; legacy single-clue input remains supported.
- Added fast-observation and deep-analysis prompt modes. Routine frames now prioritize novel visible facts and avoid routine full graph reads or candidate comparisons.
- Reserved deep analysis for first useful frames, pending state transitions, result review, and manual capture.
- Added batch validation and shared-frame relationship tests.

## 0.5.1 — Evidence relationship network
- Added a persisted, round-scoped evidence relationship graph.
- Added `link_geo_evidence` for corroboration, contradiction, derivation, shared-source, shared-frame, and contextual links.
- Added `get_geo_evidence_network` for whole-graph or evidence-centered inspection.
- Automatically links new evidence that shares a non-empty source reference or screenshot frame with active evidence.
- Candidate comparisons now expose raw sums and dependency-adjusted sums; explicitly dependent evidence is grouped and only the strongest confidence in each group contributes to the adjusted bookkeeping total.
- New rounds clear both evidence nodes and relationship edges; withdrawn evidence and its edges remain available in audit view.
- Preserved the existing evidence tools and session-file compatibility.

## 0.5.0 — Evidence management
- Added a round-scoped evidence ledger with stable evidence IDs.
- Separated direct observations, inferences, external references, and counterexamples.
- Added frame and source references for traceability.
- Added duplicate detection; repeated clues update seen-frame references rather than inflating counts.
- Added correction and withdrawal workflows with append-only revision history.
- Added evidence filtering by category, stance, candidate, and evidence kind.
- Preserved legacy session evidence fields and the existing record/get tool names.

# Changelog

## 0.4.1-geo-sleuth-compare（N.E.K.O. 适配补全）
- Replaced the public-docs `ctx.images.upload()` call at both call sites with `push_message()` inline image parts (`{"type": "image", "data": ..., "mime": ...}`), matching `plugin/sdk/shared/core/push_message_schema.py` (push_message.v2); `ctx.images.upload` does not exist in the N.E.K.O. SDK.
- Restored capture-adapter load safety (plugin stays instantiable on non-Windows hosts) and the manual-capture path: background window capture, foreground-first candidate ranking, `ambiguous` marking, and `[Geo Debug]` diagnostics.
- Restored `tr()` delayed i18n references for entry `name`/`description`; synced the 0.4.1 `plugin.description` across all eight locale files (zh-CN, zh-TW, en, ja, ko, ru, pt, es).
- Kept `[plugin.sdk]` `recommended`/`supported` and `[plugin.i18n]` (`default_locale` + `locales_dir`) in `plugin.toml` alongside the 0.4.1 `version`/`description`.
- Merged the 0.3.0 capture/window-selection tests with the 0.4.x knowledge retrieval tests; `uv run neko-plugin check neko_geo_companion` reports 0 errors and the suite passes 30 tests (2 synthetic image-header cases skipped by design).

## 0.4.1-geo-sleuth-compare
- Added a separate comparison corpus paraphrased from Oldcircle/geo-sleuth global clues.
- Preserved upstream clue-strength labels, observation guidance and counterexamples.
- Added per-record upstream file provenance and attribution/licence notes.
- Removed the 0.4.0 official-source and provisional-community corpus from this comparison build to keep the comparison isolated.
- No capture, round tracking, vision or N.E.K.O. tool interface changes intended.
