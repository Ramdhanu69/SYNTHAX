# Project SYNTHAX: Synopsis

**SYNTHAX** (Synthetic Yield & Noise Training for Hardened Agent X-Evaluation) is a
headless 3D physics engine for training and testing Reinforcement Learning (RL)
agents under varied conditions. It is a native Python library, not a web
application. It runs on a laptop CPU and is meant for students and researchers
who cannot access enterprise simulators.

## The problem

Most RL agents are trained in fixed, idealized simulations. They learn the exact
friction, mass, sensor behaviour and latency of that one world. When the same
policy meets a slightly different world, its performance drops sharply. This is
the *domain shift* or *reality gap* problem. Industrial simulators such as NVIDIA
Isaac Sim address it, but they need large GPU hardware. Students and small labs
are often unable to test generalization at all.

## The idea

SYNTHAX wraps a PyBullet 3D physics world in a standard Gymnasium interface. Each
episode it samples a different set of physical and sensory parameters: mass,
friction, actuator delay, sensor noise and dropout. The agent therefore learns
behaviour that holds across a range of conditions rather than one memorized
setup. An Automatic Domain Randomization (ADR) controller widens these ranges as
the agent improves. A held-out test world, containing effects never seen in
training, measures how well the agent generalizes.

## Who it is for

- ML researchers who want a cheap, reproducible testbed for robustness.
- Robotics and embedded-systems students who want to see sim-to-real effects
  before touching hardware.
- Developers who need a pre-deployment check on control policies.

## Core components

| Component | Responsibility |
| --- | --- |
| Physics world | Headless PyBullet scene, rigid bodies, collisions, raycast sensors |
| Level generator | Deterministic procedural layouts from a seed |
| Parameter registry | Declares randomized parameters and their ranges, and samples them per episode |
| Actuator / sensor models | Command delay, backlash, observation noise, dropout |
| Gymnasium bridge | `gymnasium.Env` with action space, observation space and reward |
| ADR controller | Adjusts randomization ranges from recent agent performance |
| Evaluation (D/R/E) | Compares agents on in-distribution, randomized and held-out worlds |

## Scope

**In scope (MVP):** PyBullet backend, Gymnasium bridge, parameter registry for
mass, friction and actuator delay, deterministic level generation, the D/R/E
evaluation matrix, and a report written to the terminal and to a file.

**Next:** ADR controller, held-out reality proxy (HRP) world.

**Later:** A sim-to-real demonstration on a basic differential-drive robot.

**Out of scope:** Photorealistic rendering, complex 3D asset creation, custom
shaders, and GPU-dependent training pipelines.

## Success criteria

1. Headless throughput above 1,000 simulation steps per second on a standard
   laptop CPU for the reference scene. This must be measured, not assumed.
2. A scripted oracle solves more than 99% of generated nominal levels.
3. A policy trained with randomization shows a statistically significant
   improvement over a policy trained on fixed parameters when both are tested in
   the held-out world.

## Main risks

- **Unstable physics** at extreme parameter combinations, such as near-zero
  friction with very high mass. Mitigation: validated parameter bounds.
- **Training collapse** when randomization is too strong too early. Mitigation:
  ADR-based curriculum.
- **Scope creep** into rendering or robot kinematics. Mitigation: the non-goals
  above.

## Open definitions

The source proposal uses several terms without defining them. These must be
settled in Phase 0 before the evaluation code is written:

- What the letters in **D/R/E** stand for and how each is scored.
- How the **Reality Gap Score** and **Extrapolation AUC** are computed.
- What the **held-out reality proxy** contains, and why it is not just another
  randomized setting.
- The statistical test used for "statistically significant".

## Summary

SYNTHAX is a small, measurable framework for asking a simple question: does this
RL agent still work when the world changes? It is built for laptop hardware,
uses established tools (PyBullet, Gymnasium, Stable-Baselines3), and produces
reproducible robustness scores rather than a single success rate.
