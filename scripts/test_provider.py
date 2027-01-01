"""Reproducible provider test in a clean Python environment without Home Assistant."""

from importlib.util import find_spec

import pytest

TESTS = (
    "browser",
    "charts",
    "dwd",
    "forecast",
    "incomplete_charts",
    "local",
    "parser",
    "provider",
    "real_charts",
    "stations",
    "transport",
    "website",
)


if __name__ == "__main__":
    if find_spec("homeassistant") is not None:
        raise SystemExit("Use an isolated environment with tests/requirements-provider.txt")
    raise SystemExit(
        pytest.main(
            [
                "-q",
                "--tb=short",
                "--cov=custom_components.kachelmannwetter_scraper.provider",
                "--cov-report=term-missing",
                "--cov-fail-under=90",
                *(f"tests/test_{name}.py" for name in TESTS),
            ]
        )
    )
