"""``policy:<path.zip>`` drivers with a real (tiny) PPO model; skipped without torch."""

import pytest

torch = pytest.importorskip("torch")
sb3 = pytest.importorskip("stable_baselines3")

from stable_baselines3 import PPO  # noqa: E402
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize  # noqa: E402

from synthax.env import EnvConfig  # noqa: E402
from synthax.scene import load_scene  # noqa: E402
from synthax.server.drivers import DriverError, make_driver  # noqa: E402
from synthax.server.session import JunctionSpec, SimSession  # noqa: E402
from synthax.sim import FixedSceneSource, SceneEnv  # noqa: E402


def test_policy_driver_loads_a_model_and_its_statistics(tmp_path):
    corridor = load_scene("scenes/corridor.json")
    vec = VecNormalize(DummyVecEnv([lambda: SceneEnv(FixedSceneSource(corridor), EnvConfig())]))
    model = PPO("MlpPolicy", vec, n_steps=32, batch_size=32, n_epochs=1, seed=0, device="cpu")
    model.learn(32)
    model.save(tmp_path / "model")
    vec.save(str(tmp_path / "vecnormalize.pkl"))
    vec.close()
    factory = make_driver(f"policy:{tmp_path / 'model.zip'}")
    runs = []
    for _ in range(2):
        s = SimSession(corridor, seed=0, driver=factory, driver_name="policy")
        s.step(10)
        runs.append(s.env.world.snapshot())
        s.close()
    assert runs[0] == runs[1]
    junction = SimSession(JunctionSpec(level_seed=1, traffic_level=0))
    with pytest.raises(DriverError, match="observes"):
        junction.set_driver(factory, "policy")
    junction.close()
