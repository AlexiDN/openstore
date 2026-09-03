from generic_api_client import APISegment

from openstoreplugin.api.authentik.models import Application, ApplicationRequest


class AuthentikApplications(APISegment):
    def create(self, application: ApplicationRequest) -> Application:
        """Create an Authentik Application"""
        return self._execute_request("core/applications/create", application)

    def delete(self, slug: str) -> None:
        """Delete an Authentik Application by slug"""
        return self._execute_request("core/applications/delete", {"SLUG": slug})
