# Changelog

## 2026-10-30

- Add portable tracked-prose hygiene tests with privacy-safe diagnostics.


What changed in this repository, newest first, grouped by the date the
work landed on `main`. A number named here is read from a committed record
under `reports/`.

## Unreleased

- 2026-12-12: SECURITY.md states the project's scope, the supported versions (`main` and the `v1.0.0` tag) and how to report a vulnerability privately through GitHub private vulnerability reporting.
- 2026-12-12: Tests for `models/eval` (`eval_detector`, `eval_forecaster` and their CLIs) on the 5k fixture with constant baseline models, so AUC, F1, per-class rates, MAE, RMSE, reduction and gate results are checked against hand-derived values.
- 2026-12-12: Tests for `features/extractors.py`, the public window-extraction import surface: re-export identity, `FeatureWindow` aggregates, sliding-window cadence and argument validation.
- 2026-11-03: Synthetic network addresses in the test fixtures and the CLI's sample generator moved from private ranges to the 198.18.0.0/15 benchmarking range, one /24 per original network with the last octet kept, so distinct addresses stay distinct. Tests: 348 passed, 9 skipped.
- 2026-11-03: The report header band reads "EmbodiedEdge Evidence"; the Labs label the earlier rename missed is removed from the theme and the four report pages.
- 2026-11-03: Evidence pages and their theme name the lab EmbodiedEdge; the retired EmbodiedEdge Labs name is removed.

- 2026-10-30: Link repository instructions to the shared hygiene policy and summarize board labels, private identifiers, hooks, immutable history and external handoff notes.
- TensorRT on the Thor, measured three ways (engine build, ONNX Runtime
  provider placement, benchmark with the TensorRT provider requested): no
  engine can be built for the shipped `ai.onnx.ml` tree and linear models,
  the provider falls back to the CPU, and the README now says so with the
  records (`reports/thor_tensorrt_*`, `reports/thor_benchmark_trt*`).
- Ingestion micro-benchmark measured on the Jetson AGX Thor
  (`reports/thor_benchmark*`, tegrastats sidecar).
- Reports name boards, not machines.
- Em dashes removed from the operator runbook title and the datasets note.
- This changelog.
