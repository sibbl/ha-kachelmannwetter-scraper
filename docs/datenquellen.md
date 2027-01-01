# Quellenprüfung und Berechnungen

Prüfstand 31. Dezember 2026.

## Kachelmannwetter und Meteologix

Die Integration liest die Diagramme der deutschen Vorhersageseite. [§ 2 Abs. 2 der Nutzungsbedingungen](https://kachelmannwetter.com/de/site/nutzungsbedingungen) untersagt automatisierte Zugriffe mit Software, Skripten und Robots. Die [robots.txt](https://kachelmannwetter.com/robots.txt) führt für `User-agent: *` unter anderem `/ajax_pub` und `/*/ajax_pub` als ausgeschlossen. Die beiden vom Browser nachgeladenen Diagramme liegen unter `/de/ajax_pub/`. Die Integration ruft die Robots-Datei im Betrieb nicht ab.

| Ansicht | Befund bei der Prüfung |
|---|---|
| Kompakt 1×1 | Die zunächst geladene Seite kann nur eine HTML-Hülle oder JavaScript-Zwischenseite enthalten. Im geladenen Diagramm stehen statische JavaScript-Arrays mit Temperatur, Taupunkt, Wind, Luftdruck, Feuchte, Niederschlag, Schnee, Sonne, Wolkenschichten, Symbolen und Modelllauf. |
| Stündliche Werte | Die Zeitstempel im Kompaktdiagramm liefern eine stündliche UTC-Achse. Eine weitere Anfrage pro Stunde der Vorhersage ist nicht nötig. Die Zahl der verfügbaren Stunden hängt vom Modelllauf ab. |
| 14-Tage-Trend | Separates Diagramm mit Tageswerten und Bandbreiten für Minimum, Maximum, Niederschlag, Sonne und Windböen. Nicht jeder Tag hat zentrale Temperaturwerte. |
| Ortsübersicht | Die Übersichtsseite kennzeichnete die Temperatur als berechnet und zeigte nur ganze Grad. Die Detailabfrage lieferte HTTP 403. Die Integration verwendet diese Angaben weder als Messung noch zum Ergänzen fehlender Modellstunden. |
| Stationswerte | Die Diagramme enthalten keine Messungen mit überprüfbarem Stationsbezug und Messzeit. Die Prüfung der Messwertseite endete bei HTTP 403 für eine nachgeladene Ressource. Der DWD-Modus bietet einen eigenen Stationsbericht. |
| Meteologix-API | Die [Referenz](referenz.md) benötigt einen API-Schlüssel. Diese Integration verwendet keine Meteologix-API. |

Der [technische Überblick](html.md) beschreibt die Reihen, Zeitbezüge, Abrufvarianten und Grenzen. Der [Testbericht](testbericht.md) unterscheidet den Live-Abruf von der lokalen Wiedergabe gespeicherter Antworten.

### Vorhandene freie Software

Untersucht wurden das [Referenzprojekt](https://github.com/globus243/kachelmannwetter-ha) und die öffentlich beschriebenen Zugänge folgender Projekte.

| Projekt | Was die Projektdokumentation zum Zugang sagt |
|---|---|
| [styler2go/kmw_integration](https://github.com/styler2go/kmw_integration) | API-Schlüssel, je nach Tarif eingeschränkte Standortzahl. |
| [manutoky/haKachelmannWetter](https://github.com/manutoky/haKachelmannWetter) | API-Schlüssel und bezahlter Zugang. |
| [maxboettinger/kachelmann-api](https://github.com/maxboettinger/kachelmann-api) | Python-Client mit kostenpflichtigem Schlüssel. |
| [styler2go/kmw-sdk](https://github.com/styler2go/kmw-sdk) | Eigenes Abonnement und Schlüssel. |
| [wneessen/go-meteologix](https://github.com/wneessen/go-meteologix) | Zugangsdaten des Meteologix-Kontos erforderlich. |
| [knrdl/kachelmannwetter-sonnenstunden-prometheus](https://github.com/knrdl/kachelmannwetter-sonnenstunden-prometheus) | Verweist auf einen inzwischen durch Robots ausgeschlossenen AJAX-Pfad. |
| [slayerofmadness/kachelmannwetter-hacs](https://github.com/slayerofmadness/kachelmannwetter-hacs) | Beschreibt die Registrierung für einen Schlüssel. Der aktuelle Tarif wurde nicht verifiziert. |

Die Integration besitzt eine eigene [Schicht für den Datenabruf](html.md#den-client-austauschen). Die aufgelisteten Projekte sind keine Laufzeitabhängigkeiten.

## DWD Open Data

Der [Deutsche Wetterdienst](https://www.dwd.de/copyright) nennt für seine frei zugänglichen Geodaten einschließlich Wetterinformationen mit Ortsbezug [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Die [Quellenhinweise](../custom_components/kachelmannwetter_scraper/NOTICE.md) liegen der Integration bei. Der Nutzer wählt DWD ausdrücklich aus.

Die Stationsauswahl wurde am 31. Dezember 2026 aus dem [Synop-Stationsverzeichnis](https://opendata.dwd.de/weather/weather_reports/stationlist_synoptic_germany.csv) und der Schnittmenge der Verzeichnisse [MOSMIX_L](https://opendata.dwd.de/weather/local_forecasts/mos/MOSMIX_L/single_stations/) und [POI](https://opendata.dwd.de/weather/weather_reports/poi/) gebildet. Sie enthält 206 fünfstellige Kennungen mit Präfix `10`. Ein Eintrag im Verzeichnis garantiert weder dauerhafte Verfügbarkeit noch eine vollständige Messgeräteausstattung. Nur die gewählte Kennung geht als Teil des Dateipfads an den DWD. Der DWD sieht bei einem Internetabruf außerdem die üblichen Verbindungsdaten.

Zur Pflege des Katalogs gibt es [scripts/stations.py](../scripts/stations.py). Speichere die oben verlinkte CSV und die beiden Verzeichnislisten unter den folgenden Namen. Das Skript arbeitet offline und gibt einen Vorschlag für die neue Stationsliste aus.

```sh
python -m scripts.stations stationlist_synoptic_germany.csv mosmix.html poi.html > stations-neu.json
diff -u custom_components/kachelmannwetter_scraper/provider/stations.json stations-neu.json
```

Prüfe neue und entfallene Kennungen vor der Übernahme. Identische Einträge werden zusammengefasst. Widersprüchliche Angaben zur gleichen Kennung, unzulässige Koordinaten oder eine leere Schnittmenge stoppen die Erzeugung. Mit den drei Eingaben vom Prüfdatum entstand die ausgelieferte Stationsliste bytegenau.

Für Leipzig-Holzhausen werden im vollständigen Zyklus genau zwei Dateien geladen.

1. [MOSMIX_L_LATEST_10471.kmz](https://opendata.dwd.de/weather/local_forecasts/mos/MOSMIX_L/single_stations/10471/kml/MOSMIX_L_LATEST_10471.kmz) enthält einen KML-Standort, den Ausgabetermin und Zeitreihen. Die Integration prüft die Station, die Zeitachse und die Längen der gelesenen Reihen. Sie interpretiert die Parameter gemäß [MetElementDefinition.xml](https://opendata.dwd.de/weather/lib/MetElementDefinition.xml).
2. [10471-BEOB.csv](https://opendata.dwd.de/weather/weather_reports/poi/10471-BEOB.csv) wird nur für die Gruppe Stationsmessungen geladen. Sie enthält mehrere Meldetermine. Die Integration prüft Stationskennung, UTC-Kennzeichnung, Zeilenlängen und Einheiten. Alle Messwerte stammen aus der jüngsten Zeile. Nur zur Berechnung der Druckänderung wird ein früherer Termin herangezogen.

Die Dateien ändern sich laufend. Die [Test-Fixtures](../tests/fixtures/) archivieren einen konkreten Stand. Die Integration lädt keine Verzeichnislisten im Betrieb. Sie akzeptiert weder beliebige URLs noch Weiterleitungen. Bei einem HTTP-Fehler oder einem ungültigen Prognosedokument unterbleibt der zweite Aufruf. Im Modus mit Station gilt ein Zyklus erst nach erfolgreicher Prüfung beider Produkte als erfolgreich. Fällt eines aus, bleibt der letzte gemeinsame Stand mit Fehlerkennzeichnung erhalten.

### Modellparameter und zeitlicher Bezug

| DWD-Feld | Abbildung |
|---|---|
| `TTT`, `Td`, `T5cm` | Lufttemperatur in 2 m, Taupunkt und Lufttemperatur in 5 cm Höhe. Kelvin minus 273,15 ergibt °C. 5 cm über Grund liefert keine Bodentemperatur in 5 cm Tiefe. |
| `E_TTT` | Absoluter Temperaturfehler in K als Unsicherheitsmaß. Daraus wird kein statistisches Konfidenzintervall konstruiert. |
| `TX`, `TN` | 12-Stunden-Extrema an den tatsächlichen Meldeterminen als Zusatzfelder in der Stundenprognose. |
| `PPPP`, `VV` | Reduzierter Druck in Pa geteilt durch 100 für hPa, Sichtweite in m geteilt durch 1.000 für km. |
| `FF`, `DD`, `FX1`, `FX3` | Wind in m/s, Richtung in Grad, Böenspitzen der zurückliegenden Stunde bzw. drei Stunden. |
| `N`, `Nl`, `Nm`, `Nh` | Bedeckungsgrad gesamt, unter 2 km, zwischen 2 und 7 km und über 7 km in %. |
| `RR1c`, `RR6c`, `RRhc`, `RRdc` | Zum signifikanten Wetter konsistente Niederschlagssumme über 1, 6, 12 oder 24 Stunden bis zum Zeitstempel. 1 kg/m² Wasser entspricht 1 mm. Mehrstündige Werte liegen nur für bestimmte Termine vor. |
| `RRS1c` | Schneefall der Stunde als Wasseräquivalent in mm. Eine Schneehöhe wird daraus nicht berechnet. |
| `wwP`, `wwL`, `wwT` | Wahrscheinlichkeit für Niederschlag, flüssigen Niederschlag einschließlich Nieselregen bzw. Gewitter in der am Zeitpunkt endenden Stunde. In den archivierten Daten war `wwT` durchgehend leer. |
| `PSd00` | Wahrscheinlichkeit eines positiven relativen Sonnenscheinanteils im zurückliegenden 24-Stunden-Fenster zum Meldetermin. Kein Wert für den Anteil sonniger Minuten der nächsten Stunde. |
| `SunD1`, `Rad1h` | Sonnenscheindauer in Sekunden geteilt durch 3.600 für Stunden. Energie in kJ/m² geteilt durch 3,6 für Wh/m². Bei einer Stunde Integrationszeit entspricht der Zahlenwert der mittleren Leistung in W/m². |
| `ww` | Signifikantes Wetter. Die unterstützten Codes werden auf HA-Zustände abgebildet. Bei unbekanntem Code bleibt der Zustand offen. |

Die Kennzeichen `-` in MOSMIX und `---` in POI bedeuten fehlende Angaben. Modelltemperatur und Stationsmessung können sich wegen Datenart, Messort und Zeitschritt unterscheiden. Für aktuelle DWD-Daten wählt die Integration die letzte volle Stunde. Die nächste Prognosestunde beginnt im Kartenabruf mit dem darauffolgenden Zeitstempel.

MOSMIX_L kennt auch `wwPd` und `Rd10`. Im geprüften Lauf endeten diese 24-Stunden-Fenster für Niederschlag um 00 und 12 Uhr UTC bzw. um 06 und 07 Uhr UTC. Keiner dieser Termine deckt den lokalen Kalendertag in Leipzig ab. Die Felder werden deshalb nicht als Wahrscheinlichkeit für heute, morgen oder übermorgen übernommen. `wwF` bezeichnet gefrierenden Regen und ist keine Frostwahrscheinlichkeit.

### Berechnete Größen

- **Druckänderung über drei Stunden** ist der aktuelle Wert der Spalte `pressure_reduced_to_mean_sea_level` abzüglich des Werts genau drei Stunden zuvor, beide in hPa. Die Integration sucht den früheren UTC-Zeitstempel ausdrücklich, auch über Mitternacht und bei unsortierten Zeilen. Fehlt einer der beiden Werte, gibt es keine Differenz. Der Sensor trägt `source: calculated`, `pressure_reference: mean_sea_level`, `period_start` und `measured_at`. Er gibt die Änderung des auf Meereshöhe reduzierten Luftdrucks wieder. Eine Tendenz des Drucks auf Stationshöhe lässt sich daraus nicht ablesen.
- **Luftfeuchte im Modell** folgt der Magnus-Näherung über Wasser für Temperatur `T` und Taupunkt `Td`. Mit `f(x) = 17,62 × x / (243,12 + x)` ergibt sich `100 × exp(f(Td) − f(T))`, auf 100 % begrenzt. Eine separat gemeldete Stationsfeuchte bleibt unverändert.
- **Gefühlte Temperatur im Schatten** nach der Steadman-Näherung mit Temperatur in °C, Wind `v` in m/s und Wasserdampfdruck `e` in hPa. Es gilt `AT = T + 0,33 × e − 0,70 × v − 4,00` und `e = (rF / 100) × 6,105 × exp(17,27 × T / (237,7 + T))`. Sonneneinstrahlung und individuelle Faktoren sind darin nicht enthalten.
- **Windrichtung** wird als internationaler 16-teiliger Kompass aus dem Gradwert abgeleitet. Nord entspricht 0° oder 360°. Der Zustand für Automationen ist eine kleingeschriebene englische Abkürzung, beispielsweise `ne`. Das Frontend zeigt dafür auf Deutsch „NO“ und auf Englisch „NE“.
- **Sonnenereignisse und Dämmerungen** berechnet Astral mit den Standortkoordinaten der MOSMIX-Datei. Mangels astronomischer Nacht können einzelne Dämmerungen ausfallen. Die Tageslänge ist der Abstand zwischen Aufgang und Untergang. Die ungefähre Mondphase stammt von `astral.moon.phase` auf einer Skala von 0 bis 28. Mit `p = Phase / 28` ergibt sich der beleuchtete Anteil näherungsweise aus `50 × (1 − cos(2πp))` Prozent. Exakte Mondaufgangs-, Untergangs-, Neu- und Vollmondtermine erfordern eigene Daten.
- **Tagesextreme der Temperatur** stammen aus allen stündlichen Momentanwerten ab Ortsmitternacht bis ausschließlich zur nächsten Ortsmitternacht. Bei Niederschlag, Sonnenscheindauer und Stundenböen zählen die am jeweiligen Zeitstempel endenden Perioden einschließlich der nächsten Mitternacht. Ein DWD-Tagessymbol steht für die Wetterlage um 12 Uhr Ortszeit. Eine tägliche Niederschlagswahrscheinlichkeit lässt sich aus unverbundenen Stundenwahrscheinlichkeiten nicht zuverlässig ermitteln und wird deshalb nicht abgeleitet.
- **Rollierende Summen** nutzen die nächsten 1, 3, 6, 12 oder 24 Stundenabschlüsse auf der UTC-Zeitachse. Die 24-Stunden-Summe und ein lokaler Kalendertag können verschieden sein. Vollständig angelieferte Tagesfelder haben Vorrang. Pro Tag und Feld müssen bei einer Berechnung alle nötigen Stunden vorliegen.
- **Trend** umfasst höchstens 14 Kalendertage ab heute. Fehlt für heute eine Wetterprognose, kann der Zeitraum stattdessen morgen beginnen. Die Niederschlagssumme benötigt 14 Tagesmengen, die Anzahl heißer Tage 14 Tagesmaxima. Ein heißer Tag hat mindestens 30 °C. MOSMIX_L liefert dafür keine ausreichende Dauer.

Weitere Einschränkungen, geprüfte Werte und Herkunft der Testdaten stehen im [Testbericht](testbericht.md).
