# Lokale Wetterdatei und Provider-Schnittstelle

Der lokale Modus liest eine eigene Datei pro Standort direkt aus dem HA-Konfigurationsordner. Der [JSON-Parser](../custom_components/kachelmannwetter_scraper/provider/parser.py) arbeitet ohne Home Assistant und benötigt kein Netzwerk.

## Dateiname und Format

- Pfad relativ zum HA-Konfigurationsordner ist `kachelmannwetter_scraper/<kennung>.json`. Dieser Ordner liegt neben `custom_components`. Beispiel für eine Kennung ist `musterstadt`.
- Die Kennung besteht aus 1 bis 64 Kleinbuchstaben des englischen Alphabets, Ziffern, Bindestrichen oder Unterstrichen. Sie beginnt mit einem Buchstaben oder einer Ziffer. Regulärer Ausdruck `[a-z0-9][a-z0-9_-]{0,63}`.
- UTF-8, maximal 1 MiB, keine doppelten JSON-Schlüssel. Ordner und Datei dürfen keine symbolischen Links sein. Bei einem Schreibvorgang empfiehlt sich eine temporäre Datei mit anschließendem atomarem Umbenennen.
- Eine gültige Wetterdatei enthält mindestens `version`, `location`, `timezone`, `kind`, `valid_at` und `current`. Dieses Objekt enthält normalerweise mindestens einen fachlichen Wert. Bei `kind: model` mit `run` und mindestens einer stündlichen Temperatur kann `current` leer bleiben, wenn noch keine gültige aktuelle Stunde vorliegt. Im JSON-Modus bleibt der aktuelle Zustand an den Inhalt der Datei gebunden.

Dieser gekürzte historische Datensatz stammt vom Deutschen Wetterdienst, Station Leipzig-Holzhausen, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Die Zeitreihen sind gekürzt, die Werte in die Zieleinheiten überführt und das Symbol aus dem Modellcode abgeleitet. Die [vollständige Beispieldatei](../tests/fixtures/10471.json) enthält zusätzliche Werte. Nach Ablauf ist sie für einen Parser-Test geeignet. Die Einrichtung in HA verlangt aktuelle Daten.

```json
{
  "version": 1,
  "location": "10471",
  "timezone": "Europe/Berlin",
  "kind": "model",
  "valid_at": "2026-12-31T16:00:00Z",
  "run": "2026-12-31T09:00:00Z",
  "current": {
    "temperature": 6.5,
    "pressure_msl": 997.1,
    "wind_speed": 3.6,
    "precipitation_1h": 0.1,
    "condition": "rainy"
  },
  "station_time": "2026-12-31T15:00:00Z",
  "station": {
    "station_temperature": 8.2,
    "station_precipitation_1h": 0
  },
  "hourly": [
    {
      "time": "2026-12-31T17:00:00Z",
      "temperature": 5.8,
      "precipitation": 0,
      "precip_probability": 40,
      "condition": "rainy"
    }
  ]
}
```

## Aufbau

| Feld | Inhalt |
|---|---|
| `version` | Formatversion `1` als Zahl. |
| `location` | Kennung exakt wie im Dateinamen ohne Endung. |
| `timezone` | IANA-Zeitzone des Standorts, etwa `Europe/Berlin`. |
| `kind` | Herkunft des aktuellen Wertesatzes. Zulässig sind `model`, `analysis` und `station`. |
| `valid_at` | Gültigkeitszeit des aktuellen Wertesatzes mit UTC-Offset. Bei `kind: station` die Messzeit. |
| `current` | Aktuelle Werte gemäß den Gruppen [Aktuelles Wetter](../README.md#aktuelles-wetter) und [Weitere Wetterwerte](../README.md#weitere-wetterwerte). `wind_cardinal` wird aus `wind_direction` berechnet. `is_day` kann zusätzlich als Wahrheitswert geliefert werden. |
| `run` | Optionaler Zeitstempel des Modelllaufs. |
| `station` | Optionales Objekt mit [Stationsfeldern](../README.md#stationsmessungen) einschließlich des Präfixes `station_`. Das Feld `station_pressure_change` enthält die gemeldete Änderung in hPa in den drei Stunden vor `station_time`. |
| `station_time` | Zeitstempel für alle Werte in `station`, bei vorhandenen Stationswerten erforderlich. |
| `hourly` | Optionale Liste mit maximal 400 verschiedenen Stundenzeitpunkten. Die Zeilen brauchen `time` mit explizitem UTC-Offset. |
| `daily` | Optionale Liste mit maximal 32 verschiedenen lokalen Kalenderdaten. Die Zeilen brauchen `date` im Format `YYYY-MM-DD`. Die Wetterkarte zeigt bis zu 14 Tage. Falls die Wetterprognose erst morgen beginnt, kann sie auch den vierzehnten Tag nach heute enthalten. Weitere Daten können für zukünftige Himmelsereignisse dienen. |
| `units` | Optionale Zuordnung von Feldschlüsseln zu abweichenden Einheiten. Sie gilt im gesamten Dokument für den jeweiligen Schlüssel. |

`null` und weggelassene Werte bedeuten „fehlt“. Eine echte Null bleibt erhalten. Numerische Werte sind als Zahl oder Dezimalzeichenkette mit Punkt oder Komma zulässig. Verwende für Wahrheitswerte `true` und `false`. Ungültige Zeitzonen, doppelte UTC-Zeitpunkte, unbekannte Wetterfelder, nicht endliche Zahlen und unplausible Werte wie 130 % Luftfeuchtigkeit verwerfen den Datenstand. Zeitangaben ohne UTC-Offset sind unzulässig.

`valid_at`, `run` und `station_time` dürfen beim Einlesen um höchstens fünf Minuten in der Zukunft liegen. Die Integration verwirft den neuen Datenstand, wenn einer dieser Zeitstempel hinter seinen letzten gültigen Wert zurückspringt. Ein abgelaufener Stand wird nicht durch Ändern der Zeitstempel aktualisiert.

### Zeitachse und Einheiten

Eine Stundenzeile beschreibt den Zeitpunkt der Messgröße. Summen und periodische Maxima enden an diesem Zeitstempel. `2026-10-25T02:00:00+02:00` und `2026-10-25T02:00:00+01:00` sind bei der Umstellung auf Winterzeit verschiedene Zeitpunkte. Die Integration führt sie in UTC getrennt. Stundeneinträge liegen auf vollen UTC-Stunden. Tageszeilen werden nach Ortsdatum zugeordnet.

Die [Entitätentabelle](../README.md#alle-entitäten) nennt die Zieleinheiten. Die folgende Tabelle ergänzt abweichende Eingaben. Exakte Schreibweise einschließlich der Hochzahlen beachten.

| Ziel | Weitere akzeptierte Eingaben |
|---|---|
| °C | `K`, `°F` |
| m/s | `km/h`, `kn`, `mph` |
| hPa | `Pa`, `kPa` |
| mm | `in`, `kg/m²` |
| km oder cm | `m` |
| h | `min`, `s` |
| Wh/m² | `kJ/m²` |
| % für Bedeckungsgrad | `okta` |

Eine Temperaturunsicherheit ist eine Differenz in K. Das Feld `global_radiation` enthält die Leistung pro Fläche in W/m². Das zusätzliche Stundenfeld `radiation` enthält die Energie pro Fläche in Wh/m². Nur das Energiefeld fließt in die Summe der nächsten 24 Stunden ein. Temperaturen werden mit `temperature`, `temp_min` und `temp_max` unabhängig voneinander konvertiert. Eine Angabe wie `"units": {"temperature": "K", "wind_speed": "km/h"}` gilt deshalb nicht automatisch für Stationsfelder, Tagesminima und Böen.

### Wetterzustand und Symbole

`condition` verwendet einen der HA-Zustände `clear-night`, `cloudy`, `exceptional`, `fog`, `hail`, `lightning`, `lightning-rainy`, `partlycloudy`, `pouring`, `rainy`, `snowy`, `snowy-rainy`, `sunny`, `windy` oder `windy-variant`. Das HA-Frontend stellt dazu das Wettersymbol dar.

Fehlt `condition`, können bekannte Symbole in `weather_symbol` übersetzt werden, etwa `partlycloudy2`, `sunshine_night` oder `showers_heavy`. Unbekannte Symbole erzeugen keinen erfundenen Zustand. Zwischen `sunny` und `clear-night` unterscheidet der aktuelle Zustand anhand der mitgelieferten Sonnenereignisse, andernfalls anhand von `is_day`, sofern vorhanden. Die Integration geht bei lokalen Dateien von bereits richtig zugeordneten Modell- oder Messwerten aus.

### Stündliche Vorhersage

Weitere optionale Felder sind `rain_amount` in mm sowie `prec_prob_1mm` und `prec_prob_10mm` in %. Neben den aktuellen Feldern sind `precipitation` in mm, `sun_hours` in h, `radiation` in Wh/m² und `model_run` als Zeitstempel möglich. `precipitation` steht für die eine am Zeitstempel endende Stunde. `precipitation_1h` in `current` ist dagegen die letzte abgeschlossene Stunde des aktuellen Berichts.

Bei einer Stundenzeile mit `is_day` gibt die Wetterentität denselben Wahrheitswert zusätzlich als natives HA-Feld `is_daytime` aus. Damit zeigt die Standardkarte bei leichter Bewölkung das Tag- oder Nachtsymbol. Fehlt die Angabe, bleibt auch `is_daytime` offen. Der DWD-Provider berechnet `is_day` für jede Modellstunde aus Sonnenaufgang und Sonnenuntergang am Standort.

Die zusätzlichen Referenzfelder `prec_6h`, `prec_12h`, `prec_24h`, `prec_total`, `snow_amount_6h`, `snow_amount_12h` und `snow_amount_24h` sind in mm anzugeben. `temp_min_6h`, `temp_max_6h`, `temp_min_12h` und `temp_max_12h` verwenden °C. Mehrstündige Summen ersetzen keine fehlenden Einzelstunden. Die Zeitreihe für `weather.get_forecasts` beginnt mit dem nächsten Stundenabschluss. Eine Zeile benötigt für die Karte mindestens Temperatur, Niederschlag oder Zustand. Lücken werden nicht aufgefüllt.

### Tägliche Vorhersage

Tageszeilen enthalten neben `date` wahlweise `model_run` mit UTC-Offset, `temp_max` und `temp_min` in °C, `precipitation` in mm, `precip_probability` in %, `sun_hours` in h, `wind_gust` in m/s und `condition`. Die Endungen `_today`, `_tomorrow` und `_day_after_tomorrow` in den Sensoren ergänzt die Integration. Diese Endungen gehören nicht in die Eingabedatei. Für Tageszeilen mit vorhandenem Maximum hat `temp_max` Vorrang vor den aus Stunden berechneten Werten.

| Zusätzliche Tagesdaten | Format |
|---|---|
| Bandbreiten | `temp_min_low`, `temp_min_high`, `temp_max_low`, `temp_max_high` in °C. `prec_low` und `prec_high` in mm. `wind_gust_low` und `wind_gust_high` in m/s. `sun_hours_low` und `sun_hours_high` in h. Die Untergrenze darf die Obergrenze nicht übersteigen. |
| Risiko und Wahrscheinlichkeit | `risks` als Liste kurzer Texte, `prec_prob_10mm` in %, `thunderstorm` als Wahrheitswert. |
| Beschreibung | `weekday`, `prec_type`, `prec_intensity`, `prec_word` und `cloud_word` als Text, `is_weekend` als Wahrheitswert. |
| Sonnenschein | `sun_hours_relative` in %, `sun_max_pos` in h. |
| Himmelsereignisse | `sunrise`, `sunset`, `solar_noon`, `civil_dawn`, `civil_dusk`, `nautical_dawn`, `nautical_dusk`, `astronomical_dawn`, `astronomical_dusk`, `moonrise`, `moonset`, `full_moon` und `new_moon` als Zeitstempel. |
| Mond | `moon_phase` und `moon_illumination` in %. |

Ein Feld darf fehlen. Für die automatische Ermittlung von Tageswerten müssen alle benötigten Stunden vorliegen. Die [genauen Regeln](datenquellen.md#berechnete-größen) legen den Zeitbezug fest. Eine tägliche Prognose benötigt für die Karte mindestens Tagesmaximum, Niederschlagsmenge oder Wetterzustand. Himmelsereignisse allein belegen keinen vollständigen Vorhersagetag.

## Einen weiteren Provider anbinden

1. Bestimme das Datenformat, die Einheiten, den Zeitbezug und die Abrufgrenzen der Quelle. Für einen anderen HTTP-Client genügt die [Schnittstelle für den Seitenabruf](html.md#den-client-austauschen).
2. Implementiere das Protokoll `Provider` aus [provider/__init__.py](../custom_components/kachelmannwetter_scraper/provider/__init__.py). `async fetch(now)` liefert einen normalisierten `Report` für genau einen Standort oder einen `ProviderError` mit stabilem Fehlercode und optionaler UTC-Wartefrist. Die Datentypen stehen in [models.py](../custom_components/kachelmannwetter_scraper/models.py).
3. Reiche eine bestehende `aiohttp.ClientSession` von HA ein. Setze feste Ziele, Grenzen für Zeit und Größe und prüfe Antworten vor dem Speichern. Verschiebe Datei- oder rechenintensive Parserarbeit in einen Worker. Führe keine HTTP-Aufrufe aus Entitätsmethoden aus.
4. Registriere den Provider in `provider_for`, der Quellenauswahl des Config Flow, den Übersetzungen und der Diagnose. Passe die unterstützten Felder und die Angabe der Herkunft an.
5. Lege neue, rechtmäßig nutzbare Testbeispiele ab. Prüfe Fehlerzustände, Zeitzonen und die tatsächliche Zahl der Aufrufe. Stelle sicher, dass `parse_document(as_document(report), report.location)` den normalisierten Bericht verlustfrei wiederherstellt.

Die vollständigen Listen zulässiger Schlüssel und kanonischer Einheiten stehen in [fields.py](../custom_components/kachelmannwetter_scraper/fields.py).
