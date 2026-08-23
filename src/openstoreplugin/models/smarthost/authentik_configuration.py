from pydantic import BaseModel

from authentik_client import Configuration as _AuthentikConfiguration


class AuthentikConfiguration(_AuthentikConfiguration, BaseModel, arbitrary_types_allowed=True):
    """Pydantic-compatible wrapper around ``authentik_client.Configuration``.

    This subclass merges the SDK's plain ``Configuration`` with pydantic's
    ``BaseModel`` so it can be declared as a model field without requiring
    ``arbitrary_types_allowed=True`` on the parent model.
    """
