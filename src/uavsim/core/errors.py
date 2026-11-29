"""Exception hierarchy for uavsim."""


class UavsimError(Exception):
    """Base class for all uavsim errors."""


class ConfigError(UavsimError):
    """A configuration file is missing, malformed, or fails validation."""


class ScenarioError(UavsimError):
    """A scenario file is missing, malformed, or inconsistent with the config."""


class EventError(UavsimError):
    """An event cannot be applied to the world (unknown target, bad payload)."""


class EnergyModelError(UavsimError):
    """A UAV class lacks the parameters an energy model needs."""


class StationError(UavsimError):
    """A station booking is impossible (unknown or offline station, no swap capability)."""


class RoutingError(UavsimError):
    """A path query is malformed or the routing grid cannot serve it."""


class NoPathError(RoutingError):
    """No collision-free path exists (or the start or goal lies inside an obstacle)."""


class AllocationError(UavsimError):
    """An allocator cannot handle the instance (e.g. MILPExact beyond its size limits)."""
