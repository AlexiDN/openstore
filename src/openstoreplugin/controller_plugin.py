from time import sleep, time
from typing import Any
from traceback import format_exc

from openstoreplugin.connectors.authentik_connector import AuthentikConnector
from openstoreplugin.controller_tasks_args import build_tasks_registry, task
from openstoreplugin.models.controller_task import ControllerTask, MethodArg
from openstoreplugin.models.controller_hooks import ControllerHooks

from openstoreplugin.models.store_config import OpenStoreConfigModel
from openstoreplugin.models.application_config import ApplicationConfiguration
from openstoreplugin.enums import TaskResponse, TaskStatus
from openstoreplugin.connectors import DockerEngineConnector
from openstoreplugin.errors import TaskArgumentError, TaskNotFoundError


class ControllerPlugin:
    application_config: ApplicationConfiguration
    docker_connector: DockerEngineConnector
    authentik_connector: AuthentikConnector
    tasks_registry: dict[str, ControllerTask]
    hooks: ControllerHooks

    AUTHENTIK_PROVIDER_VARIABLE = "AUTHENTIK_PROVIDER"

    def __init__(
        self,
        application_config: ApplicationConfiguration,
        store_config: OpenStoreConfigModel,
        hooks: ControllerHooks,
    ) -> None:
        self.application_config = application_config
        self.application_config.set_store_config(store_config)
        self.docker_connector = DockerEngineConnector()
        self.authentik_connector = AuthentikConnector(store_config.SERVICES.authentik)
        self.store_config = store_config
        self.hooks = hooks
        self.tasks_registry = build_tasks_registry(self)

    def execute_task(self, task: str, /, **kwargs: dict[str, Any]) -> TaskResponse:
        """Execute a task using the tasks mapping of the instance.
        Return the TaskResponse return by the method called.
        `task` is positional-only so a task argument may itself be named `task`.
        """
        # verify task exist
        if task in self.tasks_registry:
            method_info = self.tasks_registry.get(task).controller_method
            method_args = {arg.name: arg for arg in method_info.args}
            # verify task arguments
            for arg, value in kwargs.items():
                if arg not in method_args or not isinstance(value, method_args[arg].type_):
                    msg = f"Arg {arg} does not match any arguments avalaible for task {task}.\
                        Available args: {method_args.keys()}"
                    raise TaskArgumentError(msg)
            # extract method
            method = getattr(self, method_info.name)
            try:
                return method(**kwargs) or TaskResponse(status=TaskStatus.SUCCESS)
            except Exception as err:
                return TaskResponse(
                    status=TaskStatus.FAILURE,
                    details=f"{err.__class__.__name__}:{err}\n {format_exc()}",
                )
        msg = f"Task {task} does not exist."
        raise TaskNotFoundError(msg)

    def get_tasks(self) -> dict[str, ControllerTask]:
        """Return all the tasks available for the application"""
        return self.tasks_registry

    # ================
    # Default tasks
    # ================

    @task(
        MethodArg(
            name="time_to_start",
            type=int,
            description="Maximum time to wait in seconds for the application to start.",
            default_value=300,
        ),
    )
    def install(self, time_to_start: int = 300) -> TaskResponse:
        """Install the application"""
        self._install(time_to_start)

    def _install(self, time_to_start: int) -> TaskResponse:
        """Private method to be overriden by subclasses"""
        self.create_authentik_dependencies()
        self.create_bind_mounts()
        self.deploy_docker(time_to_start)
        return TaskResponse(status=TaskStatus.SUCCESS)

    def create_authentik_dependencies(self) -> None:
        """Create all the Authentik dependencies for the application.

        Idempotent: if a previous run already stored the created provider (see
        ``AUTHENTIK_PROVIDER_VARIABLE``), the provider/application are assumed
        to already exist in Authentik and are not recreated.
        """
        authentik_app_config = self.application_config.authentik_config
        if self.AUTHENTIK_PROVIDER_VARIABLE in self.application_config.model_variables:
            return
        # If a provider config is defined create it (else it has been created before)
        if authentik_app_config.provider:
            provider = authentik_app_config.provider
            # Fill the OAuth2 provider flows with Authentik's default flows if they are not defined
            if provider.authorization_flow is None or provider.invalidation_flow is None:
                default_flows = self.authentik_connector.get_default_provider_flows()
                provider.authorization_flow = (
                    provider.authorization_flow or default_flows.default_provider_authorization_implicit_consent
                )
                provider.invalidation_flow = (
                    provider.invalidation_flow or default_flows.default_provider_invalidation_flow
                )
            if not provider.property_mappings:
                provider.property_mappings = self.authentik_connector.get_scope_mappings(
                    provider.scope_mapping_names or ["openid", "email", "profile"]
                )
            if provider.admin_group:
                mapping_name = f"{provider.admin_group}-is-admin-mapping"
                admin_mapping_pk = self.authentik_connector.get_or_create_scope_mapping(
                    name=mapping_name,
                    scope_name="is_admin",
                    expression=(
                        f"return {{'is_admin': {provider.admin_group!r} in "
                        "[group.name for group in user.ak_groups.all()]}"
                    ),
                )
                provider.property_mappings = [*provider.property_mappings, admin_mapping_pk]
            created_provider = self.authentik_connector.create_provider(provider)
            authentik_app_config.provider = created_provider
            authentik_app_config.application.provider = created_provider.pk
            # Store the created provider itself so templates can read any of its
            # fields directly, e.g. "{{ config.AUTHENTIK_PROVIDER.client_id }}".
            self.application_config.set_variable(self.AUTHENTIK_PROVIDER_VARIABLE, created_provider)
        self.authentik_connector.create_application(authentik_app_config.application)
        self.hooks.save_config(self.application_config)

    def delete_authentik_dependencies(self) -> None:
        """Delete the Authentik Application and Provider created for this application.

        Mirror of create_authentik_dependencies(). Never touches shared Authentik
        objects such as the admin-group scope mapping, which other applications'
        providers may also reference.
        """
        authentik_app_config = self.application_config.authentik_config
        if authentik_app_config.application.slug:
            self.authentik_connector.delete_application(authentik_app_config.application.slug)
        if self.AUTHENTIK_PROVIDER_VARIABLE in self.application_config.model_variables:
            provider = self.application_config.model_variables[self.AUTHENTIK_PROVIDER_VARIABLE]
            self.authentik_connector.delete_provider(provider.pk)
            # Drop the stored provider so a later install recreates it instead of
            # assuming (via this same variable) that it still exists in Authentik.
            self.application_config.unset_variable(self.AUTHENTIK_PROVIDER_VARIABLE)
            self.hooks.save_config(self.application_config)

    def create_bind_mounts(self) -> None:
        """Create the directories and files mounted onto the docker container"""
        for docker_config in self.application_config.docker_configs:
            for volume in docker_config.container_options.volumes:
                volume.create_on_host()

    def delete_bind_mounts(self) -> None:
        """Delete all bind mounts for the application"""
        for docker_config in self.application_config.docker_configs:
            for volume in docker_config.container_options.volumes:
                volume.remove_from_host()

    def deploy_docker(self, time_to_start: int) -> None:
        """Deploy the docker part of the application"""
        begin = time()
        docker_configs = self.application_config.docker_configs
        for docker_config in docker_configs:
            # Create network if it does not exist
            if not self.docker_connector.get_network_from_name(
                docker_config.container_options.network,
                allow_failure=True,
            ):
                if docker_config.network_options is None:
                    msg = f"Network {docker_config.container_options.network} \
                        does not exist and is not declared in application config"
                    raise ValueError(msg)
                self.docker_connector.create_network(docker_config.network_options)

            # Deploy the container
            self.docker_connector.deploy_container(docker_config.container_options)
            # Wait for containers that the current container depends on
            self._wait_for_starting_containers(docker_config.depends_on, begin + time_to_start)
        # Wait for last container to start
        self._wait_for_starting_containers([docker_config.container_options.name], begin + time_to_start)
        # Wait for traefik to root
        self._wait_for_traefik_routing()

    def _wait_for_traefik_routing(self) -> None:
        """Wait Traefik to route the service"""

    @task(
        MethodArg(
            name="cleanup_volumes",
            type=bool,
            description="Should the application files be removed?",
            default_value=False,
        ),
        MethodArg(
            name="cleanup_authentik",
            type=bool,
            description="Should the Authentik Application/Provider created for this application be removed? "
            "Shared Authentik objects (e.g. the admin-group scope mapping) are never removed.",
            default_value=False,
        ),
        MethodArg(
            name="cleanup_network",
            type=bool,
            description="Should the docker network created for this application be removed? "
            "Networks reused from another application (e.g. a shared reverse-proxy network) are never removed.",
            default_value=False,
        ),
    )
    def uninstall(
        self, cleanup_volumes: bool = False, cleanup_authentik: bool = False, cleanup_network: bool = False
    ) -> None:
        """Uninstall the application and optionally remove its files, Authentik objects, and owned network."""
        self._uninstall(cleanup_volumes, cleanup_authentik, cleanup_network)

    def _uninstall(self, cleanup_volumes: bool, cleanup_authentik: bool = False, cleanup_network: bool = False) -> None:
        """Private method to be overriden by subclasses"""
        # remove docker containers
        for docker_config in self.application_config.docker_configs:
            self.docker_connector.remove_container(docker_config.container_options.name)
        # cleanup volumes
        if cleanup_volumes:
            self.delete_bind_mounts()
        # cleanup authentik
        if cleanup_authentik:
            self.delete_authentik_dependencies()
        # cleanup network (only networks this plugin created itself on install, never a reused/shared one)
        if cleanup_network:
            for docker_config in self.application_config.docker_configs:
                if docker_config.network_options is not None:
                    self.docker_connector.remove_network(docker_config.container_options.network)

    # Private methods

    def _wait_for_starting_containers(self, containers_names: list[str], max_time: float) -> None:
        """Wait for a list of containers to be out of 'starting' status"""
        for name in containers_names:
            inspect_res = self.docker_connector.inspect_container(name)
            status = inspect_res.state.health.status if inspect_res.state.health is not None else "none"

            while status == "starting":
                current_time = time()
                if current_time > max_time:
                    msg = f"Waiting exceded waiting container {name} to start"
                    raise TimeoutError(msg)
                sleep(1)
                inspect_res = self.docker_connector.inspect_container(name)
                status = inspect_res.state.health.status if inspect_res.state.health is not None else "none"
