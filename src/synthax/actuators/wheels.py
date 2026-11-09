"""Wheel command models: a fixed command delay and gear backlash."""

from __future__ import annotations

from collections import deque

import numpy as np


class DelayLine:
    """FIFO of ``steps`` commands, zero-filled: a command comes out ``steps`` calls after it went in."""

    def __init__(self, steps: int, size: int = 2) -> None:
        if steps < 0:
            raise ValueError("steps must be non-negative")
        self._queue = deque(np.zeros(size, dtype=np.float32) for _ in range(steps))

    def __call__(self, command: np.ndarray) -> np.ndarray:
        if not self._queue:
            return command
        self._queue.append(command)
        return self._queue.popleft()


class Backlash:
    """Play operator per wheel: ``out = clip(out_prev, in - width/2, in + width/2)``, starting at zero."""

    def __init__(self, width: float, size: int = 2) -> None:
        if width < 0.0:
            raise ValueError("width must be non-negative")
        self.width = width
        self._out = np.zeros(size)

    def __call__(self, command: np.ndarray) -> np.ndarray:
        half = self.width / 2.0
        self._out = np.clip(self._out, command - half, command + half)
        return self._out.copy()
