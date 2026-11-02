from copy import deepcopy

import pytest
from unittest.mock import MagicMock, patch

from openstoreplugin.api.authentik.models import OAuth2Provider

from openstoreplugin.controller_plugin import ControllerPlugin
from openstoreplugin.enums import TaskStatus
from tests.wordpress_deploy.store_config import STORE_CONFIG
from tests.wordpress_deploy.wordpress_config import WORDPRESS_CONFIG


@pytest.fixture(autouse=True)
def _no_real_volumes(tmp_path):
    """install() calls DockerVolume.create_on_host(), which writes real files
    under VOLUMES_ROOT_DIR. Redirect it to a pytest tmp_path so nothing is
    written into the repo."""
    STORE_CONFIG.VOLUMES_ROOT_DIR = str(tmp_path)


def _default_inspect() -> MagicMock:
    """Return a fake container inspect with health.status != 'starting'."""
    fake = MagicMock()
    fake_state = MagicMock()
    fake_state.health.status = "running"
    fake.state = fake_state
    return fake


def _make_controller(mock_docker, mock_auth):
    """Factory helper that mocks the tasks registry to avoid scanning
    mock connector instances for task decorators."""
    mock_docker.inspect_container.return_value = _default_inspect()
    with patch("openstoreplugin.controller_plugin.build_tasks_registry") as mock_build:
        tasks = {}
        mock_build.return_value = tasks
        # deepcopy: create_authentik_dependencies() now mutates model_variables
        # in place, and WORDPRESS_CONFIG is a module-level singleton reused by
        # every test in this file.
        plugin = ControllerPlugin(deepcopy(WORDPRESS_CONFIG), STORE_CONFIG, hooks=MagicMock())
        # Make execute_task work by delegating to the real method
        plugin.tasks_registry = tasks
        return plugin


def _mock_provider(pk: int = 42) -> MagicMock:
    """Return a minimal mock OAuth2Provider object.

    The plugin assigns ``provider.pk`` to ``application.provider`` after
    creation, so pk must be an int.
    """
    provider = MagicMock(spec=OAuth2Provider)
    provider.pk = pk
    return provider


def test_install_success():
    """install() creates authentik dependencies + network + containers."""
    with (
        patch("openstoreplugin.controller_plugin.DockerEngineConnector") as mock_docker_cls,
        patch("openstoreplugin.controller_plugin.AuthentikConnector") as mock_auth_cls,
    ):
        docker_mock = mock_docker_cls.return_value
        auth_mock = mock_auth_cls.return_value
        docker_mock.get_network_from_name.return_value = None

        auth_mock.create_provider.return_value = _mock_provider(42)
        # Simulate the network being absent then present after creation
        docker_mock.get_network_from_name.side_effect = [None, MagicMock(), MagicMock()]

        plugin = _make_controller(docker_mock, auth_mock)
        result = plugin._install(time_to_start=1)

        assert result.status == TaskStatus.SUCCESS, (result.status, result.details)

        auth_mock.create_provider.assert_called_once()
        auth_mock.create_application.assert_called_once()

        docker_mock.create_network.assert_called_once()
        assert docker_mock.deploy_container.call_count == 2

        deploy_names = [call[0][0].name for call in docker_mock.deploy_container.call_args_list]
        assert "wordpress-test-db" in deploy_names
        assert "wordpress-test" in deploy_names


def test_install_uninstall_full_cycle():
    """install + uninstall: everything is cleaned up."""
    with (
        patch("openstoreplugin.controller_plugin.DockerEngineConnector") as mock_docker_cls,
        patch("openstoreplugin.controller_plugin.AuthentikConnector") as mock_auth_cls,
    ):
        docker_mock = mock_docker_cls.return_value
        auth_mock = mock_auth_cls.return_value
        docker_mock.get_network_from_name.return_value = None

        auth_mock.create_provider.return_value = _mock_provider(42)
        docker_mock.get_network_from_name.side_effect = [None, MagicMock(), MagicMock()]

        plugin = _make_controller(docker_mock, auth_mock)
        plugin._install(time_to_start=1)
        auth_mock.create_provider.assert_called_once()
        auth_mock.create_application.assert_called_once()

        plugin.uninstall(cleanup_volumes=True)
        assert docker_mock.remove_container.call_count == 2


def test_install_with_existing_network():
    """If the network already exists, create_network is not called."""
    with (
        patch("openstoreplugin.controller_plugin.DockerEngineConnector") as mock_docker_cls,
        patch("openstoreplugin.controller_plugin.AuthentikConnector") as mock_auth_cls,
    ):
        docker_mock = mock_docker_cls.return_value

        docker_mock.get_network_from_name.return_value = MagicMock()
        fake_inspect = MagicMock()
        fake_state = MagicMock()
        fake_state.health.status = "running"
        fake_inspect.state = fake_state
        docker_mock.inspect_container.return_value = fake_inspect

        auth_mock = mock_auth_cls.return_value
        auth_mock.create_provider.return_value = _mock_provider(42)

        plugin = _make_controller(docker_mock, auth_mock)
        plugin.install(time_to_start=1)

        docker_mock.create_network.assert_not_called()


def test_missing_network_raises_error():
    """When the network does not exist and no network_options are set,
    install() must fail with a clear error message."""
    from openstoreplugin.models.docker.container import DockerContainerOptions, DockerVolume
    from openstoreplugin.models.smarthost.docker import DockerConfig
    from openstoreplugin.models.application_config import ApplicationConfiguration
    from openstoreplugin.models.smarthost.authentik import ApplicationConfig, AuthentikApplicationConfig, OAuth2ProviderConfig

    no_net_cfg = ApplicationConfiguration(
        model_variables={"SERVICE_NAME": "no-net", "APP_ROOT_DIR": "/tmp/x"},
        version="test",
        docker_configs=[
            DockerConfig(
                model_variables={},
                container_options=DockerContainerOptions(
                    name="no-net-container",
                    hostname="no-net-container",
                    image="alpine:latest",
                    network="missing-net",
                    volumes=[],
                ),
                # No network_options → error expected
            ),
        ],
        authentik_config=AuthentikApplicationConfig(
            application=ApplicationConfig(slug="no-net", name="No Net", provider=None),
            provider=OAuth2ProviderConfig(
                name="no-net",
                authorization_flow="00000000-0000-0000-0000-000000000001",
                invalidation_flow="00000000-0000-0000-0000-000000000002",
                redirect_uris=[{"matching_mode": "regex", "url": "https://no-net.example.com/.*"}],
            ),
        ),
    )
    with (
        patch("openstoreplugin.controller_plugin.DockerEngineConnector") as mock_docker_cls,
        patch("openstoreplugin.controller_plugin.AuthentikConnector") as mock_auth_cls,
    ):
        docker_mock = mock_docker_cls.return_value
        auth_mock = mock_auth_cls.return_value
        docker_mock.get_network_from_name.return_value = None

        auth_mock.create_provider.return_value = _mock_provider(42)
        with patch("openstoreplugin.controller_plugin.build_tasks_registry") as mock_build:
            mock_build.return_value = {}
            plugin = ControllerPlugin(no_net_cfg, STORE_CONFIG, hooks=MagicMock())
            plugin.tasks_registry = {}

        with pytest.raises(ValueError) as exc:
            plugin._install(time_to_start=1)
        assert "Network missing-net" in str(exc.value)
        assert "does not exist and is not declared" in str(exc.value)