"""Static script reader, malformed responses and empty data. No recorded site content."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.kachelmannwetter_scraper.models import Report
from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.charts import (
    Charts,
    _array,
    _end,
    _string,
    _tokens,
    check_document,
    read_charts,
)
from custom_components.kachelmannwetter_scraper.provider.compact import (
    _hour,
    _points,
    parse_compact,
)
from custom_components.kachelmannwetter_scraper.provider.transport import MAX_HTML
from custom_components.kachelmannwetter_scraper.provider.trend import _dates, with_trend

KEY = "1-test"
NOW = datetime(2026, 12, 31, 15, tzinfo=UTC)
EPOCH = int(NOW.timestamp() * 1000)


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", "invalid_data"),
        (b"x" * (MAX_HTML + 1), "invalid_data"),
        (b"<title>Access Denied</title>", "forbidden"),
        (b'<div class="h-captcha">', "forbidden"),
        (b"<h1>Forbidden</h1>", "forbidden"),
        (b"<title>Challenge Validation</title>", "browser_required"),
        (b"<script>akamai.interstitial()</script>", "browser_required"),
    ],
)
def test_non_forecasts_are_refused(data, code):
    with pytest.raises(ProviderError, match=f"^{code}$"):
        check_document(data)


@pytest.mark.parametrize(
    "data",
    [
        b"<!doctype html><table></table>",
        b"<script src='external.js'></script>",
        b"\xff",
        b"<script>hccompact_data_temp=[",
        b"<script>hccompact_data_temp=alert()</script>",
        b'<div id="weather-fccompact-page" data-city="2"></div>',
        b'<span id="user-units" data-forecast-v="mph"></span>',
        b'<div id="weather-trend14days-page"></div>',
        b'<div id="w-14days-data" data-gunit="mph"></div>',
    ],
)
def test_changed_layout_unknown_units_and_wrong_location(data):
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_compact(data, KEY, NOW)
    report = Report(KEY, "Europe/Berlin", NOW, "model", {})
    with pytest.raises(ProviderError, match="invalid_data"):
        with_trend(report, data, NOW)


def test_only_read_static_assignments_no_eval_or_external_sources():
    # Parser syntax only. No weather observations or forecast data.
    raw = b"""
    <script src="external.js">hccompact_data_example=[];</script>
    <script>hccompact_unused=`ignored template literal`</script>
    <script>
      // hccompact_data_items = ['old'];
      /* hccompact_data_example = []; */
      var hccompact_unrelated = [doSomething()],
          hccompact_data_items = ['a, b', 'a: b', 'https://example.invalid/', ];
      var hccompact_data_missing = null;
      const hccompact_data_example=[
        {name:'//,{}', data: [null, {"tag": "a",}], style: format({a:true,b:false})},
        {"data": [], "name":"empty"},
      ];
    </script><span>Prognose vom</span>"""
    result = read_charts(
        raw, KEY, "hccompact_", frozenset({"data_items", "data_example", "data_missing"})
    )
    assert set(result.raw) == {"data_items", "data_example"}
    assert result.array("data_items") == ["a, b", "a: b", "https://example.invalid/"]
    assert list(result.series("data_example")) == [
        ("//,{}", [None, {"tag": "a"}]),
        ("empty", []),
    ]
    assert not list(result.series("missing"))
    assert result.notes == ["Prognose vom"]


@pytest.mark.parametrize(
    "source",
    [
        "=[",
        "=[];hccompact_data_a=[];",
        "=[];hccompact_data_a=null;",
        "=null;hccompact_data_a=[];",
        "=null || []",
        "=[}]",
        "=f()",
        "=[] + []",
        "=[] /* unfinished",
        "=['unfinished]",
        "=`unfinished",
        "=[" * 36 + "]" * 36,
        "=[" * 2 + "]" * 63 + ";",
        "=['" + "x" * 16385 + "']",
    ],
)
def test_malformed_assignments_are_rejected(source):
    raw = ("<script>hccompact_data_a" + source + "</script>").encode()
    with pytest.raises(ValueError):
        read_charts(raw, KEY, "hccompact_", frozenset({"data_a"}))


@pytest.mark.parametrize(
    "source",
    [
        "[x]",
        "[{}]",
        "[{name:'a',data:[],name:'b'}]",
        "[{name:'a',data:()=>[]}]",
        "[{name:'a',data:[null null]}]",
        "[{name:thing,data:[]}]",
        "[{name:'a',data:[],} , , ]",
        "[{name:'a',data:[1 2]}]",
        """[{name:'a',data:[{"x":null,"x":null}]}]""",
    ],
)
def test_series_must_be_literals(source):
    with pytest.raises((KeyError, ValueError)):
        list(Charts({"x": _tokens(source)}).series("x"))


def test_limits_for_word_length_depth_and_array_size():
    with pytest.raises(ValueError):
        _end(["["] * 40, 0)
    with pytest.raises(ValueError):
        _string(repr("x" * 1025))
    with pytest.raises(ValueError):
        _array(_tokens("[null" + ",null" * 2000 + "]"))
    assert _array(_tokens("[-7.5, 1e-2, null]")) == [-7.5, 0.01, None]


@pytest.mark.parametrize("value", [None, True, "1", str(EPOCH) + " ", EPOCH + 1000])
def test_hour_must_be_exact_utc_milliseconds(value):
    with pytest.raises(ValueError):
        _hour(value)


def test_repeated_timestamps_and_other_accumulation_periods():
    assert _hour(str(EPOCH)) == NOW
    assert (
        _points([{"x": EPOCH, "hours": 3, "y": None}, [EPOCH, None]], "sun_hours", "min") == {}
    )
    with pytest.raises(ValueError):
        _points([[EPOCH, None], [EPOCH, None]], "temperature", "°C")


@pytest.mark.parametrize(
    ("day", "labels", "weekdays"),
    [
        ("2026-12-31", "['01.01.','02.01.']", "['Fr','Sa']"),
        ("2028-02-28", "['29.02.','01.03.']", "['Di','Mi']"),
    ],
)
def test_date_axis_wraps_without_guessing_the_current_year(day, labels, weekdays):
    from datetime import date

    today = date.fromisoformat(day)
    result = _dates(Charts({"xaxis": _tokens(labels), "xaxis2": _tokens(weekdays)}), today)
    assert result == [today + timedelta(days=i) for i in (1, 2)]


@pytest.mark.parametrize("labels", ["[]", "['01.01.','03.01.']", "['01.01.']", "['02.01.']"])
def test_missing_day_or_inconsistent_weekday(labels):
    with pytest.raises((ValueError, StopIteration)):
        _dates(Charts({"xaxis": _tokens(labels), "xaxis2": _tokens("['Mo']")}), NOW.date())


@pytest.mark.parametrize("delta", [-24, 1])
def test_model_run_age_checks_apply_before_weather_is_read(delta):
    stamp = EPOCH + delta * 3600000
    data = f"<script>var hccompact_model_starttime='{stamp}';</script>".encode()
    with pytest.raises(ProviderError, match="expired"):
        parse_compact(data, KEY, NOW)


def test_trend_icon_tokens_have_no_implicit_probability():
    """Exercise the symbol table independently of forecast values and timestamps."""
    from custom_components.kachelmannwetter_scraper.forecast import condition_for
    from custom_components.kachelmannwetter_scraper.provider.trend import _add_symbols

    tokens = Charts(
        {
            "tsym": _tokens("['', null, 'null', 1, '1', 0]"),
            "rtype": _tokens("[null, null, 'unrecognized!', 'rain', null, null]"),
            "rint": _tokens("[null, null, null, 1, null, null]"),
            "ssym": _tokens("[null, null, '6', '8', null, false]"),
        }
    )
    icons = [{} for _ in range(6)]
    _add_symbols(icons, tokens)
    assert icons[0] == icons[1] == icons[5] == {}
    assert [condition_for(icon) for icon in icons] == [
        None,
        None,
        "partlycloudy",
        "lightning-rainy",
        "lightning",
        None,
    ]
    assert all("thunderstorm_probability" not in row for row in icons)
    assert "thunderstorm" not in icons[2]
