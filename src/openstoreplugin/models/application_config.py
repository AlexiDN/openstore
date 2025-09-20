from typing import Any, Optional
from pydantic import BaseModel, Field

from openstoreplugin.models.docker import DockerContainerOptions, DockerNetworkOptions


class File(BaseModel):
    path: str = Field(description="The path of the file")
    content: Optional[str] = Field(description="Content of the file if the volume is a file")


class DockerConfig(BaseModel):
    user: str = Field("root", title="User who will execute actions onto the docker container")
    container_options: DockerContainerOptions = Field(title="Options for the docker container")
    network_options: Optional[DockerNetworkOptions] = Field(
        title="Options for the docker network used by the container if it does not already exist "
    )
    mounted_files = Optional[list[File]] = Field(title="The files that will be mounted on the container")


class ApplicationConfiguration(BaseModel):
    version: str = Field(title="Version of the Application")
    docker_config: DockerConfig = Field(title="Options for the docker container")
    extra: dict[str, Any] = Field(default={}, title="Extra configuration")
