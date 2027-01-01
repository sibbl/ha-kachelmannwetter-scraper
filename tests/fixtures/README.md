# Wetterdaten für reproduzierbare Tests

Die Dateien mit der Kennung `10471` stammen vom [Deutschen Wetterdienst](https://www.dwd.de/copyright) und sind unter [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) nutzbar. Es handelt sich um die Station **Leipzig-Holzhausen (10471)**. Die Dateien enthalten keine Daten von Kachelmannwetter. Diese historischen Beispiele sind kein automatisch aktualisierter Wetterdienst.

| Datei | Herkunft und Verarbeitung am 31.12.2026 |
|---|---|
| [10471.kmz](10471.kmz) | Unveränderte [DWD-Datei MOSMIX_L](https://opendata.dwd.de/weather/local_forecasts/mos/MOSMIX_L/single_stations/10471/kml/MOSMIX_L_LATEST_10471.kmz) mit Modelllauf 09:00 UTC. |
| [10471.csv](10471.csv) | Unveränderter [DWD-Stationsbericht POI](https://opendata.dwd.de/weather/weather_reports/poi/10471-BEOB.csv), jüngste Messung 15:00 UTC. |
| [10471.json](10471.json) | Gekürztes Beispiel für den [lokalen Import](../../docs/datenformat.md). Werte aus beiden Dateien mit Gültigkeit 16:00 UTC für das Modell und 15:00 UTC für die Station. Ausgewählte Felder wurden umgerechnet und der Wettercode wurde auf einen HA-Zustand abgebildet. |
| [10471-15z.json](10471-15z.json) | Auszug aus dem in HA gespeicherten [Live-Abruf um 19:05 UTC](https://github.com/sibbl/ha-kachelmannwetter-scraper/blob/0.1.1/docs/testbericht.md#live-mit-dwd-open-data). Der Modelllauf von 15 Uhr enthält die Temperatur und den Niederschlag der 243 dann noch zukünftigen Stunden. Der aktuelle Modellausschnitt gilt für 19 Uhr, die Messung für 18 Uhr. Die Werte sind bereits umgerechnet. Die Rohdateien oben stammen aus dem früheren Lauf. |

Die DWD-URLs liefern jeweils den aktuellen Stand. Die gespeicherten Dateien bleiben für den [Rohdatenvergleich](../test_dwd.py) unverändert. SHA-256 der archivierten Originaldateien

```text
9b7ccf057eb2830e67d84664e62b2cc54ff6058b3347eb8ff63465de0901f962  10471.kmz
e7a1d2abcdea35204bcf0741b2f70400bc5c7e39a4a6c0764bf6ef3d32e8739c  10471.csv
```

## Private Diagrammtests

Die Kachelmannwetter-Tests für vollständige Prognosen lesen unveränderte lokale Antworten außerhalb des Repositorys. Die [Testanleitung](../../docs/html.md#lokal-prüfen) beschreibt die Dateinamen und die Umgebungsvariablen. Fehlen die Dateien, werden diese Fälle in pytest als übersprungen gemeldet. Die öffentlichen Tests prüfen unter anderem ungültige Antworten, leere Zeitachsen, Fehlerbehandlung und den Transport. Sie stellen keine Anfragen an Kachelmannwetter.

`document()` in [conftest.py](../conftest.py) erzeugt Grenzfälle für die eigenständige JSON-Schnittstelle. Der Web- und HTML-Modus verwendet diese Daten nie. Das Installationsarchiv enthält keine Testdaten. Siehe auch [Quellen und Lizenzen](../../custom_components/kachelmannwetter_scraper/NOTICE.md).
