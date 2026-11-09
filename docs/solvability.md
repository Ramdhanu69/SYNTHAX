# Solvability report

Generated 2026-11-09 by `python scripts/solvability_report.py --seeds 1000 --start-seed 10000 --params nominal --obstacles 6 --out docs/solvability.md`.
6 obstacles, nominal domain parameters, force-based actuation.

| Measure | Value |
| --- | --- |
| Levels tested | 1000 (seeds 10000 to 10999) |
| Planned route | 100.0% |
| **Oracle solved in physics** | **100.0%** (threshold 99%: PASS) |
| Failures: collision | 0 |
| Failures: timeout | 0 |
| Failures: no route | 0 |
| Median steps to goal | 291 (9.7 s simulated) |
| Mean return, solved episodes | 15.05 |
| Wall-clock time | 224.5 s |
| Machine | AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD, 12 logical CPUs, Windows-10-10.0.26300-SP0 |
| Software | Python 3.11.18, pybullet 3.2.5, gymnasium 1.3.0, numpy 2.4.6 |

Failed seeds: none.
