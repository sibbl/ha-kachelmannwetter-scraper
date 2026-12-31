"""Run file checks and install into a temporary directory in the HACS Action image.

GitHub metadata and downloads are simulated. See docs/testbericht.md for invocation.
The container runs offline and has no access to any existing HA instance.
"""

import asyncio
import json
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

from custom_components.hacs.base import HacsBase
from custom_components.hacs.repositories.integration import HacsIntegrationRepository
from custom_components.hacs.utils.validate import _integration_connectivity_validator
from custom_components.hacs.validate import (
    brands,
    hacsjson,
    images,
    information,
    integration_categories,
    integration_manifest,
)
from homeassistant import loader
from homeassistant.core import HomeAssistant

import custom_components

ROOT = Path("/repo")
REPO = "sibbl/ha-kachelmannwetter-scraper"
COMPONENT = Path("custom_components/kachelmannwetter_scraper")
FILES = {
    p.relative_to(ROOT).as_posix(): p.read_bytes()
    for p in ROOT.rglob("*")
    if p.is_file() and "__pycache__" not in p.parts
}
MANIFEST = json.loads(FILES[f"{COMPONENT}/manifest.json"])


class LocalHacs(HacsBase):
    """Serve GitHub responses from a read-only mount of the project."""

    def __init__(self, directory: str, tag: str | None) -> None:
        super().__init__()
        self.core.config_path = Path(directory)
        self.hass = HomeAssistant(directory)
        self.queue = SimpleNamespace(has_pending_tasks=False)
        self.ref = tag or "main"
        self.variant = "tags" if tag else "heads"
        repo = SimpleNamespace(full_name=REPO, attributes={"default_branch": "main"})
        self.github = SimpleNamespace(
            get_repo=AsyncMock(return_value=repo),
            client=SimpleNamespace(last_response=SimpleNamespace(etag="local")),
        )
        release = SimpleNamespace(draft=False, prerelease=False, assets=[], tag_name=tag)
        releases = SimpleNamespace(data=[release] if tag else [])
        paths = {path for name in FILES for path in Path(name).parents if path != Path(".")}
        tree = [
            SimpleNamespace(path=str(folder), type="tree", url="") for folder in sorted(paths)
        ] + [SimpleNamespace(path=name, type="blob", url="") for name in FILES]
        tree_response = SimpleNamespace(data=SimpleNamespace(tree=tree))
        self.githubapi = SimpleNamespace(
            repos=SimpleNamespace(
                contents=SimpleNamespace(get=self._contents),
                releases=SimpleNamespace(list=AsyncMock(return_value=releases)),
                git=SimpleNamespace(get_tree=AsyncMock(return_value=tree_response)),
            )
        )

    async def _contents(self, *, repository, path, params):
        assert repository == REPO and params["ref"] == self.ref
        content = b64encode(FILES[path]).decode()
        return SimpleNamespace(data=SimpleNamespace(content=content))

    async def async_download_file(self, url, **kwargs):
        raw = f"https://raw.githubusercontent.com/{REPO}/{self.ref}/"
        if url.startswith(raw):
            return FILES[url.removeprefix(raw)]
        # For a branch installation HACS tries a tag before the branch archive.
        if (
            self.variant == "heads"
            and url == f"https://github.com/{REPO}/archive/refs/tags/main.zip"
        ):
            return None
        assert url == f"https://github.com/{REPO}/archive/refs/{self.variant}/{self.ref}.zip"
        payload = BytesIO()
        with ZipFile(payload, "w") as archive:
            for name, data in FILES.items():
                archive.writestr(f"repository-{self.ref}/{name}", data)
        return payload.getvalue()


async def check_files(repo: HacsIntegrationRepository) -> None:
    for module in (
        hacsjson,
        integration_manifest,
        integration_categories,
        brands,
        information,
        images,
    ):
        validator = await module.async_setup_validator(repo)
        await validator.async_validate()
        print("PASS", validator.slug)
    _integration_connectivity_validator(repo.integration_manifest["connectivity"])
    print("PASS integration connectivity")


async def main() -> None:
    for tag in (None, MANIFEST["version"]):
        with TemporaryDirectory() as directory:
            hacs = LocalHacs(directory, tag)
            repo = HacsIntegrationRepository(hacs, REPO)
            assert await repo.validate_repository(), repo.validate.errors
            assert repo.content.path.remote == COMPONENT.as_posix()
            assert (
                repo.repository_manifest.homeassistant
                == json.loads(FILES["hacs.json"])["homeassistant"]
            )
            assert repo.data.config_flow and repo.data.domain == COMPONENT.name
            assert repo.display_name == MANIFEST["name"]
            if tag is None:
                await check_files(repo)
            # Mount only this isolated config directory for discovery. The
            # HACS package itself is already loaded from the Action image.
            components = Path(directory) / "custom_components"
            components.mkdir()
            loader.async_setup(hacs.hass)
            with patch.object(custom_components, "__path__", [str(components)]):
                assert COMPONENT.name not in await loader.async_get_config_flows(hacs.hass)
                repo.data.first_install = True
                await repo.async_install(version=hacs.ref)
                assert COMPONENT.name in await loader.async_get_config_flows(hacs.hass)
                assert not repo.pending_restart
            assert repo.data.installed and repo.data.installed_version == tag
            installed = Path(directory) / COMPONENT
            actual = {
                p.relative_to(directory).as_posix(): p.read_bytes()
                for p in installed.rglob("*")
                if p.is_file()
            }
            assert actual == {k: v for k, v in FILES.items() if k.startswith(f"{COMPONENT}/")}
            print(
                "PASS HACS installation and discovery",
                hacs.variant,
                hacs.ref,
                len(actual),
                "files",
            )


if __name__ == "__main__":
    asyncio.run(main())
