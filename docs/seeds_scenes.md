# Seeds for scenes (Phase 6 onwards)

Level seeds for scene work. They do not overlap any range listed in `docs/seeds.md` (development
0 to 999, Model A held-out 10000 to 10999, validation 20000 to 20099, Phase 5 evaluation 30000 to
30999, reserved 100000 and above). Rules about never tuning on held-out seeds are the same.

| Range | Use |
| --- | --- |
| 40000 to 40999 | development: building and debugging scene code and scene-based policies |
| 50000 to 50099 | validation: picking checkpoints and settings on scenes |
| 60000 to 60999 | held-out: final evaluation on scenes, never tuned on |

A level seed taken from `reset(seed=...)` can fall into any range. Pass the level seed explicitly
when a strict split matters (see `docs/seeds.md`).
