from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel
from .models.store_config import OpenStoreConfigModel
from .models.application_config import ApplicationConfiguration
from .enums import TaskResponse, TaskStatus
from .connectors import DockerEngineConnector


class ArgInfo(BaseModel):
    type: type
    description: str


class ControllerPlugin:
    application_config: ApplicationConfiguration
    docker_connector: DockerEngineConnector
    task_mapping: dict[str, tuple[str, BaseModel | None]]
    store_config: OpenStoreConfigModel

    def __init__(self, application_config: ApplicationConfiguration, store_config: OpenStoreConfigModel) -> None:
        self.application_config = application_config
        self.application_config.set_store_config(store_config)
        self.docker_connector = DockerEngineConnector()
        self.store_config = store_config
        self.task_mapping: dict[str, tuple[Callable, dict[str, ArgInfo]]] = {
            "install": (self.install,),
            "uninstall": (
                self.uninstall,
                {"cleanup_volumes": ArgInfo(type=bool, description="Cleanup the application files")},
            ),
        }

    def execute_task(self, task: str, **kwargs: dict[str, Any]) -> TaskResponse:
        """Execute a task using the task_mapping of the instance.
        Return the TaskResponse return by the method called
        """
        method, _description = self.task_mapping.get(task)
        if method:
            try:
                # TODO add kwargs verification using task_mapping
                return method(**kwargs) or TaskResponse(status=TaskStatus.SUCCESS)
            except Exception as err:
                return TaskResponse(
                    status=TaskStatus.FAILURE,
                    details=f"{err.__class__.__name__}:{err}",
                )
        msg = f"Task {task} does not exist."
        raise RuntimeError(msg)

    def install(self) -> None:
        """Install the application"""
        self.create_bind_mounts()
        self.deploy_docker()
        return TaskResponse(status=TaskStatus.SUCCESS)

    def create_bind_mounts(self) -> None:
        """Create the directories and files mounted onto the docker container"""
        for docker_config in self.application_config.docker_configs:
            for volume in docker_config.container_options.volumes:
                volume.create_on_host()
        pass

    def delete_bind_mounts(self) -> None:
        """Delete all bind mounts for the application"""
        for docker_config in self.application_config.docker_configs:
            for volume in docker_config.container_options.volumes:
                volume.remove_from_host()

    def deploy_docker(self) -> None:
        """Deploy the docker part of the application"""
        docker_configs = self.application_config.docker_configs
        for docker_config in docker_configs:
            # create network if it does not exist
            if not self.docker_connector.get_network_from_name(
                docker_config.container_options.network,
                allow_failure=True,
            ):
                if not hasattr(docker_config, "network_options"):
                    msg = f"Network {docker_config.container_options.network} \
                        does not exist and is not declared in application config"
                    raise ValueError(msg)
                self.docker_connector.create_network(docker_config.network_options)

            # deploy the container
            self.docker_connector.deploy_container(docker_config.container_options)

    def uninstall(self, cleanup_volumes: bool = False) -> None:
        """Uninstall the application"""
        # remove docker containers
        for docker_config in self.application_config.docker_configs:
            self.docker_connector.remove_container(docker_config.container_options.name)
        # cleanup volumes
        if cleanup_volumes:
            self.delete_bind_mounts()
