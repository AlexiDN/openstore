from pydantic import BaseModel

from .authentik_configuration import AuthentikConfiguration
from .traefik import TraefikConfig


class SmarthostServices(BaseModel):
    traefik: TraefikConfig
    authentik: AuthentikConfiguration
