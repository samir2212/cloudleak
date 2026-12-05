"""Check registry: auto-discovers every `Check` subclass in this package's modules."""

from __future__ import annotations

import importlib
import inspect
import pkgutil

from cloudleak.check import Check


def discover() -> list[type[Check]]:
    """Import every module in `cloudleak.checks` and return its concrete `Check` classes."""
    found: dict[str, type[Check]] = {}
    for module_info in pkgutil.iter_modules(__path__):
        if module_info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{__name__}.{module_info.name}")
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(obj, Check)
                and obj is not Check
                and not inspect.isabstract(obj)
                and obj.__module__ == module.__name__
            ):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return [found[key] for key in sorted(found)]


def all_checks() -> list[Check]:
    """Instantiate every discovered check."""
    return [cls() for cls in discover()]
