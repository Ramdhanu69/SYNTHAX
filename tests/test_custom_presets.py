"""The editor's example maps (``static/js/presets.js``) are valid and the path follower drives each to its goal."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from synthax.scene.custom import build_scene, check_document
from synthax.sim.car_env import CarSceneEnv, junction_config
from synthax.sim.path_follower import EgoPathFollower

NODE = shutil.which("node")
PRESETS = Path(__file__).resolve().parents[1] / "src/synthax/server/static/js/presets.js"


def presets():
    script = f"import({json.dumps(PRESETS.as_uri())}).then((m) => console.log(JSON.stringify(m.PRESETS)))"
    run = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, check=True)
    return json.loads(run.stdout)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_presets_are_valid_and_the_path_follower_finishes_each():
    found = presets()
    assert [p["title"] for p in found] == ["Obstacle course", "Narrow gap", "Slalom"]
    for preset in found:
        assert check_document(preset["doc"]) == [], preset["id"]
        env = CarSceneEnv(build_scene(preset["doc"]), junction_config())
        try:
            env.reset(seed=0)
            driver = EgoPathFollower(env)
            for _ in range(1200):
                _, _, terminated, truncated, info = env.step(driver(None))
                if terminated or truncated:
                    break
        finally:
            env.close()
        assert info["success"] and not info["collided"], (preset["id"], info["distance_to_goal"], driver.status)
