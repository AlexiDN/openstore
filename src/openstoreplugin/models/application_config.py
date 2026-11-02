from typing import Any
from pydantic import Field

from openstoreplugin.models.base_model import BaseConfig
from openstoreplugin.models.smarthost.authentik import AuthentikApplicationConfig
from openstoreplugin.models.smarthost.docker import DockerConfig


class ApplicationConfiguration(BaseConfig):
    version: str = Field(title="Version of the Application", description="Version of this application configuration.")
    authentik_config: AuthentikApplicationConfig = Field(
        description="Single sign-on: the Authentik application and OAuth2 provider created for this app."
    )
    docker_configs: list[DockerConfig] = Field(
        title="Options for the docker containers",
        description=(
            "One entry per container: image, network, ports, volumes, environment, restart policy and healthcheck."
        ),
    )
    extra: dict[str, Any] = Field(
        default={}, title="Extra configuration", description="Free-form key/value data for plugin-specific needs."
    )
