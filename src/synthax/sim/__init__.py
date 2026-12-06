"""Scene simulation: vehicles, a multi-body PyBullet world and a Gymnasium environment.

Importing this package registers ``Synthax-Scene-v0``:
``gym.make("Synthax-Scene-v0", scene_source=..., config=...)``.
"""

from gymnasium.envs.registration import register

from .scene_env import FixedSceneSource, LevelSceneSource, SceneEnv
from .scene_world import SceneWorld

__all__ = ["FixedSceneSource", "LevelSceneSource", "SceneEnv", "SceneWorld"]

register(id="Synthax-Scene-v0", entry_point="synthax.sim.scene_env:SceneEnv")
register(id="Synthax-Junction-v0", entry_point="synthax.sim.junction_env:JunctionEnv")
register(id="Synthax-Goal-v0", entry_point="synthax.sim.goal_env:GoalEnv")
register(id="Synthax-Drone-v0", entry_point="synthax.drone.env:DroneEnv")
