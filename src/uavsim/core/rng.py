"""Seeded random number generation.

This is the only module allowed to construct a ``numpy.random.Generator``. Every consumer
asks the factory for a named stream, so adding a new consumer never shifts the random
sequence of an existing one.
"""

import zlib

import numpy as np


class RNGFactory:
    """Produces independent, reproducible generators keyed by a stream name.

    Args:
        seed: Root seed for the run (``sim.seed`` in the config).
    """

    def __init__(self, seed: int) -> None:
        if seed < 0:
            raise ValueError(f"seed must be >= 0, got {seed}")
        self._seed = seed

    @property
    def seed(self) -> int:
        """Root seed."""
        return self._seed

    def stream(self, name: str) -> np.random.Generator:
        """Return a fresh generator for ``name``.

        The same ``(seed, name)`` pair always yields the same sequence. Different names
        yield statistically independent sequences.
        """
        key = zlib.crc32(name.encode("utf-8"))
        seq = np.random.SeedSequence(entropy=self._seed, spawn_key=(key,))
        return np.random.Generator(np.random.PCG64(seq))


def make_rng(seed: int, name: str = "default") -> np.random.Generator:
    """Shorthand for ``RNGFactory(seed).stream(name)``."""
    return RNGFactory(seed).stream(name)
