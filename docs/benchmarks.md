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

## 2026-11-08, Phase 2 (environment)

| Item | Value |
| --- | --- |
| Machine | HP Victus 15-fb0xxx laptop, AMD Ryzen 5 5600H (6 cores / 12 threads), 16 GB RAM, Windows 11 |
| Python | 3.11.18 |
| Packages | pybullet 3.25 (conda-forge build), gymnasium 1.3.0, numpy 2.4.6 |
| Scene | Generated level, seed 0; the environment uses 240 Hz physics, 30 Hz control, 16 beams |

| Configuration | Rate |
| --- | ---: |
| Physics only (kinematic `drive`) | 39,261 steps/s |
| Physics + 16-beam raycast every step | 9,542 steps/s |
| `SynthaxEnv`, random actions | 3,106 env steps/s |
| `SynthaxEnv`, same run in physics steps (x8) | 24,847 physics steps/s |

**Notes**

- This is a laptop, so it covers the "standard laptop CPU" wording of success
  criterion 1. All figures are far above 1,000 steps/s. Power mode (plugged in
  or on battery) was not recorded.
- The environment figure includes episode resets (level generation, route
  check, scene rebuild). In a 3,000-step run, random actions timed out at 900
  steps each (3 episodes), resets took about 12 ms each, and they were about
  4% of the time. Stepping alone ran at 3,114 env steps/s.
- The environment casts one ray batch per control step, not per physics step,
  which is why its physics-step rate is higher than the 16-beam figure above.
- Reproduce with `python scripts/benchmark.py --steps 20000 --env-steps 3000`.

## 2026-11-08, Phase 2 (force-based actuation)

Same laptop, Python and packages as the entry above. `SynthaxEnv` now drives the
robot with `World.drive_force` (tyre forces) instead of the kinematic `drive`.

| Configuration | Rate |
| --- | ---: |
| Physics only (kinematic `drive`) | 36,901 steps/s |
| Physics + 16-beam raycast every step | 9,132 steps/s |
| `SynthaxEnv`, random actions | 2,662 env steps/s |
| `SynthaxEnv`, same run in physics steps (x8) | 21,292 physics steps/s |

**Notes**

- The first two rows still use the kinematic `drive`, so their code path did
  not change; the 4 to 6% drop against the previous entry is run-to-run
  variation or machine state.
- The environment dropped from 3,106 to 2,662 env steps/s (14%). `drive_force`
  reads the pose and velocity and applies a force and a torque on each of the
  8 physics substeps. Still far above 1,000 physics steps/s.
- The oracle run in `docs/solvability.md` (1,000 episodes, about 290 steps each,
  with planning) took 159 s.

## 2026-11-09, Phase 3 (domain randomization)

Same laptop, Python and packages as the Phase 2 entries. The environment now applies the
delay line, backlash and LiDAR models; with randomization off they are pass-through.

| Configuration | Rate |
| --- | ---: |
| Physics only (kinematic `drive`) | 27,049 steps/s |
| Physics + 16-beam raycast every step | 6,500 steps/s |
| `SynthaxEnv`, random actions, randomization off | 2,452 env steps/s (19,620 physics steps/s) |
| `SynthaxEnv`, random actions, randomization on (k = 1, analytic guard only) | 2,348 env steps/s (18,781 physics steps/s) |

**Notes**

- One run of `python scripts/benchmark.py --steps 20000 --env-steps 3000`. The first two rows
  use unchanged code and are 27% and 29% below the previous entry, so the machine was slower
  in this run (power mode not recorded); compare the on and off rows with each other, not
  with earlier entries.
- Randomization on costs about 4%. The physics probe (`RandomizationConfig(probe=True)`) is off
  in this measurement; one probe takes about 0.09 s.
