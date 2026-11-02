# Changelog

## [Unreleased]

## [0.2.0] - 2026-11-02

### Added

- **`secrets` is a reserved key of `model_variables`** — a variable with that name would shadow the secrets namespace (`{{ secrets.X }}` would read the variable when the model has no secrets of its own). Rejected at validation, and by `set_variable()`.
- **`BaseConfig.secrets`** — secret values kept in their own namespace, read in templates as `{{ secrets.KEY }}` (never `{{ config.KEY }}`) and propagated to nested models with the same priority as `model_variables` (own > parent > store). `DockerContainerOptions.to_docker()` excludes `secrets`, `model_variables` and `declared_variables`.
- **Field descriptions** on `ApplicationConfiguration` (`version`, `authentik_config`, `docker_configs`, `extra`) and `DockerConfig` (`container_options`, `network_options`), exposed in the JSON schema so UIs can explain each section.
- **`ControllerHooks`** — Callback interface (`save_config`) letting `ControllerPlugin` reach back into the store (e.g. persist an updated config) without depending on it directly. Required at construction (`ControllerPlugin(application_config, store_config, hooks=...)`).
- **Idempotent Authentik provisioning** — `create_authentik_dependencies()` now skips recreating the provider/application once `AUTHENTIK_PROVIDER` is already stored in `model_variables`, fills in default authorization/invalidation flows via the new `AuthentikConnector.get_default_provider_flows()`, and stores the created provider back into `model_variables` (readable in templates as `{{ config.AUTHENTIK_PROVIDER.field }}`) before calling `hooks.save_config()`.
- **`OAuth2ProviderConfig.authorization_flow` / `invalidation_flow`** — optional flow UUIDs; left unset, they're filled from Authentik's default flows at provisioning time.
- **`BaseConfig.declared_variables`** — declares `model_variables` keys (own, inherited or store-level) that a field's template may reference before they have a value. Such a field is accepted as a raw template at construction and re-validated against its own constraints once `set_variable()` fills the value in.
- **`BaseConfig.set_variable()`** — fill in a `model_variable` at runtime and re-validate every field (on the model and its submodels) whose raw template references it, raising immediately if the resolved value fails validation.
- **`model_variables` may hold a typed pydantic object**, not just strings (e.g. an Authentik API response), readable in templates as `{{ config.KEY.field }}`; the Jinja sandbox still blocks dunder/method access on it.
- **`DockerVolume.permissions` / `owner`** — chmod/chown a created bind-mount file or directory after creation; falls back to `SUDO_UID`/`SUDO_GID` when run via `sudo` so files aren't left root-owned.
- **`OpenStoreConfigModel.TRAEFIK_IP`** — IP address of the Traefik reverse proxy.

### Changed

- **`AuthentikConnector`** — appends `/api/v3` to the configured host and deep-copies the incoming configuration instead of mutating the caller's instance.
- **`jinja_renderer._render_value`** — dict keys are now interpolated too; child `BaseConfig` models resolve their own `model_variables` by reading `_config` off `__pydantic_private__` instead of the instance `__dict__`.
- **Enums are `StrEnum`** (`TaskStatus`, the Authentik enums): `str()` and f-strings now give the value (`success`) instead of `TaskStatus.success`.

### Breaking

- **`ControllerPlugin.__init__`** now requires a `hooks: ControllerHooks` argument.
- **Python >=3.11 required** (was >=3.10): `dnspython` 2.9 (fixes CVE-2026-114605) dropped 3.10.

## [0.1.0] - 2026-08

### Added

- **`@task()` decorator** — Declare controller methods as callable tasks with typed arguments, names and descriptions. Tasks are automatically discovered and validated at runtime via `build_tasks_registry()`.
- **`BaseConfig` model** — Pydantic-based configuration model with built-in **Jinja2 interpolation**. Supports:
  - Model variables (`model_variables`) sharable across nested sub-models.
  - Chained / fixed-point resolution (`A → B → value`).
  - Lenient mode at construction time; strict mode after attaching a store config.
  - Per-field opt-out via `NO_INTERPOLATE_FIELDS`.
  - `get_config_key()` for dotted-path access and `get_model_variable()` for raw values.
  - `model_dump(interpolate=True/False)` and `change_interpolation()`.
- **`ControllerPlugin` class** — Base controller with default `install` / `uninstall` lifecycle tasks, Docker deployment orchestration, Authentik dependency management, and bind-mount creation / cleanup.
- **Docker models**:
  - `DockerContainerOptions` — full container run options (CPU, memory, ports, volumes, networks, healthchecks, restart policy, etc.) with Docker-API serialization.
  - `DockerVolume` — host bind-mounts with file/dir type, content templating (`engine="jinja"`), and host-side create/remove helpers.
  - `DockerNetworkOptions` / `IPAMConfig` / `IPAMPool` — network creation options.
  - `DockerContainerInspect` — curated Pydantic models for `docker inspect` JSON output (state, health, config, host config, network settings, mounts, etc.).
- **Docker connectors**:
  - `DockerEngineConnector` — manage containers, networks, inspect, exec commands.
  - `AuthentikConnector` — create OAuth2 providers and applications via the Authentik API.
- **Smarthost models**:
  - `TraefikConfig` — full Traefik static configuration (entryPoints, providers, TLS, certificates resolvers, logs, API).
  - `AuthentikApplicationConfig` / `AuthentikConfiguration` — Authentik app & provider config.
  - `LdapConfig` — LDAP service settings.
  - `DockerConfig` — per-service Docker container & network options.
- **`OpenStoreConfigModel`** — typed store-level configuration (remote store URL, services, host info).
- **`errors.py`** — Custom exception hierarchy (`OpenStoreError`, `InterpolationError`).
- **`jinja_renderer.py`** — Sandboxed Jinja2 rendering engine with strict undefined, caching, recursive interpolation, and fixed-point resolution across chained variables.
- **Rich test suite** — 20+ unit tests covering basic interpolation, nested access, chaining, inheritance, missing keys, strict/lenient modes, sandbox safety, and `model_dump` options.

### Changed

- **Python requirement** bumped to `>=3.10` (was unconstrained).
- **Dependencies** updated:
  - `pydantic` bumped from `^2.11.4` to `^2.13.4`.
  - New runtime deps: `docker ^7.1.0`, `email-validator ^2.3.0`, `authentik-client ^2026.5.6`, `jinja2 ^3.1.6`.
- **Project metadata** now uses `dynamic = ["dependencies"]` for Poetry.
- **Ruff configuration** — now also lints `tests/` (removed from `extend-exclude`).
- **pytest options** — CLI logging enabled (`log_cli = true`, level `INFO`).
- **README.md** — minor formatting fixes.

## [0.0.1] - 2025-09

### Added

- DynamicFileProvider and StaticFileProvider to manage configurations from files.
    - Support the following extensions: yaml/yml,toml and json.
    - Support multiple files per Provider
- ConFigueValidationModel to validate configurations from files using Pydantic Model validation
