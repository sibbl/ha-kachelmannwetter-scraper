"""Build a deterministic installation ZIP with just the integration and licenses."""

import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "kachelmannwetter_scraper"
COMPONENT = ROOT / "custom_components" / DOMAIN
# Keep the public installer independent of untracked files, local reports,
# diagnostics and screenshots that happen to sit in the component directory.
PACKAGE_FILES = (
    "LICENSE",
    "NOTICE.md",
    "__init__.py",
    "binary_sensor.py",
    "brand/icon.png",
    "brand/icon@2x.png",
    "cache.py",
    "catalog.py",
    "config_flow.py",
    "const.py",
    "coordinator.py",
    "diagnostics.py",
    "entity.py",
    "fields.py",
    "forecast.py",
    "icons.json",
    "manifest.json",
    "models.py",
    "provider/__init__.py",
    "provider/access.py",
    "provider/browser.py",
    "provider/charts.py",
    "provider/client.py",
    "provider/compact.py",
    "provider/dwd.py",
    "provider/local.py",
    "provider/parser.py",
    "provider/stations.json",
    "provider/transport.py",
    "provider/trend.py",
    "provider/website.py",
    "sensor.py",
    "strings.json",
    "translations/de.json",
    "translations/en.json",
    "weather.py",
)


def build(directory: Path = ROOT / "dist") -> Path:
    files = [COMPONENT / name for name in PACKAGE_FILES]
    for source in files:
        if not source.is_file() or source.resolve() != source:
            raise ValueError(f"Missing or linked package file: {source.name}")
    version = json.loads((COMPONENT / "manifest.json").read_text())["version"]
    archive = directory / f"ha-kachelmannwetter-scraper-{version}.zip"
    archive.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(archive, "w") as z:
        for source in sorted(files):
            relative = source.relative_to(ROOT)
            entry = ZipInfo(relative.as_posix(), (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, source.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(archive) as z:
        if z.testzip() is not None:
            raise OSError("Archive verification failed")
    digest = sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(
        f"{digest}  {archive.name}\n", encoding="ascii", newline="\n"
    )
    return archive


if __name__ == "__main__":
    print(build())
