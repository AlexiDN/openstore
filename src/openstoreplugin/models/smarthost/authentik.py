from typing import Self

from pydantic import BaseModel, model_validator, Field

from openstoreplugin.api.authentik.models import ApplicationRequest, OAuth2ProviderRequest
from openstoreplugin.models.base_model import BaseConfig
from uuid import UUID


class DefaultProviderFlows(BaseModel):
    default_provider_authorization_explicit_consent: UUID = Field(
        description="Default authorization flow with explicit consent.",
        alias="default-provider-authorization-explicit-consent",
    )
    default_provider_authorization_implicit_consent: UUID = Field(
        description="Default authorization flow with implicit consent.",
        alias="default-provider-authorization-implicit-consent",
    )
    default_provider_invalidation_flow: UUID = Field(
        description="Default invalidation flow.",
        alias="default-provider-invalidation-flow",
    )


class ApplicationConfig(BaseConfig, ApplicationRequest):
    name: str | None = Field(None, description="Application's display Name.")
    slug: str | None = Field(None, description="Internal application name, used in URLs.")


class OAuth2ProviderConfig(BaseConfig, OAuth2ProviderRequest):
    name: str | None = Field(None, description="Provider's display Name.")
    authorization_flow: UUID | None = Field(None, description="Flow used when authorizing this provider.")
    invalidation_flow: UUID | None = Field(None, description="Flow used ending the session from a provider.")
    scope_mapping_names: list[str] | None = Field(
        None,
        description="Names of Authentik scope mappings (managed defaults or custom, e.g. 'groups') to "
        "resolve into property_mappings if property_mappings is not already set. Defaults to "
        "['openid', 'email', 'profile'] when neither is given.",
    )
    admin_group: str | None = Field(
        None,
        description="Name of an Authentik group whose members should get an 'is_admin' claim on their "
        "token. Generic mechanism for any app that reads an 'is_admin' OIDC claim (e.g. Nextcloud's "
        "oidc_login is_admin attribute). A dedicated scope mapping named '<name>-is-admin-mapping' is "
        "created (or reused) and added to property_mappings.",
    )


class AuthentikApplicationConfig(BaseConfig):
    application: ApplicationConfig
    provider: OAuth2ProviderConfig | None = None

    @model_validator(mode="after")
    def validate_model(self) -> Self:
        """Validate that application provider field is defined if not provider is given"""
        if self.provider is None and self.application.provider is None:
            raise ValueError("If provider is not given you need to define application.provider")
        return self
