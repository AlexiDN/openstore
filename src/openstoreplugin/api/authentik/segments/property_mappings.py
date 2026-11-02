from generic_api_client import APISegment

from openstoreplugin.api.authentik.models import PaginatedScopeMappingList, ScopeMapping, ScopeMappingRequest


class AuthentikPropertyMappings(APISegment):
    def list_provider_scope(self, name: str | None = None, scope_name: str | None = None) -> PaginatedScopeMappingList:
        """List Authentik provider scope mappings, optionally filtered by name or scope_name"""
        return self._execute_request("propertymappings/provider/scope/list", {"NAME": name, "SCOPE_NAME": scope_name})

    def create_provider_scope(self, scope_mapping: ScopeMappingRequest) -> ScopeMapping:
        """Create an Authentik provider scope mapping"""
        return self._execute_request("propertymappings/provider/scope/create", scope_mapping)
