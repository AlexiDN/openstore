"""Unit tests for AuthentikConnector and DockerEngineConnector.

Everything external is mocked: docker.from_env() and every authentik_client
Api class are patched at their import site. No real Docker daemon, no real
Authentik server, no network calls.
"""

from unittest.mock import MagicMock, patch

import pytest
from docker.errors import NotFound

from openstoreplugin.connectors.authentik_connector import AuthentikConnector
from openstoreplugin.connectors.docker_engine_connector import DockerEngineConnector
from openstoreplugin.models.smarthost.authentik_configuration import AuthentikConfiguration


# ═══════════════════════════════════════════════════════════════════════════
# AuthentikConnector
# ═══════════════════════════════════════════════════════════════════════════

@pytest.fixture
def authentik_connector():
    with patch("openstoreplugin.connectors.authentik_connector.ApiClient"):
        yield AuthentikConnector(AuthentikConfiguration(host="https://auth.example.com"))


def test_get_default_provider_flows_raises_when_not_enough_results(authentik_connector):
    with patch("openstoreplugin.connectors.authentik_connector.FlowsApi") as mock_flows_api:
        api = mock_flows_api.return_value
        result = MagicMock()
        result.pagination.count = 1  # need 3 (DefaultProviderFlows has 3 fields)
        api.flows_instances_list.return_value = result

        with pytest.raises(ValueError, match="Expected 3 default flows"):
            authentik_connector.get_default_provider_flows()


def test_get_scope_mappings_returns_pks_in_order(authentik_connector):
    with patch("openstoreplugin.connectors.authentik_connector.PropertymappingsApi") as mock_api_cls:
        api = mock_api_cls.return_value

        def _list_by_scope(scope_name):
            fake = MagicMock()
            fake.results = [MagicMock(pk=f"pk-{scope_name}")]
            return fake

        api.propertymappings_provider_scope_list.side_effect = (
            lambda scope_name: _list_by_scope(scope_name)
        )

        result = authentik_connector.get_scope_mappings(["openid", "email"])
        assert result == ["pk-openid", "pk-email"]


def test_get_or_create_scope_mapping_returns_existing_pk(authentik_connector):
    with patch("openstoreplugin.connectors.authentik_connector.PropertymappingsApi") as mock_api_cls:
        api = mock_api_cls.return_value
        existing = MagicMock()
        existing.pk = "existing-pk"
        api.propertymappings_provider_scope_list.return_value.results = [existing]

        pk = authentik_connector.get_or_create_scope_mapping(
            name="admins-is-admin-mapping", scope_name="is_admin", expression="return {}"
        )

        assert pk == "existing-pk"
        api.propertymappings_provider_scope_create.assert_not_called()


def test_get_or_create_scope_mapping_creates_when_missing(authentik_connector):
    with patch("openstoreplugin.connectors.authentik_connector.PropertymappingsApi") as mock_api_cls:
        api = mock_api_cls.return_value
        api.propertymappings_provider_scope_list.return_value.results = []
        created = MagicMock()
        created.pk = "new-pk"
        api.propertymappings_provider_scope_create.return_value = created

        pk = authentik_connector.get_or_create_scope_mapping(
            name="admins-is-admin-mapping", scope_name="is_admin", expression="return {}"
        )

        assert pk == "new-pk"
        api.propertymappings_provider_scope_create.assert_called_once()


def test_delete_application_calls_core_api(authentik_connector):
    with patch("openstoreplugin.connectors.authentik_connector.CoreApi") as mock_api_cls:
        api = mock_api_cls.return_value
        authentik_connector.delete_application("my-app")
        api.core_applications_destroy.assert_called_once_with("my-app")


def test_delete_provider_calls_providers_api(authentik_connector):
    with patch("openstoreplugin.connectors.authentik_connector.ProvidersApi") as mock_api_cls:
        api = mock_api_cls.return_value
        authentik_connector.delete_provider(42)
        api.providers_oauth2_destroy.assert_called_once_with(42)


# ═══════════════════════════════════════════════════════════════════════════
# DockerEngineConnector
# ═══════════════════════════════════════════════════════════════════════════

@pytest.fixture
def docker_connector():
    with patch("openstoreplugin.connectors.docker_engine_connector.from_env") as mock_from_env:
        client = MagicMock()
        mock_from_env.return_value = client
        yield DockerEngineConnector()


def test_get_container_from_name_not_found_allow_failure_returns_none(docker_connector):
    docker_connector.client.containers.get.side_effect = NotFound("nope")
    assert docker_connector.get_container_from_name("missing", allow_failure=True) is None


def test_get_container_from_name_not_found_raises_by_default(docker_connector):
    docker_connector.client.containers.get.side_effect = NotFound("nope")
    with pytest.raises(NotFound):
        docker_connector.get_container_from_name("missing")


def test_get_network_from_name_not_found_allow_failure_returns_none(docker_connector):
    docker_connector.client.networks.get.side_effect = NotFound("nope")
    assert docker_connector.get_network_from_name("missing", allow_failure=True) is None


def test_get_network_from_name_not_found_raises_by_default(docker_connector):
    docker_connector.client.networks.get.side_effect = NotFound("nope")
    with pytest.raises(NotFound):
        docker_connector.get_network_from_name("missing")


def test_deploy_container_missing_network_raises_runtime_error(docker_connector):
    from openstoreplugin.models.docker.container import DockerContainerOptions

    docker_connector.client.networks.get.side_effect = NotFound("nope")
    options = DockerContainerOptions(name="c1", hostname="c1", image="alpine", network="missing-net")

    with pytest.raises(RuntimeError, match="does not exist"):
        docker_connector.deploy_container(options)

    docker_connector.client.containers.run.assert_not_called()


def test_deploy_container_success_returns_container_name(docker_connector):
    from openstoreplugin.models.docker.container import DockerContainerOptions

    docker_connector.client.networks.get.return_value = MagicMock()
    docker_connector.client.version.return_value = {"ApiVersion": "1.45"}
    container = MagicMock()
    container.name = "c1"
    docker_connector.client.containers.run.return_value = container

    options = DockerContainerOptions(name="c1", hostname="c1", image="alpine", network="proxy")
    result = docker_connector.deploy_container(options)

    assert result == "c1"
    docker_connector.client.containers.run.assert_called_once()


def test_remove_network_allow_failure_missing_network_is_noop(docker_connector):
    docker_connector.client.networks.get.side_effect = NotFound("nope")
    docker_connector.remove_network("missing")  # should not raise


def test_remove_network_removes_existing_network(docker_connector):
    network = MagicMock()
    docker_connector.client.networks.get.return_value = network
    docker_connector.remove_network("proxy")
    network.remove.assert_called_once()


def test_get_api_version_defaults_to_unknown(docker_connector):
    docker_connector.client.version.return_value = {}
    assert docker_connector.get_api_version() == "Unknown"


def test_remove_container_stops_then_removes(docker_connector):
    container = MagicMock()
    docker_connector.client.containers.get.return_value = container

    docker_connector.remove_container("c1")

    container.stop.assert_called_once()
    container.remove.assert_called_once()
