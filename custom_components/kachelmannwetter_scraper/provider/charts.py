"""Read static Highcharts series from the two public forecast fragments.

The site mixes JSON arrays with JavaScript styling functions and commented-out
series. Split only the named assignments and fields. Never run page code.
"""

import ast
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from . import ProviderError
from .transport import MAX_HTML

# Token order matters: a quoted label may contain braces, HTML or "//".
_TOKEN = re.compile(
    r"""\s+|//[^\r\n]*|/\*[\s\S]*?\*/|'(?:[^'\\\r\n]|\\.)*'|"(?:[^"\\\r\n]|\\.)*"|-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|[\w$]+|.""",
)
_MATCH = {"[": "]", "{": "}", "(": ")"}
_DENIAL = re.compile(
    rb"""<(?:title|h1)[^>]*>\s*(?:access denied|forbidden|just a moment|captcha|zugriff verweigert)|(?:class|id)=["'](?:g-recaptcha|h-captcha|cf-challenge|captcha)["']""",
    re.I,
)
_UNITS = {"t": "celsius", "v": "kmh", "l": "metrisch", "p": "hpa"}
_MAX_TOKENS = 120_000
_MAX_DEPTH = 32


class ScriptBlocks(HTMLParser):
    """Treat the full browser DOM and the individual chart response identically."""

    def __init__(self, location: str) -> None:
        super().__init__()
        self.city = location.partition("-")[0]
        self.inline = False
        self.blocks: list[str] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        attrs = dict(attributes)
        if tag == "script":
            self.inline = "src" not in attrs
        if (
            attrs.get("id") in {"weather-fccompact-page", "weather-trend14days-page"}
            and attrs.get("data-city") != self.city
        ):
            raise ValueError
        if attrs.get("id") == "w-14days-data" and attrs.get("data-gunit", "km/h") != "km/h":
            raise ValueError
        if attrs.get("id") == "user-units":
            for key, expected in _UNITS.items():
                if attrs.get(f"data-forecast-{key}", expected) != expected:
                    raise ValueError

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.inline = False

    def handle_data(self, data: str) -> None:
        if self.inline:
            if "hccompact_" in data or "hc_data_14days_" in data:
                self.blocks.append(data)
        elif "Prognose vom" in data:
            self.text.append(data.strip())


def check_document(data: bytes) -> None:
    if not data or len(data) > MAX_HTML:
        raise ProviderError("invalid_data")
    if _DENIAL.search(data):
        raise ProviderError("forbidden")
    start = data[:8192].lower()
    if b"challenge validation" in start or (b"interstitial" in start and b"akamai" in start):
        raise ProviderError("browser_required")


def _tokens(script: str) -> list[str]:
    result: list[str] = []
    for match in _TOKEN.finditer(script):
        item = match[0]
        if item == "/" and script.startswith("/*", match.start()):
            # A comment opener that failed to produce a whole comment.
            raise ValueError
        if item.isspace() or item.startswith(("//", "/*")):
            continue
        if item in ("'", '"', "`") or len(item) > 16384 or len(result) >= _MAX_TOKENS:
            raise ValueError
        result.append(item)
    return result


def _end(tokens: list[str], start: int) -> int:
    """Exclusive end of an array/object, accounting for nested styling calls."""
    stack = []
    for pos in range(start, len(tokens)):
        item = tokens[pos]
        if item in _MATCH:
            stack.append(_MATCH[item])
            if len(stack) > _MAX_DEPTH:
                raise ValueError
        elif item in ("]", "}", ")") and (not stack or stack.pop() != item):
            raise ValueError
        if not stack:
            return pos + 1
    raise ValueError


def _parts(tokens: list[str]) -> Iterator[list[str]]:
    """Only split commas at the immediately enclosing level."""
    start = pos = 1
    while pos < len(tokens) - 1:
        if tokens[pos] == ",":
            if start == pos:
                raise ValueError
            yield tokens[start:pos]
            start = pos + 1
        pos = _end(tokens, pos)
    if start < pos:
        yield tokens[start:pos]


def _string(item: str) -> str:
    if not item.startswith(("'", '"')):
        raise ValueError
    # The lexer has isolated one quoted string, never a JS expression.
    text = ast.literal_eval(item)
    if not isinstance(text, str) or len(text) > 1024:
        raise ValueError
    return text


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _array(tokens: list[str]) -> list[Any]:
    """Accept JSON numbers, arrays, objects and null, plus JS string quotes."""
    if not tokens or tokens[0] != "[" or tokens[-1] != "]":
        raise ValueError
    # Preserve token boundaries. Malformed adjacent numbers must not merge.
    payload = " ".join(
        json.dumps(_string(item)) if item.startswith("'") else item
        for i, item in enumerate(tokens)
        if not (item == "," and tokens[i + 1] in ("]", "}"))
    )
    values: list[Any] = json.loads(payload, object_pairs_hook=_strict_object)
    if len(values) > 2000:
        raise ValueError
    return values


@dataclass(slots=True)
class Charts:
    """Only the script fields expected for this forecast type are retained."""

    raw: dict[str, list[str]] = field(default_factory=dict, repr=False)
    notes: list[str] = field(default_factory=list, repr=False)
    _seen: set[str] = field(default_factory=set, init=False, repr=False)

    def array(self, key: str) -> list[Any]:
        return _array(self.raw[key])

    def series(self, key: str) -> Iterator[tuple[str, list[Any]]]:
        if key not in self.raw:
            return
        for record in _parts(self.raw[key]):
            if record[0] != "{" or record[-1] != "}":
                raise ValueError
            fields: dict[str, list[str]] = {}
            for part in _parts(record):
                label = part[0].strip("'\"")
                if label in ("data", "name"):
                    if len(part) < 3 or part[1] != ":" or label in fields:
                        raise ValueError
                    fields[label] = part[2:]
            (name,) = fields["name"]
            yield _string(name), _array(fields["data"])

    def _read(self, tokens: list[str], prefix: str, keys: frozenset[str]) -> None:
        pos = 0
        while pos < len(tokens) - 2:
            name = tokens[pos]
            pos += 1
            if not name.startswith(prefix) or tokens[pos] != "=":
                continue
            key = name.removeprefix(prefix)
            pos += 1
            if key not in keys:
                continue
            if key in self._seen:
                raise ValueError
            self._seen.add(key)
            if tokens[pos] not in ("[", "null") and key != "model_starttime":
                raise ValueError
            end = _end(tokens, pos)
            if end < len(tokens) and tokens[end] not in (";", ","):
                raise ValueError
            if tokens[pos] != "null":
                self.raw[key] = tokens[pos:end]
            pos = end


def read_charts(data: bytes, location: str, prefix: str, keys: frozenset[str]) -> Charts:
    """Extract known declarations, and ignore all external script references."""
    check_document(data)
    html = ScriptBlocks(location)
    html.feed(data.decode("utf-8-sig"))
    html.close()
    charts = Charts(notes=html.text)
    for script in html.blocks:
        if any(prefix + key in script for key in keys):
            charts._read(_tokens(script), prefix, keys)
    return charts
