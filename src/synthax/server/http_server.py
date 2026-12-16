"""The live-simulation HTTP server: a JSON API over ``http.server`` on 127.0.0.1 only.

=========================================== ==================================================
Route                                       Answer
=========================================== ==================================================
``GET /api/scenes``                         ``{"scenes": [...]}`` (``SceneLibrary.entries``)
``POST /api/scenes``                        201 ``{"id": "upload:<hex>", "scene"}``: an uploaded
                                            scene JSON or PNG plan (``uploads``), kept in
                                            memory for this server run
``GET /api/demo``                           the demo playlist (``demo``; no entries when the
                                            scenes folder has none; 500 if it is broken)
``POST /api/sessions``                     201 ``{"id", "scene", "frame"}``; body ``{"scene": id,
                                            "params": {...}, "seed": int, "driver": name}``
                                            (only ``scene`` is required; scene ``drone``
                                            makes a ``drone_session`` with its own drivers
                                            and frames)
``GET /api/sessions/<id>``                  ``{"id", "scene", "frame"}``
``GET /api/sessions/<id>/frame``            the current frame (``synthax.server.frames``)
``POST /api/sessions/<id>/control``         ``{"frame"}`` after a command (``controls``)
``DELETE /api/sessions/<id>``               ``{"deleted": id}``
``GET /api/sessions/<id>/stream``           Server-sent events, see below
``GET /api/sessions/<id>/trace``            the episode so far as a ``synthax.sim.trace`` file
                                            (a download)
``GET /api/models?scene=<id>``              ``{"scene", "obs_dim", "action_dim", "models"}``:
                                            ``ModelRegistry.entries`` with ``compatible`` and
                                            ``reason`` for that scene (default ``junction``)
``POST /api/models/upload?filename=<n>.npz`` 201 ``{"id", "model"}``: an ``application/
                                            octet-stream`` body of at most 20 MB, validated
                                            as a ``NumpyMLP`` file and saved under a
                                            generated name (the file name is only checked)
``POST /api/eval``                          202 a job view: starts an ``evaljobs`` job (409
                                            while another job or training runs)
``GET /api/eval/<id>``                      the job view: ``status``, ``progress``, ``results``
                                            per model, ``comparisons``, ``episodes``
``POST /api/eval/<id>/cancel``              the job view; the job stops after its episode
``GET /api/eval/<id>/episode?model=&seed=`` one episode of the job re-run, with its
                                            ``trace`` and ``scene``
``POST /api/train``                         202 the launcher view: starts
                                            ``scripts/train_junction.py`` (``training``; 409
                                            while a run or a job runs)
``POST /api/train/start``                   202 the launcher view: starts a goal-only run
                                            of ``scripts/train_goal.py`` on a saved map or the
                                            junction (``training.goal_request``; 409 while a
                                            run or a job runs)
``GET /api/train/log``,                     the launcher view: ``{"running", "returncode",
``GET /api/train/status``                   "kind", "run", "map_name", "stopping", "args",
                                            "lines"}``
``GET /api/train/progress``                 the goal-only run's ``progress.summarize`` with
                                            ``run``, ``running``, ``kind`` and ``map_name``
                                            (``{"run": null}`` before a run)
``GET /api/train/milestones``               ``{"run", "kind", "map", "map_name", "scene",
                                            "params", "seed", "latest", "milestones"}``: model
                                            ids (``run:<run>/<file>``) of the run's milestones,
                                            the scene to watch them on, and its seed
``POST /api/train/drone/start``             202 the launcher view: starts a drone run of
                                            ``scripts/train_drone.py`` (``training.drone_request``;
                                            409 while a training run or evaluation job runs)
``GET /api/train/drone/progress``           the drone run's ``progress.summarize`` with ``run``,
                                            ``running``, ``stopping``, ``returncode``, ``phases``
                                            (the curriculum's stage names), ``model`` (its
                                            exported model's id once it has ended, else None)
                                            and ``reached`` (that model's stage); ``{"run": null}``
                                            before one
``POST /api/train/stop``                    the launcher view after asking the run to stop
                                            (a goal-only run gets its STOP file; a junction
                                            run is ended); the ``/api/train`` routes answer
                                            403 unless the server allows training
``POST /api/custom/validate``               ``{"valid", "errors"}`` for an editor document
                                            (``synthax.scene.custom``); each error has
                                            ``where`` (its JSON path) and ``message``
``POST /api/custom/load``                   201 ``{"scene_id", "id", "scene", "frame"}``: body
                                            ``{"document", "driver"?, "seed"?}`` (driver
                                            ``path`` by default); 400 with ``errors``
``GET /api/custom/saved``                   ``{"maps": [{"file", "name"}]}``; with
                                            ``?file=<name>``: ``{"file", "document"}``
``POST /api/custom/saved``                  201 ``{"file"}``: saves a valid document in
                                            ``custom_dir`` (``custom_maps``)
``GET /`` and ``GET /static/<file>``        the browser client (``static/``)
=========================================== ==================================================

**Stream**: ``text/event-stream`` of ``event: frame`` messages (``data`` is a frame, ``id``
its step). While the session plays, the stream runs the control steps due by the clock
(``SimSession.advance``: control rate times speed) and sends a frame at most every
1/60 s, so at high speed one frame covers several steps. While paused it sends a frame
when anything changes and a ``: ping`` comment every second, which also notices a client
that left. Deleting the session (or closing the server) ends the stream with
``event: end``. A stream keeps its session from being reaped as idle.

Errors are ``{"error": message}`` with status 400 (bad input), 404, 405, 411, 413 (body over
``MAX_BODY``), 415 or 503 (too many sessions). Static files are served only by exact name from the package's ``static`` folder
(letters, digits, ``_`` and ``-``, then ``.html``, ``.js`` or ``.css``; or ``js/`` and such a
name ending ``.js`` from its ``js`` subfolder), so ``..``, encoded
separators and absolute paths never reach the file system. Requests whose ``Host`` is not this server's
loopback address are refused (400), which blocks DNS-rebinding pages. Policy drivers load
only models inside ``policy_dir``: ``policy:<path>`` is relative to it. ``model:<id>``
drivers use the ``ModelRegistry`` of ``models_dir``. The API never runs uploaded code: a
model upload is a weights-only ``.npz``, and a Python policy file is loaded only from the
command line (``policy_file``).
"""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

from synthax.drone.env import DroneEnv
from synthax.models.adapter import ModelError, UnknownModelError
from synthax.models.numpy_mlp import MAX_FILE as MAX_MODEL_FILE
from synthax.models.policy_file import PolicyFile
from synthax.models.registry import NPZ_PREFIX, ModelRegistry, env_dims, read_record
from synthax.scene import scene_hash
from synthax.scene.custom import CustomError, build_scene, check_document
from synthax.train.curriculum import STAGES
from synthax.train.progress import summarize

from .controls import MAX_SEED, apply_command, parse_command
from .custom_maps import MAX_DOCUMENT, CustomMaps, MapError
from .demo import PlaylistError, load_playlist
from .drivers import MODEL_PREFIX, POLICY_PREFIX, DriverError, follow_run_driver, make_driver, model_driver
from .drone_session import DRONE_SCENE_ID, DroneSession, drone_driver, drone_spec
from .evaljobs import EvalJobs, JobError
from .frames import make_frame, scene_payload
from .library import LibraryError, SceneLibrary, describe
from .session import DriverFactory, SimSession, make_env
from .training import TrainLauncher
from .uploads import UploadError, scene_from_upload

HOST = "127.0.0.1"
MAX_BODY = 2 * 1024 * 1024  # bytes
MAX_SESSIONS = 8
IDLE_TIMEOUT = 600.0  # s without a request before a session is closed
MIN_FRAME_PERIOD = 1.0 / 60.0  # s between stream frames at most speeds
PING_PERIOD = 1.0  # s between keep-alive comments while nothing changes
_SESSION = re.compile(r"^/api/sessions/([0-9a-f]{16})(?:/([a-z]+))?$")
STATIC_DIR = Path(__file__).parent / "static"
_STATIC_NAME = re.compile(r"^[A-Za-z0-9_-]+\.(html|js|css)$")
_MODULE_NAME = re.compile(r"^js/[A-Za-z0-9_-]+\.(js)$")  # the demo view's ES modules
CONTENT_TYPES = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8"}
# The tab icon: a car in the app's colours (style.css --bg, --accent, --ink); a constant so no static file needs a URL.
FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#0f131b"/>'
    '<path d="M9 15l2.6-5.2c.3-.5.8-.8 1.4-.8h6c.6 0 1.1.3 1.4.8L23 15z" fill="#3f8cff"/>'
    '<path d="M11.4 14l1.6-3.2h6l1.6 3.2z" fill="#0f131b"/>'
    '<rect x="4" y="14.5" width="24" height="7.5" rx="3" fill="#3f8cff"/>'
    '<circle cx="10.5" cy="22.5" r="3.2" fill="#e6e9ef" stroke="#0f131b" stroke-width="1.4"/>'
    '<circle cx="21.5" cy="22.5" r="3.2" fill="#e6e9ef" stroke="#0f131b" stroke-width="1.4"/></svg>'
)
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data: blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
_UPLOAD_NAME = re.compile(r"[A-Za-z0-9 ._()-]{1,200}\.npz", re.IGNORECASE)
_EVAL = re.compile(r"^/api/eval/([0-9a-f]{16})(?:/(cancel|episode))?$")
_MILESTONE_FILE = re.compile(r"[0-9]{2}_[a-z0-9_]{1,30}\.npz")
JOURNEY_SEED = 50000  # a validation seed (docs/seeds_scenes.md): milestones are watched on it
JOURNEY_TRAFFIC = 1  # light traffic when a junction run's milestones are watched
TRAIN_ROUTES = {
    "/api/train": "POST", "/api/train/log": "GET", "/api/train/stop": "POST", "/api/train/start": "POST",
    "/api/train/status": "GET", "/api/train/progress": "GET", "/api/train/milestones": "GET",
    "/api/train/drone/start": "POST", "/api/train/drone/progress": "GET",
}


MAX_ERROR_TEXT = 300  # characters of an error message: messages echo what the caller sent, which may be megabytes


def clip(text: str) -> str:
    return text if len(text) <= MAX_ERROR_TEXT else text[: MAX_ERROR_TEXT - 1] + "…"


def read_milestones(run_dir: Path, run: str) -> list[dict[str, Any]]:
    """A run's ``milestones.json`` entries whose file is a plain milestone ``.npz``, as ``run:`` model ids."""
    try:
        index = json.loads((run_dir / "milestones.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        index = []
    return [
        {"label": e["label"], "step": e["step"], "stage": e.get("stage"), "stage_success": e.get("stage_success"),
         "model": f"run:{run}/{e['file'][: -len('.npz')]}"}
        for e in (index if isinstance(index, list) else [])
        if isinstance(e, dict) and isinstance(e.get("file"), str) and _MILESTONE_FILE.fullmatch(e["file"])
    ]


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def status_of(error: BaseException | None, default: int = 400) -> int:
    """404 when an unknown model or run id is behind ``error`` (errors are re-raised ``from`` their cause), else ``default``."""
    while error is not None:
        if isinstance(error, UnknownModelError):
            return 404
        error = error.__cause__
    return default


class SimServer(ThreadingHTTPServer):
    """Serves the API on ``127.0.0.1:port`` (0 picks a free port; see ``port``)."""

    daemon_threads = True

    def __init__(
        self,
        port: int = 0,
        scenes_dir: str | Path | None = None,
        policy_dir: str | Path | None = None,
        max_sessions: int = MAX_SESSIONS,
        idle_timeout: float = IDLE_TIMEOUT,
        quiet: bool = True,
        models_dir: str | Path = "models",
        policy_file: PolicyFile | None = None,
        allow_train: bool = False,
        train_command: list[str] | None = None,
        goal_train_command: list[str] | None = None,
        drone_train_command: list[str] | None = None,
        custom_dir: str | Path = "custom_maps",
        runs_dir: str | Path = "runs",
    ) -> None:
        self.library = SceneLibrary(scenes_dir)
        self.custom_maps = CustomMaps(custom_dir)
        self.runs_dir = Path(runs_dir)
        self.models = ModelRegistry(models_dir, policy_file, self.runs_dir)
        self.allow_train = allow_train
        self.training = TrainLauncher(train_command, goal_train_command, drone_train_command)
        self.evaljobs = EvalJobs(
            self.library, self.models.factory, lambda: "a training run is running" if self.training.running() else None,
            self.custom_maps,
        )
        self.policy_dir = Path(policy_dir).resolve() if policy_dir is not None else None
        self.max_sessions = max_sessions
        self.idle_timeout = idle_timeout
        self.quiet = quiet
        self.sessions: dict[str, SimSession] = {}
        self.sessions_lock = threading.Lock()
        super().__init__((HOST, port), Handler)  # calls server_close if the bind fails

    @property
    def port(self) -> int:
        return self.server_address[1]

    # ------------------------------------------------------------ sessions

    def resolve_driver(self, name: str) -> DriverFactory:
        if name.startswith(POLICY_PREFIX):
            if self.policy_dir is None:
                raise DriverError("policy: this server was started without a policy folder")
            rel = name[len(POLICY_PREFIX) :]
            if not rel or rel.startswith(("/", "\\")) or ":" in rel or ".." in Path(rel).parts:
                raise DriverError("policy: give a path relative to the policy folder")
            path = (self.policy_dir / rel).resolve()
            if not path.is_relative_to(self.policy_dir):
                raise DriverError("policy: the path leaves the policy folder")
            return make_driver(POLICY_PREFIX + str(path))
        if name.startswith(MODEL_PREFIX):
            ident = name[len(MODEL_PREFIX) :]
            try:
                if ident.startswith("run:") and "/" not in ident:  # model:run:<run> follows a training run
                    return follow_run_driver(self.models, ident[len("run:") :])
                return model_driver(self.models.factory(ident))
            except ModelError as e:
                raise DriverError(str(e)) from e
        return make_driver(name)

    def model_list(self, scene_id: str) -> dict[str, Any]:
        """The models, with their fit to a scene's environment (built and reset once)."""
        if scene_id == DRONE_SCENE_ID:
            env, level_seed = DroneEnv(), 0
        else:
            try:
                source = self.library.resolve(scene_id)
            except LibraryError as e:
                raise ApiError(400, str(e)) from e
            env, level_seed = make_env(source)
        try:
            env.reset(seed=0, options={"level_seed": level_seed})
            obs_dim, action_dim = env_dims(env)
            return {"scene": scene_id, "obs_dim": obs_dim, "action_dim": action_dim, "models": self.models.entries(env)}
        finally:
            env.close()

    def train_progress(self) -> dict[str, Any]:
        goal, view = self.training.goal, self.training.view()
        if goal is None:
            return {"run": None}
        info = {"run": goal["run"], "running": view["running"] and view["kind"] == "goal", "kind": goal["kind"],
                "map_name": goal["map_name"]}
        return {**info, **summarize(goal["run_dir"] / "progress.jsonl", goal["kind"], goal["total_timesteps"])}

    def drone_run(self) -> str | None:
        """The drone run this server started, watchable before its folder exists."""
        return None if self.training.drone is None else self.training.drone["run"]

    def drone_progress(self) -> dict[str, Any]:
        """Where the drone run is, its milestones and, once it has ended, its exported model and the stage reached."""
        drone, view = self.training.drone, self.training.view()
        if drone is None:
            return {"run": None}
        mine = view["kind"] == "drone"
        running = view["running"] and mine
        model = reached = None
        npz = drone["models_dir"] / f"{drone['run']}.npz"
        if not running and npz.is_file():
            model = NPZ_PREFIX + npz.stem
            reached = (read_record(npz.with_suffix(".json")) or {}).get("stage")
        return {
            "run": drone["run"], "running": running, "stopping": running and view["stopping"],
            "returncode": view["returncode"] if mine else None, "phases": [s["name"] for s in STAGES["drone"]],
            "model": model, "reached": reached, "milestones": read_milestones(drone["run_dir"], drone["run"]),
            **summarize(drone["run_dir"] / "progress.jsonl", "drone", drone["total_timesteps"]),
        }

    def train_milestones(self) -> dict[str, Any]:
        """The goal-only run's milestone models, its latest model, and the scene to watch them on."""
        goal = self.training.goal
        if goal is None:
            return {"run": None, "milestones": [], "latest": None}
        run_dir, run = goal["run_dir"], goal["run"]
        milestones = read_milestones(run_dir, run)
        if goal["document"] is None:
            scene, params = "junction", {"seed": JOURNEY_SEED, "traffic_level": JOURNEY_TRAFFIC}
        else:
            built = build_scene(goal["document"])
            uid = scene_hash(built)[:16]
            self.library.add(uid, built)
            scene, params = f"upload:{uid}", None
        return {
            "run": run, "kind": goal["kind"], "map": goal["map"], "map_name": goal["map_name"], "scene": scene,
            "params": params, "seed": JOURNEY_SEED,
            "latest": f"run:{run}/latest" if (run_dir / "latest.npz").is_file() else None, "milestones": milestones,
        }

    def reap(self) -> None:
        """Close sessions idle for longer than ``idle_timeout``."""
        now = time.monotonic()
        with self.sessions_lock:
            stale = [sid for sid, s in self.sessions.items() if now - s.last_access > self.idle_timeout]
            closed = [self.sessions.pop(sid) for sid in stale]
        for s in closed:
            s.close()

    def create_session(self, body: Any) -> tuple[str, SimSession]:
        if not isinstance(body, dict):
            raise ApiError(400, "body: expected a JSON object")
        unknown = sorted(set(body) - {"scene", "params", "seed", "driver"})
        if unknown:
            raise ApiError(400, f"{unknown[0]}: unknown key")
        if "scene" not in body:
            raise ApiError(400, "scene: required")
        params = body.get("params", {})
        if not isinstance(params, dict):
            raise ApiError(400, "params: expected an object")
        seed = body.get("seed", 0)
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MAX_SEED:
            raise ApiError(400, f"seed: expected an integer 0 to {MAX_SEED}")
        driver = body.get("driver", "zero")
        if not isinstance(driver, str) or not driver:
            raise ApiError(400, "driver: expected a non-empty string")
        self.reap()
        full = ApiError(503, f"too many sessions (at most {self.max_sessions}); delete one first")
        with self.sessions_lock:
            if len(self.sessions) >= self.max_sessions:
                raise full
        try:
            if body["scene"] == DRONE_SCENE_ID:
                factory = drone_driver(driver, self.models, self.drone_run())
                session = DroneSession(drone_spec(params), seed=seed, driver=factory, driver_name=driver)
            else:
                source = self.library.resolve(body["scene"], params)
                factory = self.resolve_driver(driver)
                session = SimSession(source, seed=seed, driver=factory, driver_name=driver, bot_driver=self.resolve_driver)
        except ValueError as e:  # LibraryError, DriverError, DroneParamsError, no free start slot for an extra bot
            raise ApiError(status_of(e), str(e)) from e
        sid = secrets.token_hex(8)
        with self.sessions_lock:
            # building took a while, and other clients may have filled the last slots meanwhile
            if len(self.sessions) < self.max_sessions:
                self.sessions[sid] = session
                return sid, session
        session.close()
        raise full

    def session(self, sid: str) -> SimSession:
        with self.sessions_lock:
            s = self.sessions.get(sid)
        if s is None:
            raise ApiError(404, f"no session {sid}")
        s.touch()
        return s

    def delete_session(self, sid: str) -> None:
        with self.sessions_lock:
            s = self.sessions.pop(sid, None)
        if s is None:
            raise ApiError(404, f"no session {sid}")
        s.close()

    def server_close(self) -> None:
        super().server_close()
        self.evaljobs.close()
        self.training.stop()
        with self.sessions_lock:
            sessions = list(self.sessions.values())
            self.sessions.clear()
        for s in sessions:
            s.close()


def session_view(sid: str, session: SimSession) -> dict[str, Any]:
    return {"id": sid, "scene": scene_payload(session.env.scene), "frame": make_frame(session)}


def _reject_constant(name: str) -> Any:
    raise ValueError(f"{name} is not a number")


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    d: dict = {}
    for key, value in pairs:
        if key in d:
            raise ValueError(f"duplicate key {key!r}")
        d[key] = value
    return d


class Handler(BaseHTTPRequestHandler):
    server: SimServer
    server_version = "synthax"
    sys_version = ""

    # ------------------------------------------------------------ plumbing

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if not self.server.quiet:
            super().log_message(format, *args)

    def send_bytes(self, status: int, data: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status: int, payload: Any) -> None:
        data = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode("utf-8")
        self.send_bytes(status, data, "application/json; charset=utf-8")

    def read_body(self, limit: int = MAX_BODY) -> bytes:
        length = self.headers.get("Content-Length")
        if length is None:
            raise ApiError(411, "a Content-Length header is required")
        try:
            n = int(length)
        except ValueError:
            raise ApiError(400, "bad Content-Length") from None
        if n < 0:
            raise ApiError(400, "bad Content-Length")
        if n > limit:
            raise ApiError(413, f"body too large: {n} bytes, at most {limit}")
        return self.rfile.read(n)

    def query(self, allowed: set[str]) -> dict[str, str]:
        """The query string's parameters: each at most once, and only ``allowed`` ones."""
        try:
            pairs = parse_qsl(urlsplit(self.path).query, keep_blank_values=True, strict_parsing=False, max_num_fields=8)
        except ValueError as e:
            raise ApiError(400, f"query: {e}") from None
        out: dict[str, str] = {}
        for key, value in pairs:
            if key not in allowed:
                raise ApiError(400, f"{key[:40]}: unknown query parameter")
            if key in out:
                raise ApiError(400, f"{key}: given twice")
            out[key] = value
        return out

    def read_json(self, limit: int = MAX_BODY) -> Any:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise ApiError(415, "expected Content-Type: application/json")
        try:
            text = self.read_body(limit).decode("utf-8")
            return json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_no_duplicates)
        except (UnicodeDecodeError, ValueError) as e:
            raise ApiError(400, f"body: not valid JSON ({e})") from None

    def check_host(self) -> None:
        host = self.headers.get("Host", "")
        if host not in (f"{HOST}:{self.server.port}", f"localhost:{self.server.port}"):
            raise ApiError(400, "bad Host header")

    def dispatch(self, method: str) -> None:
        try:
            self.check_host()
            self.server.reap()
            self.route(method, urlsplit(self.path).path)
        except ApiError as e:
            if e.status in (411, 413):
                self.close_connection = True  # an unread body cannot be skipped safely
            self.send_json(e.status, {"error": clip(str(e))})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
        except Exception as e:  # noqa: BLE001  (a bug must not take the server down)
            self.send_json(500, {"error": clip(f"internal error: {type(e).__name__}: {e}")})

    def do_GET(self) -> None:  # noqa: N802
        self.dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self.dispatch("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self.dispatch("DELETE")

    def do_PUT(self) -> None:  # noqa: N802
        self.dispatch("PUT")

    # -------------------------------------------------------------- routes

    def static(self, name: str) -> None:
        m = _STATIC_NAME.fullmatch(name) or _MODULE_NAME.fullmatch(name)
        files = {p.name: p for p in STATIC_DIR.iterdir() if p.is_file()} if STATIC_DIR.is_dir() else {}
        modules = STATIC_DIR / "js"
        if modules.is_dir():
            files.update({f"js/{p.name}": p for p in modules.iterdir() if p.is_file()})
        if m is None or name not in files:
            raise ApiError(404, "no such file")
        extra = {"Content-Security-Policy": CSP} if m.group(1) == "html" else None
        self.send_bytes(200, files[name].read_bytes(), CONTENT_TYPES[m.group(1)], extra)

    def route(self, method: str, path: str) -> None:
        server = self.server
        if path in ("/", "/index.html") or path.startswith("/static/"):
            if method != "GET":
                raise ApiError(405, f"{method} is not allowed on {path}")
            return self.static("index.html" if not path.startswith("/static/") else unquote(path[len("/static/") :]))
        if path == "/favicon.ico":
            if method != "GET":
                raise ApiError(405, f"{method} is not allowed on {path}")
            return self.send_bytes(200, FAVICON.encode("utf-8"), "image/svg+xml")
        if path == "/api/scenes":
            if method == "GET":
                return self.send_json(200, {"scenes": server.library.entries()})
            if method == "POST":
                try:
                    scene = scene_from_upload(self.read_json())
                except UploadError as e:
                    raise ApiError(400, str(e)) from e
                uid = secrets.token_hex(8)
                server.library.add(uid, scene)
                return self.send_json(201, {"id": f"upload:{uid}", "summary": describe(scene), "scene": scene_payload(scene)})
            raise ApiError(405, f"{method} is not allowed on {path}")
        if path == "/api/demo":
            if method != "GET":
                raise ApiError(405, f"{method} is not allowed on {path}")
            try:
                return self.send_json(200, load_playlist(server.library.scenes_dir))
            except PlaylistError as e:
                raise ApiError(500, str(e)) from e
        if path == "/api/sessions":
            if method == "POST":
                sid, session = server.create_session(self.read_json())
                return self.send_json(201, session_view(sid, session))
            raise ApiError(405, f"{method} is not allowed on {path}")
        if path == "/api/models":
            if method != "GET":
                raise ApiError(405, f"{method} is not allowed on {path}")
            return self.send_json(200, server.model_list(self.query({"scene"}).get("scene", "junction")))
        if path == "/api/models/upload":
            if method != "POST":
                raise ApiError(405, f"{method} is not allowed on {path}")
            if not _UPLOAD_NAME.fullmatch(self.query({"filename"}).get("filename", "")):
                raise ApiError(400, "filename: expected a plain file name ending in .npz")
            if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/octet-stream":
                raise ApiError(415, "expected Content-Type: application/octet-stream")
            data = self.read_body(MAX_MODEL_FILE)
            try:
                mid = server.models.add(data)
            except ModelError as e:
                raise ApiError(400, str(e)) from e
            entry = next(e for e in server.models.entries() if e["id"] == mid)
            return self.send_json(201, {"id": mid, "model": entry})
        if path.startswith("/api/custom/"):
            return self.custom_route(method, path)
        if path == "/api/eval" or path.startswith("/api/eval/"):
            try:
                return self.eval_route(method, path)
            except JobError as e:
                raise ApiError(status_of(e, e.status), str(e)) from e
        if path in TRAIN_ROUTES:
            if not server.allow_train:
                raise ApiError(403, "training is off; the app turns it on unless --no-train, the server with --allow-train")
            if method != TRAIN_ROUTES[path]:
                raise ApiError(405, f"{method} is not allowed on {path}")
            if path in ("/api/train/log", "/api/train/status"):
                return self.send_json(200, server.training.view())
            if path == "/api/train/stop":
                return self.send_json(200, server.training.request_stop())
            if path == "/api/train/progress":
                return self.send_json(200, server.train_progress())
            if path == "/api/train/milestones":
                return self.send_json(200, server.train_milestones())
            if path == "/api/train/drone/progress":
                return self.send_json(200, server.drone_progress())
            busy = lambda: server.evaljobs.running() is not None  # noqa: E731
            try:
                if path == "/api/train/start":
                    view = server.training.start_goal(self.read_json(), busy, server.custom_maps, server.runs_dir)
                    return self.send_json(202, view)
                if path == "/api/train/drone/start":
                    view = server.training.start_drone(self.read_json(), busy, server.runs_dir, server.models.models_dir)
                    return self.send_json(202, view)
                return self.send_json(202, server.training.start(self.read_json(), busy))
            except JobError as e:
                raise ApiError(status_of(e, e.status), str(e)) from e
        m = _SESSION.match(path)
        if m is None:
            raise ApiError(404, f"no route {path}")
        sid, action = m.group(1), m.group(2)
        allowed = {None: ("GET", "DELETE"), "frame": ("GET",), "control": ("POST",), "stream": ("GET",), "trace": ("GET",)}
        if action not in allowed:
            raise ApiError(404, f"no route {path}")
        if method not in allowed[action]:
            raise ApiError(405, f"{method} is not allowed on {path}")
        if action is None and method == "DELETE":
            server.delete_session(sid)
            return self.send_json(200, {"deleted": sid})
        session = server.session(sid)
        if action is None:
            return self.send_json(200, session_view(sid, session))
        if action == "frame":
            return self.send_json(200, make_frame(session))
        if action == "stream":
            return self.stream(sid, session)
        if action == "trace":
            with session.lock:
                trace = session.trace.to_dict()
                name = re.sub(r"[^A-Za-z0-9_-]", "_", trace["scene"] or "scene")[:60]
                filename = f"{name}_seed{session.seed}_trace.json"
            data = json.dumps(trace, allow_nan=False, separators=(",", ":")).encode("utf-8")
            disposition = {"Content-Disposition": f'attachment; filename="{filename}"'}
            return self.send_bytes(200, data, "application/json; charset=utf-8", disposition)
        command = self.read_json()
        if isinstance(session, DroneSession):
            resolve = lambda name: drone_driver(name, server.models, server.drone_run())  # noqa: E731
        else:
            resolve = server.resolve_driver
        try:
            apply_command(session, parse_command(command), resolve)
        except ValueError as e:  # ControlError, DriverError
            raise ApiError(status_of(e), str(e)) from e
        return self.send_json(200, {"frame": make_frame(session)})

    def custom_route(self, method: str, path: str) -> None:
        server = self.server
        allowed = {"/api/custom/validate": ("POST",), "/api/custom/load": ("POST",), "/api/custom/saved": ("GET", "POST")}
        if path not in allowed:
            raise ApiError(404, f"no route {path}")
        if method not in allowed[path]:
            raise ApiError(405, f"{method} is not allowed on {path}")
        if method == "GET":
            q = self.query({"file"})
            if "file" not in q:
                return self.send_json(200, {"maps": server.custom_maps.entries()})
            try:
                return self.send_json(200, {"file": q["file"], "document": server.custom_maps.read(q["file"])})
            except MapError as e:
                raise ApiError(e.status, str(e)) from e
        body = self.read_json(MAX_DOCUMENT)
        if path == "/api/custom/validate":
            errors = check_document(body)
            return self.send_json(200, {"valid": not errors, "errors": errors})
        if path == "/api/custom/saved":
            try:
                return self.send_json(201, {"file": server.custom_maps.save(body)})
            except MapError as e:
                return self.send_json(e.status, {"error": str(e), "errors": e.errors})
        if not isinstance(body, dict) or "document" not in body:
            raise ApiError(400, "body: expected an object with a document")
        unknown = sorted(set(body) - {"document", "driver", "seed"})
        if unknown:
            raise ApiError(400, f"{unknown[0]}: unknown key")
        try:
            scene = build_scene(body["document"])
        except CustomError as e:
            return self.send_json(400, {"error": str(e), "errors": e.errors})
        uid = scene_hash(scene)[:16]
        server.library.add(uid, scene)
        request = {"scene": f"upload:{uid}", "driver": body.get("driver", "path"), "seed": body.get("seed", 0)}
        sid, session = server.create_session(request)
        return self.send_json(201, {"scene_id": f"upload:{uid}", **session_view(sid, session)})

    def eval_route(self, method: str, path: str) -> None:
        jobs = self.server.evaljobs
        if path == "/api/eval":
            if method != "POST":
                raise ApiError(405, f"{method} is not allowed on {path}")
            return self.send_json(202, jobs.start(self.read_json()).view())
        m = _EVAL.match(path)
        if m is None:
            raise ApiError(404, f"no route {path}")
        jid, action = m.group(1), m.group(2)
        if method != {None: "GET", "cancel": "POST", "episode": "GET"}[action]:
            raise ApiError(405, f"{method} is not allowed on {path}")
        job = jobs.get(jid)
        if action is None:
            return self.send_json(200, job.view())
        if action == "cancel":
            job.cancel.set()
            return self.send_json(200, job.view())
        q = self.query({"model", "seed"})
        if "model" not in q or not re.fullmatch(r"[0-9]{1,10}", q.get("seed", "")) or int(q["seed"]) > MAX_SEED:
            raise ApiError(400, f"query: expected model=<id> and seed=<integer 0 to {MAX_SEED}>")
        return self.send_json(200, jobs.replay(jid, q["model"], int(q["seed"])))

    # -------------------------------------------------------------- stream

    def stream(self, sid: str, session: SimSession) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.close_connection = True
        last_state = None
        last_sent = 0.0
        try:
            while True:
                with session.lock:
                    if session.closed or self.server.sessions.get(sid) is not session:
                        self.wfile.write(b"event: end\ndata: {}\n\n")
                        self.wfile.flush()
                        return
                    session.touch()
                    session.advance()
                    state = (session.steps, session.running, session.done, session.driver_name, session.speed, session.seed)
                    frame = make_frame(session) if state != last_state else None
                    period = max(MIN_FRAME_PERIOD, session.dt / session.speed)
                now = time.monotonic()
                if frame is not None:
                    data = json.dumps(frame, allow_nan=False, separators=(",", ":"))
                    self.wfile.write(f"id: {frame['step']}\nevent: frame\ndata: {data}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    last_state, last_sent = state, now
                elif now - last_sent >= PING_PERIOD:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    last_sent = now
                time.sleep(period)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return  # the client went away


def serve_in_thread(server: SimServer) -> threading.Thread:
    """Run ``serve_forever`` in a daemon thread (tests, notebooks); stop with ``shutdown``."""
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    return thread
