"""``synthax.server.controls``: strict command parsing and application."""

import pytest

from synthax.scene import load_scene
from synthax.server.controls import (
    ControlError,
    Driver,
    Pause,
    Play,
    Reset,
    Seed,
    Speed,
    Step,
    TrafficLevel,
    apply_command,
    parse_command,
)
from synthax.server.drivers import make_driver
from synthax.server.session import JunctionSpec, SimSession


def test_parse_good_commands():
    assert parse_command({"cmd": "play"}) == Play()
    assert parse_command({"cmd": "pause"}) == Pause()
    assert parse_command({"cmd": "step"}) == Step(1)
    assert parse_command({"cmd": "step", "n": 30}) == Step(30)
    assert parse_command({"cmd": "reset"}) == Reset(None)
    assert parse_command({"cmd": "reset", "seed": 9}) == Reset(9)
    assert parse_command({"cmd": "speed", "value": 2}) == Speed(2.0)
    assert parse_command({"cmd": "driver", "name": "oracle"}) == Driver("oracle")
    assert parse_command({"cmd": "traffic_level", "level": 3}) == TrafficLevel(3)
    assert parse_command({"cmd": "seed", "seed": 0}) == Seed(0)


@pytest.mark.parametrize(
    "bad, message",
    [
        ([], "JSON object"),
        ({}, "cmd"),
        ({"cmd": "jump"}, "cmd"),
        ({"cmd": "play", "now": True}, "now: unknown key"),
        ({"cmd": "step", "n": 0}, "n: must be"),
        ({"cmd": "step", "n": 3001}, "n: must be"),
        ({"cmd": "step", "n": 2.0}, "n: expected an integer"),
        ({"cmd": "step", "n": True}, "n: expected an integer"),
        ({"cmd": "reset", "seed": -1}, "seed: must be"),
        ({"cmd": "reset", "seed": "1"}, "seed: expected an integer"),
        ({"cmd": "speed"}, "value: required"),
        ({"cmd": "speed", "value": 0.05}, "value: must be"),
        ({"cmd": "speed", "value": float("inf")}, "value: expected a number"),
        ({"cmd": "speed", "value": "fast"}, "value: expected a number"),
        ({"cmd": "driver", "name": ""}, "name:"),
        ({"cmd": "driver", "name": "x" * 600}, "name:"),
        ({"cmd": "traffic_level", "level": 4}, "level: must be"),
        ({"cmd": "seed", "seed": 2**31}, "seed: must be"),
    ],
)
def test_parse_rejects_bad_commands(bad, message):
    with pytest.raises(ControlError, match=message):
        parse_command(bad)


def test_apply_to_a_scene_session():
    s = SimSession(load_scene("scenes/corridor.json"))
    apply_command(s, parse_command({"cmd": "driver", "name": "random"}), make_driver)
    assert s.driver_name == "random"
    apply_command(s, Step(7), make_driver)
    assert s.steps == 7
    apply_command(s, Play(), make_driver)
    assert s.running
    apply_command(s, Speed(3.0), make_driver)
    apply_command(s, Pause(), make_driver)
    assert not s.running and s.speed == 3.0
    apply_command(s, Seed(5), make_driver)
    assert s.seed == 5 and s.steps == 0
    apply_command(s, Reset(6), make_driver)
    assert s.seed == 6
    with pytest.raises(ControlError, match="junction sessions only"):
        apply_command(s, TrafficLevel(2), make_driver)
    with pytest.raises(ControlError, match="unknown"):
        apply_command(s, Driver("warp"), make_driver)
    assert s.driver_name == "random"
    s.close()


def test_apply_to_a_junction_session():
    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=0))
    apply_command(s, TrafficLevel(2), make_driver)
    assert s.source.traffic_level == 2 and len(s.env.scene.actors) >= 3
    apply_command(s, Seed(40001), make_driver)
    assert s.source.level_seed == 40001 and s.level_seed == 40001 and s.seed == 40001
    assert s.info["level_seed"] == 40001
    s.close()
