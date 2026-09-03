from pydantic import BaseModel, Field


class AuthentikConfiguration(BaseModel):
    """Connection details for an Authentik instance."""

    host: str = Field(description="Base URL of the Authentik instance (example: https://auth.test.com)")
    access_token: str | None = Field(None, description="API token used to authenticate against Authentik")
