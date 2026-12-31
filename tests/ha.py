"""Use the testing package that belongs to the active Core release."""

from importlib.util import find_spec

if find_spec("pytest_homeassistant"):
    from pytest_homeassistant import common
else:
    # Core 2026.10 predates the official pytest-homeassistant distribution.
    from pytest_homeassistant_custom_component import common

__all__ = ["common"]
