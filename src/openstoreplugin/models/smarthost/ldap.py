from pydantic import Field
from .docker import DockerService


class LdapConfig(DockerService):
    tls: bool = Field(False, description="Either the ldap support TLS connection or not")
    base: str = Field(description="Ldap base dn")
    user_base: str = Field(None, description="Users base dn")
    groups_base: str = Field(None, description="Groups base dn")
    service_account_dn: str = Field(description="Dn of the service account")
    service_account_password: str = Field(description="Password of the service account")
    group_filter: str = Field(
        "(&(|(objectclass=groupOfNames)(objectclass=posixGroup)))",
        description="Suggested filter for groups.",
    )
    user_filter: str = Field("(|(objectclass=person))", description="Suggested filter for users.")
    group_object_class: str = Field(
        "groupOfNames;posixGroup",
        description="Groups object class. If multiple they must be separated by ';'.",
    )
    user_object_class: str = Field(
        "person",
        description="Users object class. If multiple they must be separated by ';'.",
    )
    group_member_association_attr: str = Field("member", description="Attribute from member to match a group.")
