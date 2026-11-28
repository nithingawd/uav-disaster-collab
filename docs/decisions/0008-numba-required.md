# 0008: Numba is a required dependency

- Status: accepted
- Date: 2026-11-28
- PRD sections: §13 (tech stack), §14 Phase 3 (A* ≤ 100 ms)

## Context

The default map is 400 × 400 × 13 voxels, about 2.1 M. A 2 km+ A* query expands about
40,000 voxels with 26 neighbours each. A pure-Python A* (heapq and NumPy arrays) took
about 3 s per query, 30 times the 100 ms budget. Vectorising the expansion with NumPy does
not help, because A* is sequential.

## Decision

- `numba>=0.59` is a core dependency, not an optional extra. The search kernels (A*,
  Theta*, D* Lite, line walks, the 2D heuristic Dijkstra and the column-cost pass) are
  `@njit` functions in `routing/`.
- Helper wrappers in `routing/grid.py`:
  - `njit` (`cache=True`);
  - `njit_inline` (`inline="always"` for small kernels taking array arguments);
  - `njit_parallel` (`prange`, for the column-cost pass).
- Kernels take flat NumPy arrays and scalars only. Python objects stay on the Python side,
  so mypy strict still covers every public interface. Numba itself is untyped and listed
  under `ignore_missing_imports`.
- The kernels must also run with `NUMBA_DISABLE_JIT=1`, for debugging and line coverage.
  They therefore avoid NumPy-bool arithmetic and other constructs that only work compiled.

## Consequences

- A* median latency on the default map is 85 ms, against about 3 s in pure Python.
- The first call in a process compiles the kernels, or loads them from Numba's on-disk
  cache. Benchmarks warm up first. Tests that build planners pay this once per session.
- Numba pins a NumPy range, which upgrades must respect.
