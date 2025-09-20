from typing import Literal, Optional
from pydantic import BaseModel, Field


class RestartPolicy(BaseModel):
    Name: Literal["on-failure", "always"] = Field(description="The type of policy")
    MaximumRetryCount: int = Field(ge=0, description="Maximum number of retry before stoping the container")


class DockerContainerOptions(BaseModel):
    name: str = Field(description="The name for this container")
    hostname: str = Field(description="Hostname for the container")
    image: str = Field(description="The image to run")
    network: str = Field(None, description="Name of the network this container will be connected to at creation time")
    restart_policy: Optional[RestartPolicy] = Field(None, description="Restart the container when it exits.")
    command: Optional[str | list[str]] = Field(None, description="The command to run in the container")
    entrypoint: Optional[str | list[str]] = Field(None, description="The entrypoint for the container")
    ports: Optional[dict[int | str, int | list[int], tuple[str, int]]] = Field(
        None,
        description="Ports to bind inside the container.\n\
        The keys of the dictionary are the ports to bind inside the container,\
        either as an integer or a string in the form port/protocol, where the protocol is either tcp, udp, or sctp.",
    )
    volumes: Optional[list[str]] = Field(
        None, description="A list of bind mounts to configure volumes mounted inside the container."
    )
    environment: Optional[list[str] | dict[str, str]] = Field(
        None, description="Environment variables to set inside the container"
    )
    labels: Optional[dict[str, str] | list[str]] = Field(None, description="The labels of the container")
    user: Optional[str | int] = Field(description="Username or UID to run commands as inside the container.")
    privileged: bool = Field(False, description="Give extended privileges to this container.")


class DockerNetworkOptions(BaseModel):
    name: str = Field(description="Name of the network")
    driver: Optional[str] = Field(description="Name of the driver used to create the network")
    internal: bool = Field(False, description="Restrict external access to the network.")
    check_duplicate: Optional[bool] = Field(None, description="Request daemon to check for networks with same name.")
