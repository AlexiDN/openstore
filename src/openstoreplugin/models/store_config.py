from pydantic import BaseModel, Field, computed_field

from openstoreplugin.models.smarthost.services import SmarthostServices


class OpenStoreConfigModel(BaseModel):
    # SMARTHOST
    REMOTE_STORE_URL: str = Field(description="The url of the remote store")
    SERVICES: SmarthostServices = Field(description="The services from Smarthost")
    # HOST
    HOST_USER: str = Field(description="The user used on the host")
    SERVER_BASE_DOMAIN: str = Field(description="The base domain of the server (example: test.com)")
    SERVER_PUBLIC_IP: str = Field(description="The public ip of the server")
    SERVER_PRIVATE_IP: str = Field(description="The private ip of the server")
    VOLUMES_ROOT_DIR: str = Field(description="The root directory for docker volumes on the host")
    TRAEFIK_IP: str = Field(description="IP address of the Traefik reverse proxy")

    @computed_field(description="Base URL of the Authentik instance (example: https://auth.test.com)")
    @property
    def AUTHENTIK_URL(self) -> str:  # noqa: N802
        """Returnt the authentik url"""
        return self.SERVICES.authentik.host
