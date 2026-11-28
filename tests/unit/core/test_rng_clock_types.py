import numpy as np
import pytest

from uavsim.core.clock import SimClock
from uavsim.core.rng import RNGFactory, make_rng
from uavsim.core.types import Capability, Task, TaskType, Vec3


def test_same_seed_same_stream() -> None:
    a = RNGFactory(7).stream("x").random(5)
    b = RNGFactory(7).stream("x").random(5)
    assert np.array_equal(a, b)


def test_streams_are_independent_by_name() -> None:
    f = RNGFactory(7)
    assert not np.array_equal(f.stream("x").random(5), f.stream("y").random(5))


def test_different_seed_differs() -> None:
    assert not np.array_equal(make_rng(1).random(5), make_rng(2).random(5))


def test_negative_seed_rejected() -> None:
    with pytest.raises(ValueError):
        RNGFactory(-1)


def test_clock_has_no_drift() -> None:
    c = SimClock(0.1, 100)
    for _ in range(1000):
        c.advance()
    assert c.t == pytest.approx(100.0, abs=1e-12)
    assert c.done
    c.reset()
    assert c.t == 0 and not c.done


def test_clock_validation() -> None:
    with pytest.raises(ValueError):
        SimClock(0, 10)
    with pytest.raises(ValueError):
        SimClock(1, 0)


def test_task_priority_range() -> None:
    with pytest.raises(ValueError, match="priority"):
        Task(
            id="T",
            type=TaskType.ASSESS,
            priority=6,
            location=Vec3(0, 0, 0),
            geometry=None,
            required_caps=frozenset({Capability.CAMERA_RGB}),
            release_time=0,
            soft_deadline=10,
            hard_deadline=None,
            duration_est=1,
        )
