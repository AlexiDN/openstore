from generic_api_client import APISegment

from openstoreplugin.api.authentik.models import PaginatedFlowList


class AuthentikFlows(APISegment):
    def list_instances(self, search: str | None = None) -> PaginatedFlowList:
        """List Authentik flow instances, optionally filtered by a search term"""
        return self._execute_request("flows/instances/list", {"SEARCH": search})
