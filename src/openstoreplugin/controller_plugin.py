from pathlib import Path
from .models.application_config import ApplicationConfiguration
from .enums import TaskResponse, TaskStatus
from .connectors import DockerEngineConnector


class ControllerPlugin:
    application_config: ApplicationConfiguration
    docker_connector: DockerEngineConnector
    task_mapping: dict[str, str]

    def __init__(self, application_config: ApplicationConfiguration) -> None:
        self.application_config = application_config
        self.docker_connector = DockerEngineConnector(application_config.docker_config.user)
        self.task_mapping = {"install", self.deploy_docker}

    def execute_task(self, task: str) -> TaskResponse:
        """Execute a task using the task_mapping of the instance.
        Return the TaskResponse return by the method called
        """
        method = self.task_mapping.get(task)
        if method:
            try:
                return method() or TaskResponse(status=TaskStatus.SUCCESS)
            except Exception as err:
                return TaskResponse(
                    status=TaskStatus.FAILURE,
                    details=f"{err.__class__.__name__}:{err}",
                )
        msg = f"Task {task} does not exist."
        raise RuntimeError(msg)

    def install(self) -> None:
        """Install the application"""
        self.deploy_docker()
        return TaskResponse(status=TaskStatus.SUCCESS)

    def create_bind_mounts(self) -> None:
        """Create the directories and files mounted onto the docker container"""
        # create files
        for file in self.application_config.docker_config:
            path = Path(file.path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(file.content, encoding="utf-8")
        # create host directories
        for path in self.application_config.docker_config.container_options.volumes:
            host_path = Path(path.split(":")[0])
            if host_path.is_dir():
                host_path.mkdir(parents=True, exist_ok=True)

    def deploy_docker(self) -> None:
        """Deploy the docker part of the application"""
        docker_config = self.application_config.docker_config
        # create network if it does not exist
        if not self.docker_connector.get_network_from_name(docker_config.container_options.network, allow_failure=True):
            if not hasattr(docker_config, "network_options"):
                msg = f"Network {docker_config.container_options.network} \
                    does not exist and is not declared in application config"
                raise ValueError(msg)
            self.docker_connector.create_network(docker_config.network_options)

        # deploy the container
        self.docker_connector.deploy_container(docker_config.container_options)
