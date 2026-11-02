from generic_api_client import APIAggregate

from openstoreplugin.api.authentik.api_connector import AuthentikAPIConnector


class AuthentikAPIBaseAggregate(APIAggregate):
    connector: AuthentikAPIConnector
