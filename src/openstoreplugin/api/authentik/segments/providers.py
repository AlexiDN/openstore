from generic_api_client import APISegment

from openstoreplugin.api.authentik.models import OAuth2Provider, OAuth2ProviderRequest


class AuthentikProviders(APISegment):
    def create_oauth2(self, provider: OAuth2ProviderRequest) -> OAuth2Provider:
        """Create an Authentik OAuth2 Provider"""
        return self._execute_request("providers/oauth2/create", provider)

    def delete_oauth2(self, pk: int) -> None:
        """Delete an Authentik OAuth2 Provider by pk"""
        return self._execute_request("providers/oauth2/delete", {"PK": pk})
