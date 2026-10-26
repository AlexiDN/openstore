"""Unit tests for ControllerPlugin.

Docker and Authentik are always mocked (patched at their import site in
controller_plugin). No Docker daemon, no Authentik server, no filesystem
writes: DockerVolume.create_on_host()/remove_from_host() calls are mocked too.
"""

from copy import deepcopy
from time import time
from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest
from openstoreplugin.api.authentik.models import OAuth2Provider

from openstoreplugin.controller_plugin import ControllerPlugin
from openstoreplugin.enums import TaskResponse, TaskStatus
from openstoreplugin.errors import TaskArgumentError
from openstoreplugin.models.controller_task import ControllerMethod, ControllerTask, MethodArg
from tests.wordpress_deploy.store_config import STORE_CONFIG
from tests.wordpress_deploy.wordpress_config import WORDPRESS_CONFIG


def _healthy_inspect(status: str = "running") -> MagicMock:
    fake = MagicMock()
    fake.state.health.status = status
    return fake


def _mock_provider(pk: int = 42) -> MagicMock:
    provider = MagicMock(spec=OAuth2Provider)
    provider.pk = pk
    return provider


@pytest.fixture
def mocks():
    """Patch DockerEngineConnector and AuthentikConnector where controller_plugin
    imports them, and build_tasks_registry so no scanning happens automatically."""
    with (
        patch("openstoreplugin.controller_plugin.DockerEngineConnector") as mock_docker_cls,
        patch("openstoreplugin.controller_plugin.AuthentikConnector") as mock_auth_cls,
        patch("openstoreplugin.controller_plugin.build_tasks_registry") as mock_build,
    ):
        docker_mock = mock_docker_cls.return_value
        auth_mock = mock_auth_cls.return_value
        docker_mock.inspect_container.return_value = _healthy_inspect()
        mock_build.return_value = {}
        yield docker_mock, auth_mock


def _make_plugin(config=None):
    """Build a ControllerPlugin with a fresh deepcopy of WORDPRESS_CONFIG
    (create_authentik_dependencies mutates model_variables in place)."""
    return ControllerPlugin(config or deepcopy(WORDPRESS_CONFIG), STORE_CONFIG, hooks=MagicMock())


# ═══════════════════════════════════════════════════════════════════════════
# execute_task
# ═══════════════════════════════════════════════════════════════════════════

def test_execute_task_unknown_task_raises(mocks):
    plugin = _make_plugin()
    with pytest.raises(RuntimeError, match="does not exist"):
        plugin.execute_task("NotATask")


def test_execute_task_unknown_kwarg_raises(mocks):
    plugin = _make_plugin()
    plugin.tasks_registry = {
        "Install": ControllerTask(
            name="Install",
            description="",
            controller_method=ControllerMethod(
                name="install",
                args=[MethodArg(name="time_to_start", type=int, description="d", default_value=300)],
            ),
        )
    }
    with pytest.raises(ValueError, match="does not match any arguments"):
        plugin.execute_task("Install", bogus_arg=1)


def test_execute_task_wrong_type_raises(mocks):
    plugin = _make_plugin()
    plugin.tasks_registry = {
        "Install": ControllerTask(
            name="Install",
            description="",
            controller_method=ControllerMethod(
                name="install",
                args=[MethodArg(name="time_to_start", type=int, description="d", default_value=300)],
            ),
        )
    }
    with pytest.raises(TaskArgumentError, match="does not match any arguments"):
        plugin.execute_task("Install", time_to_start="not-an-int")


def test_execute_task_accepts_an_argument_named_task(mocks):
    plugin = _make_plugin()
    received = {}

    def fake_method(task):
        received["task"] = task

    plugin.tasks_registry = {
        "Install": ControllerTask(
            name="Install",
            description="",
            controller_method=ControllerMethod(
                name="fake_method",
                args=[MethodArg(name="task", type=str, description="d", default_value="x")],
            ),
        )
    }
    plugin.fake_method = fake_method
    assert plugin.execute_task("Install", task="value").status == TaskStatus.SUCCESS
    assert received == {"task": "value"}


def test_execute_task_success_calls_method_and_returns_response(mocks):
    docker_mock, auth_mock = mocks
    docker_mock.get_network_from_name.return_value = MagicMock()
    auth_mock.create_provider.return_value = _mock_provider(42)
    plugin = _make_plugin()
    plugin.tasks_registry = {
        "Install": ControllerTask(
            name="Install",
            description="",
            controller_method=ControllerMethod(
                name="install",
                args=[MethodArg(name="time_to_start", type=int, description="d", default_value=300)],
            ),
        )
    }
    result = plugin.execute_task("Install", time_to_start=1)
    assert result.status == TaskStatus.SUCCESS


def test_execute_task_method_returning_none_defaults_to_success(mocks):
    plugin = _make_plugin()

    def fake_method():
        return None

    plugin.foo = fake_method
    plugin.tasks_registry = {
        "Foo": ControllerTask(
            name="Foo",
            description="",
            controller_method=ControllerMethod(name="foo", args=[]),
        )
    }
    result = plugin.execute_task("Foo")
    assert result == TaskResponse(status=TaskStatus.SUCCESS)


def test_execute_task_exception_captured_as_failure_response(mocks):
    plugin = _make_plugin()

    def failing_method():
        raise ValueError("boom")

    plugin.foo = failing_method
    plugin.tasks_registry = {
        "Foo": ControllerTask(
            name="Foo",
            description="",
            controller_method=ControllerMethod(name="foo", args=[]),
        )
    }
    result = plugin.execute_task("Foo")
    assert result.status == TaskStatus.FAILURE
    assert "ValueError" in result.details
    assert "boom" in result.details


# ═══════════════════════════════════════════════════════════════════════════
# get_tasks
# ═══════════════════════════════════════════════════════════════════════════

def test_get_tasks_returns_registry(mocks):
    plugin = _make_plugin()
    sentinel = {"Install": MagicMock()}
    plugin.tasks_registry = sentinel
    assert plugin.get_tasks() is sentinel


# ═══════════════════════════════════════════════════════════════════════════
# create_authentik_dependencies
# ═══════════════════════════════════════════════════════════════════════════

def test_create_authentik_dependencies_idempotent_when_provider_var_set(mocks):
    docker_mock, auth_mock = mocks
    plugin = _make_plugin()
    plugin.application_config.set_variable(
        ControllerPlugin.AUTHENTIK_PROVIDER_VARIABLE, _mock_provider(1)
    )
    auth_mock.reset_mock()

    plugin.create_authentik_dependencies()

    auth_mock.create_provider.assert_not_called()
    auth_mock.create_application.assert_not_called()


def test_create_authentik_dependencies_creates_provider_and_application(mocks):
    docker_mock, auth_mock = mocks
    auth_mock.create_provider.return_value = _mock_provider(42)
    plugin = _make_plugin()

    plugin.create_authentik_dependencies()

    auth_mock.create_provider.assert_called_once()
    auth_mock.create_application.assert_called_once()
    plugin.hooks.save_config.assert_called_once()


def test_create_authentik_dependencies_no_provider_only_creates_application(mocks):
    docker_mock, auth_mock = mocks
    config = deepcopy(WORDPRESS_CONFIG)
    config.authentik_config.provider = None
    config.authentik_config.application.provider = 7
    plugin = _make_plugin(config)

    plugin.create_authentik_dependencies()

    auth_mock.create_provider.assert_not_called()
    auth_mock.create_application.assert_called_once()


def test_create_authentik_dependencies_default_flows_only_when_missing(mocks):
    docker_mock, auth_mock = mocks
    auth_mock.create_provider.return_value = _mock_provider(42)
    plugin = _make_plugin()
    # WORDPRESS_CONFIG already sets both flows explicitly
    plugin.create_authentik_dependencies()
    auth_mock.get_default_provider_flows.assert_not_called()


def test_create_authentik_dependencies_admin_group_creates_scope_mapping(mocks):
    docker_mock, auth_mock = mocks
    auth_mock.create_provider.return_value = _mock_provider(42)
    auth_mock.get_or_create_scope_mapping.return_value = "00000000-0000-0000-0000-000000000098"
    auth_mock.get_scope_mappings.return_value = ["00000000-0000-0000-0000-000000000097"]

    config = deepcopy(WORDPRESS_CONFIG)
    config.authentik_config.provider.admin_group = "admins"
    plugin = _make_plugin(config)

    plugin.create_authentik_dependencies()

    auth_mock.get_or_create_scope_mapping.assert_called_once()
    call_kwargs = auth_mock.get_or_create_scope_mapping.call_args.kwargs
    assert call_kwargs["name"] == "admins-is-admin-mapping"
    assert call_kwargs["scope_name"] == "is_admin"

    created_provider_arg = auth_mock.create_provider.call_args[0][0]
    assert UUID("00000000-0000-0000-0000-000000000098") in created_provider_arg.property_mappings


def test_create_authentik_dependencies_existing_property_mappings_skips_scope_lookup(mocks):
    docker_mock, auth_mock = mocks
    auth_mock.create_provider.return_value = _mock_provider(42)

    config = deepcopy(WORDPRESS_CONFIG)
    config.authentik_config.provider.property_mappings = ["00000000-0000-0000-0000-000000000099"]
    plugin = _make_plugin(config)

    plugin.create_authentik_dependencies()

    auth_mock.get_scope_mappings.assert_not_called()


def test_create_authentik_dependencies_stores_provider_variable(mocks):
    docker_mock, auth_mock = mocks
    auth_mock.create_provider.return_value = _mock_provider(99)
    plugin = _make_plugin()

    plugin.create_authentik_dependencies()

    assert (
        plugin.application_config.model_variables[ControllerPlugin.AUTHENTIK_PROVIDER_VARIABLE].pk == 99
    )


# ═══════════════════════════════════════════════════════════════════════════
# delete_authentik_dependencies
# ═══════════════════════════════════════════════════════════════════════════

def test_delete_authentik_dependencies_deletes_application_when_slug_set(mocks):
    docker_mock, auth_mock = mocks
    plugin = _make_plugin()
    plugin.delete_authentik_dependencies()
    auth_mock.delete_application.assert_called_once_with("wordpress-test")


def test_delete_authentik_dependencies_removes_provider_when_variable_set(mocks):
    docker_mock, auth_mock = mocks
    plugin = _make_plugin()
    plugin.application_config.set_variable(
        ControllerPlugin.AUTHENTIK_PROVIDER_VARIABLE, _mock_provider(7)
    )

    plugin.delete_authentik_dependencies()

    auth_mock.delete_provider.assert_called_once_with(7)
    assert ControllerPlugin.AUTHENTIK_PROVIDER_VARIABLE not in plugin.application_config.model_variables
    plugin.hooks.save_config.assert_called_once()


def test_delete_authentik_dependencies_no_variable_skips_provider_delete(mocks):
    docker_mock, auth_mock = mocks
    plugin = _make_plugin()

    plugin.delete_authentik_dependencies()

    auth_mock.delete_provider.assert_not_called()
    plugin.hooks.save_config.assert_not_called()


# ═══════════════════════════════════════════════════════════════════════════
# create_bind_mounts / delete_bind_mounts
# ═══════════════════════════════════════════════════════════════════════════

def test_create_bind_mounts_calls_create_on_host_for_every_volume(mocks):
    plugin = _make_plugin()
    volumes = [v for dc in plugin.application_config.docker_configs for v in dc.container_options.volumes]
    assert volumes, "fixture should have at least one volume"

    with patch("openstoreplugin.models.docker.container.DockerVolume.create_on_host") as mock_create:
        plugin.create_bind_mounts()
        assert mock_create.call_count == len(volumes)


def test_delete_bind_mounts_calls_remove_from_host_for_every_volume(mocks):
    plugin = _make_plugin()
    volumes = [v for dc in plugin.application_config.docker_configs for v in dc.container_options.volumes]

    with patch("openstoreplugin.models.docker.container.DockerVolume.remove_from_host") as mock_remove:
        plugin.delete_bind_mounts()
        assert mock_remove.call_count == len(volumes)


# ═══════════════════════════════════════════════════════════════════════════
# deploy_docker
# ═══════════════════════════════════════════════════════════════════════════

def test_deploy_docker_creates_network_when_missing(mocks):
    docker_mock, auth_mock = mocks
    # 1st check (MYSQL_CONTAINER): missing -> create_network. 2nd check
    # (WP_CONTAINER, shares "proxy"): now present since it was just created.
    docker_mock.get_network_from_name.side_effect = [None, MagicMock()]
    plugin = _make_plugin()

    plugin.deploy_docker(time_to_start=1)

    assert docker_mock.create_network.call_count == 1  # only MYSQL_CONTAINER declares network_options
    assert docker_mock.deploy_container.call_count == 2


def test_deploy_docker_skips_create_network_when_present(mocks):
    docker_mock, auth_mock = mocks
    docker_mock.get_network_from_name.return_value = MagicMock()
    plugin = _make_plugin()

    plugin.deploy_docker(time_to_start=1)

    docker_mock.create_network.assert_not_called()


def test_deploy_docker_missing_network_without_options_raises(mocks):
    docker_mock, auth_mock = mocks
    docker_mock.get_network_from_name.return_value = None
    plugin = _make_plugin()
    # WP_CONTAINER has no network_options and shares the "proxy" network
    plugin.application_config.docker_configs = [plugin.application_config.docker_configs[1]]

    with pytest.raises(ValueError, match="does not exist and is not declared"):
        plugin.deploy_docker(time_to_start=1)


# ═══════════════════════════════════════════════════════════════════════════
# _wait_for_starting_containers
# ═══════════════════════════════════════════════════════════════════════════

def test_wait_for_starting_containers_returns_when_not_starting(mocks):
    docker_mock, auth_mock = mocks
    docker_mock.inspect_container.return_value = _healthy_inspect("healthy")
    plugin = _make_plugin()

    plugin._wait_for_starting_containers(["c1"], max_time=time() + 10)
    docker_mock.inspect_container.assert_called_once_with("c1")


def test_wait_for_starting_containers_no_health_treated_as_none(mocks):
    docker_mock, auth_mock = mocks
    fake = MagicMock()
    fake.state.health = None
    docker_mock.inspect_container.return_value = fake
    plugin = _make_plugin()

    plugin._wait_for_starting_containers(["c1"], max_time=time() + 10)
    docker_mock.inspect_container.assert_called_once_with("c1")


def test_wait_for_starting_containers_times_out(mocks):
    docker_mock, auth_mock = mocks
    docker_mock.inspect_container.return_value = _healthy_inspect("starting")
    plugin = _make_plugin()

    with patch("openstoreplugin.controller_plugin.sleep"):
        with pytest.raises(TimeoutError, match="exceded"):
            plugin._wait_for_starting_containers(["c1"], max_time=time() - 1)


def test_wait_for_starting_containers_recovers_before_timeout(mocks):
    docker_mock, auth_mock = mocks
    starting = _healthy_inspect("starting")
    healthy = _healthy_inspect("healthy")
    docker_mock.inspect_container.side_effect = [starting, healthy]
    plugin = _make_plugin()

    with patch("openstoreplugin.controller_plugin.sleep"):
        plugin._wait_for_starting_containers(["c1"], max_time=time() + 100)

    assert docker_mock.inspect_container.call_count == 2


# ═══════════════════════════════════════════════════════════════════════════
# _uninstall
# ═══════════════════════════════════════════════════════════════════════════

def test_uninstall_default_only_removes_containers(mocks):
    docker_mock, auth_mock = mocks
    plugin = _make_plugin()

    plugin._uninstall(cleanup_volumes=False)

    assert docker_mock.remove_container.call_count == 2
    docker_mock.remove_network.assert_not_called()
    auth_mock.delete_application.assert_not_called()


def test_uninstall_cleanup_network_skips_shared_network(mocks):
    """WP_CONTAINER shares the 'proxy' network without network_options: never removed."""
    docker_mock, auth_mock = mocks
    plugin = _make_plugin()

    plugin._uninstall(cleanup_volumes=False, cleanup_network=True)

    # Only MYSQL_CONTAINER declares network_options -> only it gets removed
    docker_mock.remove_network.assert_called_once_with("proxy")


def test_uninstall_cleanup_authentik_calls_delete(mocks):
    docker_mock, auth_mock = mocks
    plugin = _make_plugin()

    plugin._uninstall(cleanup_volumes=False, cleanup_authentik=True)

    auth_mock.delete_application.assert_called_once()


def test_uninstall_cleanup_volumes_calls_delete_bind_mounts(mocks):
    plugin = _make_plugin()
    with patch("openstoreplugin.models.docker.container.DockerVolume.remove_from_host") as mock_remove:
        plugin._uninstall(cleanup_volumes=True)
        assert mock_remove.called
