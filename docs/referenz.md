# Vergleich mit der Meteologix-Integration

Untersucht wurde [globus243/kachelmannwetter-ha, v1.0.0][ref] vom 16. August 2026,
Commit `e51acd5568f288de16312e4337f8c52a6a5beb8b`. Die Analyse vom 31. Dezember 2026 beruht auf dem veröffentlichten Quellcode, den Übersetzungen und der README. Für diesen Vergleich gab es weder API-Aufrufe noch einen Test mit einem Meteologix-Konto.

**Die Referenz kann pro Standort 52 bis 95 Entitäten anlegen.** Davon sind 50 Sensoren, eine Wetterentität und ein Binärsensor fest vorgesehen. Vier weitere Analysesensoren und bis zu 39 Stationssensoren hängen von der Konfiguration und den Daten beim Start ab. Die [Sensoreinrichtung][setup], die [Wetterentität][weather] und der [Binärsensor][binary] bestimmen diese Anzahl. Die Übersetzungen bestätigen die 93 unterschiedlichen Sensorschlüssel.

**Offlineprüfung der Referenz.** Mit Home Assistant Core 2026.10.4 und 2026.12.4 wurden die drei Plattformfunktionen `async_setup_entry` direkt mit künstlichen Coordinator-Daten aufgerufen. Ohne konfigurierte Station und ohne optionale Analysefelder entstanden 52 Entitäten. Mit einer Station, die nur Temperatur lieferte, waren es 58. Mit konfigurierter Station und leerer Stationsantwort waren es 91. Mit allen Feldern waren es 95. Geprüft wurden die eindeutigen IDs, Gerätekennungen, Übersetzungsschlüssel und die Einheiten und Klassen der Sensoren. Das [Prüfskript](../scripts/check_reference.py) erzeugt die Referenzobjekte ohne Netzwerkzugriff und vergleicht sie mit den Zeilen weiter unten. Die [Testanleitung](testbericht.md#referenzmatrix) beschreibt die Wiederholung.

In `kachelmannwetter_scraper` gibt es für **94 der 95 möglichen Entitäten** eine fachliche Entsprechung, sofern die gewählten Gruppen aktiv sind und eine lokale Datei die erforderlichen Werte enthält. Das API-Restkontingent entfällt. Die Diagramme von Kachelmannwetter und daraus berechnete Größen decken bis zu **32** der 95 Schlüssel ab, DWD Open Data bis zu **58**. Das sind Zuordnungen von Feldern. Ein konkretes Modell kann einzelne Werte auslassen. Die [README](../README.md) beschreibt die Einrichtung und die Grenzen des Datenbezugs.

## Architektur und Betrieb der Referenz

| Aspekt | Befund im untersuchten Stand |
|---|---|
| Paket | Domain `kachelmannwetter`, `service`, `cloud_polling`, keine zusätzlichen Python-Pakete. Die [hacs.json][hacs] nennt Home Assistant 2025.1.0 als Mindestversion. Die [CI][ci] führt Hassfest und HACS Validation mit Ausnahme von `brands` aus. Siehe auch das [Manifest][manifest]. |
| Einrichtung | Der [Config Flow][flow] fragt API-Key und Koordinaten ab. HA liefert die Vorgabewerte für die Koordinaten. `current` muss funktionieren. Die API-Fehler führen zu `invalid_auth`, `location_forbidden` oder `cannot_connect`. Danach prüft der Flow Duplikate über `{lat:.4f}_{lon:.4f}`. |
| Stationswahl | [Schritt zwei][flow] bietet Stationen aus einer Suche mit 25 km Radius an, einschließlich Entfernung und Genauigkeit. Vorgabe ist die erste Station oder `No weather station`, falls die Suche nichts ergibt oder fehlschlägt. Der Eintrag speichert bei Auswahl Stations-ID und Namen. Der Titel lautet `Kachelmannwetter`. Es gibt keinen Options Flow. |
| HTTP | Der [Client][api] verwendet die HA-ClientSession, GET mit `X-API-Key`, metrische Einheiten, 30 Sekunden Timeout und JSON. Er liest Limits und `x-ratelimit-retry-after`. HTTP 401, 403 und 429 behandelt er gesondert. Er zeigt die Wartefrist in der Fehlermeldung zu 429 an. Eine eigene Backoff-Steuerung fehlt. |
| Datenmodell | [`KmwData`][coordinator] bündelt Client, Standort, optionale Station und sieben bzw. acht `DataUpdateCoordinator`-Instanzen in `ConfigEntry.runtime_data`. Jede hält das JSON eines Endpunkts als Dictionary. Der Coordinator übersetzt `KmwError` in `UpdateFailed`. Die Entitäten interpretieren die einzelnen Felder. |
| Start und Ende | [`async_setup_entry`][init] lädt die aktuelle Analyse zuerst mit `async_config_entry_first_refresh`. Die übrigen Endpunkte werden parallel per `async_refresh` geladen. Das Setup leitet an `sensor`, `binary_sensor` und `weather` weiter. Der Zeitplan wird beim Entladen abgemeldet, die Plattformen werden entladen. |
| Geräte | Die [Standortentitäten][setup] gehören zum Dienstgerät `Kachelmannwetter` mit Hersteller `Meteologix AG`, Modell `Kachelmannwetter API v2` und Kennung `(DOMAIN, entry_id)`. Die Station hat ein zweites Dienstgerät `Weather station <Name oder ID>` mit Modell `Station <ID>` und Kennung `(DOMAIN, entry_id + "_station")`. Der Scraper bündelt die Entitäten eines Standorts auf einem Gerät. |
| Übersetzungen | [`strings.json`][strings] und [`translations/en.json`][en] stimmen bytegenau überein. [`translations/de.json`][de] enthält die deutschen Texte. Übersetzt sind beide Formularschritte, die Fehler, der Duplikatabbruch und die Sensoren. Gerätenamen und der Eintrag für die abgewählte Station stehen direkt im Python-Code. |

### Aktualisierung

Die [Intervallkonstanten][intervals] und die [Einrichtung][init] ergeben folgenden Sollplan für die Referenz. Die Zahlen sind rechnerische Werte bei durchgehend aktivem Standort und aktivierten Entitäten.

| Daten | Intervall | Abrufe je 24 Stunden |
|---|---:|---:|
| Analyse `current` | 10 min | 144 |
| Station, falls konfiguriert | 10 min | 144 |
| `advanced/1h` | 30 min | 48 |
| `advanced/3h` | 1 h | 24 |
| `advanced/6h` | 3 h | 8 |
| `3day` mit ECMWF | 1 h | 24 |
| `trend14days` | 3 h | 8 |
| `astronomy` | 12 h | 2 |

Die [Referenz-README][budget] veranschlagt mit Station 402 Abrufe pro Tag plus 16 für die beiden vollständigen Aktualisierungen um 00:05 und 12:05 Uhr lokaler HA-Zeit. Start, manuelle Aktualisierungen und einzelne [Mondtermine][astrologic] können weitere Abrufe auslösen. Im lokalen Import des Scrapers fallen je Aktualisierung **0 HTTP-Anfragen** an.

## Vergleichsmatrix aller Entitäten

Die Spalten vor „Umsetzung im Scraper“ beschreiben die **Referenz**. Die ID-Endung ergänzt `<entry_id>_` zur `unique_id`. So wird z. B. aus `current_temp` die Kennung `<entry_id>_current_temp`. Die sichtbare `entity_id` kann von Sprache, Gerätename und Registry abhängen. Die Namen stehen ohne Gerätepräfix in der Reihenfolge [Deutsch][de] und [Englisch][en]. `M` steht für `measurement`, ein Strich für keine gesetzte Einheit oder Klasse.

Die Spalte „Umsetzung im Scraper“ nennt den entsprechenden Schlüssel für den lokalen Import. Ein Schlüssel steht für die gleiche fachliche Größe, ohne eine identische API-Antwort, Attributstruktur oder automatisch übernommene Registry-ID zu versprechen. Bei Prognosen verzichtet der Scraper auf die State Class `measurement`. Wo Herkunft oder Zeitbezug fehlen, bleibt die Zuordnung offen. Modellprognosen und Stationsmessungen werden getrennt geführt.

Die Spalte „Kachelmannwetter“ nennt die Herkunft im Web- und HTML-Modus. „Kompakt“ bezeichnet die stündliche Modellreihe. „Trend“ bezeichnet Tageswerte. Bei „Trend / Kompakt“ hat der Trend Vorrang vor vollständigen Kompakttagen. Die Referenz verwendet für aktuelle Werte eine Analyse, der Scraper die passende Modellstunde. Rückblickende Modellmengen sind keine Messungen. Die Gesamtbewölkung kann fehlen, auch wenn Wolkenschichten vorliegen. Die Anzahl der Hitzetage setzt 14 zentrale Tageshöchstwerte voraus.

Die letzte Spalte zeigt, welche Entsprechungen der optionale DWD-Provider liefern kann. MOSMIX bezeichnet eine Modellvorhersage, POI eine Messung aus der Stationsdatei und „Berechnet“ eine lokale Ableitung. Ein Strich bedeutet, dass es diese Entität im DWD-Modus nicht gibt. Einzelne Meldetermine können auch bei unterstützten Feldern fehlen. Die DWD-Wetterentität zeigt das Modell und ordnet dem Wettercode einen HA-Zustand zu.

### Wetter und Tag/Nacht · 2

Die [Wetterentität][weather] trägt den Gerätenamen. Die [Referenz-README][features] nennt `weather.kachelmannwetter` als Beispiel. Der [Binärsensor][binary] liest `data.isDay.value` aus der Analyse und erhält das Symbol `mdi:theme-light-dark`. Ein fehlender Wert bleibt unbekannt.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `weather` | Kachelmannwetter | – | – | – | `weather` | Kompakt / Trend | MOSMIX |
| `is_day` | Tag / Day | – | – | – | `is_day` | Berechnet | Berechnet |

**Aktueller Zustand.** [`KmwWeather`][weather] nutzt `weatherSymbol` und `isDay`. Die [Zuordnung][conditions] berücksichtigt Nachtvarianten, Ziffern am Ende und Schlüsselwörter. Sie liefert unter anderem `sunny`, `clear-night`, `partlycloudy`, `cloudy`, `fog`, `rainy`, `pouring`, `lightning-rainy`, `snowy`, `snowy-rainy` und `windy`. Ein unbekanntes Symbol kann `None` ergeben. Hinzu kommen Temperatur und Taupunkt in °C, relative Feuchte und Bewölkung in %, Luftdruck in hPa, Wind und Böen in m/s und Windrichtung in Grad. Die Niederschlagseinheit ist mm. Zusätzliche Attribute sind `model_run_<Reihe>` und, sofern vorhanden, `resolution_<Reihe>` für `1h`, `3h`, `6h` und `trend`.

**Stündliche Vorhersage.** [`async_forecast_hourly`][hourly] kombiniert [drei Zeitreihen][features]. Die erste liefert 24 Stunden in einstündiger Auflösung. Daran schließen die 3-Stunden-Reihe bis Stunde 120 und die 6-Stunden-Reihe bis Stunde 240 an. Die Routine vergleicht sortierte Zeitstempel mit einheitlichem UTC-Offset als Zeichenketten. Die Einträge enthalten Zeitstempel, Zustand, Temperatur, Taupunkt, Druck, Feuchte, Wind, Böe, Windrichtung, Bewölkung und Niederschlag. Das Standardfeld für die Niederschlagswahrscheinlichkeit fehlt hier. Die [Zusatzfelder][extras] der Stundenzeilen sind `is_day`, `weather_symbol`, `wmo_code`, `cloud_coverage_low`, `cloud_coverage_medium`, `cloud_coverage_high`, `global_radiation`, `sun_hours`, `prec_6h`, `prec_12h`, `prec_24h`, `prec_total`, `snow_amount`, `snow_amount_6h`, `snow_amount_12h`, `snow_amount_24h`, `snow_height`, `temp_min_6h`, `temp_max_6h`, `temp_min_12h`, `temp_max_12h`, `wind_gust_3h`.

**Tägliche Vorhersage.** [`async_forecast_daily`][daily] nimmt die Trendtage und ergänzt fehlende Daten aus der Dreitagesprognose. Bei gleichem Datum hat der Trend Vorrang. Die Zeit basiert auf `timeZone` des Trends oder der Dreitagesprognose, ersatzweise UTC. Der Code sortiert das Ergebnis und begrenzt die kombinierte Liste nicht ausdrücklich auf 14 Einträge. Beide Quellen liefern Datum, Zustand, Maximum, Minimum, Niederschlag, Wahrscheinlichkeit, Böe und Bewölkung. Im Trend stammen Niederschlagsmenge und -wahrscheinlichkeit aus `prec` und `precProb1mm`. Bewölkungsachtel werden mit 12,5 in Prozent umgerechnet. In der Dreitagesreihe sind es `precCurrent`, `precProb` und `cloudCoverage`. Dazu kommen Windgeschwindigkeit und -richtung. Die verschiedenen Wahrscheinlichkeitsschwellen müssen bei einem Vergleich berücksichtigt werden.

- [Zusatzfelder der Dreitagesreihe][extras] sind `weather_symbol`, `sun_hours`, `prec_prob_10mm`, `risks`.
- [Zusatzfelder des Trends][extras] sind `weather_symbol`, `weekday`, `is_weekend`, `temp_max_low`, `temp_max_high`, `temp_min_low`, `temp_min_high`, `prec_low`, `prec_high`, `prec_prob_10mm`, `prec_type`, `prec_intensity`, `prec_word`, `wind_gust_low`, `wind_gust_high`, `sun_hours`, `sun_hours_relative`, `sun_hours_low`, `sun_hours_high`, `sun_max_pos`, `cloud_word`, `thunderstorm`.

Die [Wetterentität][weather] hört auf die fünf Vorhersage-Coordinatoren und benachrichtigt mit `async_update_listeners` die Abonnenten von `daily` und `hourly`. Für `weather.get_forecasts` sind die beiden Vorhersagemethoden maßgeblich. Das Attribut `forecast` des Trendsensors ist davon unabhängig.

### Aktuelle Analyse · 14 feste und 4 optionale Sensoren

[`CURRENT_SENSORS`][current] definiert die ersten 14 Sensoren. [`KmwCurrentSensor`][curlogic] liest `data.<Feld>.value`. Sofern vorhanden, übernimmt er `dateTime` als `measured_at` sowie `source`. `snowHeight` wird von Metern in Zentimeter umgerechnet. `snowAmount` ist das Wasseräquivalent in mm. Die Niederschlagswerte der Analyse beziehen sich auf die Gegenwart bzw. zurückliegende Zeiträume.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `current_temp` | Temperatur / Temperature | °C | `temperature` | M | `temperature` | Kompakt | MOSMIX |
| `current_dewpoint` | Taupunkt / Dew point | °C | `temperature` | M | `dew_point` | Kompakt | MOSMIX |
| `current_humidityRelative` | Luftfeuchtigkeit / Humidity | % | `humidity` | M | `humidity` | Kompakt | Berechnet |
| `current_pressureMsl` | Luftdruck / Pressure | hPa | `atmospheric_pressure` | M | `pressure_msl` | Kompakt | MOSMIX |
| `current_windSpeed` | Windgeschwindigkeit / Wind speed | m/s | `wind_speed` | M | `wind_speed` | Kompakt | MOSMIX |
| `current_windGust` | Windböen / Wind gusts | m/s | `wind_speed` | M | `wind_gust` | Kompakt | MOSMIX |
| `current_windDirection` | Windrichtung / Wind direction | ° | – | – | `wind_direction` | Kompakt | MOSMIX |
| `current_cloudCoverage` | Bewölkung / Cloud coverage | % | – | M | `cloud_coverage` | Kompakt | MOSMIX |
| `current_prec1h` | Niederschlag (1h) / Precipitation (1 h) | mm | `precipitation` | M | `precipitation_1h` | Berechnet | MOSMIX |
| `current_sunHours` | Sonnenschein (1h) / Sunshine (1 h) | h | – | M | `sun_hours_1h` | Kompakt | MOSMIX |
| `current_snowAmount` | Neuschnee (Wasseräquivalent) / Fresh snow (water equivalent) | mm | – | M | `snow_amount` | Kompakt | MOSMIX |
| `current_snowHeight` | Schneehöhe / Snow depth | cm | – | M | `snow_height` | Kompakt | – |
| `current_wmoCode` | WMO-Code / WMO code | – | – | – | `wmo_code` | – | MOSMIX |
| `current_weatherSymbol` | Wettersymbol / Weather symbol | – | – | – | `weather_symbol` | Kompakt | – |

Die folgenden vier Felder legt die [Einrichtung][setup] nur bei vorhandenem Schlüssel in der ersten Analyse an.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `current_precCurrent` | Niederschlag (aktuell) / Precipitation (current) | mm | `precipitation` | M | `precipitation_current` | – | – |
| `current_prec6h` | Niederschlag (6h) / Precipitation (6 h) | mm | `precipitation` | M | `precipitation_6h` | – | MOSMIX |
| `current_prec24h` | Niederschlag (24h) / Precipitation (24 h) | mm | `precipitation` | M | `precipitation_24h` | – | MOSMIX |
| `current_windGust3h` | Windböen (3h) / Wind gusts (3 h) | m/s | `wind_speed` | M | `wind_gust_3h` | – | MOSMIX |

### Nächste 24 Stunden · 5 Sensoren

Die [Aggregatbeschreibungen][agg] und [`KmwForecastAggSensor`][agglogic] verwenden alle numerisch lesbaren Werte aus `advanced/1h`, auch bei Lücken. Die Summen beruhen auf `precCurrent` und `globalRadiation`, die Extremwerte auf `windGust` und `temp`. Die Referenz rundet auf zwei Dezimalstellen. Für den Vergleich ist eine Globalstrahlungssumme in Wh/m² von der momentanen Leistung in W/m² zu unterscheiden.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `agg_prec_sum_24h` | Niederschlag nächste 24h / Precipitation next 24 h | mm | `precipitation` | M | `prec_sum_24h` | Berechnet | Berechnet |
| `agg_radiation_sum_24h` | Globalstrahlung nächste 24h / Global radiation next 24 h | Wh/m² | – | M | `radiation_sum_24h` | – | Berechnet |
| `agg_gust_max_24h` | Maximale Böe nächste 24h / Maximum gust next 24 h | m/s | `wind_speed` | M | `gust_max_24h` | Berechnet | Berechnet |
| `agg_temp_max_24h` | Höchsttemperatur nächste 24h / Maximum temperature next 24 h | °C | `temperature` | M | `temp_max_24h` | Berechnet | Berechnet |
| `agg_temp_min_24h` | Tiefsttemperatur nächste 24h / Minimum temperature next 24 h | °C | `temperature` | M | `temp_min_24h` | Berechnet | Berechnet |

### Dreitagesprognose · 12 Sensoren

Die [Tagesauswahl][date] vergleicht das Kalenderdatum in der Zeitzone der Antwort mit dem Datumsanteil von `dateTime`. Die drei [Wahrscheinlichkeitssensoren][prob] lesen `precProb`. Trotz der deutschen Bezeichnung „Regenwahrscheinlichkeit“ bezeichnet die englische Übersetzung Niederschlag. Regen allein erfordert ein gesondertes Datenfeld.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `day3_risks` | Wetterrisiken heute / Weather risks today | – | – | – | `risks_today` | – | – |
| `day3_prob_0` | Regenwahrscheinlichkeit heute / Precipitation probability today | % | – | M | `precip_probability_today` | Trend | – |
| `day3_prob_1` | Regenwahrscheinlichkeit morgen / Precipitation probability tomorrow | % | – | M | `precip_probability_tomorrow` | Trend | – |
| `day3_prob_2` | Regenwahrscheinlichkeit übermorgen / Precipitation probability day after tomorrow | % | – | M | `precip_probability_day_after_tomorrow` | Trend | – |
| `day3_tempMax_0` | Höchsttemperatur heute / Maximum temperature today | °C | `temperature` | M | `temp_max_today` | Trend / Kompakt | Berechnet |
| `day3_tempMin_0` | Tiefsttemperatur heute / Minimum temperature today | °C | `temperature` | M | `temp_min_today` | Trend / Kompakt | Berechnet |
| `day3_precCurrent_0` | Niederschlag heute / Precipitation today | mm | `precipitation` | M | `precipitation_today` | Trend / Kompakt | Berechnet |
| `day3_sunHours_0` | Sonnenstunden heute / Sunshine hours today | h | – | M | `sun_hours_today` | Trend / Kompakt | Berechnet |
| `day3_tempMax_1` | Höchsttemperatur morgen / Maximum temperature tomorrow | °C | `temperature` | M | `temp_max_tomorrow` | Trend / Kompakt | Berechnet |
| `day3_tempMin_1` | Tiefsttemperatur morgen / Minimum temperature tomorrow | °C | `temperature` | M | `temp_min_tomorrow` | Trend / Kompakt | Berechnet |
| `day3_precCurrent_1` | Niederschlag morgen / Precipitation tomorrow | mm | `precipitation` | M | `precipitation_tomorrow` | Trend / Kompakt | Berechnet |
| `day3_sunHours_1` | Sonnenstunden morgen / Sunshine hours tomorrow | h | – | M | `sun_hours_tomorrow` | Trend / Kompakt | Berechnet |

- [Wetterrisiken][risks] zählen die Listeneinträge und führen `date`, `risks` und gegebenenfalls `risks_tomorrow`. Die Referenz ersetzt in einer vorhandenen Tageszeile ein fehlendes Risikofeld durch eine leere Liste. Im Scraper darf nur eine ausdrücklich leere Liste einen bestätigten Wert null ergeben.
- [Wahrscheinlichkeiten][prob] tragen bei vorhandenen Feldern `dateTime`, `tempMax`, `tempMin`, `precCurrent`, `precProb1mm`, `precProb10mm`, `windSpeed`, `windGust`, `windDirection`, `sunHours`, `cloudCoverage`, `weatherSymbol` und `time_of_day`. Letzteres ist von der Recorder-Aufzeichnung ausgenommen.
- [Tageswerte][field] für Höchsttemperatur, Tiefsttemperatur, Niederschlag und Sonnenscheindauer ergänzen das Attribut `date`. Die [Einrichtung][setup] erzeugt diese vier Einzelwerte nur für heute und morgen. `RestoreSensor` hilft allen drei Tagesgruppen beim Neustart. Zwischengespeicherte Daten gelten nur für das passende Zieldatum.

### Trend für 14 Tage · 2 Sensoren

[`KmwTrendSensor`][trend] summiert die verfügbaren `prec`-Werte auf eine Dezimalstelle. Die Attribute lauten `run`, `next_run` und `forecast`. Die vollständige Liste `forecast` ist von der Recorder-Aufzeichnung ausgenommen. [`KmwTrendHeatDaysSensor`][trend] zählt Tage mit `tempMax` **größer oder gleich** 30 °C. Hinzu kommen `threshold` und `days` mit `date` und `temp_max`. Fehlende Tageswerte können die Referenzsumme oder die Zählung verkürzen.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `trend` | Regensumme 14 Tage / Precipitation total 14 days | mm | `precipitation` | – | `trend_precip_sum_14d` | Berechnet | – |
| `trend_hitzetage` | Hitzetage 14 Tage / Heat days in 14 days | d | – | – | `trend_heat_days` | Berechnet | – |

### Astronomie · 16 Sensoren

Elf der dreizehn [Zeitstempelsensoren][astrologic] suchen in `dailyData` jeweils das nächste Ereignis. Ein Timer schreibt den Zustand eine Sekunde nach dem Ereignis neu. Voll- und Neumond stehen auf der obersten Ebene der Antwort. Für sie fordert die Referenz beim Wechsel eine Aktualisierung an. Fehlt bei der erneuten Planung ein neuer zukünftiger Mondtermin und liegt der bisherige bereits zurück, wird nach einer Stunde erneut geprüft.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `astro_sunrise` | Nächster Sonnenaufgang / Next sunrise | – | `timestamp` | – | `next_sunrise` | – | Berechnet |
| `astro_sunset` | Nächster Sonnenuntergang / Next sunset | – | `timestamp` | – | `next_sunset` | – | Berechnet |
| `astro_transit` | Nächster Sonnenhöchststand / Next solar noon | – | `timestamp` | – | `next_solar_noon` | – | Berechnet |
| `astro_civilDawn` | Nächste bürgerliche Morgendämmerung / Next civil dawn | – | `timestamp` | – | `next_civil_dawn` | – | Berechnet |
| `astro_civilDusk` | Nächste bürgerliche Abenddämmerung / Next civil dusk | – | `timestamp` | – | `next_civil_dusk` | – | Berechnet |
| `astro_nauticalDawn` | Nächste nautische Morgendämmerung / Next nautical dawn | – | `timestamp` | – | `next_nautical_dawn` | – | Berechnet |
| `astro_nauticalDusk` | Nächste nautische Abenddämmerung / Next nautical dusk | – | `timestamp` | – | `next_nautical_dusk` | – | Berechnet |
| `astro_astronomicalDawn` | Nächste astronomische Morgendämmerung / Next astronomical dawn | – | `timestamp` | – | `next_astronomical_dawn` | – | Berechnet |
| `astro_astronomicalDusk` | Nächste astronomische Abenddämmerung / Next astronomical dusk | – | `timestamp` | – | `next_astronomical_dusk` | – | Berechnet |
| `astro_moonRise` | Nächster Mondaufgang / Next moonrise | – | `timestamp` | – | `next_moonrise` | – | – |
| `astro_moonSet` | Nächster Monduntergang / Next moonset | – | `timestamp` | – | `next_moonset` | – | – |
| `astro_nextFullMoon` | Nächster Vollmond / Next full moon | – | `timestamp` | – | `next_full_moon` | – | – |
| `astro_nextNewMoon` | Nächster Neumond / Next new moon | – | `timestamp` | – | `next_new_moon` | – | – |
| `astro_moonIllumination` | Mondbeleuchtung / Moon illumination | % | – | M | `moon_illumination` | – | Berechnet |
| `astro_moonPhase` | Mondphase / Moon phase | % | – | – | `moon_phase` | – | Berechnet |
| `astro_summary` | Tageslänge / Day length | h | `duration` | M | `day_length` | – | Berechnet |

Die [numerischen Sensoren][astronumbers] beziehen sich auf den lokalen Tag. `moonPhase` hat das Attribut `phase` mit `new_moon` bei 0, `waxing` unter 50, `full_moon` bei 50 und `waning` darüber. Die Tageslänge entspricht der Differenz zwischen Sonnenuntergang und Sonnenaufgang in Stunden, gerundet auf zwei Nachkommastellen. Attribute sind `next_full_moon`, `next_new_moon` und die von der Recorder-Aufzeichnung ausgenommene Tagesliste `days`.

### API-Diagnose · 1 Sensor

Der [Diagnosesensor][api_sensor] mit dem Übersetzungsschlüssel `api_requests_remaining` meldet den zuletzt gelesenen Header `X-RateLimit-Remaining`. `daily_limit` und `reset` beruhen auf den im [API-Client][api] gespeicherten Headern. Ein lokaler Dateiimport besitzt kein solches Kontingent.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `api_budget` | API-Requests übrig / API requests remaining | – | – | M | Entfällt | – | – |

### Optionale Station · bis zu 39 Sensoren

Die [Stationsbeschreibungen][station] und die [Einrichtung][setup] berücksichtigen Felder der ersten Stationsantwort. Zusätzlich sind `prec1h`, `prec6h`, `prec24h`, `tempMin1h` und `tempMax1h` vorgesehen. Bei leerer Stationsantwort entstehen alle 39 Sensoren. Ohne konfigurierte Station gibt es keine dieser Entitäten. [`KmwStationSensor`][stationlogic] hält den letzten Eintrag bei fehlendem Feld vor und kann ihn per `RestoreSensor` nach einem Neustart wiederherstellen. Das Attribut `measured_at` enthält die Messzeit. Die [Umrechnung][intervals] von Knoten in m/s verwendet den Faktor 0,514444.

| ID-Endung | Name DE / EN | Einheit | Device Class | State Class | Umsetzung im Scraper | Kachelmannwetter | DWD |
|---|---|---|---|---|---|---|---|
| `station_temp` | Temperatur / Temperature | °C | `temperature` | M | `station_temperature` | – | POI |
| `station_dewpoint` | Taupunkt / Dew point | °C | `temperature` | M | `station_dew_point` | – | POI |
| `station_wetBulbTemp` | Feuchtkugeltemperatur / Wet-bulb temperature | °C | `temperature` | M | `station_wet_bulb_temp` | – | – |
| `station_humidityRelative` | Luftfeuchtigkeit / Humidity | % | `humidity` | M | `station_humidity` | – | POI |
| `station_pressureMsl` | Luftdruck (QFF) / Pressure (QFF) | hPa | `atmospheric_pressure` | M | `station_pressure_msl` | – | POI |
| `station_pressure` | Luftdruck Stationshöhe (QFE) / Station pressure (QFE) | hPa | `pressure` | M | `station_pressure_qfe` | – | – |
| `station_pressureChange` | Drucktendenz (3h) / Pressure tendency (3 h) | hPa | – | M | `station_pressure_change` | – | Berechnet |
| `station_windSpeed` | Windgeschwindigkeit / Wind speed | m/s | `wind_speed` | M | `station_wind_speed` | – | POI |
| `station_windDirection` | Windrichtung / Wind direction | ° | – | – | `station_wind_direction` | – | POI |
| `station_windGust` | Windböen / Wind gusts | m/s | `wind_speed` | M | `station_wind_gust` | – | – |
| `station_windGust10m` | Windböen (10min) / Wind gusts (10 min) | m/s | `wind_speed` | M | `station_wind_gust_10m` | – | – |
| `station_windGust1h` | Windböen (1h) / Wind gusts (1 h) | m/s | `wind_speed` | M | `station_wind_gust_1h` | – | POI |
| `station_temp5cm` | Temperatur 5cm / Temperature 5 cm | °C | `temperature` | M | `station_temp_5cm` | – | POI |
| `station_temp5cmMin` | Temperatur 5cm Minimum / Temperature 5 cm minimum | °C | `temperature` | M | `station_temp_5cm_min` | – | POI |
| `station_tempMin` | Tiefsttemperatur (12h) / Minimum temperature (12 h) | °C | `temperature` | M | `station_temp_min_12h` | – | POI |
| `station_tempMax` | Höchsttemperatur (12h) / Maximum temperature (12 h) | °C | `temperature` | M | `station_temp_max_12h` | – | POI |
| `station_tempMin1h` | Tiefsttemperatur (1h) / Minimum temperature (1 h) | °C | `temperature` | M | `station_temp_min_1h` | – | – |
| `station_tempMax1h` | Höchsttemperatur (1h) / Maximum temperature (1 h) | °C | `temperature` | M | `station_temp_max_1h` | – | – |
| `station_snowHeight` | Schneehöhe / Snow depth | cm | – | M | `station_snow_height` | – | POI |
| `station_soilTemp10` | Bodentemperatur 10cm / Soil temperature 10 cm | °C | `temperature` | M | `station_soil_temp_10` | – | – |
| `station_soilTemp20` | Bodentemperatur 20cm / Soil temperature 20 cm | °C | `temperature` | M | `station_soil_temp_20` | – | – |
| `station_soilTemp80` | Bodentemperatur 80cm / Soil temperature 80 cm | °C | `temperature` | M | `station_soil_temp_80` | – | – |
| `station_soilTemp120` | Bodentemperatur 120cm / Soil temperature 120 cm | °C | `temperature` | M | `station_soil_temp_120` | – | – |
| `station_prec` | Niederschlag (Referenzzeitraum) / Precipitation (reference period) | mm | `precipitation` | M | `station_precipitation` | – | – |
| `station_prec10m` | Niederschlag (10min) / Precipitation (10 min) | mm | `precipitation` | M | `station_precipitation_10m` | – | – |
| `station_prec1h` | Niederschlag (1h) / Precipitation (1 h) | mm | `precipitation` | M | `station_precipitation_1h` | – | POI |
| `station_prec6h` | Niederschlag (6h) / Precipitation (6 h) | mm | `precipitation` | M | `station_precipitation_6h` | – | POI |
| `station_prec24h` | Niederschlag (24h) / Precipitation (24 h) | mm | `precipitation` | M | `station_precipitation_24h` | – | POI |
| `station_globalRadiation10m` | Globalstrahlung (10min) / Global radiation (10 min) | kJ/m² | – | M | `station_global_radiation_10m` | – | – |
| `station_globalRadiation1h` | Globalstrahlung (1h) / Global radiation (1 h) | kJ/m² | – | M | `station_global_radiation_1h` | – | – |
| `station_globalRadiation24h` | Globalstrahlung (24h) / Global radiation (24 h) | J/cm² | – | M | `station_global_radiation_24h` | – | – |
| `station_leafWet` | Blattnässe / Leaf wetness | % | – | M | `station_leaf_wet` | – | – |
| `station_soilHumidity10` | Bodenfeuchte 10cm / Soil moisture 10 cm | % | – | M | `station_soil_humidity_10` | – | – |
| `station_soilHumidity20` | Bodenfeuchte 20cm / Soil moisture 20 cm | % | – | M | `station_soil_humidity_20` | – | – |
| `station_soilHumidity30` | Bodenfeuchte 30cm / Soil moisture 30 cm | % | – | M | `station_soil_humidity_30` | – | – |
| `station_soilHumidity60` | Bodenfeuchte 60cm / Soil moisture 60 cm | % | – | M | `station_soil_humidity_60` | – | – |
| `station_soilWaterPot10` | Bodenwasserpotenzial 10cm / Soil water potential 10 cm | kPa | – | M | `station_soil_water_pot_10` | – | – |
| `station_soilWaterPot30` | Bodenwasserpotenzial 30cm / Soil water potential 30 cm | kPa | – | M | `station_soil_water_pot_30` | – | – |
| `station_soilWaterPot60` | Bodenwasserpotenzial 60cm / Soil water potential 60 cm | kPa | – | M | `station_soil_water_pot_60` | – | – |

Ein Messwert 5 cm **über** dem Boden ist fachlich von einer Bodentemperatur in einer bestimmten Tiefe zu trennen. Ebenso wenig sind QFE und QFF austauschbar. Beim DWD ist die [Druckänderung](datenquellen.md#berechnete-größen) eine Differenz zweier auf Meereshöhe reduzierter Stationswerte. Für `pressureChange` legt der Referenzcode die Bezugshöhe nicht fest. Die Stationstabelle setzt eine zugelassene Quelle mit geeigneten Messzeiten, Bezugshöhen, Tiefen und Intervallen voraus. Der reine Ortsname genügt dafür nicht.

## Lizenz und Nachweise

Die Tabelle dokumentiert die Bezeichnungen und technischen Schlüssel der Referenz. Die [MIT-Lizenz][license] der Referenz bezieht sich auf den Programmcode. Der Originalhinweis zu den hier dokumentierten Bestandteilen folgt unverändert.

```text
MIT License

Copyright (c) 2026 Tim Hartmann

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

[ref]: https://github.com/globus243/kachelmannwetter-ha/tree/e51acd5568f288de16312e4337f8c52a6a5beb8b
[hacs]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/hacs.json
[license]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/LICENSE
[ci]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/.github/workflows/validate.yml
[features]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/README.md#L47-L79
[budget]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/README.md#L81-L101
[manifest]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/manifest.json
[flow]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/config_flow.py#L16-L91
[api]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/api.py#L26-L106
[coordinator]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/coordinator.py#L19-L82
[init]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/__init__.py#L32-L119
[intervals]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/const.py#L12-L47
[conditions]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/const.py#L49-L112
[strings]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/strings.json
[en]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/translations/en.json
[de]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/translations/de.json
[binary]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/binary_sensor.py#L16-L50
[weather]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/weather.py#L122-L222
[extras]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/weather.py#L50-L119
[hourly]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/weather.py#L226-L270
[daily]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/weather.py#L272-L351
[setup]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L1098-L1253
[current]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L68-L203
[curlogic]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L538-L586
[station]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L205-L410
[stationlogic]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L589-L635
[agg]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L413-L467
[agglogic]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L638-L646
[date]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L513-L535
[prob]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L649-L731
[field]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L734-L804
[risks]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L807-L869
[trend]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L872-L919
[astrologic]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L922-L1009
[astronumbers]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L1012-L1063
[api_sensor]: https://github.com/globus243/kachelmannwetter-ha/blob/e51acd5568f288de16312e4337f8c52a6a5beb8b/custom_components/kachelmannwetter/sensor.py#L1066-L1095
