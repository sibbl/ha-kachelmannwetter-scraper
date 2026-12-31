"""Station selection is compiled from local DWD metadata, never at HA startup."""

import json

import pytest

from scripts.stations import compile_catalog

SYNOP = """Kennung;Stationsname;Geog_Breite;Geog_Laenge
10471;Leipzig-Holzhausen;51.31509;12.446226
10471;Leipzig-Holzhausen;51.31509;12.446226
10469;Leipzig/Halle;51.43471;12.23958
10488;Dresden-Klotzsche;51.1278;13.75425
01008;Test;54;8
"""
MOS = """<pre><a href='10471/'>10471/</a><a href="10488/">10488/</a>
<a href="01008/">01008/</a></pre>"""
POI = """<ul><li><a class="item" href="10471-BEOB.csv">Download</a></li>
<li><a href="10469-BEOB.csv">Leipzig/Halle</a></li>
<li><a href="01008-BEOB.csv">01008</a></li></ul>"""


def test_station_catalog_needs_both_products_and_preserves_name():
    output = compile_catalog(SYNOP, MOS, POI)
    assert json.loads(output) == {"10471": ["Leipzig-Holzhausen", 51.31509, 12.44623]}


@pytest.mark.parametrize(
    ("stations", "mos", "poi"),
    [
        (SYNOP, "<html>index replaced</html>", POI),
        (SYNOP, MOS, "10471-BEOB.csv"),
        (SYNOP, MOS, '<a href="https://invalid.example/10471-BEOB.csv">x</a>'),
        (SYNOP.replace("51.31509", "NaN"), MOS, POI),
        (SYNOP.replace("51.31509", "151.3"), MOS, POI),
        (SYNOP + "10471;Different station;50;13\n", MOS, POI),
    ],
)
def test_inconsistent_product_catalog_is_rejected(stations, mos, poi):
    with pytest.raises(ValueError):
        compile_catalog(stations, mos, poi)
