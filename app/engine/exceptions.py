"""Typed execution exceptions distinguishing assertion vs environment failures."""


class ExecutionFailure(Exception):
    """Base execution failure with classified failure_kind."""

    failure_kind: str = "environment"


class AssertionFailure(ExecutionFailure):
    """Test assertion failed against expected behavior."""

    failure_kind = "assertion"


class EnvironmentFailure(ExecutionFailure):
    """Infrastructure, network, device, or target setup failure."""

    failure_kind = "environment"


class SafetyGateBlocked(Exception):
    """Raised when a destructive/purchase action is attempted without authorization."""
