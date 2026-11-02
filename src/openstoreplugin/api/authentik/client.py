from generic_api_client import ClientInterface

from openstoreplugin.api.authentik.segments.all import AuthentikAPISegments


class AuthentikClient(ClientInterface):
    segments: AuthentikAPISegments
