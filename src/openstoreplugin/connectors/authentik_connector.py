from generic_api_client.models.authentication import Token
from generic_api_client.models.target import Target

from openstoreplugin.api.authentik.client import AuthentikClient
from openstoreplugin.api.authentik.models import (
    Application,
    ApplicationRequest,
    OAuth2Provider,
    OAuth2ProviderRequest,
    ScopeMappingRequest,
)
from openstoreplugin.models.smarthost.authentik import DefaultProviderFlows
from openstoreplugin.models.smarthost.authentik_configuration import AuthentikConfiguration


class AuthentikConnector:
    def __init__(self, configuration: AuthentikConfiguration) -> None:
        self.client = AuthentikClient()
        auth_data = Token(token=configuration.access_token) if configuration.access_token else None
        self.client.set_target(Target(url=configuration.host + "/api/v3", auth_data=auth_data))

    def create_provider(self, provider: OAuth2ProviderRequest) -> OAuth2Provider:
        """Create an Authentik Provider"""
        return self.client.segments.providers.create_oauth2(provider)

    def create_application(self, application: ApplicationRequest) -> Application:
        """Create an Authentik Application"""
        return self.client.segments.applications.create(application)

    def delete_application(self, slug: str) -> None:
        """Delete an Authentik Application by slug"""
        self.client.segments.applications.delete(slug)

    def delete_provider(self, pk: int) -> None:
        """Delete an Authentik OAuth2 Provider by pk"""
        self.client.segments.providers.delete_oauth2(pk)

    def get_default_provider_flows(self) -> DefaultProviderFlows:
        """Return the default OAuth2 provider flow UUIDs."""
        search_key = "default-provider-"
        flows = self.client.segments.flows.list_instances(search=search_key)
        results_expected = len(DefaultProviderFlows.model_fields)
        if len(flows.results) < results_expected:
            msg = f"Expected {results_expected} default flows. Got {len(flows.results)} results. Details:{flows}"
            raise ValueError(msg)
        return DefaultProviderFlows.model_validate({res.slug: res.pk for res in flows.results}, by_alias=True)

    def get_scope_mappings(self, scope_names: list[str]) -> list[str]:
        """Return the PKs of Authentik's default scope mappings matching scope_names."""
        return [
            self.client.segments.property_mappings.list_provider_scope(scope_name=name).results[0].pk
            for name in scope_names
        ]

    def get_or_create_scope_mapping(self, name: str, scope_name: str, expression: str) -> str:
        """Return the PK of a scope mapping with the given (display) name, creating it if missing."""
        existing = self.client.segments.property_mappings.list_provider_scope(name=name).results
        if existing:
            return existing[0].pk
        created = self.client.segments.property_mappings.create_provider_scope(
            ScopeMappingRequest(name=name, scope_name=scope_name, expression=expression)
        )
        return created.pk
