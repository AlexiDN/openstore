from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from openstoreplugin.models.application_config import ApplicationConfiguration


class ControllerHooks:
    """Callbacks a ControllerPlugin uses to reach back into the store (registry,
    persisted configuration, ...) without depending on it directly.

    Extend with new methods here (e.g. update_version) as new use cases show up.
    """

    def save_config(self, config: "ApplicationConfiguration") -> None:
        """Persist the (possibly updated) application configuration."""
        raise NotImplementedError
