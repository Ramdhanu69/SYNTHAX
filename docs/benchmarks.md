# Benchmarks

Record of headless throughput measurements. Target (roadmap success criterion 1):
at least 1,000 physics steps per second on a standard laptop CPU.

Reproduce with:

```bash
python scripts/benchmark.py --steps 20000
```

## 2026-11-02, Phase 1

| Item | Value |
| --- | --- |
| Machine | Intel Xeon @ 2.10 GHz, 2 vCPU, Linux (cloud sandbox, **not** a laptop) |
| Python | 3.13.18 |
| PyBullet | 3.2.x, DIRECT mode, timestep 1/240 s |
| Scene | Generated level, seed 0, robot driven at 0.5 m/s with 0.2 rad/s yaw |

| Configuration | Steps per second |
| --- | ---: |
| Physics only | 49,736 |
| Physics + 16-beam raycast (max range 6 m) | 10,956 |

**Notes**

- Both figures are well above the 1,000 steps/s target, on a slower machine than
  the target laptop. The target still needs to be re-checked on a laptop before
  it is marked as met.
- Raycasting costs about 4.5x the physics step with 16 beams. Keep this in mind
  when adding beams or raising the sensor rate.
- The benchmark resets the scene every 500 steps. The reset cost is included.
