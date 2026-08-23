"""Unit tests for controller_tasks_args (the @task decorator + build_tasks_registry).

Pure in-memory tests: no Docker, no Authentik, no filesystem access.
"""

import pytest

from openstoreplugin.controller_tasks_args import build_tasks_registry, task
from openstoreplugin.models.controller_task import MethodArg


# ═══════════════════════════════════════════════════════════════════════════
# @task: default name/description derivation
# ═══════════════════════════════════════════════════════════════════════════

def test_default_name_and_description_derived():
    class Plugin:
        @task()
        def create_bind_mounts(self) -> None:
            """Create the bind mounts.

            Extra detail line, ignored.
            """

    registry = build_tasks_registry(Plugin())
    assert "Create Bind Mounts" in registry
    entry = registry["Create Bind Mounts"]
    assert entry.description == "Create the bind mounts."


def test_no_docstring_gives_empty_description():
    class Plugin:
        @task()
        def install(self) -> None:
            pass

    registry = build_tasks_registry(Plugin())
    assert registry["Install"].description == ""


def test_explicit_name_and_description_override_defaults():
    class Plugin:
        @task(name="Custom Name", description="Custom description.")
        def install(self) -> None:
            """Docstring that should be ignored."""

    registry = build_tasks_registry(Plugin())
    assert "Custom Name" in registry
    assert "Install" not in registry
    assert registry["Custom Name"].description == "Custom description."


# ═══════════════════════════════════════════════════════════════════════════
# build_tasks_registry: scanning
# ═══════════════════════════════════════════════════════════════════════════

def test_no_tasks_gives_empty_registry():
    class Plugin:
        def not_a_task(self) -> None:
            pass

    assert build_tasks_registry(Plugin()) == {}


def test_multiple_tasks_all_present():
    class Plugin:
        @task()
        def install(self) -> None:
            pass

        @task()
        def uninstall(self) -> None:
            pass

    registry = build_tasks_registry(Plugin())
    assert set(registry) == {"Install", "Uninstall"}


def test_duplicate_task_name_last_one_wins():
    """Two @task methods sharing the same name: later one (dir() order is
    alphabetical) overwrites the earlier one in the registry."""
    class Plugin:
        @task(name="Same")
        def a_method(self) -> None:
            pass

        @task(name="Same")
        def b_method(self) -> None:
            pass

    registry = build_tasks_registry(Plugin())
    assert len(registry) == 1
    # dir() yields 'a_method' before 'b_method' alphabetically, so b_method wins
    assert registry["Same"].controller_method.name == "b_method"


# ═══════════════════════════════════════════════════════════════════════════
# Validation: args declared in @task must match the method signature
# ═══════════════════════════════════════════════════════════════════════════

def test_matching_args_validate_successfully():
    class Plugin:
        @task(MethodArg(name="time_to_start", type=int, description="d", default_value=300))
        def install(self, time_to_start: int = 300) -> None:
            pass

    registry = build_tasks_registry(Plugin())
    assert registry["Install"].controller_method.args[0].name == "time_to_start"


def test_type_mismatch_raises():
    class Plugin:
        @task(MethodArg(name="time_to_start", type=str, description="d"))
        def install(self, time_to_start: int = 300) -> None:
            pass

    with pytest.raises(ValueError, match="type mismatch"):
        build_tasks_registry(Plugin())


def test_default_value_mismatch_raises():
    class Plugin:
        @task(MethodArg(name="time_to_start", type=int, description="d", default_value=100))
        def install(self, time_to_start: int = 300) -> None:
            pass

    with pytest.raises(ValueError, match="default value mismatch"):
        build_tasks_registry(Plugin())


def test_declared_default_but_method_has_none_raises():
    class Plugin:
        @task(MethodArg(name="time_to_start", type=int, description="d", default_value=300))
        def install(self, time_to_start: int) -> None:
            pass

    with pytest.raises(ValueError, match="no default value"):
        build_tasks_registry(Plugin())


def test_missing_type_annotation_raises():
    class Plugin:
        @task(MethodArg(name="time_to_start", type=int, description="d"))
        def install(self, time_to_start=300) -> None:
            pass

    with pytest.raises(ValueError, match="no type annotation"):
        build_tasks_registry(Plugin())


def test_undeclared_method_arg_raises():
    """Method has a parameter that is not declared in @task."""
    class Plugin:
        @task()
        def install(self, time_to_start: int = 300) -> None:
            pass

    with pytest.raises(ValueError, match="not declared in @task"):
        build_tasks_registry(Plugin())


def test_declared_arg_not_in_method_signature_raises():
    class Plugin:
        @task(MethodArg(name="nonexistent", type=int, description="d"))
        def install(self) -> None:
            pass

    with pytest.raises(ValueError, match="is not a parameter"):
        build_tasks_registry(Plugin())
