"""OpenStore exceptions hierarchy.

All custom exceptions inherit from ``OpenStoreError`` so callers can
``except OpenStoreError`` to catch any library-specific error.
"""

from typing import Any


class OpenStoreError(Exception):
    """Base for all OpenStore custom exceptions."""


class TaskNotFoundError(OpenStoreError, RuntimeError):
    """No task with this name on the ControllerPlugin (RuntimeError kept for existing callers)."""


class TaskArgumentError(OpenStoreError, ValueError):
    """A task was called with an unknown argument name or a value of the wrong type."""


class InterpolationError(OpenStoreError, ValueError):
    """Raised when a Jinja template cannot be fully rendered (missing key / syntax error).

    Carries the offending template source, the original engine exception,
    and a snapshot of the available config keys so callers can debug.
    """

    def __init__(self, source: str, err: Exception, config: dict[str, Any]) -> None:
        available = ", ".join(sorted(_flatten_keys(config))) or "(none)"
        super().__init__(
            f"Failed to render config template.\n"
            f"  template : {source!r}\n"
            f"  error    : {err}\n"
            f"  available keys : {available}"
        )


def _flatten_keys(config: dict[str, Any], prefix: str = "") -> list[str]:
    """Flatten a (possibly nested) config dict into dotted keys."""
    keys: list[str] = []
    for key, value in config.items():
        dotted = f"{prefix}.{key}" if prefix else key
        keys.append(dotted)
        if isinstance(value, dict):
            keys.extend(_flatten_keys(value, dotted))
    return keys
