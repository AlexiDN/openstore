from pydantic import BaseModel, Field

from openstoreplugin.models.base_model import BaseConfig
from openstoreplugin.models.docker.container import DockerContainerOptions, DockerNetworkOptions


class DockerService(BaseModel):
    container_name: str
    hostname: str
    network: str
    port: int


class DockerConfig(BaseConfig):
    container_options: DockerContainerOptions = Field(
        title="Options for the docker container",
        description="Image, resources, network, ports, volumes, environment and restart policy.",
    )
    network_options: DockerNetworkOptions | None = Field(
        None,
        title="Options for the docker network used by the container if it does not already exist ",
        description="Docker network to create if it does not exist yet.",
    )
    depends_on: list[str] = Field(
        default_factory=list, description="Names of the containers the current container depends on"
    )
