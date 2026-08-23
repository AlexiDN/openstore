from typing import Any
from pydantic import Field

from openstoreplugin.models.base_model import BaseConfig
from openstoreplugin.models.smarthost.authentik import AuthentikApplicationConfig
from openstoreplugin.models.smarthost.docker import DockerConfig


class ApplicationConfiguration(BaseConfig):
    version: str = Field(title="Version of the Application")
    authentik_config: AuthentikApplicationConfig
    docker_configs: list[DockerConfig] = Field(title="Options for the docker containers")
    extra: dict[str, Any] = Field(default={}, title="Extra configuration")
