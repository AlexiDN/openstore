from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator, model_validator

from openstoreplugin.jinja_renderer import (
    SECRETS_NAMESPACE,
    has_jinja,
    interpolate_value,
    render_dump,
    resolve_fixed_point,
    template_config_keys,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pydantic_core.core_schema import ValidatorFunctionWrapHandler


class BaseConfig(BaseModel):
    model_variables: dict[str, Any] = Field(
        default={},
        description="The variables shared accross the model and its submodels. "
        "This is accessible using '{{ config.key_to_access }}'. Values are usually "
        "strings but may also be a pydantic BaseModel instance (e.g. an API response), "
        "readable in templates as '{{ config.KEY.field }}'.",
    )
    declared_variables: list[str] = Field(
        default=[],
        description="Names of model_variables (own, inherited or store-level) that this "
        "model's fields may reference before they have a value (e.g. a secret filled in "
        "later by set_variable(), once an Authentik provider has been created). A field "
        "whose template only references declared-but-not-yet-set keys is accepted as a raw "
        "template at construction; referencing a key that is neither set nor declared raises.",
    )
    secrets: dict[str, Any] = Field(
        default={},
        description="Secret values, shared like model_variables but read in templates as "
        "'{{ secrets.KEY }}'. Kept out of config so a secret is always recognizable where it is used.",
    )

    @field_validator("model_variables")
    @classmethod
    def _reserve_secrets_key(cls, value: dict[str, Any]) -> dict[str, Any]:
        """``secrets`` is the namespace of the secrets in templates: a variable
        with that name would shadow it (``{{ secrets.X }}`` would read the variable).
        """
        if SECRETS_NAMESPACE in value:
            msg = f"'{SECRETS_NAMESPACE}' is reserved for the secrets namespace and cannot be a model variable."
            raise ValueError(msg)
        return value

    # Fields that must never be interpolated even when _config is set.
    # Subclasses may override (e.g. DockerVolume gates its `content` field
    # on the `engine` value).
    NO_INTERPOLATE_FIELDS: ClassVar[set[str]] = set()

    _config: dict[str, Any] = None
    _interpolate: bool = True
    # The store_config dict last passed to _propagate_model_variables, kept so
    # set_variable() can re-propagate without dropping the store config merge.
    _store_config: dict[str, Any] = None

    def __init__(self, *args: tuple, **kwargs: dict[str, Any]) -> None:
        super().__init__(*args, **kwargs)
        self._propagate_model_variables()

    @model_validator(mode="wrap")
    @classmethod
    def _allow_declared_variable_templates(cls, data: Any, handler: "ValidatorFunctionWrapHandler") -> "BaseConfig":
        """Let a field keep its raw Jinja template when validation only fails
        because it references a ``declared_variables`` key that has no value yet.

        A field failing for any other reason (a real type/pattern mismatch, a
        template referencing an undeclared key — a typo, or a required field
        with no default — see below) still raises normally.
        The accepted fields are dropped from validation (so pydantic applies
        their default) and the raw template is restored on the built instance
        afterwards — a deliberate exception to "one state per field", scoped to
        only the fields that actually needed it. Only works for fields that
        have a default: a required field has nothing valid to fall back to
        while its template is unresolved, so it must declare one (even
        ``None``) to be deferrable this way.
        """
        try:
            return handler(data)
        except ValidationError as err:
            if not isinstance(data, dict):
                raise

            def _field_or_default(name: str) -> Any:
                if name in data:
                    return data[name]
                field = cls.model_fields.get(name)
                return field.get_default(call_default_factory=True) if field else None

            known = set(_field_or_default("declared_variables") or []) | set(
                (_field_or_default("model_variables") or {}).keys()
            )
            errors = err.errors()
            if not all(cls._is_deferrable_error(error, data, known) for error in errors):
                raise
            deferrable_fields = {error["loc"][0] for error in errors}
            instance = handler({k: v for k, v in data.items() if k not in deferrable_fields})
            for field_name in deferrable_fields:
                object.__setattr__(instance, field_name, data[field_name])
                instance.__pydantic_fields_set__.add(field_name)
            return instance

    @classmethod
    def _is_deferrable_error(cls, error: dict[str, Any], data: dict[str, Any], known: set[str]) -> bool:
        """True when a field's validation error can be deferred: the field has a
        default (a required field has nothing valid to fall back to while its
        template is unresolved — see the docstring above) and its raw template
        only references keys that are either provided or declared.
        """
        loc = error["loc"]
        if len(loc) != 1 or not isinstance(loc[0], str):
            return False
        field = cls.model_fields.get(loc[0])
        raw_value = data.get(loc[0])
        if not isinstance(raw_value, str) or field is None or field.is_required():
            return False
        referenced = template_config_keys(raw_value)
        return bool(referenced) and referenced <= known

    def get_config_key(self, key: str) -> Any:
        """Return the resolved value for a config key, supporting dotted paths
        (e.g. 'SERVICES.traefik.entryPoints').
        """
        node = self._config or {}
        parts = key.split(".")
        for index, part in enumerate(parts):
            if isinstance(node, dict) and part in node:
                node = node[part]
                continue
            if hasattr(node, part):
                node = getattr(node, part)
                continue
            msg = f"Config key '{key}' not found (failed at '{'.'.join(parts[: index + 1])}')."
            raise KeyError(msg)
        return node

    def get_model_variable(self, key: str) -> Any:
        """Return the raw (unresolved) definition of a model variable."""
        if key not in self.model_variables:
            msg = f"Model variable '{key}' not found. Available: {sorted(self.model_variables)}"
            raise KeyError(msg)
        return self.model_variables[key]

    def model_dump(self, *, interpolate: bool = True, **kwargs: Any) -> dict[str, Any]:
        """Generate a dictionary representation of the model.

        ``interpolate=True`` (default) renders the final interpolated config;
        ``interpolate=False`` returns the raw template definition.
        """
        context = kwargs.get("context")
        if isinstance(context, dict) and "interpolate" in context:
            interpolate = bool(context["interpolate"])
        if not interpolate:
            return super().model_dump(**kwargs)
        data = super().model_dump(**kwargs)
        if self.__pydantic_private__.get("_config"):
            return render_dump(data, self, self._config)
        return data

    def set_store_config(self, config: BaseModel) -> None:
        """Set the _config variable using the store config object.

        Apply it recursively to the model fields.  Can be called again to
        recompute _config after editing ``model_variables``.
        """
        store_dict = config.model_dump(mode="python")
        self._propagate_model_variables(None, store_dict)

    def unset_variable(self, key: str) -> None:
        """Remove a previously-set model_variable (e.g. after deleting the
        remote object it referenced) and re-propagate so ``_config`` reflects
        the removal.
        """
        del self.model_variables[key]
        self._propagate_model_variables()

    def set_variable(self, key: str, value: Any) -> None:
        """Fill in a model_variable (typically one only known at runtime, e.g. a
        secret obtained after creating an Authentik provider) and re-validate
        every field, on this model and its submodels, whose raw template
        references it.

        Unlike construction (where a field referencing a declared-but-unset
        variable is accepted as a raw template), this raises immediately if
        the now-resolved value does not satisfy the field's own constraints
        (pattern, type, ...).
        """
        if key == SECRETS_NAMESPACE:
            msg = f"'{SECRETS_NAMESPACE}' is reserved for the secrets namespace and cannot be a model variable."
            raise ValueError(msg)
        self.model_variables[key] = value
        self._propagate_model_variables()
        self._revalidate_deferred_fields()
        for attr in vars(self).values():
            self._recursive_call_method_on_fields(attr, "_revalidate_deferred_fields")

    def _revalidate_deferred_fields(self) -> None:
        """Now that ``_config`` may have gained a new value, re-check every
        field still holding a raw template against its own constraints
        (pattern, type, ...), raising if the resolved value doesn't satisfy
        them. The field itself stays raw — resolution keeps happening lazily
        on access via ``__getattribute__`` — this only fails fast instead of
        deferring the error to whenever the field is next read.
        """
        for name, field in self.__pydantic_fields__.items():
            raw_value = self.__dict__.get(name)
            if not isinstance(raw_value, str) or not has_jinja(raw_value):
                continue
            resolved = interpolate_value(raw_value, self._config, strict=True)
            if resolved == raw_value or has_jinja(resolved):
                continue  # still unresolved (references another still-missing variable)
            TypeAdapter(field.rebuild_annotation()).validate_python(resolved)

    def change_interpolation(self, interpolate: bool) -> None:
        """Set the _interpolate variable using the boolean given.
        Apply it recursively to the model fields
        Note that only lists and dicts iterables are checked
        """
        self._interpolate = interpolate
        for attr in vars(self).values():
            self._recursive_call_method_on_fields(attr, "change_interpolation", interpolate)

    def _propagate_model_variables(
        self,
        parent_config: dict[str, Any] | None = None,
        store_config: dict[str, Any] | None = None,
    ) -> None:
        """Propagate model_variables to self._config for model and submodels.

        Priority: own ``model_variables`` > parent config > store config.
        Resolution is strict once a store config is attached (deployment);
        lenient before (construction), so templates referencing store keys
        that are not known yet stay unresolved without raising.
        """
        parent_config = parent_config or {}
        store_config = store_config or self._store_config or {}
        self._store_config = store_config
        # model_variables are top priority then parent ones then store ones
        merged = {**store_config, **parent_config, **self.model_variables}
        # Same priority for secrets, kept under their own namespace in the context.
        # Only added when non-empty: a non-empty _config switches interpolation on.
        secrets = {
            **store_config.get(SECRETS_NAMESPACE, {}),
            **parent_config.get(SECRETS_NAMESPACE, {}),
            **self.secrets,
        }
        if secrets:
            merged[SECRETS_NAMESPACE] = secrets
        self._config = resolve_fixed_point(merged, strict=bool(store_config))
        # propagate to model fields
        for attr in vars(self).values():
            self._recursive_call_method_on_fields(attr, "_propagate_model_variables", self._config, store_config)

    @staticmethod
    def _recursive_call_method_on_fields(obj: Any, method_name: str, *args: tuple, **kwargs: dict[str, Any]) -> None:
        """Recursively call method on fields with the args and kwargs given.
        Only lists and dicts iterables are checked
        """
        if isinstance(obj, BaseConfig):
            method: Callable = getattr(obj, method_name)
            method(*args, **kwargs)
        elif isinstance(obj, list):
            for elem in obj:
                BaseConfig._recursive_call_method_on_fields(elem, method_name, *args, **kwargs)
        elif isinstance(obj, dict):
            for v in obj.values():
                BaseConfig._recursive_call_method_on_fields(v, method_name, *args, **kwargs)

    def __getattribute__(self, name: str) -> Any:
        """Return the requested attribute, rendering it with the jinja engine
        when it is a config field, _config is set and interpolation is active.
        """
        res = super().__getattribute__(name)
        if name.startswith("_"):  # exclude private attributes (and this very lookup)
            return res
        if self._is_interpolated_attribute(name):
            return interpolate_value(res, self._config, strict=True)
        return res

    def _is_interpolated_attribute(self, name: str) -> bool:
        """Return True when accessing ``name`` should return its interpolated value."""
        if name.startswith("_") or name not in self.__pydantic_fields__:
            return False
        if name == "model_variables":  # prevent double interpolation
            return False
        private = self.__pydantic_private__
        if not private.get("_interpolate") or not private.get("_config"):
            return False
        return self._should_interpolate_field(name)

    def _should_interpolate_field(self, name: str) -> bool:
        """Return False for fields that must stay raw.

        A field listed in ``NO_INTERPOLATE_FIELDS`` is skipped only when the
        instance opts out (e.g. ``DockerVolume.content`` with ``engine=None``).
        """
        if name not in self.NO_INTERPOLATE_FIELDS:
            return True
        return self.__dict__.get("engine") is not None
