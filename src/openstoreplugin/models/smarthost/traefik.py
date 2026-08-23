from pydantic import BaseModel, EmailStr, Field
from typing import Literal

# =============
# API CONFIG
# =============


class ApiConfig(BaseModel):
    dashboard: bool = True
    debug: bool = False
    insecure: bool = False


# =============
# LOG CONFIG
# =============


class LogConfig(BaseModel):
    level: str = "INFO"


# =============
# ACCESS LOGS CONFIG
# =============


class AccessLogConfig(BaseModel):
    filePath: str


# =============
# ENTRYPOINTS
# =============


class RedirectionConfig(BaseModel):
    to: str
    scheme: Literal["http", "https"]
    permanent: bool = True


class EntryPointRedirections(BaseModel):
    entryPoint: RedirectionConfig


class HttpConfig(BaseModel):
    redirections: EntryPointRedirections | None = None


class TlsConfig(BaseModel):
    certResolver: str | None = None


class HttpWithTls(BaseModel):
    tls: TlsConfig | None = None


class EntryPointConfig(BaseModel):
    address: str
    http: HttpConfig | HttpWithTls | None = None


class EntryPointsConfigs(BaseModel):
    traefik: EntryPointConfig
    web: EntryPointConfig
    websecure: EntryPointConfig


# =============
# PROVIDERS
# =============


class DockerProviderConfig(BaseModel):
    exposedByDefault: bool = False
    watch: bool = True


class ProvidersConfig(BaseModel):
    docker: DockerProviderConfig


# =============
# CERTIFICATES
# =============


class DnsChallengeConfig(BaseModel):
    provider: str = Field(description="Provider name.")


class AcmeConfig(BaseModel):
    email: EmailStr = Field(description="Email of the owner of the base domain used to generate certificates.")
    storage: str = Field(description="Path of the file where the certificates will be stored.")
    keyType: str = Field(description="Key type used to generate certificates.")
    dnsChallenge: DnsChallengeConfig


class CertificateResolverConfig(BaseModel):
    acme: AcmeConfig


class CertificatesResolversConfig(BaseModel):
    myresolver: CertificateResolverConfig


# =============
# TLS CONFIG
# =============


class TlsOptionsDefault(BaseModel):
    minVersion: str = Field(description="Min version of TLS supported.")
    cipherSuites: list[str] = Field(description="List of cipher suites supported.")


class TlsOptionsConfig(BaseModel):
    default: TlsOptionsDefault


class TlsConfig(BaseModel):
    options: TlsOptionsConfig


# =============
# TRAEFIK CONFIG
# =============


class TraefikConfig(BaseModel):
    api: ApiConfig = Field(description="Traefik api config")
    log: LogConfig = Field(description="Traefik logging config")
    accessLog: AccessLogConfig = Field(description="Traefik access logs config")
    entryPoints: dict[str, EntryPointConfig] = Field(description="Traefik access logs config")
    providers: ProvidersConfig = Field(description="Traefik providers config")
    certificatesResolvers: CertificatesResolversConfig = Field(description="Traefik access logs config")
    tls: TlsConfig = Field(description="Traefik access logs config")
