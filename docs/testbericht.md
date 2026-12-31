# Tests der Versionen 0.1.0 und 0.1.1

Prüfdatum 31. Dezember 2026. Alle Uhrzeiten im Bericht sind UTC. Für Leipzig gilt an diesem Datum MEZ, also UTC+1.

**Kein Live-Test von Kachelmannwetter.** Die [Quellenprüfung](datenquellen.md) ergab keinen verifizierten freien Zugang für regelmäßige automatische Abrufe. Tests mit Live-Wetterdaten beziehen sich ausschließlich auf DWD Open Data für **Leipzig-Holzhausen, WMO 10471**. Die automatisierten Tests für **Musterstadt** verwenden ausdrücklich gekennzeichnete lokale Testdaten.

## Auslieferung

Das öffentliche Paket **0.1.1** enthält die unveränderten Wetterprovider, Berechnungen und HA-Plattformen aus 0.1.0. Neu sind Hinweise zur Nutzung auf eigene Verantwortung und zum Datenverkehr in beiden Sprachen. Die Projektlizenz und [die Hinweise zu Datenschutz und Haftung](../custom_components/kachelmannwetter_scraper/NOTICE.md) liegen direkt im Installationsordner. Die folgenden Live-Messungen und Langzeittests stammen aus der Entwicklung von 0.1.0. Die Beispielkonfiguration verwendet in der öffentlichen Fassung den fiktiven Ort Musterstadt und für die Entfernungssuche die Koordinaten der öffentlichen DWD-Station 10471.

Das [Build-Skript](../scripts/package.py) nimmt ausschließlich die vorgesehenen 29 Dateien auf. Der [Pakettest](../tests/test_distribution.py) legt zusätzlich lokale Testdateien an, prüft deren Ausschluss und weist symbolische Verknüpfungen anstelle einer Paketdatei zurück. Der [Diagnosetest](../tests/test_diagnostics.py) prüft die Liste der freigegebenen Felder.

### Erneute Prüfungen für 0.1.1

| Home Assistant | pytest auf macOS mit Python 3.14.11 | Isolierter Container mit lokalem Wetterbericht, erster Abruf → automatischer Abruf |
|---|---|---|
| 2026.12.4 | 226 bestanden, fünf Warnungen aus HA und `backoff` | 19:31:06 → 19:32:01 |
| 2026.10.4 | 224 bestanden, zwei Tests für den erst später eingeführten Marketplace übersprungen | 19:32:35 → 19:33:27 |

Die Testabdeckung einschließlich Verzweigungen betrug unter 2026.12.4 **98,76 % insgesamt und 100 % für die Provider**. Ruff, mypy, die Prüfung der festgeschriebenen Abhängigkeiten, actionlint und Hassfest bestanden. Der lokale HACS-Test installierte aus dem simulierten Hauptzweig und dem simulierten Release jeweils alle 29 Dateien.

Beide Container verwendeten das unten genannte ZIP. In der gestoppten Testinstanz wurde das Alter des Cache kontrolliert vorgegeben. Der Timer lief mit dem regulären Mindestintervall von 60 Minuten. Beide Tests prüften Einrichtung, Optionen, 141 Entitäten pro Testort, 48 Stunden und 14 Tage Vorhersage, native Karten und Mushroom, Neustart, zweiten Ort, Ausfall und Wiederherstellung. Es gab **keine Wetteranfragen**, keine Fehler und keine Hinweise auf blockierende Aufrufe in den Logs. Die Werte für Musterstadt waren synthetisch.

Gitleaks 8.30.1 fand im Quellstand und im Installationsarchiv keine Zugangsdaten. Eine zusätzliche Prüfung auf private Kennungen, Adressen, lokale Pfade und Bildmetadaten ergab ebenfalls keine Treffer. Diese Prüfungen gelten für die geprüften Dateien. Eigene Konfigurationen und Diagnoseexporte müssen vor jeder Weitergabe separat geprüft werden.

SHA-256 des [Installationspakets 0.1.1](https://github.com/sibbl/ha-kachelmannwetter-scraper/releases/download/0.1.1/ha-kachelmannwetter-scraper-0.1.1.zip)

```text
ca2880c1dd8cc3275a1ade9a49c0e41574e217704bd877b4f702984ede4dc4a3  ha-kachelmannwetter-scraper-0.1.1.zip
```

## Was womit geprüft wurde

| Bereich | Tatsächlich verwendete Umgebung |
|---|---|
| Referenz | Quellstand `e51acd5`, Offline-Erzeugung der Referenzentitäten mit künstlichen Coordinator-Daten in Core 2026.10.4 und 2026.12.4. [Ergebnisse und Matrix aller 95 Entitäten](referenz.md). |
| Verarbeitung | Zwei Originalprodukte des DWD und zwei gekürzte JSON-Dateien aus unterschiedlichen Modellläufen unter [tests/fixtures](../tests/fixtures/). Weitere Eingaben wurden für die jeweiligen Grenzfälle künstlich erstellt. |
| Integration | Echte HA-Config-Entries, Gerätedatenbank, Entity Registry, Events, Serviceaufrufe und HA Storage in pytest. HTTP-Antworten nachgebildet, zusätzlich echte HTTP-Übertragungen über einen nur lokal erreichbaren Testserver. |
| Installation | Entpacken des lokalen ZIP in leere, temporäre HA-Konfigurationen. Lokale Quellarchive durchliefen den Installationscode von HACS und HA Marketplace mit simulierten GitHub-Antworten. |
| Oberfläche | Offizielle HA-Container 2026.10.4 und 2026.12.4, deutsche Oberfläche, Chrome über Playwright 1.66.1, native Wetterkarten und Mushroom 5.5.1. |
| CI | Lokale Ausführung von pytest, Ruff, mypy und Hassfest. Prüfung der Workflow-Dateien mit actionlint. Die Ergebnisse im GitHub-Dienst stehen getrennt unter [Actions](https://github.com/sibbl/ha-kachelmannwetter-scraper/actions). |

## DWD mit echtem Internetabruf

`python -m scripts.check_dwd` benutzte am 31.12.2026 um **16:04:22** den eigenständigen Provider mit `aiohttp`. Über `TraceConfig.on_request_start` wurden **zwei GET-Anfragen** gezählt. Eine lud die MOSMIX_L-Datei, die andere den POI-Stationsbericht. Es gab keine Weiterleitung. Die beobachteten Werte gehören zu zwei verschiedenen Zeitpunkten.

| Herkunft | Gültigkeit | Temperatur | Niederschlag der endenden Stunde |
|---|---|---:|---:|
| MOSMIX_L, Modelllauf 09:00 | 16:00 | 6,5 °C | 0,1 mm |
| POI, Messung Leipzig-Holzhausen | 15:00 | 8,2 °C | 0,0 mm |

Die archivierten Originalprodukte wurden separat gelesen und mit den Parserergebnissen verglichen. [Der Rohdatenvergleich](../tests/test_dwd.py) prüft die **28 eingelesenen MOSMIX-Reihen für alle 247 Zeitpunkte**. Dazu gehören die Zeitachse, `TTT` nach Umrechnung von Kelvin in °C und `RR1c` in mm. Für die Stationsdatei wurden **alle 25 Meldungen** einzeln eingelesen und jeweils die Messzeit und 20 Spalten positionsweise verglichen. Fehlende Werte mussten auch im Ergebnis fehlen. Die Prüfung umfasst damit auch Reihen wie `wwT`, für die im archivierten Beispiel kein Wert vorliegt.

- Alle 22 in der Datei möglichen Dreistundenpaare wurden mit der umgekehrt sortierten Eingabe und einem unabhängigen Vergleich der Dezimalzahlen geprüft. Der auf Meereshöhe reduzierte Luftdruck fiel am 31.12.2026 von 996,2 hPa um 12 Uhr auf 995,9 hPa um 15 Uhr. Der Sensor meldete **−0,3 hPa**. Die Differenz ist eine Berechnung aus zwei Stationsmeldungen. Bei fehlendem Anfangs- oder Endwert blieb sie unbekannt.
- Die Zeitreihe reicht von 31.12.2026 10:00 bis 10.01.2027 16:00. Um 16:04 lagen 240 zusammenhängende zukünftige Stunden und neun vollständige lokale Prognosetage vor.
- Für den **1. Januar 2027 in Leipzig** ergaben die stündlichen Modelltemperaturen ein Minimum von 3,4 °C und ein Maximum von 6,3 °C. Die am 1. Januar von 00:00 bis 23:00 UTC endenden Stundenperioden ergeben zusammen **2,9 mm**.
- Die rollierende Summe der nächsten 24 Stunden ab dem Abruf war **0,0 mm**. Die Summe für den unvollständigen 31. Dezember blieb offen. Der Unterschied folgt aus den unterschiedlichen Zeitfenstern.
- Die [reduzierte JSON-Datei](../tests/fixtures/10471.json) und das [Beispiel in der Formatbeschreibung](datenformat.md) wurden Feld für Feld mit den Originalprodukten verglichen. Die historischen Zeitstempel wurden beibehalten.

DWD-Daten © [Deutscher Wetterdienst](https://www.dwd.de/copyright), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Die Integration wählt Felder aus, konvertiert Einheiten und bildet Summen und Tageswerte. Die [Quellenhinweise](../custom_components/kachelmannwetter_scraper/NOTICE.md) gelten auch für die Testbeispiele.

## Isolierte Home-Assistant-Instanzen

Zum Einsatz kamen die offiziellen [Home-Assistant-Container](https://www.home-assistant.io/installation/linux#install-home-assistant-container) für zwei Versionen.

| Version | Image-Digest von `ghcr.io/home-assistant/home-assistant` |
|---|---|
| 2026.12.4, aktueller stabiler Stand am Prüftag | `sha256:c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea` |
| 2026.10.4, Mindestversion in `hacs.json` | `sha256:23f4dfbb69ce76315dbc4de7915504f1c2dcecd7ca2648113a493a385972e133` |

Für jeden Lauf erzeugt [scripts/smoke.py](../scripts/smoke.py) ein temporäres Verzeichnis, entpackt das Installationsarchiv, bindet nur dieses Verzeichnis nach `/config` ein und veröffentlicht den Port dynamisch unter `127.0.0.1`. Die lokale Anmeldung verwendet für jeden Container ein neues Zufallspasswort. Es werden weder ein bestehender HA-Server noch dessen Zugangsdaten benutzt.

Die Prüfungen erfolgen über echte HA-Schnittstellen. Der Test legt den Benutzer über das Onboarding an, richtet den Standort über den Config Flow ein und liest die Registry per WebSocket aus. Anschließend prüft er Zustände, die Antwort der nativen Diagnosefunktion und `weather.get_forecasts` mit beiden Prognosetypen. Er fordert eine manuelle Aktualisierung an, stoppt und startet denselben Testcontainer und prüft erneut. Beim Browserlauf werden die übrigen Onboarding-Schritte im temporären Verzeichnis übersprungen, damit keine weiteren Dienste eingerichtet werden.

### Live mit DWD Open Data

Die Station `10471` wurde über den Config Flow mit Stationsmessungen eingerichtet. Die Wetterentität hieß `weather.dwd_leipzig_holzhausen`. Die Temperatur auf der Wetterkarte stammt aus dem Modell. Jede Stationsmessung hat ihren eigenen Messzeitpunkt. Der Niederschlag gilt jeweils für die am genannten Zeitpunkt endende Stunde.

**Teststand 0.1.0, ZIP `5d2abed4…` unter HA 2026.12.4** · Beim Einrichten um **19:05:50** entstanden **100 Entitäten an einem Gerät**. Der Test zählte einen GET für MOSMIX_L und einen für POI. Die manuelle Aktualisierung und der anschließende Neustart lösten keinen weiteren Wetterabruf aus. Beide Prüfungen lieferten denselben Datenstand. Es gab keine Fehler oder Hinweise auf blockierende Aufrufe im Protokoll.

| Herkunft | Gültigkeit | Temperatur | Niederschlag | Weitere Werte |
|---|---|---:|---:|---|
| MOSMIX_L, Modelllauf 15 Uhr | 19 Uhr | 5,7 °C | 0,0 mm | Bewölkt, 243 zukünftige Stunden und zehn Tagesprognosen |
| POI, Station Leipzig-Holzhausen | 18 Uhr | 4,8 °C | 0,0 mm | 999,6 hPa auf Meereshöhe reduziert |
| Berechnet aus zwei Stationsmeldungen | 15 bis 18 Uhr | – | – | Druckänderung **+3,7 hPa** gegenüber 995,9 hPa um 15 Uhr |

**Wie viele Entitäten hatten tatsächlich einen Wert?** Eine gesonderte Offlineprüfung lud den vollständigen gespeicherten DWD-Bericht in die HA-Testumgebung 2026.12.4. Die Uhr stand auf dem ursprünglichen Abrufzeitpunkt, ein weiterer Netzwerkabruf war gesperrt. Von den 100 registrierten Entitäten hatten **88 einen Zustand**, aufgeteilt in 22 Modellwerte einschließlich Wetterentität, 18 Stationsmessungen, 39 Berechnungen und neun Diagnosen. Keine Entität war `unavailable`. Die folgenden zwölf blieben `unknown`.

| Fehlende Eingabe beim Abruf | Betroffene Schlüssel |
|---|---|
| Einzelne Modellfelder fehlten zu diesem Termin | `precipitation_6h`, `precipitation_24h`, `sun_probability`, `thunderstorm_probability` |
| Keine Angabe in der jüngsten Stationsmeldung | `station_precipitation_24h`, `station_sun_hours_1h` |
| Stunden vor Beginn des Modelllaufs fehlten für den laufenden Tag | `condition_today`, `temp_min_today`, `temp_max_today`, `precipitation_today`, `sun_hours_today`, `wind_gust_today` |

Der Ausgangsdruck steht auch in der [archivierten POI-Datei](../tests/fixtures/10471.csv). Der [gekürzte Datenstand des Live-Tests](../tests/fixtures/10471-15z.json) enthält den Enddruck und alle 243 zukünftigen Temperatur- und Niederschlagswerte. Beim [erneuten Abspielen in HA](../tests/test_weather.py) stimmten alle Stundenwerte und Zeitstempel sowie die Minima und Maxima der zehn Tage mit der separaten Auswertung nach Leipziger Ortsdatum überein. Für den 1. Januar ergaben sich **3,5 bis 6,4 °C und 2,3 mm**.

Für den 1. bis 9. Januar liegen vollständige Tagesmengen vor. Der 10. Januar hat 24 Temperaturen, aber nur 23 abgeschlossene Niederschlagsstunden. Das Modell endet um 23 Uhr Ortszeit. HA lieferte für diesen Tag 1,4 bis 3,3 °C und ließ die Niederschlagsmenge offen. Für den vollständig abgedeckten und trockenen 4. Januar lieferte HA dagegen ausdrücklich 0,0 mm.

Die [Aufnahme der Wetterkarten](dwd-wetterkarten.png) entstand bei diesem Live-Test. Quelle © [Deutscher Wetterdienst](https://www.dwd.de/copyright), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), umgerechnet und zu Tageswerten zusammengefasst.

**Früherer unbeschleunigter DWD-Stundentest** · Dieser Lauf unter HA 2026.12.4 verwendete den Paketstand `8bd337da…` vor der Ergänzung der Druckänderung und hatte 99 Entitäten.

| Zeitpunkt | Vorgang | MOSMIX_L | POI | Prognose | GETs |
|---|---|---|---|---|---:|
| 17:05:16 | Einrichtung | 17 Uhr, 6,4 °C und 0,0 mm | 16 Uhr, 6,1 °C und 0,3 mm | 245 Stunden, 10 Tage | 2 |
| Direkt danach | Manuelle Aktualisierung und Neustart | Stand unverändert | Stand unverändert | 245 Stunden, 10 Tage | 0 |
| 18:05:18 | Automatischer Abruf | 18 Uhr, 6,0 °C und 0,0 mm | 17 Uhr, 5,4 °C und 0,0 mm | 244 Stunden, 10 Tage | 2 |

Die Zeitstempel im HA-Speicher liegen **3.601,317 Sekunden** auseinander. Die HA-Zeitstempelsensoren geben nur ganze Sekunden aus. Die Logprüfung zählte insgesamt **zwei GETs für MOSMIX_L und zwei für POI**. Die Logs enthielten weder Fehler noch Hinweise auf blockierende Aufrufe.

- Beide Antworten enthielten denselben 15-Uhr-Modelllauf. Die gespeicherten Stundenreihen stimmten vollständig überein. Nach einer Stunde entfiel der nun aktuelle Zeitpunkt aus der Liste der zukünftigen Stunden. Der letzte Prognosezeitpunkt war jeweils der 10.01.2027 um 22 Uhr.
- Der Sensor für die nächsten drei Stunden und die drei Einzelwerte auf der Karte ergaben bei beiden Abrufen zusammen 0,0 mm. Die zehn Tage umfassen den 1. bis 10. Januar 2027, jeweils ab Mitternacht in Leipzig. Der erste Zeitpunkt liegt am 31.12.2026 um 23 Uhr UTC. Für den 1. Januar ergaben sich **3,5 bis 6,4 °C und 2,3 mm**. Der archivierte 9-Uhr-Lauf enthält andere Prognosewerte.
- Ein weiterer isolierter Container übernahm mit dem ZIP von 0.1.0 nur den DWD-Eintrag und dessen unveränderten Cache von 18:05:18. Er erstellte **100 Entitäten an einem Gerät**, lieferte 244 Stunden und zehn Tage und benötigte **keine weitere Wetteranfrage**. Die neu hinzugekommene Druckänderung blieb beim Einlesen des alten Cache unbekannt. Der vorherige Datenstand enthielt nur den jüngsten Stationsdruck.

### Behobene Fehler und Regressionstests

- Eine überlange ungültige Zeitzone im JSON wird nun als ungültige Eingabe behandelt.
- Eine verspätete Antwort beim Neuladen löste einen zweiten Abruf aus. Ein Test reproduzierte dies sowohl bei einer erfolgreichen automatischen Aktualisierung als auch bei einer manuellen Aktualisierung mit HTTP 429. HA wartet jetzt vor dem Entladen auf das Ergebnis und dessen Speicherung. Die Wiederholung lieferte einen Lesevorgang bzw. die korrekt durchgesetzte dreistündige Sperrfrist. Entfernen hinterlässt weder Cache noch Timer.
- Ein Test mit 14 Sekunden verzögerter zweiter Antwort zeigte, dass eine relative Wartefrist zu früh enden konnte. Ein `Retry-After` in Sekunden läuft jetzt ab dem Empfang der Antwort. Nach 3.599 Sekunden blieb ein neuer Abruf gesperrt. Nach 3.600 Sekunden gelang er. HTTP 429 war in diesem Test simuliert.
- Bei leichter Bewölkung um 23 Uhr Ortszeit erschien das Tagsymbol, obwohl das Zusatzfeld `is_day` bereits den Wert `false` enthielt. Die Wetterentität liefert die Tag- und Nachtangabe jetzt auch im nativen Feld `is_daytime`. Zwei Regressionstests haben das mit lokalen Fällen und für jede ausgegebene Stunde der archivierten MOSMIX-Datei geprüft. Die korrigierte Darstellung wurde im Browser kontrolliert.

### Lokale Daten für Musterstadt

Die Wetterdatei ist eine synthetische Testeingabe. Die Werte sind keine Wetterauskunft für Musterstadt.

- Das ZIP wurde erkannt, der Config Flow richtete den Testort ein und die Registry zeigte alle **141 Entitäten auf einem Gerät**. Die Karte erhielt **48 Stunden** und **14 Tage**. Der Endpunkt für Diagnose enthielt keinen Ortsnamen.
- Beim Neustart war der zuvor gespeicherte Wert von **−2,5 °C** sofort wieder verfügbar. Erst zum fälligen Zeitpunkt übernahm HA automatisch **1,5 °C** aus einer neuen Datei. Die getrennte simulierte Station blieb bei −2,7 °C. Beide DWD-Anfragezähler blieben bei **null**.
- Die Oberfläche wurde zusätzlich in Chrome durchgeklickt. Die DWD-Auswahl zeigte 206 Einträge und schlug Leipzig-Holzhausen vor. Die Eingabe des Namensanfangs sprang zur passenden Station. Dieser Auswahldialog wurde ohne Abruf geschlossen. Die lokale Quelle wurde anschließend über die Oberfläche eingerichtet.
- Im Options Flow änderte der Browser den Namen auf „Umbenannter Testort“ und das Intervall auf 90 Minuten. Das Abwählen der Stationsgruppe reduzierte die Zahl von 141 auf 97. Nach der Rückkehr zum ursprünglichen Namen und Intervall sowie dem Wiederaktivieren der Stationsgruppe waren alle **141 ursprünglichen IDs** auf demselben Gerät zurück. Die Prüfung kontrollierte Eintragstitel, Anzeigenamen des Temperatursensors und die Registry in beiden HA-Versionen.
- Die [Abbildung aus dem Browser](wetterkarten.png) zeigt beide nativen Karten mit Testdaten. Die zwei Mushroom-Karten aus der README zeigten −2,5 °C und 0,6 mm. Verwendet wurde das separat heruntergeladene [Mushroom 5.5.1](https://github.com/piitaya/lovelace-mushroom/releases/tag/v5.5.1), dessen SHA-256 mit dem veröffentlichten Release-Asset verglichen wurde. Mushroom und Playwright sind keine Laufzeitabhängigkeiten der Integration.

Der **unbeschleunigte Lauf mit dem ZIP von 0.1.0 `5d2abed4…`** in HA 2026.12.4 begann um **18:05:15**. Nach dem Neustart las der automatische Timer um **19:05:16** die neue Datei mit 1,5 °C ein. Zwischen den beiden HA-Sensorzeitstempeln lagen **3.601 Sekunden**. Von 48 ursprünglichen Stunden lagen danach 47 in der Zukunft. Die Tagesprognose enthielt weiterhin 14 Tage. Die Protokollprüfung fand keine Fehler oder blockierenden Aufrufe.

### Ausfall und Wiederherstellung im Container

Der Test `--outage` lief mit dem **ZIP von 0.1.0** in beiden offiziellen HA-Containern. Er stellte nur im gestoppten Testcontainer die Zeitstempel des synthetischen Berichts und seines Cache-Eintrags ein. Zum ersten Neustart wurde der letzte erfolgreiche Abruf auf 59 Minuten und 15 Sekunden vor dem Start gesetzt. Die Konfiguration und das Mindestintervall von 60 Minuten blieben unverändert.

| HA-Version | Erster Abruf | Automatische Aktualisierung mit kontrolliertem Cache-Alter | Anschließende Ausfalltests |
|---|---|---|---|
| 2026.12.4 ohne Browser | 18:11:25 | 18:12:11 | Alle drei bestanden |
| 2026.10.4 ohne Browser | 18:12:30 | 18:13:16 | Alle drei bestanden |
| 2026.12.4 mit Browser | 18:12:54 | 18:13:44 | Alle drei bestanden |
| 2026.10.4 mit Browser | 18:13:15 | 18:14:05 | Alle drei bestanden |

Anschließend versuchte das Skript, dieselbe Ortskennung unter einem anderen Namen hinzuzufügen. Der Config Flow lehnte das Duplikat ab. Ein zweiter Testort erhielt ein eigenes Gerät mit 141 weiteren Entitäten. Die Schnittmenge der beiden Listen von Entity-IDs war leer. Das Skript rief `homeassistant.update_entity` für alle 282 Entitäten zusammen auf.

Dann simulierte das Skript in drei weiteren Starts einen Ausfall und die Rückkehr der Quelle für Musterstadt. Beim zweiten Testort blieben der Erfolgszeitpunkt, die Temperatur von −7,5 °C und die stündliche Prognose unabhängig vom ersten Standort verfügbar. Seine Warnung für veraltete Daten blieb aus.

| Datei und Cache beim Start | Tatsächlicher Zustand in HA |
|---|---|
| HTML statt einer gültigen JSON-Datei beim fälligen Abruf | `invalid_data`, ein Fehler, `stale` an. 1,5 °C und die Stundenprognose blieben aus dem vorherigen gültigen Stand verfügbar. |
| Sieben Stunden alter Bericht, nächste Wiederholung noch nicht fällig | Temperatur, Stationsmessung und Wetterentität waren `unavailable`. Der Diagnoseexport meldete den abgelaufenen Stand. Der Zeitpunkt des letzten Versuchs blieb unverändert. |
| Gültige Datei und fälliger Wiederholungsversuch | 2,5 °C, 48 Stunden, 14 Tage. Status `ok`, Fehlerzahl null und `stale` aus. |

Die beiden DWD-Anfragezähler blieben null. Die Logs enthielten weder Fehler noch Hinweise auf blockierende Aufrufe. Erwartete Warnungen betreffen die Testoption `--skip-pip`, die Erkennung einer Custom-Integration und den absichtlich herbeigeführten Quellenausfall. Ein erster Versuch mit einem Modelllauf nach dem künstlichen Erfolgszeitpunkt wurde zu Recht als widersprüchlicher Cache verworfen. Die [Tests zur Speicherung](../tests/test_cache.py) decken diesen Fall ausdrücklich ab.

Ein früher Versuch, Core 2026.10.4 in einem schlanken Python-Container mit den Paketen der pytest-Umgebung zu starten, scheiterte an der fehlenden optionalen HA-Kameraabhängigkeit `turbojpeg`. Im offiziellen Container waren alle benötigten Pakete vorhanden. Dort erschien eine zusätzliche Python-`SyntaxWarning` des Pakets `rich`. Keine dieser Abhängigkeiten wurde dem Manifest der Wetterintegration hinzugefügt.

## Automatisierte Tests

Die Tests im Repository benötigen beim Ausführen keinen Wetterdienst. Das pytest-Profil sperrt externe Verbindungen mit `pytest-socket`. Ein HTTP-Test verwendet einen freien Port auf `127.0.0.1`. Unix-Sockets für lokale Systemfunktionen sind erlaubt. Nur die separat gestarteten Live-Prüfungen benutzen das Internet für Wetterabrufe. Die Tabelle dokumentiert den Teststand 0.1.0.

| Umgebung | Eingesetzte Pakete | Ergebnis |
|---|---|---|
| macOS 27.3.1, arm64, Python 3.14.11 | HA Core und `pytest-homeassistant` jeweils 2026.12.4 | 225 bestanden |
| macOS, arm64, Python 3.14.11 | HA Core 2026.10.4 und `pytest-homeassistant-custom-component` 0.13.375 | 223 bestanden, 2 übersprungen |
| Linux, Debian Bookworm, aarch64 und x86_64, Python 3.14.2 | HA Core und `pytest-homeassistant` jeweils 2026.12.4 | 225 bestanden |
| Linux, Debian Bookworm, aarch64 und x86_64, Python 3.14.2 | HA Core 2026.10.4 und `pytest-homeassistant-custom-component` 0.13.375 | 223 bestanden, 2 übersprungen |
| Isolierte Python-Umgebung ohne Home Assistant | `aiohttp` 3.14.5, `astral` 2.2, `tzdata` 2026.6 | 142 bestanden, Teilmenge der oben genannten Tests |

Core 2026.10.4 enthält noch keinen [Marketplace](https://www.home-assistant.io/integrations/marketplace/). Die beiden zugehörigen Tests laufen deshalb nur mit 2026.12.4. Die Zahlen in den Linux-Zeilen gelten jeweils pro Architektur. Für x86_64 lief das amd64-Image unter Emulation auf dem ARM-Mac. In der aktuellen Testsuite stammen fünf `DeprecationWarning`-Meldungen aus `homeassistant.components.http.server` und dem Paket `backoff`.

### Abdeckung einschließlich Verzweigungen

Gemessen mit `pytest` 9.2.0, `pytest-cov` 7.1.0 und `coverage` 7.16.2. Die Gesamtzahl bezieht sich auf den Integrationscode im Ordner `custom_components/kachelmannwetter_scraper`. Testcode und Entwicklungsskripte gehören nicht zum Messbereich.

| Bereich | Ausgeführte Anweisungen | Genommene Zweige | Zusammen |
|---|---:|---:|---:|
| Integration einschließlich der Provider | 1.255 / 1.264 | 422 / 434 | 98,76 % |
| Alle Module unter `provider/` | 413 / 413 | 184 / 184 | 100 % |
| JSON-Parser | 123 / 123 | 82 / 82 | 100 % |
| DWD-Parser und Normalisierung | 176 / 176 | 76 / 76 | 100 % |
| HTTP-Client | 62 / 62 | 16 / 16 | 100 % |
| Lokaler Dateizugriff | 42 / 42 | 10 / 10 | 100 % |

Die CI prüft die Mindestabdeckung von 90 % für `provider/` gesondert. Der zweite Testlauf in einer Umgebung ganz ohne Home Assistant erreichte für diese Module ebenfalls 100 %. Die Abdeckung sagt aus, welche Programmteile ausgeführt wurden. Sie belegt keine lückenlose Verfügbarkeit von Wetterfeldern.

### Geprüfte Fälle

| Bereich | Beispiele und zugehörige Tests |
|---|---|
| [Dateiparser](../tests/test_parser.py) und [lokale Quelle](../tests/test_local.py) | Fehlende und unbekannte Felder, echte Nullen, negative Temperaturen, Dezimalpunkt und Komma, Einheitenwechsel, HTML statt Wetterdaten, ungültiges JSON, doppelte Schlüssel, Ausreißer, beschädigte Zeitangaben und Zeitzonen, Größenbegrenzung, Pfadprüfung und Lesefehler. |
| [DWD-Dateien](../tests/test_dwd.py) und [Stationsliste](../tests/test_stations.py) | Reale archivierte Daten, kaputte ZIP- und KML-Dateien, geänderte Felder oder Einheiten, unbekannte Kodierung, fehlende Modellparameter, falsche Station, sortierte und unsortierte CSV-Zeilen, doppelte Zeitpunkte und die Schnittmenge der Stationsverzeichnisse. |
| [Netzwerkgrenze](../tests/test_provider.py) | Simulierte HTTP-Statuscodes 302, 403, 404, 429, 500 und 503, Datum und Sekunden in `Retry-After`, Verbindungsabbruch, Timeout, zu große Dokumente und ungültige zweite Antwort. Nach einer ungültigen ersten Datei erfolgt keine zweite Anfrage. Ein lokaler `aiohttp`-Server übertrug beide Originaldateien und testete Umleitung, 429 mit HTTP-Datum, Abbruch mitten im Datenstrom und Lesetimeout über sechs echte lokale GETs. |
| [Zeitreihen](../tests/test_forecast.py) und [Wetterdienst](../tests/test_weather.py) | Jahreswechsel, lokaler Tageswechsel, 23 und 25 Stunden in Berlin am 29. März und 25. Oktober 2026, beide 02-Uhr-Zeitpunkte im Herbst, unvollständige Zeitfenster, Prognosebandbreiten, gemischte Modellläufe, Anzeigeeinheiten, leere Prognose und laufende Kartenabonnements. |
| [Einrichtung](../tests/test_config_flow.py) und [Sensoren](../tests/test_sensor.py) | Lokale Sortierung nach HA-Position, ungültige Eingaben, Duplikate, mehrere Orte, Eintrag ohne Zusatzgruppen, Registry, Geräte, Herkunft, Änderung von Name, Intervall und Gruppen, erneute Aktivierung mit ursprünglichen IDs, benutzerdefinierten Namen und Deaktivierungen. |
| [Coordinator](../tests/test_coordinator.py) und [Speicherung](../tests/test_cache.py) | Stündliche Aktualisierung mit simulierter Zeit, sechs gleichzeitige manuelle Aktualisierungen, Reload, Unload, Neustart, Timer für Sonnenereignisse, alternatives Intervall, Ausfall und Rückkehr, Backoff, Alter, Verfügbarkeit, widersprüchlicher Cache und Zurückspringen von Messzeiten. Löschen während eines Abrufs oder einer laufenden Speicherung hinterlässt weder Cache noch Timer. |
| [Diagnose](../tests/test_diagnostics.py), [Katalog](../tests/test_catalog.py), [Dokumentation](../tests/test_documentation.py) und [Paket](../tests/test_distribution.py) | Keine Standortdaten im Diagnoseinhalt, alle 262 Texte je Sprache über die HA-Übersetzungsfunktion, alle 141 Entitäten mit vollständigen synthetischen Eingaben, alle 95 Matrixzeilen, relative Links, Originalprüfsummen, Beispiele für beide HA-Aktionen und die Automation mit und ohne veraltete Daten, reproduzierbares ZIP und lokale Marketplace-Installationen. |

## Validierung für HACS und Marketplace

- `uv lock --check`, `ruff check .` und `ruff format --check .` mit Ruff 0.17.8 bestanden. Striktes mypy 2.5.0 meldete für alle 19 Integrationsmodule keine Fehler. `actionlint` 1.7.12 akzeptierte [Tests](../.github/workflows/tests.yml) und [Validierung](../.github/workflows/validate.yml).
- **Hassfest** lief im offiziellen Container ohne Netzwerk und meldete eine geprüfte Integration und **0 ungültige Integrationen**.
- **HACS** bestand offline die Prüfungen `hacsjson`, `integration_manifest`, `integration_categories`, `brands`, `information`, `images` und `integration connectivity` im offiziellen Action-Image. [scripts/hacs_offline.py](../scripts/hacs_offline.py) ersetzt die GitHub-Eingabe durch die lokalen Dateien und ruft die Validatoren aus diesem Image auf. Die Konnektivität wird direkt mit der dortigen Prüffunktion geprüft. Der Bildertest ist eine zusätzliche Prüfung der README.
- **HACS-Installation** mit der Klasse `HacsIntegrationRepository` aus demselben Image. Mit gesperrtem Netzwerk und jeweils leerer temporärer Konfiguration simulierte der Test zunächst einen GitHub-Hauptzweig `main`, dann ein Release. Die Prüfung vergleicht alle Quelldateien des Integrationsordners bytegenau. Der HA-Loader fand den Config Flow erst nach der Installation. Die übliche Warnung für Custom-Integrationen erschien bei beiden Durchläufen.
- **HA Marketplace** mit Core 2026.12.4. [Die beiden Tests](../tests/test_distribution.py) prüfen den Installationsweg für eine Katalogversion und das Hinzufügen eines benutzerdefinierten Repositorys ohne Releases. Beim zweiten Test erkannte der echte `MarketplaceManager` die Kategorie Integration, registrierte den Link als benutzerdefiniertes Repository und installierte aus dem simulierten Hauptzweig. Anschließend wurden der Config Flow und die Dateiinhalte geprüft.
- **Öffentliches Repository** · Der [Validierungsworkflow](https://github.com/sibbl/ha-kachelmannwetter-scraper/actions/workflows/validate.yml) prüft mit Hassfest und der HACS Action auch Metadaten wie Beschreibung, Topics, Issues und Lizenz. Die [Marketplace-Dokumentation](https://contributors.home-assistant.io/marketplace/reference/validation/) erläutert die Prüfungen. Eine Aufnahme in einen öffentlichen Katalog wurde nicht beantragt.

Der Workflow [Tests](../.github/workflows/tests.yml) enthält für einen manuellen Start über `workflow_dispatch` die lokale HACS-Prüfung und beide zusätzlichen HA-Container-Tests mit `--outage`. Weder die Tests bei einem Push oder Pull Request noch die manuell gestartete CI rufen Live-Wetterdaten ab.

## Tests wiederholen

### Installation, Prüfungen und Paket

Die [Entwicklungsbefehle der README](../README.md#entwicklung) verwenden die festgeschriebenen Versionen in [uv.lock](../uv.lock). Die erstmalige Installation der Python-Pakete und Container-Images kann Internetzugang benötigen. Folgende Befehle ergänzen die reguläre Testsuite.

```sh
uv lock --check
actionlint
uv run --no-project --python 3.14 --isolated \
  --with-requirements tests/requirements-minimum.txt python -m pytest -q
```

Für die eigenständige Provider-Prüfung wurde vor dem Start mit `find_spec` kontrolliert, dass Home Assistant in der separaten Umgebung fehlt. Die Coverage-Datei erhält einen eigenen Namen.

```sh
COVERAGE_FILE=.coverage-provider uv run --isolated --no-project --python 3.14 \
  --with 'aiohttp==3.14.5' --with 'astral==2.2' --with 'tzdata==2026.6' \
  --with 'pytest==9.2.0' --with 'pytest-asyncio==1.5.0' --with 'pytest-socket==0.8.1' \
  --with 'pytest-cov==7.1.0' python -c '
from importlib.util import find_spec
import pytest
assert find_spec("homeassistant") is None
raise SystemExit(pytest.main([
    "-q", "--cov=custom_components.kachelmannwetter_scraper.provider",
    "--cov-report=term-missing", "--cov-fail-under=90",
    "tests/test_provider.py", "tests/test_dwd.py", "tests/test_parser.py",
    "tests/test_local.py", "tests/test_forecast.py", "tests/test_stations.py"
]))
'
```

### Referenzmatrix

Für diese optionale Prüfung wird eine vertrauenswürdige lokale Git-Kopie von [globus243/kachelmannwetter-ha](https://github.com/globus243/kachelmannwetter-ha) mit dem Commit `e51acd5568f288de16312e4337f8c52a6a5beb8b` benötigt. [Das Skript](../scripts/check_reference.py) entpackt genau diesen Stand in einen temporären Ordner und importiert dort den Referenzcode bei gesperrtem Netzwerk. Es braucht keinen API-Key. Geprüft wurden 35 Datei- und Zeilenverweise, der Lizenztext, die vier möglichen Testkonfigurationen und die Abdeckung der zusätzlichen Prognoseschlüssel durch das lokale Datenformat.

```sh
uv run --locked python -m scripts.check_reference /pfad/zu/kachelmannwetter-ha
uv run --no-project --python 3.14 --isolated \
  --with-requirements tests/requirements-minimum.txt \
  python -m scripts.check_reference /pfad/zu/kachelmannwetter-ha
```

### Linux in einem sauberen Container

Der Linux-Test kopiert den Quellstand aus einem schreibgeschützten Verzeichnis. Dieses Beispiel verwendet den letzten lokalen Git-Commit. Es enthält keine virtuelle Umgebung des Hosts. Für die Python-Pakete wird Zugriff auf PyPI benötigt. Für die zusätzliche Prüfung von x86_64 wurde beim Aufruf von `docker run` die Option `--platform linux/amd64` und das zugehörige Image des untenstehenden Index mit dem Digest `sha256:e1869b1ddae289d6aa3c76649d0b663c11cb3215371146bf7dce95c821935fea` verwendet.

```sh
(
  set -eu
  source_dir=$(mktemp -d)
  trap 'rm -rf "$source_dir"' EXIT
  git archive HEAD | tar -xf - -C "$source_dir"
  docker run --rm --cpus=2 --memory=3g -v "$source_dir:/src:ro" \
    --workdir /test --entrypoint /bin/sh \
    ghcr.io/astral-sh/uv@sha256:7cf77f594be8042dab6daa9fe326f90962252268b4f120a7f5dccce4d947e6c1 \
    -c 'set -eu
      cp -r /src/. /test/
      uname -ms
      python --version
      uv --version
      uv sync --locked --group dev
      uv run --locked ruff check .
      uv run --locked ruff format --check .
      uv run --locked mypy
      uv run --locked pytest -q --cov --cov-report=term-missing
      uv run --locked coverage report --include="*/provider/*" --fail-under=90
      uv run --locked python -m scripts.package
      sha256sum dist/*.zip
      uv run --no-project --python 3.14 --isolated \
        --with-requirements tests/requirements-minimum.txt python -m pytest -q'
)
```

### Hassfest und HACS ohne Netzwerk

Die folgenden Befehle verwenden die Image-Digests vom Prüfdatum. Auf ARM-Hardware ist dafür eine Docker-Umgebung mit amd64-Emulation erforderlich.

```sh
docker run --rm --platform linux/amd64 --network none \
  -v "$PWD/custom_components:/github/workspace/custom_components:ro" \
  -v "$PWD/hacs.json:/github/workspace/hacs.json:ro" \
  ghcr.io/home-assistant/hassfest@sha256:450d0e1130549d12b0a41b48c7aa0fa4f3e16dea9c704ccc8d72b321e7ea7393

docker run --rm --platform linux/amd64 --network none -i \
  -v "$PWD/custom_components:/repo/custom_components:ro" \
  -v "$PWD/README.md:/repo/README.md:ro" \
  -v "$PWD/hacs.json:/repo/hacs.json:ro" \
  --entrypoint python3 \
  ghcr.io/hacs/action@sha256:cd00fe11ceb74bd469c8511c32d37020c6bb42542d42d37a75be0878c28912a1 \
  - < scripts/hacs_offline.py
```

### Isolierter Home-Assistant-Test

Die folgenden Varianten können einzeln ausgeführt werden. Sie brauchen Docker und eine POSIX-Shell. Die Skripte verwenden keine vorhandene HA-Konfiguration. Der kurze Test überprüft den automatischen Timer mit kontrolliertem Cache-Alter. `--outage` ergänzt die Duplikatprüfung, einen zweiten Ort und einen Quellenausfall mit Neustarts. Mit `--real-hour` bleibt der Cache unverändert und das Skript wartet eine echte Stunde.

```sh
uv run --locked python -m scripts.smoke
uv run --locked python -m scripts.smoke --outage
uv run --locked python -m scripts.smoke --minimum --outage
uv run --locked python -m scripts.smoke --real-hour
```

Für den optionalen Oberflächentest muss Chrome installiert sein. Ohne `--mushroom-js` werden nur die beiden nativen Wetterkarten geprüft. Als zusätzliche Quelldatei diente [mushroom.js aus Release 5.5.1](https://github.com/piitaya/lovelace-mushroom/releases/download/v5.5.1/mushroom.js) mit SHA-256 `ec8537e4c066894d7db940c44969ecc4547f1867331486d0c6c31b09647ec4b8`. Die Datei ist nicht im Repository enthalten. Der Test vergleicht die angezeigten Werte beider Zusatzkarten mit den Zuständen in HA.

```sh
uv run --locked --with playwright==1.66.1 python -m scripts.smoke \
  --cards dist/wetterkarten.png --mushroom-js /pfad/zu/mushroom.js --options --real-hour

uv run --locked --with playwright==1.66.1 python -m scripts.smoke \
  --cards dist/ausfalltest.png --mushroom-js /pfad/zu/mushroom.js --options --outage

uv run --locked --with playwright==1.66.1 python -m scripts.smoke --minimum \
  --cards dist/ausfalltest-minimum.png --mushroom-js /pfad/zu/mushroom.js --options --outage
```

### DWD mit Netzwerkzugriff

Wähle für eine eigene Live-Prüfung einen der beiden folgenden Befehle. Der eigenständige Test fordert beide Produkte einmal an. Der Container-Test fordert beide Produkte beim Einrichten an, führt eine manuelle Aktualisierung und einen Neustart durch und überprüft die Zahl der Anfragen. Ergänze `--real-hour` für einen weiteren Abruf nach einer Stunde. Beide Varianten verwenden die öffentliche Station 10471. Für wiederholte Prüfungen ohne Internetzugriff stehen die archivierten Fixtures zur Verfügung.

```sh
uv run --locked python -m scripts.check_dwd
```

```sh
uv run --locked --with playwright==1.66.1 python -m scripts.smoke \
  --dwd-live --cards dist/dwd-wetterkarten.png
```

## Frühere Paketprüfung von 0.1.0

`dist/ha-kachelmannwetter-scraper-0.1.0.zip` enthält nur den Installationspfad `custom_components/kachelmannwetter_scraper/` mit 29 Dateien einschließlich Übersetzungen, lokaler Stationsliste, Bildern, MIT-Lizenz und Quellenhinweisen. Das ZIP enthält keine Wetterbeispiele, Zugangsdaten, Testkonfiguration oder Python-Umgebung.

[scripts/package.py](../scripts/package.py) baut das ZIP und schreibt die Prüfsumme in die gleichnamige Datei mit der zusätzlichen Endung `.sha256`. Aus einem frischen `git archive` des Teststands 0.1.0 entstanden auf macOS und in beiden Linux-Containern bytegleiche Installationspakete. Die Prüfsumme stimmt mit der des im HA-Container getesteten ZIP überein. `unzip -t`, `shasum -a 256 -c` und der Vergleich aller 29 Dateien mit den Originaldateien in Git waren erfolgreich.

```text
5d2abed484379046acf8a727ef2b8c9ba1219dfb738b247f82973777acb49ad5  ha-kachelmannwetter-scraper-0.1.0.zip
```

Diese Prüfsumme gilt nur für den früheren lokalen Teststand. Die aktuelle [Installationsanleitung](../README.md#installation) verweist auf das öffentliche Release mit eigener Prüfsumme. Die Prüfungen liefen mit isolierten Instanzen.
