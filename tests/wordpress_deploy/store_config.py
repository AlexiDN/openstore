from pathlib import Path

from openstoreplugin.models.smarthost.authentik_configuration import AuthentikConfiguration
from openstoreplugin.models.smarthost.services import SmarthostServices
from openstoreplugin.models.store_config import OpenStoreConfigModel


class OpenStoreMockConfig(OpenStoreConfigModel):
    REMOTE_STORE_URL: str = "https://store.example.com"
    HOST_USER: str = "testuser"
    SERVER_BASE_DOMAIN: str = "example.com"
    SERVER_PUBLIC_IP: str = "203.0.113.1"
    SERVER_PRIVATE_IP: str = "10.0.0.1"
    VOLUMES_ROOT_DIR: str = f"{Path(__file__).resolve().parent}/volumes"
    TRAEFIK_IP: str = "127.0.0.1"
    SERVICES: SmarthostServices = SmarthostServices(
        traefik={
            "api": {"dashboard": True},
            "log": {"level": "INFO"},
            "accessLog": {"filePath": "/var/log/traefik/access.log"},
            "entryPoints": {"web": {"address": ":80"}, "websecure": {"address": ":443"}},
            "providers": {"docker": {"exposedByDefault": False}},
            "certificatesResolvers": {
                "myresolver": {
                    "acme": {
                        "email": "admin@example.com",
                        "storage": "/letsencrypt/acme.json",
                        "keyType": "RSA4096",
                        "dnsChallenge": {"provider": "cloudflare"},
                    }
                }
            },
            "tls": {"options": {"default": {"minVersion": "VersionTLS12", "cipherSuites": ["TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384"]}}},
        },
        authentik=AuthentikConfiguration(host="https://auth.example.com"),
    )


STORE_CONFIG = OpenStoreMockConfig()