"""Installable ZIP and a simulated download through the real HA Marketplace code."""

import json
import tomllib
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from awesomeversion import AwesomeVersion
from homeassistant.const import __version__ as HA_VERSION

from scripts.package import COMPONENT, DOMAIN, ROOT, build

REPO = "sibbl/ha-kachelmannwetter-scraper"
MANIFEST = json.loads((COMPONENT / "manifest.json").read_text())
VERSION = MANIFEST["version"]


def test_installation_zip_is_reproducible_and_self_contained(tmp_path):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["version"] == VERSION
    assert project["name"] == REPO.split("/")[1]
    assert MANIFEST["domain"] == DOMAIN
    assert MANIFEST["documentation"] == "https://github.com/" + REPO
    assert (COMPONENT / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    first = build(tmp_path).read_bytes()
    second = build(tmp_path)
    assert first == second.read_bytes()
    assert second.name == f"{project['name']}-{VERSION}.zip"
    assert second.with_suffix(".zip.sha256").read_bytes() == (
        f"{sha256(first).hexdigest()}  {second.name}\n".encode("ascii")
    )
    with ZipFile(second) as archive:
        assert archive.testzip() is None
        files = archive.namelist()
        base = f"custom_components/{DOMAIN}/"
        assert len(files) == len(set(files))
        assert all(
            path.startswith(base)
            and ".." not in Path(path).parts
            and "__pycache__" not in path
            for path in files
        )
        for name in (
            "LICENSE",
            "NOTICE.md",
            "manifest.json",
            "__init__.py",
            "config_flow.py",
            "translations/de.json",
            "translations/en.json",
            "provider/stations.json",
            "brand/icon.png",
        ):
            assert base + name in files
        archive.extractall(tmp_path)
        for name in files:
            original = ROOT / ("LICENSE" if name.endswith("/LICENSE") else name)
            assert (tmp_path / name).read_bytes() == original.read_bytes()


def test_installer_excludes_local_files_and_rejects_symlinks(tmp_path, monkeypatch):
    from scripts import package

    root = tmp_path.resolve()
    component = root / "custom_components" / DOMAIN
    copytree(COMPONENT, component)
    monkeypatch.setattr(package, "ROOT", root)
    monkeypatch.setattr(package, "COMPONENT", component)
    for path in ("personal.json", "notes.md", "dashboard.png", "provider/private.py"):
        (component / path).write_text("private test content")
    archive_path = build(root / "dist")
    with ZipFile(archive_path) as archive:
        assert len(archive.namelist()) == 36
        assert all(b"private test content" not in archive.read(n) for n in archive.namelist())
    asset = component / "provider/stations.json"
    asset.unlink()
    asset.symlink_to(component / "personal.json")
    with pytest.raises(ValueError, match="linked package file"):
        build(root / "dist")


def _github_archive():
    # Build the GitHub-style source archive in memory. All HTTP is disabled.
    content = BytesIO()
    with ZipFile(content, "w", ZIP_DEFLATED) as archive:
        for path in [ROOT / "hacs.json", ROOT / "LICENSE", *COMPONENT.rglob("*")]:
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, "repository-tag/" + path.relative_to(ROOT).as_posix())
    return content.getvalue()


async def test_marketplace_resolves_extracts_and_loads_repository(hass, tmp_path):
    if AwesomeVersion(HA_VERSION) < "2026.11.0":
        pytest.skip("Marketplace first shipped with HA 2026.11")
    from homeassistant.components.marketplace.repositories.integration import (
        IntegrationRepository,
    )

    payloads = {
        f"{REPO}/{VERSION}/hacs.json": (ROOT / "hacs.json").read_bytes(),
        f"{REPO}/{VERSION}/custom_components/{DOMAIN}/manifest.json": (
            COMPONENT / "manifest.json"
        ).read_bytes(),
        f"{REPO}/archive/refs/tags/{VERSION}.zip": _github_archive(),
    }

    async def download(remote, **kwargs):
        return payloads.pop(remote.path)

    manager = SimpleNamespace(
        core=SimpleNamespace(config_path=str(tmp_path)),
        version=AwesomeVersion(HA_VERSION),
        hass=hass,
        repositories=SimpleNamespace(list_installed=[]),
        async_download_file=download,
    )
    repository = IntegrationRepository(manager, REPO)
    write = await repository._async_prepare_catalog_install(VERSION, commit=False)
    assert not payloads
    assert repository.data.domain == DOMAIN
    assert repository.data.config_flow
    assert repository.data.authors == MANIFEST["codeowners"]
    assert repository.display_name == MANIFEST["name"]
    assert repository.repository_manifest.homeassistant == "2026.10.4"
    assert repository.content.path.remote == f"custom_components/{DOMAIN}"
    assert not await repository.async_replaces_built_in()
    await repository.async_pre_install()
    await write()
    await repository.async_check_written_content()
    assert not repository.validate.errors
    installed = tmp_path / "custom_components" / DOMAIN
    assert (installed / "provider/stations.json").is_file()
    assert (installed / "translations/en.json").is_file()
    assert not (installed / "tests").exists()


async def test_marketplace_add_custom_repository_from_main(hass, tmp_path, monkeypatch):
    """Drive the custom repository route through an HA manager without a GitHub account."""
    if AwesomeVersion(HA_VERSION) < "2026.11.0":
        pytest.skip("Marketplace first shipped with HA 2026.11")
    from base64 import b64encode
    from unittest.mock import AsyncMock

    from homeassistant import loader
    from homeassistant.components.lovelace import LOVELACE_DATA
    from homeassistant.components.marketplace.base import MarketplaceManager
    from homeassistant.components.marketplace.enums import RepositoryCategory
    from homeassistant.components.marketplace.repositories.base import RepositoryArchive

    import custom_components

    from .ha import common

    # Mirror a freshly added link to a repository with no published releases.
    archive = _github_archive()
    contents = RepositoryArchive(archive)
    meta = SimpleNamespace(
        full_name=REPO,
        pushed_at=None,
        as_dict={"id": 1234, "full_name": REPO, "default_branch": "main"},
    )

    async def get_file(*, repository, path, params):
        assert repository == REPO and params == {"ref": "main"}
        data = b64encode(contents.read(path)).decode()
        return SimpleNamespace(data=SimpleNamespace(content=data))

    payloads = {
        f"{REPO}/main/hacs.json": (ROOT / "hacs.json").read_bytes(),
        f"{REPO}/archive/refs/tags/main.zip": None,
        f"{REPO}/archive/refs/heads/main.zip": archive,
    }

    async def download(remote, **kwargs):
        return payloads.pop(remote.path)

    hass.data[LOVELACE_DATA] = SimpleNamespace(resource_mode="yaml")
    manager = MarketplaceManager(hass, common.MockConfigEntry(domain="marketplace"))
    manager.set_active_categories()
    manager.githubapi = SimpleNamespace(
        repos=SimpleNamespace(
            get=AsyncMock(return_value=SimpleNamespace(data=meta, etag="test")),
            releases=SimpleNamespace(list=AsyncMock(return_value=SimpleNamespace(data=[]))),
            git=SimpleNamespace(
                get_tree=AsyncMock(return_value=SimpleNamespace(data=contents))
            ),
            contents=SimpleNamespace(get=get_file),
        )
    )
    manager.async_download_file = download
    category = RepositoryCategory.INTEGRATION
    assert await manager.async_detect_categories(REPO) == [category]
    assert not await manager.async_register_repository(REPO, category)
    repo = manager.repositories.get_by_full_name(REPO)
    assert repo.data.id in manager.common.custom_repositories
    assert repo.data.domain == DOMAIN and repo.data.config_flow
    assert not manager.repositories.is_default(repo.data.id)

    # The loader should discover only the newly installed directory.
    components = tmp_path / "custom_components"
    components.mkdir(exist_ok=True)
    monkeypatch.setattr(custom_components, "__path__", [str(components)])
    loader.async_clear_custom_components_cache(hass)
    assert DOMAIN not in await loader.async_get_config_flows(hass)
    await repo.async_install_repository(ref="main")
    assert repo.data.installed and not repo.data.installed_version
    assert DOMAIN in await loader.async_get_config_flows(hass)
    assert not repo.pending_restart and not payloads
    installed = components / DOMAIN
    assert {
        item.relative_to(tmp_path).as_posix(): item.read_bytes()
        for item in installed.rglob("*")
        if item.is_file()
    } == {
        name: contents.read(name)
        for name in contents.members
        if name.startswith(f"custom_components/{DOMAIN}/")
    }
