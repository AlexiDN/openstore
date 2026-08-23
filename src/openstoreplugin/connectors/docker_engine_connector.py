from docker import from_env
from docker.errors import NotFound
from docker.models.containers import Container, ExecResult
from docker.models.networks import Network

from openstoreplugin.models.docker import DockerContainerOptions, DockerNetworkOptions, DockerContainerInspect


class DockerEngineConnector:
    user: str

    def __init__(self, user: str = "root", timeout: int = 60) -> None:
        self.client = from_env()
        self.user = user
        self.timeout = timeout

    def get_api_version(self) -> str:
        """Return the docker API Version or 'Unknown' if it does not exist"""
        return self.client.version().get("ApiVersion", "Unknown")

    def inspect_container(self, container_name: str) -> DockerContainerInspect:
        """Inspect a container. Similar to 'docker inspect' command"""
        return DockerContainerInspect.model_validate(self.client.api.inspect_container(container_name), by_alias=True)

    def get_container_from_hostname(self, container_hostname: str, allow_failure: bool = False) -> Container:
        """Return the container associated to the hostname given or raise an error if it is not found"""
        for container in self.client.containers.list():
            hostname = container.attrs.get("Config", {})("Hostname")
            if hostname == container_hostname:
                return container
        if allow_failure:
            return None
        msg = f"No container found with hostname {container_hostname}."
        raise NotFound(msg)

    def get_container_from_name(self, container_name: str, allow_failure: bool = False) -> Container:
        """Return the container associated to the name given or raise an error if it is not found"""
        try:
            return self.client.containers.get(container_name)
        except NotFound as err:
            if allow_failure:
                return None
            msg = f"No container found with name {container_name}."
            raise NotFound(msg) from err

    def get_network_from_name(self, network_name: str, allow_failure: bool = False) -> Network:
        """Return the network associated to the name given or raise an error if it is not found"""
        try:
            return self.client.networks.get(network_name)
        except NotFound as err:
            if allow_failure:
                return None
            msg = f"No network found with name {network_name}."
            raise NotFound(msg) from err

    def execute_command_on_container(self, container_name: str, command: str, user: str | None = None) -> ExecResult:
        """Execute the command on the container described
        by container_name and return the ExecResult object associated
        """
        return self.get_container_from_name(container_name).exec_run(command, user=user or self.user)

    def deploy_container(self, options: DockerContainerOptions) -> str:
        """Deploy a container and return its name"""
        try:
            self.get_network_from_name(options.network)
        except NotFound as err:
            msg = f"Can't deploy container {options.name} since the network {options.network} does not exist."
            raise RuntimeError(msg) from err
        data = options.to_docker(self.get_api_version())
        container: Container = self.client.containers.run(detach=True, **data)
        return container.name

    def remove_container(self, container_name: str, force: bool = True) -> None:
        """Remove a container from docker"""
        if force:
            self.stop_container(container_name)
        return self.get_container_from_name(container_name).remove()

    def start_container(self, container_name: str) -> None:
        """Start an already created container"""
        return self.get_container_from_name(container_name).start()

    def restart_container(self, container_name: str) -> None:
        """Restart an already created container"""
        return self.get_container_from_name(container_name).restart(timeout=self.timeout)

    def stop_container(self, container_name: str) -> None:
        """Stop the container without removing it"""
        return self.get_container_from_name(container_name).stop(timeout=self.timeout)

    def create_network(self, network_options: DockerNetworkOptions) -> str:
        """Create a docker network"""
        return self.client.networks.create(**network_options.model_dump(mode="json", exclude_unset=True)).name

    def remove_network(self, network_name: str, allow_failure: bool = True) -> None:
        """Remove a Docker network and return its name"""
        network = self.get_network_from_name(network_name, allow_failure=allow_failure)
        if network:
            network.remove()
