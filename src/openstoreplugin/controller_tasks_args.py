import inspect
from collections.abc import Callable

from openstoreplugin.models.controller_task import ControllerTask, MethodArg


TASK_METADATA_ATTR = "_task_meta"


def task(*args: MethodArg, name: str = "", description: str = "") -> Callable:
    """Decorator that marks a method as a task and stores its metadata.

    Args:
        *args: ``MethodArg`` instances describing each argument of the task
               (name, type, description, default_value).
        name: Optional human-readable name of the task.  Defaults to the
              method name with underscores replaced by spaces and each word
              capitalized (e.g. ``create_bind_mounts`` → ``Create Bind Mounts``).
        description: Optional description of what the task does.  Defaults to
                     the method's docstring (first line only).


    Usage:
        # Minimal — name and description are derived from the method:
        @task()
        def install(self, time_to_start: int = 300) -> TaskResponse:
            '''Install the application.'''

        # With explicit overrides:
        @task(
            MethodArg(name='time_to_start', type=int, ...),
            name='Install',
            description='Custom description.',
        )
        def install(self, time_to_start: int = 300) -> TaskResponse:
            ...

    """

    def _decorate(func: Callable) -> Callable:
        _name = name or _default_task_name(func)
        _desc = description or _default_task_description(func)

        setattr(
            func,
            TASK_METADATA_ATTR,
            ControllerTask(
                name=_name,
                description=_desc,
                controller_method={
                    "name": func.__name__,
                    "args": [
                        {
                            "name": arg.name,
                            "type": arg.type_,
                            "description": arg.description,
                            "default_value": arg.default_value,
                        }
                        for arg in args
                    ],
                },
            ),
        )
        return func

    return _decorate


def _default_task_name(func: Callable) -> str:
    """Derive a human-readable task name from the method name.

    'install'            → 'Install'
    'create_bind_mounts' → 'Create Bind Mounts'
    """
    return func.__name__.replace("_", " ").title()


def _default_task_description(func: Callable) -> str:
    """Derive a task description from the method's docstring.

    Returns the first non-empty line of the docstring, or an empty string.
    """
    doc = func.__doc__
    if not doc:
        return ""
    for line in doc.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def build_tasks_registry(instance: object) -> dict[str, ControllerTask]:
    """Scan an instance's class for @task-decorated methods, validate them, and
    return the tasks registry.

    Validates that:
    - The method exists on the instance.
    - Every arg declared in the decorator matches the method's signature
      (same name, same type annotation, same default value).
    - The method has no extra args beyond 'self' that aren't declared in the decorator.
    """
    registry: dict[str, ControllerTask] = {}

    for attr_name in dir(instance):
        attr = getattr(instance, attr_name, None)
        if attr is None:
            continue
        task_meta: ControllerTask = getattr(attr, TASK_METADATA_ATTR, None)
        if task_meta is None:
            continue
        _validate_task_method(instance, task_meta)
        registry[task_meta.name] = task_meta

    return registry


def _validate_task_method(instance: object, task_meta: ControllerTask) -> None:
    """Thoroughly validate a @task-decorated method against the actual method on the class."""
    method_name = task_meta.controller_method.name  # type: ignore[attr-defined]
    cls_name = instance.__class__.__name__

    method = _get_and_verify_method(instance, task_meta, method_name, cls_name)
    sig = _get_inspect_signature(method, task_meta, method_name, cls_name)

    declared_args = {arg.name: arg for arg in task_meta.controller_method.args}  # type: ignore[attr-defined]

    _verify_declared_args_match(sig, declared_args, task_meta, cls_name, method_name)
    _verify_no_undeclared_args(sig, declared_args, task_meta, cls_name, method_name)


def _get_and_verify_method(
    instance: object,
    task_meta: ControllerTask,
    method_name: str,
    cls_name: str,
) -> Callable:
    """Fetch the method from instance and verify it exists, is callable, and name matches."""
    method = getattr(instance, method_name, None)
    if method is None or not callable(method):
        msg = f"{cls_name} does not have a callable method '{method_name}' required for task '{task_meta.name}'"
        raise ValueError(msg)
    if method.__name__ != method_name:
        msg = (
            f"Task '{task_meta.name}' declares method name '{method_name}' "
            f"but the decorated method is named '{method.__name__}'"
        )
        raise ValueError(msg)
    return method


def _get_inspect_signature(
    method: Callable,
    task_meta: ControllerTask,
    method_name: str,
    cls_name: str,
) -> inspect.Signature:
    """Return the inspect.Signature of *method*, or raise on failure."""
    try:
        return inspect.signature(method)
    except (ValueError, TypeError) as err:
        msg = f"Cannot inspect signature of '{method_name}' on '{cls_name}' (task '{task_meta.name}'): {err}"
        raise ValueError(msg) from err


def _verify_declared_args_match(
    sig: inspect.Signature,
    declared_args: dict[str, MethodArg],
    task_meta: ControllerTask,
    cls_name: str,
    method_name: str,
) -> None:
    """Every arg declared in @task must exist in the method with the correct
    name, type annotation, and default value.
    """
    for arg_name, declared in declared_args.items():
        if arg_name not in sig.parameters:
            msg = f"Task '{task_meta.name}': declared arg '{arg_name}' is not a parameter of '{cls_name}.{method_name}'"
            raise ValueError(msg)

        param = sig.parameters[arg_name]

        # Type annotation check
        if param.annotation is inspect.Parameter.empty:
            msg = (
                f"Task '{task_meta.name}': method '{cls_name}.{method_name}', "
                f"arg '{arg_name}' has no type annotation but the @task decorator "
                f"declares type '{declared.type_}'"
            )
            raise ValueError(msg)

        if param.annotation is not declared.type_:
            msg = (
                f"Task '{task_meta.name}': type mismatch for arg '{arg_name}' "
                f"on '{cls_name}.{method_name}': "
                f"method declares '{param.annotation}', "
                f"@task declares '{declared.type_}'"
            )
            raise ValueError(msg)

        # Default value check
        param_has_default = param.default is not inspect.Parameter.empty

        if declared.has_default and param_has_default:
            if declared.default_value != param.default:
                msg = (
                    f"Task '{task_meta.name}': default value mismatch for "
                    f"arg '{arg_name}' on '{cls_name}.{method_name}': "
                    f"method default is '{param.default}', "
                    f"@task declares '{declared.default_value}'"
                )
                raise ValueError(msg)
        elif declared.has_default and not param_has_default:
            msg = (
                f"Task '{task_meta.name}': arg '{arg_name}' on "
                f"'{cls_name}.{method_name}' has no default value "
                f"but @task declares a default"
            )
            raise ValueError(msg)
        # else: neither declares a default, or only the method has one — OK


def _verify_no_undeclared_args(
    sig: inspect.Signature,
    declared_args: dict[str, MethodArg],
    task_meta: ControllerTask,
    cls_name: str,
    method_name: str,
) -> None:
    """Every method parameter beyond 'self' must be declared in @task."""
    for param_name in sig.parameters:
        if param_name == "self":
            continue
        if param_name not in declared_args:
            msg = (
                f"Task '{task_meta.name}': method '{cls_name}.{method_name}' "
                f"has parameter '{param_name}' that is not declared in @task"
            )
            raise ValueError(msg)
