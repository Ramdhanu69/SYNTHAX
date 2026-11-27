"""Control commands for a session, parsed strictly from JSON objects.

A command is ``{"cmd": name, ...}`` with exactly the keys of its kind:

=============== =========================== ===========================================
cmd             keys                        effect
=============== =========================== ===========================================
play            none                        run in real time
pause           none                        stop running
step            ``n`` int 1 to 3000         run n control steps now (paused or not)
reset           ``seed`` int (optional)     restart the episode, with a new seed if given
speed           ``value`` 0.1 to 20         real-time multiplier
driver          ``name`` string             ``zero``, ``random``, ``oracle``, ``policy:<path.zip>``
traffic_level   ``level`` int 0 to 3        junction sessions only: rebuild and reset
seed            ``seed`` int                set the seed and reset; for a junction, the
                                            seed is also its level seed (a new scenario)
=============== =========================== ===========================================

Integers are 0 to 2**31 - 1 where not stated; booleans are not integers. Anything else
raises ``ControlError`` with a message naming the key.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Callable

from .session import MAX_SPEED, MIN_SPEED, DriverFactory, JunctionSpec, SimSession

MAX_SEED = 2**31 - 1
MAX_STEP = 3000
MAX_NAME = 512


class ControlError(ValueError):
    """A command that is malformed or does not apply to this session."""


@dataclass(frozen=True)
class Play:
    pass


@dataclass(frozen=True)
class Pause:
    pass


@dataclass(frozen=True)
class Step:
    n: int = 1


@dataclass(frozen=True)
class Reset:
    seed: int | None = None


@dataclass(frozen=True)
class Speed:
    value: float


@dataclass(frozen=True)
class Driver:
    name: str


@dataclass(frozen=True)
class TrafficLevel:
    level: int


@dataclass(frozen=True)
class Seed:
    seed: int


Command = Play | Pause | Step | Reset | Speed | Driver | TrafficLevel | Seed
_KEYS = {
    "play": ((), ()),
    "pause": ((), ()),
    "step": ((), ("n",)),
    "reset": ((), ("seed",)),
    "speed": (("value",), ()),
    "driver": (("name",), ()),
    "traffic_level": (("level",), ()),
    "seed": (("seed",), ()),
}


def _int(d: dict, key: str, lo: int, hi: int) -> int:
    v = d[key]
    if isinstance(v, bool) or not isinstance(v, int):
        raise ControlError(f"{key}: expected an integer, got {v!r}")
    if not lo <= v <= hi:
        raise ControlError(f"{key}: must be {lo} to {hi}, got {v}")
    return v


def parse_command(d: Any) -> Command:
    if not isinstance(d, dict):
        raise ControlError("command: expected a JSON object")
    cmd = d.get("cmd")
    if cmd not in _KEYS:
        raise ControlError(f"cmd: expected one of {', '.join(_KEYS)}, got {cmd!r}")
    required, optional = _KEYS[cmd]
    for key in required:
        if key not in d:
            raise ControlError(f"{key}: required for {cmd}")
    unknown = sorted(set(d) - {"cmd", *required, *optional})
    if unknown:
        raise ControlError(f"{unknown[0]}: unknown key for {cmd}")
    if cmd == "play":
        return Play()
    if cmd == "pause":
        return Pause()
    if cmd == "step":
        return Step(_int(d, "n", 1, MAX_STEP) if "n" in d else 1)
    if cmd == "reset":
        return Reset(_int(d, "seed", 0, MAX_SEED) if "seed" in d else None)
    if cmd == "speed":
        v = d["value"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ControlError(f"value: expected a number, got {v!r}")
        if not MIN_SPEED <= v <= MAX_SPEED:
            raise ControlError(f"value: must be {MIN_SPEED} to {MAX_SPEED}, got {v}")
        return Speed(float(v))
    if cmd == "driver":
        name = d["name"]
        if not isinstance(name, str) or not name or len(name) > MAX_NAME:
            raise ControlError(f"name: expected a non-empty string of at most {MAX_NAME} characters")
        return Driver(name)
    if cmd == "traffic_level":
        return TrafficLevel(_int(d, "level", 0, 3))
    return Seed(_int(d, "seed", 0, MAX_SEED))


def apply_command(session: SimSession, command: Command, resolve_driver: Callable[[str], DriverFactory]) -> None:
    """Apply a parsed command. ``resolve_driver`` turns a driver name into a factory and
    raises ``ValueError`` (for example ``DriverError``) for names it refuses."""
    with session.lock:
        if isinstance(command, Play):
            session.play()
        elif isinstance(command, Pause):
            session.pause()
        elif isinstance(command, Step):
            session.step(command.n)
        elif isinstance(command, Reset):
            session.reset(command.seed)
        elif isinstance(command, Speed):
            session.set_speed(command.value)
        elif isinstance(command, Driver):
            try:
                session.set_driver(resolve_driver(command.name), command.name)
            except ValueError as e:
                raise ControlError(str(e)) from e
        elif isinstance(command, TrafficLevel):
            if not isinstance(session.source, JunctionSpec):
                raise ControlError("level: traffic levels apply to junction sessions only")
            session.set_source(replace(session.source, traffic_level=command.level))
        elif isinstance(command, Seed):
            session.seed = command.seed
            if isinstance(session.source, JunctionSpec):
                session.set_source(replace(session.source, level_seed=command.seed))
            else:
                session.reset()
