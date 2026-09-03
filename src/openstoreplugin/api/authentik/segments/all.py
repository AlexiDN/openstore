from openstoreplugin.api.authentik.segments.applications import AuthentikApplications
from openstoreplugin.api.authentik.segments.flows import AuthentikFlows
from openstoreplugin.api.authentik.segments.interfaces import AuthentikAPIBaseAggregate
from openstoreplugin.api.authentik.segments.property_mappings import AuthentikPropertyMappings
from openstoreplugin.api.authentik.segments.providers import AuthentikProviders


class AuthentikAPISegments(AuthentikAPIBaseAggregate):
    applications: AuthentikApplications
    providers: AuthentikProviders
    property_mappings: AuthentikPropertyMappings
    flows: AuthentikFlows
