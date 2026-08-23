from copy import deepcopy

from authentik_client import (
    Application,
    ApplicationRequest,
    Configuration,
    ApiClient,
    OAuth2Provider,
    ProvidersApi,
    OAuth2ProviderRequest,
    CoreApi,
    FlowsApi,
    PropertymappingsApi,
    ScopeMappingRequest,
)

from openstoreplugin.models.smarthost.authentik import DefaultProviderFlows


class AuthentikConnector:
    user: str

    def __init__(self, configuration: Configuration) -> None:
        self.configuration = deepcopy(configuration)
        self.configuration.host += "/api/v3"
        self.client = ApiClient(self.configuration)

    def create_provider(self, provider: OAuth2ProviderRequest) -> OAuth2Provider:
        """Create an Authentik Provider"""
        resolved = OAuth2ProviderRequest.model_validate(provider.model_dump(exclude_unset=True))
        return ProvidersApi(self.client).providers_oauth2_create(resolved)

    def create_application(self, application: ApplicationRequest) -> Application:
        """Create an Authentik Application"""
        resolved = ApplicationRequest.model_validate(application.model_dump(exclude_unset=True))
        return CoreApi(self.client).core_applications_create(resolved)

    def delete_application(self, slug: str) -> None:
        """Delete an Authentik Application by slug"""
        CoreApi(self.client).core_applications_destroy(slug)

    def delete_provider(self, pk: int) -> None:
        """Delete an Authentik OAuth2 Provider by pk"""
        ProvidersApi(self.client).providers_oauth2_destroy(pk)

    def get_default_provider_flows(self) -> DefaultProviderFlows:
        """Return the default OAuth2 provider flow UUIDs."""
        search_key = "default-provider-"
        flows = FlowsApi(self.client).flows_instances_list(search=search_key)
        results_expected = len(DefaultProviderFlows.model_fields)
        if flows.pagination.count < results_expected:
            msg = f"Expected {results_expected} default flows. Got {flows.pagination.count} results. Details:{flows}"
            raise ValueError(msg)
        return DefaultProviderFlows.model_validate({res.slug: res.pk for res in flows.results}, by_alias=True)

    def get_scope_mappings(self, scope_names: list[str]) -> list[str]:
        """Return the PKs of Authentik's default scope mappings matching scope_names."""
        api = PropertymappingsApi(self.client)
        return [api.propertymappings_provider_scope_list(scope_name=name).results[0].pk for name in scope_names]

    def get_or_create_scope_mapping(self, name: str, scope_name: str, expression: str) -> str:
        """Return the PK of a scope mapping with the given (display) name, creating it if missing."""
        api = PropertymappingsApi(self.client)
        existing = api.propertymappings_provider_scope_list(name=name).results
        if existing:
            return existing[0].pk
        created = api.propertymappings_provider_scope_create(
            ScopeMappingRequest(name=name, scope_name=scope_name, expression=expression)
        )
        return created.pk
