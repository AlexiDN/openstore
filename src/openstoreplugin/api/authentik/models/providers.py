from uuid import UUID

from pydantic import BaseModel, ConfigDict

from openstoreplugin.api.authentik.models.enums import (
    ClientTypeEnum,
    GrantTypesEnum,
    IssuerModeEnum,
    MatchingModeEnum,
    RedirectURITypeEnum,
    SubModeEnum,
)


class RedirectURIRequest(BaseModel):
    matching_mode: MatchingModeEnum
    url: str
    redirect_uri_type: RedirectURITypeEnum | None = None


class OAuth2ProviderRequest(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    name: str
    authorization_flow: UUID
    invalidation_flow: UUID
    authentication_flow: UUID | None = None
    property_mappings: list[UUID] | None = None
    client_type: ClientTypeEnum | None = None
    grant_types: list[GrantTypesEnum] | None = None
    client_id: str | None = None
    client_secret: str | None = None
    redirect_uris: list[RedirectURIRequest] = []
    sub_mode: SubModeEnum | None = None
    issuer_mode: IssuerModeEnum | None = None


class OAuth2Provider(OAuth2ProviderRequest):
    pk: int
    client_id: str | None = None
    client_secret: str | None = None
    assigned_application_slug: str | None = None
    assigned_application_name: str | None = None
