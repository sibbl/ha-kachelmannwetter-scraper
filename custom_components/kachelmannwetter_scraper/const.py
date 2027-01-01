"""Integration identity and config-entry keys."""

from typing import Final

DOMAIN: Final = "kachelmannwetter_scraper"
NAME: Final = "Kachelmannwetter Scraper"
LOCAL: Final = "local"
DWD: Final = "dwd"
CONF_LOCATION: Final = "location"
CONF_SOURCE: Final = "source"
CONF_GROUPS: Final = "groups"
CONF_INTERVAL: Final = "interval"
MIN_INTERVAL: Final = 60
MAX_INTERVAL: Final = 1440
GROUPS: Final = ("current", "extended", "forecast", "astronomy", "station")
DEFAULT_GROUPS: Final = GROUPS[:-1]
WEB: Final = "kachelmannwetter"
HTML: Final = "html"
CONF_PROXY: Final = "proxy"
CONF_ENGINE: Final = "engine"
CONF_TREND: Final = "trend"
DEFAULT_ENGINE: Final = "curl_cffi"
ENGINES: Final = (DEFAULT_ENGINE, "aiohttp", "playwright", "playwright_chrome", "auto")
HTML_GROUPS: Final = ("current", "extended", "forecast")
