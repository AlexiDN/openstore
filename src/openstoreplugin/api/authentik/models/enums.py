from enum import StrEnum


class ClientTypeEnum(StrEnum):
    CONFIDENTIAL = "confidential"
    PUBLIC = "public"


class GrantTypesEnum(StrEnum):
    AUTHORIZATION_CODE = "authorization_code"
    IMPLICIT = "implicit"
    HYBRID = "hybrid"
    REFRESH_TOKEN = "refresh_token"  # noqa: S105
    CLIENT_CREDENTIALS = "client_credentials"
    PASSWORD = "password"  # noqa: S105
    DEVICE_CODE = "urn:ietf:params:oauth:grant-type:device_code"


class SubModeEnum(StrEnum):
    HASHED_USER_ID = "hashed_user_id"
    USER_ID = "user_id"
    USER_UUID = "user_uuid"
    USER_USERNAME = "user_username"
    USER_EMAIL = "user_email"
    USER_UPN = "user_upn"


class IssuerModeEnum(StrEnum):
    GLOBAL = "global"
    PER_PROVIDER = "per_provider"


class MatchingModeEnum(StrEnum):
    STRICT = "strict"
    REGEX = "regex"


class RedirectURITypeEnum(StrEnum):
    AUTHORIZATION = "authorization"
    LOGOUT = "logout"
