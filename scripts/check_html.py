"""Check an offline snapshot locally without printing paths, IDs, markup or values."""

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from custom_components.kachelmannwetter_scraper.forecast import build_view, has_forecast
from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.access import site_id
from custom_components.kachelmannwetter_scraper.provider.compact import parse_compact
from custom_components.kachelmannwetter_scraper.provider.parser import timestamp
from custom_components.kachelmannwetter_scraper.provider.transport import MAX_HTML
from custom_components.kachelmannwetter_scraper.provider.trend import with_trend


def check(
    path: Path, location: str | None, at: str | None, trend: Path | None = None
) -> dict[str, Any]:
    """The result is an allow-list. Even diagnostic errors must be safe to share."""
    try:
        key = site_id(location or os.getenv("KWS_LOCATION") or path.stem)
        now = timestamp(at) if at else datetime.fromtimestamp(path.stat().st_mtime, UTC)
        if path.is_symlink() or not path.is_file():
            raise ProviderError("invalid_location")
        with path.open("rb") as stream:
            data = stream.read(MAX_HTML + 1)
        report = parse_compact(data, key, now)
        if trend is not None:
            if trend.is_symlink() or not trend.is_file():
                raise ProviderError("invalid_location")
            with trend.open("rb") as stream:
                report = with_trend(report, stream.read(MAX_HTML + 1), now)
    except ProviderError as err:
        return {"status": err.code}
    except OSError, ValueError, OverflowError:
        return {"status": "invalid_input"}
    view = build_view(report, now)
    return {
        "status": "ok",
        "current_fields": len(report.current),
        "future_hours": sum(has_forecast(row, daily=False) for row in view.hourly.values()),
        "days": sum(has_forecast(row, daily=True) for row in view.daily.values()),
        "has_model_run": report.run is not None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--trend", type=Path, help="Local 14-day chart")
    parser.add_argument("--location", help="Location ID, defaults to the filename stem")
    parser.add_argument("--at", help="Capture time with UTC offset, defaults to file mtime")
    result = check(**vars(parser.parse_args()))
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["status"] == "ok" else 1)
