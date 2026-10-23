"""Jinja2 rendering engine for BaseConfig.

Sandboxed on purpose: configs come from the remote store and are not trusted.
Nested access (``{{ config.A.B.C }}``) and filters (``{{ config.X | upper }}``)
work; attribute access to private/dunder members and method calls are blocked.
"""

import functools
from typing import Any

from pydantic import BaseModel

from jinja2 import StrictUndefined, Template, nodes
from jinja2.exceptions import TemplateError
from jinja2.sandbox import SandboxedEnvironment

from openstoreplugin.errors import InterpolationError

_MAX_RESOLVE_ITERATIONS = 10

# Key under which the secrets live in a config dict. Templates read them as
# ``{{ secrets.KEY }}`` rather than ``{{ config.KEY }}``, so a secret stays visible as one.
SECRETS_NAMESPACE = "secrets"


class _ModelAttrSandbox(SandboxedEnvironment):
    """Sandbox that also allows read-only attribute access on pydantic models.

    Lets a model_variable be a typed pydantic object (e.g. the response of an
    Authentik provider creation) and be read in templates as
    ``{{ config.PROVIDER.client_id }}``, while still blocking dunder/private
    access and method calls like the base sandbox does for everything else.
    """

    def is_safe_attribute(self, obj: Any, attr: str, value: Any) -> bool:
        if isinstance(obj, BaseModel) and attr in obj.__class__.model_fields:
            return True
        return super().is_safe_attribute(obj, attr, value)


_JINJA_ENV = _ModelAttrSandbox(undefined=StrictUndefined)


# =============
# Cache
# =============


@functools.lru_cache(maxsize=256)
def _compile_template(source: str) -> Template:
    """Compile a Jinja2 template string into a reusable ``Template`` object."""
    return _JINJA_ENV.from_string(source)


# =============
# Detection
# =============


def has_jinja(value: str) -> bool:
    """Fast-path check: does the string contain a jinja expression?"""
    return "{{" in value or "{%" in value or "{#" in value


def template_config_keys(source: str) -> set[str]:
    """Return the top-level ``config.KEY`` names referenced by a template.

    Used to tell apart a field that references a declared-but-not-yet-set
    variable (accepted, stays a raw template) from one referencing an
    unknown key (a typo, should raise).
    """
    if not has_jinja(source):
        return set()
    ast = _JINJA_ENV.parse(source)
    return {
        node.attr
        for node in ast.find_all(nodes.Getattr)
        if isinstance(node.node, nodes.Name) and node.node.name == "config"
    }


# =============
# Rendering
# =============


def render(source: str, config: dict[str, Any], strict: bool = True) -> str:
    """Render a single string with the Jinja2 engine.

    Parameters
    ----------
    source:
        The template string (e.g. ``/data/{{ config.SERVICE_NAME }}/logs``).
    config:
        Flat or nested dict used as the ``config`` variable in the template.
    strict:
        When ``True`` (default), raise :class:`InterpolationError` on missing
        keys / syntax errors.  When ``False``, return *source* unchanged —
        used during construction before the store config is attached.

    """
    if not has_jinja(source):
        return source
    template = _compile_template(source)
    try:
        return template.render(config=config, secrets=config.get(SECRETS_NAMESPACE, {}))
    except TemplateError as err:
        if not strict:
            return source
        raise InterpolationError(source, err, config) from err


def interpolate_value(value: Any, config: dict[str, Any], strict: bool = True) -> Any:
    """Recursively render every string in a mixed value with the Jinja2 engine.

    Nested pydantic models are left untouched: they render their own fields
    lazily when accessed.
    """
    if isinstance(value, str):
        return render(value, config, strict)
    if isinstance(value, dict):
        return {key: interpolate_value(val, config, strict) for key, val in value.items()}
    if isinstance(value, list):
        return [interpolate_value(val, config, strict) for val in value]
    if isinstance(value, tuple):
        return tuple(interpolate_value(val, config, strict) for val in value)
    return value


def resolve_fixed_point(config: dict[str, Any], strict: bool = False) -> dict[str, Any]:
    """Resolve chained model variables (``A = {{ config.B }}``, ``B = {{ config.X }}``)
    to a fixed point.

    A cycle (``A → B → A``) converges untouched without looping forever.
    """
    resolved = dict(config)
    for _ in range(_MAX_RESOLVE_ITERATIONS):
        changed = False
        for key, value in resolved.items():
            new_value = interpolate_value(value, resolved, strict)
            if new_value != value:
                resolved[key] = new_value
                changed = True
        if not changed:
            break
    return resolved


# =============
# model_dump helpers
# =============


def render_dump(data: dict[str, Any], model: object, config: dict[str, Any]) -> dict[str, Any]:
    """Render in place the strings of a dumped dict guided by the model structure
    (so per-field ``NO_INTERPOLATE_FIELDS`` / ``engine`` rules are respected).

    Parameters
    ----------
    data:
        The output of pydantic's ``model_dump()`` — a plain nested dict.
    model:
        The pydantic model instance that produced *data*.  Used to read
        per-field metadata (``engine``, ``NO_INTERPOLATE_FIELDS``).
    config:
        The resolved config dict to render against.

    """
    no_interpolate = getattr(model.__class__, "NO_INTERPOLATE_FIELDS", set())
    engine = model.__dict__.get("engine")
    for name, dumped in data.items():
        if name == "model_variables" or (name in no_interpolate and engine == "none"):
            continue
        raw = model.__dict__.get(name)
        data[name] = _render_value(dumped, raw, config)
    return data


def _render_value(dumped: Any, raw: Any, config: dict[str, Any]) -> Any:
    """Render a value from a dumped dict, using *raw* (the model's stored value)
    to know whether it corresponds to a nested model.
    """
    if isinstance(dumped, dict):
        if isinstance(raw, BaseModel):
            # Use the child model's own resolved config so its local
            # model_variables are visible when rendering its fields.
            child_config = config
            # _config is a pydantic private attribute, stored in
            # __pydantic_private__, not a plain instance attribute. Reading it
            # is the only way to get a BaseConfig child's resolved variables
            # without exposing them on the public API.
            private = getattr(raw, "__pydantic_private__", None)
            child_cfg = private.get("_config") if private else None
            if child_cfg is not None:
                child_config = child_cfg
            return render_dump(dumped, raw, child_config)
        raw_dict = raw if isinstance(raw, dict) else {}
        return {
            render(key, config, strict=True) if isinstance(key, str) else key: _render_value(
                val, raw_dict.get(key), config
            )
            for key, val in dumped.items()
        }
    if isinstance(dumped, list):
        items = raw if isinstance(raw, (list, tuple)) else dumped
        return [_render_value(item, items[i] if i < len(items) else item, config) for i, item in enumerate(dumped)]
    if isinstance(dumped, str):
        return render(dumped, config, strict=True)
    return dumped
