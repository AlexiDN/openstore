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

# ── secrets namespace ─────────────────────────────────────────────────────

def test_secret_renders_from_secrets_namespace():
    """A secret is read as {{ secrets.KEY }}, not {{ config.KEY }}."""
    class Cfg(BaseConfig):
        secrets: dict = Field(default_factory=lambda: {"DB_PASS": "hunter2"})
        env: str = "MARIADB_PASSWORD={{ secrets.DB_PASS }}"

    c = Cfg()
    c.set_store_config(_store())
    assert c.model_dump(interpolate=True)["env"] == "MARIADB_PASSWORD=hunter2"


def test_raw_dump_keeps_secret_templates_and_values():
    """interpolate=False keeps the template as written and the secret values stored."""
    class Cfg(BaseConfig):
        secrets: dict = Field(default_factory=lambda: {"DB_PASS": "hunter2"})
        env: str = "MARIADB_PASSWORD={{ secrets.DB_PASS }}"

    dump = Cfg().model_dump(interpolate=False)
    assert dump["env"] == "MARIADB_PASSWORD={{ secrets.DB_PASS }}"
    assert dump["secrets"] == {"DB_PASS": "hunter2"}


def test_child_secret_overrides_store_secret():
    """Priority matches model_variables: own secrets > parent > store."""
    class Child(BaseConfig):
        secrets: dict = Field(default_factory=lambda: {"DB_PASS": "child"})
        value: str = "{{ secrets.DB_PASS }}"

    class Parent(BaseConfig):
        secrets: dict = Field(default_factory=lambda: {"DB_PASS": "parent"})
        child: Child = Field(default_factory=Child)

    p = Parent()
    p.set_store_config(_store())
    assert p.child.model_dump(interpolate=True)["value"] == "child"


def test_store_secret_reaches_child_without_own_secret():
    class Cfg(BaseConfig):
        value: str = "{{ secrets.STORE_KEY }}"

    class StoreWithSecret(FakeStore):
        secrets: dict = Field(default_factory=lambda: {"STORE_KEY": "s3"})

    c = Cfg()
    c.set_store_config(StoreWithSecret())
    assert c.model_dump(interpolate=True)["value"] == "s3"


def test_unknown_secret_raises_in_strict_mode():
    class Cfg(BaseConfig):
        value: str = "{{ secrets.MISSING }}"

    c = Cfg()
    with pytest.raises(InterpolationError):
        c.set_store_config(_store())
        c.model_dump(interpolate=True)


# ── propagation through nested models ─────────────────────────────────────

class _Leaf(BaseConfig):
    v: str = "{{ config.X }}"
    s: str = "{{ secrets.S }}"


class _Mid(BaseConfig):
    leaf: _Leaf = Field(default_factory=_Leaf)
    leaves: list[_Leaf] = Field(default_factory=list)
    by_name: dict[str, _Leaf] = Field(default_factory=dict)


class _Root(BaseConfig):
    mid: _Mid = Field(default_factory=_Mid)


def _vals(leaf):
    return leaf.v, leaf.s


@pytest.mark.parametrize("level", ["own", "parent", "store"])
def test_priority_own_parent_store_three_levels(level):
    """Own > parent > store, for variables and secrets, seen from a grandchild."""
    class StoreSecrets(FakeStore):
        X: str = "store"
        secrets: dict = Field(default_factory=lambda: {"S": "store"})

    leaf_kw, mid_kw, root_kw = {}, {}, {}
    if level == "own":
        leaf_kw = {"model_variables": {"X": "own"}, "secrets": {"S": "own"}}
    if level in ("own", "parent"):
        mid_kw = {"model_variables": {"X": "parent"}, "secrets": {"S": "parent"}}
        root_kw = {"model_variables": {"X": "root"}, "secrets": {"S": "root"}}
    leaf = _Leaf(**leaf_kw)
    root = _Root(mid=_Mid(leaf=leaf, **mid_kw), **root_kw)
    root.set_store_config(StoreSecrets())
    expected = {"own": "own", "parent": "parent", "store": "store"}[level]
    assert _vals(leaf) == (expected, expected)


def test_root_value_reaches_grandchild_when_mid_is_silent():
    leaf = _Leaf()
    root = _Root(mid=_Mid(leaf=leaf), model_variables={"X": "root"}, secrets={"S": "rs"})
    assert _vals(leaf) == ("root", "rs")


def test_propagation_inside_lists_and_dicts():
    a, b, c = _Leaf(), _Leaf(), _Leaf(model_variables={"X": "own"})
    mid = _Mid(leaves=[a, c], by_name={"b": b}, model_variables={"X": "mid"}, secrets={"S": "ms"})
    assert _vals(a) == ("mid", "ms")
    assert _vals(b) == ("mid", "ms")
    assert _vals(c) == ("own", "ms")
    assert mid.model_dump()["by_name"]["b"]["v"] == "mid"


def test_sibling_isolation():
    """A variable/secret set on one child reaches neither its sibling nor the parent."""
    left = _Leaf(model_variables={"X": "left"}, secrets={"S": "left"})
    right = _Leaf(model_variables={"X": "right"}, secrets={"S": "right"})
    parent = _Mid(leaf=left, leaves=[right], model_variables={"X": "p"}, secrets={"S": "p"})
    assert _vals(left) == ("left", "left")
    assert _vals(right) == ("right", "right")
    assert parent._config["X"] == "p"
    assert parent._config["secrets"] == {"S": "p"}


def test_set_variable_on_sibling_does_not_leak():
    class Cfg(BaseConfig):
        a: _Leaf = Field(default_factory=lambda: _Leaf(declared_variables=["X"], secrets={"S": "x"}))
        b: _Leaf = Field(default_factory=lambda: _Leaf(declared_variables=["X"], secrets={"S": "x"}))

    c = Cfg()
    c.a.set_variable("X", "only-a")
    assert c.a.v == "only-a"
    assert "X" not in c._config
    assert "X" not in c.b._config


def test_set_variable_on_parent_repropagates_and_revalidates():
    class Port(BaseConfig):
        port: int | None = None
        label: str = "{{ config.PORT }}"

    class Cfg(BaseConfig):
        child: Port = Field(default_factory=lambda: Port(declared_variables=["PORT"]))

    c = Cfg(declared_variables=["PORT"])
    c.set_variable("PORT", "8080")
    assert c.child.label == "8080"

    class Deferred(BaseConfig):
        n: int = 1

    class Strict(BaseConfig):
        child: Deferred = Field(default_factory=Deferred)

    # a deferred int field on a grandchild: bad resolved value must raise from the parent
    child = Deferred.model_validate({"n": "{{ config.N }}", "declared_variables": ["N"]})
    parent = Strict(child=child)
    with pytest.raises(ValidationError):
        parent.set_variable("N", "not-an-int")
    parent2 = Strict(child=Deferred.model_validate({"n": "{{ config.N }}", "declared_variables": ["N"]}))
    parent2.set_variable("N", "5")
    assert parent2.child.n == "5" or parent2.child.n == 5


def test_unset_variable_removes_from_nested_config():
    leaf = _Leaf(declared_variables=["X"], secrets={"S": "s"})
    root = _Root(mid=_Mid(leaf=leaf), model_variables={"X": "1"})
    assert leaf.v == "1"
    root.unset_variable("X")
    assert "X" not in root._config
    assert "X" not in leaf._config
    with pytest.raises(InterpolationError):
        _ = leaf.v
    with pytest.raises(KeyError):
        root.unset_variable("X")


def test_secrets_and_variables_are_independent_namespaces():
    class Cfg(BaseConfig):
        a: str = "{{ config.K }}"
        b: str = "{{ secrets.K }}"

    c = Cfg(model_variables={"K": "var"}, secrets={"K": "sec"})
    assert (c.a, c.b) == ("var", "sec")
    # a secret alone does not satisfy {{ config.K }}
    only_secret = Cfg(secrets={"K": "sec"})
    with pytest.raises(InterpolationError):
        _ = only_secret.a
    assert only_secret.b == "sec"


def test_secret_not_in_config_lookups():
    c = _Leaf(secrets={"S": "hidden"}, model_variables={"X": "x"})
    assert "S" not in c._config
    with pytest.raises(KeyError):
        c.get_config_key("S")
    with pytest.raises(KeyError):
        c.get_model_variable("S")


def test_dump_raw_vs_interpolated_nested():
    root = _Root(mid=_Mid(leaf=_Leaf()), model_variables={"X": "vx"}, secrets={"S": "sx"})
    raw = root.model_dump(interpolate=False)
    assert raw["mid"]["leaf"]["v"] == "{{ config.X }}"
    assert raw["mid"]["leaf"]["s"] == "{{ secrets.S }}"
    done = root.model_dump(interpolate=True)
    assert done["mid"]["leaf"]["v"] == "vx"
    assert done["mid"]["leaf"]["s"] == "sx"


def test_secret_declared_on_nested_model_only():
    class Cfg(BaseConfig):
        leaf: _Leaf = Field(default_factory=lambda: _Leaf(secrets={"S": "nested"}, model_variables={"X": "x"}))
        own: str = "{{ secrets.S }}"

    c = Cfg()
    assert c.leaf.s == "nested"
    with pytest.raises(InterpolationError):
        c.set_store_config(_store())
        _ = c.own


def test_real_models_nested_secret_in_environment():
    from openstoreplugin.models.docker.container import DockerContainerOptions
    from openstoreplugin.models.smarthost.docker import DockerConfig

    opts = DockerContainerOptions(
        name="n", hostname="h", image="i", network="net",
        environment={"PASS": "{{ secrets.DB }}", "HOST": "{{ config.HOST }}"},
        secrets={"DB": "pw"},
    )
    cfg = DockerConfig(container_options=opts, model_variables={"HOST": "db"})
    assert cfg.container_options.environment == {"PASS": "pw", "HOST": "db"}
    dumped = cfg.model_dump()
    assert dumped["container_options"]["environment"] == {"PASS": "pw", "HOST": "db"}
    raw = cfg.model_dump(interpolate=False)
    assert raw["container_options"]["environment"]["PASS"] == "{{ secrets.DB }}"
    assert "secrets" not in cfg._config  # DockerConfig itself has none
    assert "pw" not in str(cfg.model_dump(interpolate=False)["model_variables"])


def test_application_configuration_nested_secret():
    from openstoreplugin.models.application_config import ApplicationConfiguration

    app = ApplicationConfiguration.model_validate({
        "version": "1",
        "authentik_config": {"application": {"name": "a", "slug": "a"}, "provider": {"name": "a"}},
        "docker_configs": [{"container_options": {
            "name": "n", "hostname": "h", "image": "i", "network": "net",
            "environment": ["P={{ secrets.DB }}"], "secrets": {"DB": "pw"},
        }}],
    })
    assert app.docker_configs[0].container_options.environment == ["P=pw"]
    assert "DB" not in app._config.get("secrets", {})


def test_to_docker_excludes_templating_fields():
    from openstoreplugin.models.docker.container import DockerContainerOptions

    opts = DockerContainerOptions(
        name="n", hostname="h", image="i", network="net", cpus=1,
        model_variables={"A": "b"}, declared_variables=["A"], secrets={"DB": "pw"},
        environment=["P={{ secrets.DB }}"],
    )
    out = opts.to_docker("1.43")
    assert "cpus" not in out
    assert "model_variables" not in out
    assert "declared_variables" not in out
    assert "secrets" not in out, "secrets would be passed to docker-py as a kwarg"


def test_secrets_key_is_reserved_in_model_variables():
    class Cfg(BaseConfig):
        a: str = "x"

    with pytest.raises(ValidationError, match="reserved"):
        Cfg(model_variables={"secrets": {"K": "evil"}})
    with pytest.raises(ValidationError, match="reserved"):
        Cfg(model_variables={"secrets": "x"}, secrets={"K": "real"})


def test_set_variable_rejects_secrets_key():
    class Cfg(BaseConfig):
        a: str = "x"

    cfg = Cfg()
    with pytest.raises(ValueError, match="reserved"):
        cfg.set_variable("secrets", {"K": "evil"})
    assert "secrets" not in cfg.model_variables


def test_secrets_key_is_reserved_in_a_nested_model():
    class Child(BaseConfig):
        a: str = "{{ secrets.K }}"

    class Root(BaseConfig):
        child: Child = Child()

    with pytest.raises(ValidationError, match="reserved"):
        Root(secrets={"K": "real"}, child={"model_variables": {"secrets": {"K": "evil"}}})
