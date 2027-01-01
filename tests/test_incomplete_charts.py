"""Check missing inputs at the parser boundary. These tests contain no weather values."""

from datetime import timedelta
from unittest.mock import Mock

import pytest

from custom_components.kachelmannwetter_scraper.models import Report
from custom_components.kachelmannwetter_scraper.provider import ProviderError, compact, trend
from custom_components.kachelmannwetter_scraper.provider.charts import Charts

from .test_charts import EPOCH, KEY, NOW


def empty_chart(series, arrays=None):
    """Provide only axis and label metadata. A missing value is always None."""
    obj = Mock(spec=Charts)
    obj.raw = arrays or {}
    obj.notes = []
    obj.array.side_effect = obj.raw.__getitem__
    obj.series.side_effect = lambda name: iter(series.get(name, ()))
    return obj


def test_null_axis_and_unknown_series_produce_no_forecast(monkeypatch):
    stamps = [EPOCH, EPOCH + 3600000]
    axis = [[n, None] for n in stamps]
    series = {
        "data_temp": [("unknown", []), ("Temperatur", axis)],
        "data_rainpop": [("no threshold", []), ("unknown &gt; 2mm", []), ("&gt; 0,1mm", axis)],
        "data_clouds": [("", [[stamp, 0, None] for stamp in stamps])],
    }
    source = empty_chart(
        series,
        {
            "model_starttime": [str(EPOCH)],
            "data_direction": [None, None],
            "data_symbols": ["", None],
        },
    )
    assert compact._columns(source) == {"temperature": {}, "precip_probability": {}}
    joined = compact._join(source, NOW)
    assert set(joined) == {NOW, NOW + timedelta(hours=1)}
    assert all(
        set(row) == {"model_run"} and not compact.current_fields(row)
        for row in joined.values()
    )
    assert compact._calendar_sums(source, joined, NOW) == []
    monkeypatch.setattr(compact, "read_charts", lambda *_: source)
    with pytest.raises(ProviderError, match="expired"):
        compact.parse_compact(b"", KEY, NOW)


@pytest.mark.parametrize(
    "series",
    [
        {"data_temp": [("Temperatur", []), ("Temperatur", [])]},
        {"data_rainpop": [("&gt; 1mm", []), ("&gt; 1.0mm", [])]},
        {"data_rainpop": [("&gt; 1mm", []), ("&gt; 1,0mm", [])]},
    ],
)
def test_even_an_empty_column_must_not_appear_twice(series):
    with pytest.raises(ValueError):
        compact._columns(empty_chart(series))


def test_ordered_time_axis_required_and_no_injection_from_symbols():
    time = [EPOCH, None]
    after = [EPOCH + 3600000, None]
    for axis in ([], [time], [after, time]):
        with pytest.raises(ValueError):
            compact._join(empty_chart({"data_temp": [("Temperatur", axis)]}), NOW)
    series = {"data_temp": [("Temperatur", [time, after])]}
    for values in (["<script>", None], [None], ["unrecognized", None, None]):
        with pytest.raises(ValueError):
            compact._join(empty_chart(series, {"data_symbols": values}), NOW)
    rows = compact._join(empty_chart(series, {"data_symbols": ["unrecognized", None]}), NOW)
    assert "is_day" not in rows[NOW] and "condition" not in rows[NOW]


def test_empty_or_incomplete_accumulation_period():
    source = empty_chart({}, {"rainsum": [[EPOCH, None]]})
    assert compact._calendar_sums(source, {}, NOW) == []


def test_empty_trend_and_ancillary_labels_do_not_make_weather(monkeypatch):
    item = [None]
    series = {
        "maxmin": [
            ("unknown", []),
            ("Tmax", item),
            ("Tmin", item),
            ("Tmin-Bandbreite", [[None, None]]),
        ]
    }
    arrays = {
        "xaxis": ["01.01."],
        "xaxis2": ["Fr"],
        "rtype": item,
        "rint": item,
        "weekdays": ["Freitag"],
        "sun_rel": item,
        "ssym": item,
    }
    source = empty_chart(series, arrays)
    report = Report(KEY, "Europe/Berlin", NOW, "model", {})
    monkeypatch.setattr(trend, "read_charts", lambda *_: source)
    for notes, code in (
        ([], "invalid_data"),
        (["Prognose vom 31.12.2026, 15z"], "invalid_data"),
        (["Prognose vom 01.01.2027, 0z"], "expired"),
    ):
        source.notes = notes
        with pytest.raises(ProviderError, match=code):
            trend.with_trend(report, b"", NOW)
    assert not report.daily


@pytest.mark.parametrize(
    "labels",
    [
        ["Tmin"],
        ["Tmax"],
        ["Tmin", "Tmin"],
        ["Tmin", "Tmax", "Tmax-Bandbreite", "Tmax-Bandbreite"],
    ],
)
def test_trend_needs_unambiguous_minimum_and_maximum_labels(labels):
    source = empty_chart({"maxmin": [(label, [None]) for label in labels]})
    with pytest.raises(ValueError):
        trend._add_series([{}], source)
