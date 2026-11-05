# 09 — Rust Acceleration: When and How

## Principle
Rust is optional, **not** a default requirement. For 5 countries × 6 annual series, network latency, chart rendering, API cold starts and Groq inference will dominate; a rewrite could degrade delivery reliability. Polars already uses native Rust under the hood, and NumPy uses optimized native kernels.

## Candidate hotspots if profiling justifies
1. Repeated rolling-window statistics over large daily/multivariate series.
2. Cross-correlation or pairwise alignment across hundreds/thousands of series (P1/P2).
3. Fast changepoint scoring / robust metric computation after a proven benchmark.
4. Native streaming aggregation of big SDMX CSV files only if size proves material.

## Integration
- Module crate `macrolens_kernels`, using `pyo3` and `maturin` as a CPython extension.
- Input arrays must be contiguous numeric buffers; minimize Python↔Rust conversion overhead; do not cross FFI boundary per observation.
- Provide a pure Python/NumPy fallback with the same function signature and numerical tolerance.
- Unit tests compare Rust vs Python on gaps, NaN, edge cases, large series and overflow.
- Benchmark with `pytest-benchmark` or `time.perf_counter` warm repeat trials, report median/p95 and speedup *including data conversion*.
- Ship only if at least ~2x faster for a measured bottleneck on realistic data with manageable cold start/memory and stable Linux build.

## Release/build tradeoffs
A multi-stage Docker Rust toolchain may inflate build time and deployment risk. Prefer pinned, tested wheels built in CI and reused where appropriate, but verify architecture/ABI. Default production build `ENABLE_RUST=0` until performance tests justify it. No dependency on Rust for P0 correctness.

## Benchmark artifact
| Kernel | N observations | Python ms | Rust ms | conversion ms | total speedup | decision |
|---|---:|---:|---:|---:|---:|---|
| rolling correlation | TBD | TBD | TBD | TBD | TBD | profile first |

Official: https://www.maturin.rs/ ; https://pyo3.rs/
