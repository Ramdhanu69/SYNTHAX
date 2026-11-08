"""SYNTHAX: a headless 3D physics engine for testing RL agent robustness."""

from gymnasium.envs.registration import register

__version__ = "0.1.0"

# Entry point is a string so importing synthax does not start PyBullet.
register(id="Synthax-v0", entry_point="synthax.env:SynthaxEnv")
