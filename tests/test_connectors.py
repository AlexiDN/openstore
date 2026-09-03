"""Unit tests for AuthentikConnector and DockerEngineConnector.

Everything external is mocked: docker.from_env() and requests.request (the
HTTP boundary used by generic_api_client) are patched at their import site.
No real Docker daemon, no real Authentik server, no network calls.
"""

from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest
from docker.errors import NotFound

from openstoreplugin.connectors.authentik_connector import AuthentikConnector
from openstoreplugin.connectors.docker_engine_connector import DockerEngineConnector
from openstoreplugin.models.smarthost.authentik_configuration import AuthentikConfiguration


# ═══════════════════════════════════════════════════════════════════════════
# AuthentikConnector
# ═══════════════════════════════════════════════════════════════════════════

def _api_response(status_code=200, body=None):
    res = MagicMock()
    res.status_code = status_code
    res.headers = {}
    res.cookies = {}
    res.json.return_value = body or {}
    return res


@pytest.fixture
def authentik_connector():
    yield AuthentikConnector(
        AuthentikConfiguration(host="https://auth.example.com", access_token="test-token")
    )


@pytest.fixture
def mock_requests():
    with patch("generic_api_client.api_connector_interface.requests_request") as mock_request:
        yield mock_request


def test_get_default_provider_flows_raises_when_not_enough_results(authentik_connector, mock_requests):
    mock_requests.return_value = _api_response(
        body={"results": [{"pk": "00000000-0000-0000-0000-000000000001", "slug": "s", "name": "n"}]}
    )

    with pytest.raises(ValueError, match="Expected 3 default flows"):
        authentik_connector.get_default_provider_flows()


def test_get_scope_mappings_returns_pks_in_order(authentik_connector, mock_requests):
    def _response(**kwargs):
        scope_name = dict(kwargs["params"])["scope_name"]
        return _api_response(
            body={
                "results": [
                    {
                        "pk": "00000000-0000-0000-0000-000000000001",
                        "name": scope_name,
                        "expression": "e",
                        "scope_name": scope_name,
                    }
                ]
            }
        )

    mock_requests.side_effect = lambda **kwargs: _response(**kwargs)

    result = authentik_connector.get_scope_mappings(["openid", "email"])
    assert result == [UUID("00000000-0000-0000-0000-000000000001")] * 2


def test_get_or_create_scope_mapping_returns_existing_pk(authentik_connector, mock_requests):
    mock_requests.return_value = _api_response(
        body={
            "results": [
                {
                    "pk": "00000000-0000-0000-0000-000000000002",
                    "name": "admins-is-admin-mapping",
                    "expression": "return {}",
                    "scope_name": "is_admin",
                }
            ]
        }
    )

    pk = authentik_connector.get_or_create_scope_mapping(
        name="admins-is-admin-mapping", scope_name="is_admin", expression="return {}"
    )

    assert pk == UUID("00000000-0000-0000-0000-000000000002")
    assert mock_requests.call_count == 1


def test_get_or_create_scope_mapping_creates_when_missing(authentik_connector, mock_requests):
    mock_requests.side_effect = [
        _api_response(body={"results": []}),
        _api_response(
            status_code=201,
            body={
                "pk": "00000000-0000-0000-0000-000000000003",
                "name": "admins-is-admin-mapping",
                "expression": "return {}",
                "scope_name": "is_admin",
            },
        ),
    ]

    pk = authentik_connector.get_or_create_scope_mapping(
        name="admins-is-admin-mapping", scope_name="is_admin", expression="return {}"
    )

    assert pk == UUID("00000000-0000-0000-0000-000000000003")
    assert mock_requests.call_count == 2


def test_delete_application_calls_core_api(authentik_connector, mock_requests):
    mock_requests.return_value = _api_response(status_code=204)
    authentik_connector.delete_application("my-app")
    called_url = mock_requests.call_args.kwargs["url"]
    assert called_url.endswith("/core/applications/my-app/")


def test_delete_provider_calls_providers_api(authentik_connector, mock_requests):
    mock_requests.return_value = _api_response(status_code=204)
    authentik_connector.delete_provider(42)
    called_url = mock_requests.call_args.kwargs["url"]
    assert called_url.endswith("/providers/oauth2/42/")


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
