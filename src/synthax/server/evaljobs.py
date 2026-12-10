"""Batch evaluation jobs: models run on the same seeds in a background thread.

A job spec (``parse_spec``) is a JSON object with ``models`` (1 to ``MAX_MODELS``
distinct model ids), and optional ``scene`` (a scene id, default ``junction``) or ``map``
(the file name of a map saved in the server's ``custom_maps`` folder: each seed is then
also the level seed of the map with ``MAP_JITTER``, as goal-only training ends),
or a drone scene ``drone:<name>`` (``field_easy``, ``field_dense``, ``tunnel``; each seed is
also the level seed, the world must be ``D``, and the model ``autopilot`` flies it too),
``traffic_level`` (junction only: 0 to 3, or null for levels 0 to 2 cycled by seed),
``episodes`` (1 to ``MAX_EPISODES`` per model, default 20), ``seed_start`` (default 0)
and ``world`` (``D`` nominal, ``R`` randomization k = 1, ``E`` k = 3; default ``D``).

Seed ``s`` is the environment seed of the episode and, for the junction, also its level
seed (as in ``scripts/evaluate_junction.py``); every model meets the same seeds. Each
episode is deterministic, so ``replay`` re-runs one with its trace.

Results per model (``summary``): episodes, success count, rate and Wilson 95% interval,
collision, timeout and error rates, mean steps and the smallest clearance (m). With two or
more models, each is compared with the first on the seeds both finished (``paired``).
"""

from __future__ import annotations

import math
import secrets
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable

import numpy as np

from synthax.drone.autopilot import Autopilot
from synthax.drone.env import DroneEnv
from synthax.drone.scenes import SCENES as DRONE_SCENES
from synthax.drone.world import CONTROL_HZ as DRONE_HZ
from synthax.eval.stats import bootstrap_mean_ci, permutation_p, wilson
from synthax.models.adapter import ModelAdapter, ModelError
from synthax.sim.trace import TraceRecorder

from .controls import MAX_SEED
from .custom_maps import FILE_NAME, CustomMaps, MapError
from .frames import current_clearance, scene_payload
from .library import LibraryError, SceneLibrary
from .session import JunctionSpec

MAX_EPISODES = 200  # per model
MAX_MODELS = 4
MAX_JOBS_KEPT = 8
WORLDS = {"D": None, "R": 1.0, "E": 3.0}  # randomization scale k
OUTCOMES = ("success", "collision", "timeout", "error")
EXACT_LIMIT = 4000  # label splits enumerated by permutation_p at most; beyond, the same p in closed form
MAP_JITTER = 0.1  # m and rad: the start and obstacle jitter of saved maps, as scripts/train_goal.py's last stage
DRONE_PREFIX = "drone:"
AUTOPILOT = "autopilot"


class JobError(ValueError):
    """A bad job spec or a request the jobs cannot serve now."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class JobSpec:
    models: tuple[str, ...]
    scene: str = "junction"
    traffic_level: int | None = None
    episodes: int = 20
    seed_start: int = 0
    world: str = "D"
    map: str | None = None  # a saved map's file name; scene is then "map:<file>"

    @property
    def seeds(self) -> range:
        return range(self.seed_start, self.seed_start + self.episodes)


def _int(body: dict, key: str, lo: int, hi: int, default: int) -> int:
    v = body.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise JobError(f"{key}: expected an integer {lo} to {hi}")
    return v


def parse_spec(body: Any) -> JobSpec:
    if not isinstance(body, dict):
        raise JobError("body: expected a JSON object")
    unknown = sorted(set(body) - {"models", "scene", "traffic_level", "episodes", "seed_start", "world", "map"})
    if unknown:
        raise JobError(f"{unknown[0]}: unknown key")
    models = body.get("models")
    if (
        not isinstance(models, list) or not 1 <= len(models) <= MAX_MODELS
        or not all(isinstance(m, str) and 0 < len(m) <= 100 for m in models) or len(set(models)) != len(models)
    ):
        raise JobError(f"models: expected 1 to {MAX_MODELS} distinct model ids")
    map_file = body.get("map")
    if map_file is not None:
        if "scene" in body:
            raise JobError("map: give a scene or a saved map, not both")
        if not isinstance(map_file, str) or not FILE_NAME.fullmatch(map_file):
            raise JobError("map: expected a saved map's file name (<name>-<8 hex>.json)")
    scene = body.get("scene", "junction") if map_file is None else f"map:{map_file}"
    if not isinstance(scene, str) or not scene:
        raise JobError("scene: expected a scene id")
    level = body.get("traffic_level")
    if level is not None:
        if scene != "junction":
            raise JobError("traffic_level: applies to the junction only")
        level = _int(body, "traffic_level", 0, 3, 0)
    episodes = _int(body, "episodes", 1, MAX_EPISODES, 20)
    seed_start = _int(body, "seed_start", 0, MAX_SEED - episodes + 1, 0)
    world = body.get("world", "D")
    if world not in WORLDS:
        raise JobError(f"world: expected one of {', '.join(WORLDS)}")
    return JobSpec(tuple(models), scene, level, episodes, seed_start, world, map_file)


class AutopilotModel(ModelAdapter):
    """The drone autopilot as a model: it plans on the scene of each episode and reads the drone's state."""

    metadata = {"name": AUTOPILOT, "description": "The drone autopilot: plans a path and flies it.", "source": "builtin"}
    action_dim = 4

    def __init__(self, env: Any, seed: int) -> None:
        if not isinstance(env.unwrapped, DroneEnv):
            raise ModelError("autopilot: flies drones only")
        self.env = env.unwrapped
        self.reset()

    def reset(self) -> None:
        self.pilot = Autopilot(self.env.scene)

    def act(self, obs: np.ndarray) -> np.ndarray:
        return self.pilot.act(self.env.world.state())


def make_job_env(spec: JobSpec, library: SceneLibrary, maps: CustomMaps | None = None) -> tuple[Any, bool]:
    """The environment of a job, and whether the seed is also the level seed (junction, saved maps, drones)."""
    if spec.scene.startswith(DRONE_PREFIX):
        name = spec.scene[len(DRONE_PREFIX) :]
        if name not in DRONE_SCENES:
            raise JobError(f"scene: no drone scene {name[:80]!r}; expected one of {', '.join(DRONE_SCENES)}")
        if spec.world != "D":
            raise JobError("world: drone scenes have no randomization; use D")
        return DroneEnv(name), True
    from synthax.env import EnvConfig
    from synthax.randomization import RandomizationConfig
    from synthax.sim.car_env import CarSceneEnv, junction_config
    from synthax.sim.scene_env import FixedSceneSource, SceneEnv

    k = WORLDS[spec.world]
    randomization = None if k is None else RandomizationConfig(scale_k=k)
    if spec.scene == "junction":
        from synthax.sim.junction_env import JunctionEnv

        levels = (0, 1, 2) if spec.traffic_level is None else (spec.traffic_level,)
        return JunctionEnv(levels, config=junction_config(randomization=randomization)), True
    if spec.map is not None:
        from synthax.sim.goal_env import CustomSource

        if maps is None:
            raise JobError("map: this server has no saved maps")
        try:
            source = CustomSource(maps.read(spec.map), MAP_JITTER)
        except MapError as e:
            raise JobError(f"map: {e}", e.status) from e
        return CarSceneEnv(source, junction_config(randomization=randomization)), True
    try:
        source = library.resolve(spec.scene)
    except LibraryError as e:
        raise JobError(str(e)) from e
    if isinstance(source, JunctionSpec):  # pragma: no cover  (only "junction" resolves to one)
        raise JobError("scene: use the junction id")
    if source.ego.vehicle.type == "car":
        return CarSceneEnv(FixedSceneSource(source), junction_config(randomization=randomization)), False
    return SceneEnv(FixedSceneSource(source), EnvConfig(randomization=randomization)), False


def run_episode(env: Any, factory: Callable[[Any, int], Any], seed: int, level_seed: int, record: bool = False) -> dict[str, Any]:
    """One episode; with ``record``, its ``synthax.sim.trace`` trace under ``trace``."""
    obs, info = env.reset(seed=seed, options={"level_seed": level_seed})
    model = factory(env, seed)
    model.reset()
    trace = None
    if record and isinstance(env.unwrapped, DroneEnv):
        trace = TraceRecorder(f"drone {env.scene.kind}", 1.0 / DRONE_HZ)
    elif record:
        trace = TraceRecorder(env.scene.name, 1.0 / env.config.control_hz)
    if trace:
        trace.record(env.world.snapshot(), info)
    total, steps, error, smallest = 0.0, 0, None, math.inf
    while True:
        try:
            action = model(obs)
        except ModelError as e:
            error = str(e)
            break
        obs, reward, terminated, truncated, info = env.step(action)
        total += float(reward)
        steps += 1
        if "min_clearance" not in info:
            smallest = min(smallest, current_clearance(env))
        elif env.scene.actors:  # without other vehicles the car env's 6 m is a placeholder, not a distance
            smallest = float(info["min_clearance"])
        if trace:
            trace.record(env.world.snapshot(), info)
        if terminated or truncated:
            break
    outcome = "error" if error else "success" if info["success"] else "collision" if info["collided"] else "timeout"
    row = {
        "seed": seed, "outcome": outcome, "steps": steps, "return": round(total, 4),
        "min_clearance": None if math.isinf(smallest) else round(smallest, 4),
        "collided_with": info.get("collided_with"), "error": error,
    }
    if trace:
        row["trace"] = trace.to_dict()
    return row


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    out: dict[str, Any] = {"episodes": n}
    if n == 0:
        return out
    successes = sum(r["outcome"] == "success" for r in rows)
    lo, hi = wilson(successes, n)
    out.update(successes=successes, success_rate=successes / n, success_ci=[lo, hi])
    for k in OUTCOMES[1:]:
        out[f"{k}_rate"] = sum(r["outcome"] == k for r in rows) / n
    out["mean_steps"] = sum(r["steps"] for r in rows) / n
    clearances = [r["min_clearance"] for r in rows if r["min_clearance"] is not None]
    out["min_clearance"] = min(clearances) if clearances else None
    return out


def exact_p(a: list[int], b: list[int]) -> float:
    """``permutation_p(a, b)`` (exact, one-sided: B better) for 0/1 outcomes of equal-sized
    groups. With 0/1 outcomes the Mann-Whitney U is increasing in B's success count, so
    when there are too many label splits to enumerate the same p is the hypergeometric
    tail (one-sided Fisher exact test)."""
    n = len(a)
    if math.comb(2 * n, n) <= EXACT_LIMIT:
        return permutation_p(a, b)
    total, kb = sum(a) + sum(b), sum(b)
    return sum(math.comb(total, k) * math.comb(2 * n - total, n - k) for k in range(kb, min(n, total) + 1)) / math.comb(2 * n, n)


def paired(model_a: str, rows_a: list[dict[str, Any]], model_b: str, rows_b: list[dict[str, Any]]) -> dict[str, Any]:
    """B against A on the seeds both finished: outcomes per seed, the difference in success
    rate (B - A) with a paired bootstrap 95% interval (seeds resampled), and the exact
    one-sided p that B succeeds more often (``exact_p``)."""
    by_b = {r["seed"]: r for r in rows_b}
    pairs = [(r["seed"], r["outcome"], by_b[r["seed"]]["outcome"]) for r in rows_a if r["seed"] in by_b]
    out: dict[str, Any] = {
        "a": model_a, "b": model_b, "seeds": len(pairs),
        "pairs": [{"seed": s, "a": oa, "b": ob} for s, oa, ob in pairs],
    }
    if not pairs:
        return out
    a = [int(oa == "success") for _, oa, _ in pairs]
    b = [int(ob == "success") for _, _, ob in pairs]
    diffs = [y - x for x, y in zip(a, b)]
    lo, hi = bootstrap_mean_ci(diffs)
    out.update(
        both=sum(x and y for x, y in zip(a, b)), only_a=sum(x and not y for x, y in zip(a, b)),
        only_b=sum(y and not x for x, y in zip(a, b)), neither=sum(not x and not y for x, y in zip(a, b)),
        diff=float(np.mean(diffs)), diff_ci=[lo, hi], p_b_better=exact_p(a, b),
    )
    return out


class Job:
    def __init__(self, jid: str, spec: JobSpec) -> None:
        self.id, self.spec = jid, spec
        self.status = "running"
        self.error: str | None = None
        self.rows: dict[str, list[dict[str, Any]]] = {m: [] for m in spec.models}
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.started, self.finished = time.time(), None

    def view(self) -> dict[str, Any]:
        with self.lock:
            rows = {m: list(r) for m, r in self.rows.items()}
            status, error = self.status, self.error
        models = self.spec.models
        return {
            "id": self.id, "status": status, "error": error, "spec": {**asdict(self.spec), "models": list(models)},
            "progress": {"done": sum(len(r) for r in rows.values()), "total": self.spec.episodes * len(models)},
            "results": {m: summary(rows[m]) for m in models},
            "comparisons": [paired(models[0], rows[models[0]], m, rows[m]) for m in models[1:]],
            "episodes": rows,
        }


class EvalJobs:
    """The jobs of one server; at most one runs at a time. ``busy`` names other work
    (training) that also blocks a new job, or returns None."""

    def __init__(
        self, library: SceneLibrary, factory: Callable[[str], Any], busy: Callable[[], str | None] = lambda: None,
        maps: CustomMaps | None = None,
    ) -> None:
        self.library, self.factory, self.busy, self.maps = library, factory, busy, maps
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def model(self, model_id: str) -> Any:
        """The factory of a model id: the registry's, or the drone autopilot."""
        return AutopilotModel if model_id == AUTOPILOT else self.factory(model_id)

    def running(self) -> Job | None:
        with self.lock:
            return next((j for j in self.jobs.values() if j.status == "running"), None)

    def start(self, body: Any) -> Job:
        spec = parse_spec(body)
        try:
            factories = {m: self.model(m) for m in spec.models}
        except ModelError as e:
            raise JobError(str(e)) from e
        env, level_is_seed = make_job_env(spec, self.library, self.maps)
        try:
            env.reset(seed=spec.seed_start, options={"level_seed": spec.seed_start if level_is_seed else 0})
            for f in factories.values():
                f(env, spec.seed_start)  # refuse a model that does not fit before starting
        except ModelError as e:
            env.close()
            raise JobError(str(e)) from e
        other = self.busy()  # outside our lock: the training launcher takes it while holding its own
        with self.lock:
            if other or any(j.status == "running" for j in self.jobs.values()):
                env.close()
                raise JobError(f"busy: {other or 'another evaluation job is running'}; wait or cancel it", 409)
            job = Job(secrets.token_hex(8), spec)
            self.jobs[job.id] = job
            for old in [j for j in self.jobs.values() if j.status != "running"][:-MAX_JOBS_KEPT]:
                del self.jobs[old.id]
        job.thread = threading.Thread(target=self._run, args=(job, env, factories, level_is_seed), name=f"eval-{job.id}", daemon=True)
        job.thread.start()
        return job

    def close(self, timeout: float = 10.0) -> None:
        """Cancel every job and wait for its thread, so none is still stepping after the server is closed."""
        with self.lock:
            jobs = list(self.jobs.values())
        for job in jobs:
            job.cancel.set()
        for job in jobs:
            if job.thread is not None:
                job.thread.join(timeout)

    def _run(self, job: Job, env: Any, factories: dict[str, Any], level_is_seed: bool) -> None:
        try:
            for seed in job.spec.seeds:
                for m, f in factories.items():
                    if job.cancel.is_set():
                        with job.lock:
                            job.status = "cancelled"
                        return
                    row = run_episode(env, f, seed, seed if level_is_seed else 0)
                    with job.lock:
                        job.rows[m].append(row)
            with job.lock:
                job.status = "done"
        except Exception as e:  # noqa: BLE001  (a failure ends this job, not the server)
            with job.lock:
                job.status, job.error = "error", f"{type(e).__name__}: {e}"
        finally:
            job.finished = time.time()
            env.close()

    def get(self, jid: str) -> Job:
        with self.lock:
            job = self.jobs.get(jid)
        if job is None:
            raise JobError(f"no job {jid}", 404)
        return job

    def replay(self, jid: str, model: str, seed: int) -> dict[str, Any]:
        """Re-run one episode of a job with its trace, plus the scene to draw it on."""
        job = self.get(jid)
        if model not in job.spec.models:
            raise JobError(f"model: {model[:80]!r} is not in job {jid}", 404)
        if seed not in job.spec.seeds:
            raise JobError(f"seed: {seed} is not in job {jid} ({job.spec.seed_start} to {job.spec.seeds[-1]})")
        try:
            factory = self.model(model)
        except ModelError as e:
            raise JobError(str(e)) from e
        env, level_is_seed = make_job_env(job.spec, self.library, self.maps)
        try:
            row = run_episode(env, factory, seed, seed if level_is_seed else 0, record=True)
            row["scene"] = scene_payload(env.scene)
        except ModelError as e:
            raise JobError(str(e)) from e
        finally:
            env.close()
        return {"job": jid, "model": model, **row}
