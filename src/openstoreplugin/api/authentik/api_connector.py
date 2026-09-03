from http import HTTPStatus
from pathlib import Path

from generic_api_client import APICommonRequestFields, APIConectorInterface, Request, RequestError, Response


class AuthentikAPIConnector(APIConectorInterface):
    api_common_requests_fields = APICommonRequestFields(
        headers={"Accept": "application/json"},
        retries={"delay": 0, "max_retries": 1},
    )

    templates_dir = Path(__file__).parent.joinpath("templates")

    def _inject_auth(self, prepared_request: Request) -> Request:
        """Inject the Authentik API token as a Bearer token."""
        prepared_request.update_headers({"Authorization": f"Bearer {self.api_auth_data.token}"})
        return prepared_request

    def _proccess_response(self, res: Response) -> Response:
        if res.status_code not in (HTTPStatus.OK, HTTPStatus.CREATED, HTTPStatus.NO_CONTENT):
            raise RequestError("Request failed.", res, self._current_request)
        return super()._proccess_response(res)
