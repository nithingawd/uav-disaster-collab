"""Discrete simulation clock."""


class SimClock:
    """Fixed-step simulation clock.

    Time is derived from an integer tick counter (``t = tick * dt``) so it never
    accumulates floating-point drift.

    Args:
        dt_s: Step length in seconds (> 0).
        duration_s: Total simulated time in seconds (> 0).
    """

    def __init__(self, dt_s: float, duration_s: float) -> None:
        if dt_s <= 0:
            raise ValueError(f"dt_s must be > 0, got {dt_s}")
        if duration_s <= 0:
            raise ValueError(f"duration_s must be > 0, got {duration_s}")
        self.dt_s = dt_s
        self.duration_s = duration_s
        self._tick = 0

    @property
    def tick(self) -> int:
        """Number of steps taken so far."""
        return self._tick

    @property
    def t(self) -> float:
        """Current simulated time in seconds."""
        return self._tick * self.dt_s

    @property
    def done(self) -> bool:
        """True once ``t`` has reached ``duration_s``."""
        return self.t >= self.duration_s - 1e-9

    def advance(self) -> float:
        """Advance one step and return the new time."""
        self._tick += 1
        return self.t

    def reset(self) -> None:
        """Return to ``t = 0``."""
        self._tick = 0
