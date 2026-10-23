# OpenStorPlugin

[![pipeline status](https://gitlab.autonhomeserver.com/open/python/libs/openstoreplugin/badges/main/pipeline.svg)](https://gitlab.autonhomeserver.com/open/python/libs/openstoreplugin/-/commits/main)
[![coverage report](https://gitlab.autonhomeserver.com/open/python/libs/openstoreplugin/badges/main/coverage.svg)](https://gitlab.autonhomeserver.com/open/python/libs/openstoreplugin/-/commits/main)
[![codecov](https://codecov.io/gh/AlexiDN/openstoreplugin/branch/main/graph/badge.svg)](https://codecov.io/gh/AlexiDN/openstoreplugin)

## Features

- **`BaseConfig` — Config model with Jinja2 interpolation** — Pydantic models whose string fields are automatically resolved against a shared config dictionary. Supports chained variables, nested access, inheritance, strict/lenient modes, and per-field opt-out.
- **Variables and secrets, scoped per model** — every `BaseConfig` (root and nested) has `model_variables` (read as `{{ config.KEY }}`), `declared_variables` (names a template may reference before they have a value) and `secrets` (read as `{{ secrets.KEY }}`, a separate namespace). A value set on a model propagates to its nested models; priority is own > parent > store, and siblings never see each other's values. `DockerContainerOptions.to_docker()` drops all three before calling docker-py.
- **`@task()` decorator** — Declare typed, documented tasks on your controller. Tasks are auto-discovered and validated against the method signature at runtime.
- **`ControllerPlugin` base class** — Ready-to-extend controller with `install` / `uninstall` lifecycle, idempotent Authentik provider & application creation, Docker deployment orchestration, and bind-mount management.
- **`ControllerHooks`** — Callback interface (`save_config`) letting `ControllerPlugin` persist configuration changes back into the store, passed in at construction.
- **`DockerEngineConnector`** — Manage containers, networks, inspect, and exec commands against a local Docker daemon.
- **`AuthentikConnector`** — Create OAuth2 providers and applications via the Authentik API.
- **Smarthost models** — Typed configuration models for Traefik, Authentik, LDAP, and Docker services.
- **Jinja2 sandbox** — Config templates are rendered in a sandboxed environment that blocks unsafe attribute access (dunder, method calls).

## Installation

```bash
pip install openstoreplugin
```
## Usage

Define your application configuration by subclassing `BaseConfig`:

```python
from openstoreplugin import BaseConfig, ControllerPlugin
from openstoreplugin.models import ApplicationConfiguration, OpenStoreConfigModel


class MyAppConfig(ApplicationConfiguration):
    """Override or extend the base config."""

    pass


class MyController(ControllerPlugin):
    """Your custom controller logic."""

    def _install(self, time_to_start: int) -> None:
        # Your install logic here
        pass

    def _uninstall(self, cleanup_volumes: bool) -> None:
        # Your uninstall logic here
        pass


store_config = OpenStoreConfigModel(...)
app_config = MyAppConfig(...)
controller = MyController(app_config, store_config, hooks=MyControllerHooks())

# List available tasks
for name, task in controller.get_tasks().items():
    print(f"{name}: {task.description}")

# Execute a task
controller.execute_task("Install", time_to_start=120)
```

## License 

The project is released under the MIT License.

## Project Status

> **NOTE** <br>
> The project is currently in development phase. If you have any remark or question feel free to open an Issue