"""Unit tests for BaseConfig — the core interpolation engine.

These tests require no Docker daemon. They exercise the Jinja2-based
interpolation layer of openstoreplugin.
"""

from typing import Annotated

import pytest
from pydantic import BaseModel, Field, ValidationError

from openstoreplugin.errors import InterpolationError
from openstoreplugin.models.base_model import BaseConfig
from openstoreplugin.models.docker.container import DockerVolume


# ── helpers ────────────────────────────────────────────────────────────────

class FakeStore(BaseModel):
    DB_HOST: str = "mydb"
    DB_USER: str = "root"
    DB_PASSWORD: str = "secret"
    DB_NAME: str = "appdb"
    VOLUMES_ROOT_DIR: str = "/data/volumes"
    HOST_USER: str = "testuser"
    SERVER_BASE_DOMAIN: str = "test.com"
    SERVER_PUBLIC_IP: str = "1.2.3.4"
    SERVER_PRIVATE_IP: str = "10.0.0.1"
    SERVICES: dict = {}
    REMOTE_STORE_URL: str = "https://store.test"
    TRAEFIK_CONF: dict = {}
    TRAEFIK_IP: str = "127.0.0.1"


def _store(**overrides):
    """Build a minimal store config for testing."""
    return FakeStore(**overrides)


# ═══════════════════════════════════════════════════════════════════════════
# 1 — Import & instantiation
# ═══════════════════════════════════════════════════════════════════════════

def test_import_package():
    import openstoreplugin  # noqa: F401


def test_store_config_model_defaults():
    """OpenStoreConfigModel imports and its fields are properly required (descriptions != defaults)."""
    import openstoreplugin.models.store_config as _sc_mod
    field = _sc_mod.OpenStoreConfigModel.model_fields["SERVICES"]
    assert field.description is not None, "description should be set, not default"


# ═══════════════════════════════════════════════════════════════════════════
# 2 — Basic interpolation
# ═══════════════════════════════════════════════════════════════════════════

def test_basic_interpolation():
    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"SERVICE_NAME": "myapp"})
        name: str = "{{ config.SERVICE_NAME }}"

    c = Cfg()
    c.set_store_config(_store())
    assert c.name == "myapp"


def test_mixed_interpolation():
    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"SERVICE_NAME": "myapp"})
        string: str = "/data/{{ config.SERVICE_NAME }}/logs"

    c = Cfg()
    c.set_store_config(_store())
    assert c.string == "/data/myapp/logs"


# ═══════════════════════════════════════════════════════════════════════════
# 3 — Nested access (config.X.Y.Z)
# ═══════════════════════════════════════════════════════════════════════════

def test_nested_config_access():
    class Cfg(BaseConfig):
        addr: str = "{{ config.SERVICES.traefik.entryPoints.websecure.address }}"

    store = _store(
        SERVICES={"traefik": {"entryPoints": {"websecure": {"address": ":443"}}}}
    )
    c = Cfg()
    c.set_store_config(store)
    assert c.addr == ":443"


# ═══════════════════════════════════════════════════════════════════════════
# 4 — Chaining (A -> B -> value)
# ═══════════════════════════════════════════════════════════════════════════

def test_chained_model_variables():
    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"A": "{{ config.B }}", "B": "{{ config.DB_HOST }}"})
        result: str = "{{ config.A }}"

    c = Cfg()
    c.set_store_config(_store(DB_HOST="mydb"))
    assert c.result == "mydb"


# ═══════════════════════════════════════════════════════════════════════════
# 5 — Inheritance: parent variable visible inside a nested submodel
# ═══════════════════════════════════════════════════════════════════════════

def test_inherited_variables():
    class Inner(BaseConfig):
        model_variables: dict = Field(default_factory=dict)
        path: str = "{{ config.APP_ROOT_DIR }}"

    class Outer(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"APP_ROOT_DIR": "{{ config.VOLUMES_ROOT_DIR }}/app"})
        inner: Inner

    c = Outer(inner=Inner())
    c.set_store_config(_store(VOLUMES_ROOT_DIR="/vols"))
    assert c.inner.path == "/vols/app"


# ═══════════════════════════════════════════════════════════════════════════
# 6 — Strict: missing key raises InterpolationError
# ═══════════════════════════════════════════════════════════════════════════

def test_missing_key_raises():
    class Cfg(BaseConfig):
        name: str = "{{ config.MISSING_KEY }}"

    c = Cfg()
    c.set_store_config(_store())
    with pytest.raises(InterpolationError):
        _ = c.name  # lazy — first attribute access after set_store_config


def test_conditional_missing_key_ok():
    """{% if config.MISSING is defined %} does not raise on missing key."""
    class Cfg(BaseConfig):
        value: str = "{% if config.OPTIONAL is defined %}present{% else %}absent{% endif %}"

    c = Cfg()
    c.set_store_config(_store())
    assert c.value == "absent"

def test_conditional_missing_key_present():
    class Cfg(BaseConfig):
        value: str = "{% if config.DB_HOST is defined %}{{ config.DB_HOST }}{% else %}none{% endif %}"

    c = Cfg()
    c.set_store_config(_store())
    assert c.value == "mydb"


# ═══════════════════════════════════════════════════════════════════════════
# 7 — Lenient at construction time (no store config)
# ═══════════════════════════════════════════════════════════════════════════

def test_no_store_passthrough():
    class Cfg(BaseConfig):
        name: str = "{{ config.SERVICE_NAME }}"

    c = Cfg()
    # without set_store_config — name should stay raw
    # (__getattribute__ skips interpolation when _config is not set)
    assert c.name == "{{ config.SERVICE_NAME }}"


# ═══════════════════════════════════════════════════════════════════════════
# 8 — engine=None on DockerVolume
# ═══════════════════════════════════════════════════════════════════════════

def test_volume_engine_none_content_raw():
    """engine=None (default): content stays raw, host_path is still resolved."""
    store = _store(DB_HOST="mydb")
    v = DockerVolume(
        host_path="{{ config.VOLUMES_ROOT_DIR }}/app.conf",
        container_path="/etc/app/app.conf",
        content="{{ config.DB_HOST }} {{ literal }}",
        engine=None,
    )
    v.set_store_config(store)
    assert v.content == "{{ config.DB_HOST }} {{ literal }}", "content should stay raw"
    expected_host = store.VOLUMES_ROOT_DIR + "/app.conf"
    assert v.host_path == expected_host, "host_path should be resolved"


def test_volume_engine_jinja_content_rendered():
    store = _store(DB_HOST="mydb")
    v = DockerVolume(
        host_path="{{ config.VOLUMES_ROOT_DIR }}/app.conf",
        container_path="/etc/app/app.conf",
        content="host={{ config.DB_HOST }}",
        engine="jinja",
    )
    v.set_store_config(store)
    assert v.content == "host=mydb"


# ═══════════════════════════════════════════════════════════════════════════
# 9 — get_config_key (dotted) / get_model_variable (raw)
# ═══════════════════════════════════════════════════════════════════════════

def test_get_config_key_dotted():
    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=dict)

    store = _store(
        SERVICES={"traefik": {"entryPoints": {"web": {"address": ":80"}}}}
    )
    c = Cfg()
    c.set_store_config(store)
    assert c.get_config_key("SERVICES.traefik.entryPoints") == {"web": {"address": ":80"}}
    assert c.get_config_key("DB_HOST") == "mydb"


def test_get_config_key_missing():
    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=dict)

    c = Cfg()
    c.set_store_config(_store())
    with pytest.raises(KeyError):
        c.get_config_key("WHATEVER")


def test_get_model_variable_raw():
    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"X": "{{ config.DB_HOST }}"})

    c = Cfg()
    c.set_store_config(_store())
    assert c.get_model_variable("X") == "{{ config.DB_HOST }}"
    assert c.get_model_variable("X") != "mydb"
    with pytest.raises(KeyError):
        c.get_model_variable("NOT_THERE")


# ═══════════════════════════════════════════════════════════════════════════
# 10 — model_dump (interpolated vs raw)
# ═══════════════════════════════════════════════════════════════════════════

def test_model_dump_interpolated():
    class Inner(BaseConfig):
        x: str = "{{ config.DB_HOST }}"

    class Outer(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"DATA": "{{ config.DB_HOST }}/data"})
        inner: Inner
        flat: str = "{{ config.DATA }}"

    c = Outer(inner=Inner())
    c.set_store_config(_store())
    dump = c.model_dump(interpolate=True)
    assert dump["inner"]["x"] == "mydb"
    assert dump["flat"] == "mydb/data"
    # model_variables stays raw
    assert dump["model_variables"]["DATA"] == "{{ config.DB_HOST }}/data"


def test_model_dump_raw():
    class Inner(BaseConfig):
        x: str = "{{ config.DB_HOST }}"

    class Outer(BaseConfig):
        model_variables: dict = Field(default_factory=dict)
        inner: Inner
        flat: str = "{{ config.DB_HOST }}"

    c = Outer(inner=Inner())
    c.set_store_config(_store())
    dump = c.model_dump(interpolate=False)
    assert dump["inner"]["x"] == "{{ config.DB_HOST }}"
    assert dump["flat"] == "{{ config.DB_HOST }}"


# ═══════════════════════════════════════════════════════════════════════════
# 11 — change_interpolation(False)
# ═══════════════════════════════════════════════════════════════════════════

def test_change_interpolation():
    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"SERVICE_NAME": "myapp"})
        name: str = "{{ config.SERVICE_NAME }}"

    c = Cfg()
    c.set_store_config(_store())
    assert c.name == "myapp"          # resolved
    c.change_interpolation(False)
    assert c.name == "{{ config.SERVICE_NAME }}"  # raw
    c.change_interpolation(True)
    assert c.name == "myapp"          # resolved again


# ═══════════════════════════════════════════════════════════════════════════
# 12 — Sandbox: dunder blocked, filter allowed
# ═══════════════════════════════════════════════════════════════════════════

def test_sandbox_blocks_dunder():
    class Cfg(BaseConfig):
        content: str = "{{ config.DB_HOST.__class__ }}"

    c = Cfg()
    c.set_store_config(_store())
    with pytest.raises(InterpolationError):
        _ = c.content


def test_sandbox_allows_filter():
    class Cfg(BaseConfig):
        value: str = "{{ config.DB_HOST | upper }}"

    c = Cfg()
    c.set_store_config(_store(DB_HOST="mydb"))
    assert c.value == "MYDB"


# ═══════════════════════════════════════════════════════════════════════════
# 13 — {% raw %} escape host inside the template
# ═══════════════════════════════════════════════════════════════════════════

def test_raw_escape():
    class Cfg(BaseConfig):
        content: str = "{% raw %}{{ pas_interprete }}{% endraw %} {{ config.DB_HOST }}"

    c = Cfg()
    c.set_store_config(_store(DB_HOST="mydb"))
    assert c.content == "{{ pas_interprete }} mydb"


# ═══════════════════════════════════════════════════════════════════════════
# 14 — Constrained fields referencing a not-yet-set declared_variables key
# ═══════════════════════════════════════════════════════════════════════════
#
# A field constrained by a pydantic constraint (pattern, etc.) can only defer
# validation past construction if it has a default: there is no fake value
# that both looks like a valid str AND satisfies an arbitrary pattern, so a
# required constrained field referencing an unset variable still raises
# immediately (see test_constrained_field_without_default_still_raises).

def test_constrained_field_with_declared_variable_defers():
    """A constrained field (with a default) referencing a declared-but-unset
    variable is accepted as a raw template at construction, and resolves once
    the variable is filled in via set_variable()."""
    class SlugConfig(BaseConfig):
        declared_variables: list = Field(default_factory=lambda: ["SERVICE_NAME"])
        slug: Annotated[str, Field(pattern=r"^[-a-zA-Z0-9_]+$")] = None

    c = SlugConfig(slug="{{ config.SERVICE_NAME | lower }}")
    # raw template is preserved for later rendering...
    assert c.model_dump(interpolate=False)["slug"] == "{{ config.SERVICE_NAME | lower }}"
    c.set_store_config(_store())
    # ...construction succeeds, but reading it before the variable exists still raises
    with pytest.raises(InterpolationError):
        _ = c.slug

    c.set_variable("SERVICE_NAME", "MyApp")
    assert c.slug == "myapp"


def test_constrained_field_with_undeclared_key_raises():
    """A constrained field referencing a key that is neither provided nor
    declared is a typo, not a deferred variable: it must raise immediately."""
    class SlugConfig(BaseConfig):
        slug: Annotated[str, Field(pattern=r"^[-a-zA-Z0-9_]+$")] = None

    with pytest.raises(ValidationError):
        SlugConfig(slug="{{ config.SERVICE_NAME | lower }}")


def test_constrained_field_without_default_still_raises():
    """A required constrained field has no valid fallback while its template
    is unresolved — it must declare a default to be deferrable."""
    class SlugConfig(BaseConfig):
        declared_variables: list = Field(default_factory=lambda: ["SERVICE_NAME"])
        slug: Annotated[str, Field(pattern=r"^[-a-zA-Z0-9_]+$")]  # no default

    with pytest.raises(ValidationError):
        SlugConfig(slug="{{ config.SERVICE_NAME | lower }}")


def test_set_variable_raises_when_resolved_value_is_invalid():
    """set_variable() re-validates every field depending on the variable it
    just filled in: an invalid resolved value must raise right there, not
    silently produce a broken model."""
    class SlugConfig(BaseConfig):
        declared_variables: list = Field(default_factory=lambda: ["SERVICE_NAME"])
        slug: Annotated[str, Field(pattern=r"^[-a-zA-Z0-9_]+$")] = None

    c = SlugConfig(slug="{{ config.SERVICE_NAME }}")
    with pytest.raises(ValidationError):
        c.set_variable("SERVICE_NAME", "not a valid slug!")


def test_round_trip_preserves_raw_templates():
    """model_dump(interpolate=False) -> model_validate must keep templates raw
    (the DB round-trip used by ApplicationConfigurationLibConnector). A field's
    template is never resolved at construction time — even when the variable
    it references is already provided — resolution only happens lazily on
    read, so the field must still be declared to survive construction."""
    class SlugConfig(BaseConfig):
        declared_variables: list = Field(default_factory=lambda: ["SERVICE_NAME"])
        model_variables: dict = Field(default_factory=lambda: {"SERVICE_NAME": "MyApp"})
        slug: Annotated[str, Field(pattern=r"^[-a-zA-Z0-9_]+$")] = None

    c = SlugConfig(slug="{{ config.SERVICE_NAME | lower}}")
    raw = c.model_dump(interpolate=False)
    reloaded = SlugConfig.model_validate(raw)
    assert reloaded.model_dump(interpolate=False) == raw


# ═══════════════════════════════════════════════════════════════════════════
# 15 — model_variables holding a typed pydantic object, not just strings
# ═══════════════════════════════════════════════════════════════════════════

def test_model_variable_object_field_access():
    """A model_variable can be a pydantic BaseModel instance (e.g. an API
    response); templates read its fields as '{{ config.KEY.field }}'."""
    class Provider(BaseModel):
        client_id: str
        client_secret: str

    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=dict)
        issuer: str = "{{ config.PROVIDER.client_id }}"

    c = Cfg()
    c.set_store_config(_store())
    c.set_variable("PROVIDER", Provider(client_id="abc123", client_secret="s3cr3t"))
    assert c.issuer == "abc123"


def test_model_variable_object_blocks_method_calls():
    """The sandbox still blocks dunder access on an object stored as a
    model_variable, same as for any other sandboxed value. set_variable()
    re-validates fields depending on the key it just set, so this is caught
    right there instead of at the next read."""
    class Provider(BaseModel):
        client_id: str

    class Cfg(BaseConfig):
        model_variables: dict = Field(default_factory=dict)
        leak: str = "{{ config.PROVIDER.__class__ }}"

    c = Cfg()
    c.set_store_config(_store())
    with pytest.raises(InterpolationError):
        c.set_variable("PROVIDER", Provider(client_id="abc123"))


def test_local_child_variable_renders():
    """A child with its own model_variables resolves them in model_dump
    (regression: _render_value used to ignore the child's resolved _config)."""
    class LocalChild(BaseConfig):
        model_variables: dict = Field(default_factory=lambda: {"CONTAINER_NAME": "{{ config.DB_HOST }}"})
        container_name: str = "{{ config.CONTAINER_NAME }}"

    c = LocalChild()
    c.set_store_config(_store(DB_HOST="mydb"))
    dump = c.model_dump(interpolate=True)
    assert dump["container_name"] == "mydb"


def test_deferred_store_key_resolves_after_set_store_config():
    """A template referencing a store-only key constructs fine and resolves
    once the store config is attached."""
    class Cfg(BaseConfig):
        path: str = "{{ config.VOLUMES_ROOT_DIR }}/app"

    c = Cfg(path="{{ config.VOLUMES_ROOT_DIR }}/app")
    assert c.model_dump(interpolate=False)["path"] == "{{ config.VOLUMES_ROOT_DIR }}/app"
    c.set_store_config(_store(VOLUMES_ROOT_DIR="/vols"))
    assert c.path == "/vols/app"


# ── extra ─────────────────────────────────────────────────────────────────

def test_plain_model_works_with_set_store_config():
    """A plain model (not BaseConfig) remains usable when it is a field of BaseConfig."""
    class Inner(BaseModel):
        x: str = "plain"

    class Outer(BaseConfig):
        inner: Inner
        outer_x: str = "{{ config.DB_HOST }}"

    c = Outer(inner=Inner())
    c.set_store_config(_store())
    assert c.inner.x == "plain"
    assert c.outer_x == "mydb"


def test_volume_validation_on_engine():
    """DockerVolume host_path must look like a file path when content is set."""
    v = DockerVolume(
        host_path="{{ config.VOLUMES_ROOT_DIR }}/app.conf",
        container_path="/app.conf",
        content="data",
    )
    v.set_store_config(_store())
    assert v.content == "data"


def test_interchangeable_volumes_conf():
    """Volume without content but with an engine is not forbidden."""
    v = DockerVolume(
        host_path="{{ config.VOLUMES_ROOT_DIR }}/dir",
        container_path="/data",
        engine="jinja",
    )
    v.set_store_config(_store())
    assert v.host_path.startswith("/data/volumes")