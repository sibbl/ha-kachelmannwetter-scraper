# Testbericht für 0.2.0

Geprüft am 31. Dezember 2026 und 1. Januar 2027. Zeitangaben in UTC, lokale Tagesgrenzen in `Europe/Berlin`. Der [frühere Testbericht](https://github.com/sibbl/ha-kachelmannwetter-scraper/blob/0.1.1/docs/testbericht.md) dokumentiert die Versionen bis 0.1.1.

## Kachelmannwetter

### Welche Daten wurden geprüft?

Für den Vergleich dienten die Kompaktvorhersage und der 14-Tage-Trend desselben Orts. Die Diagramme lieferten Modellprognosen. Der Test verwendete keine künstlichen Wetterwerte für Kachelmannwetter. Quellantworten, Screenshots und Ortskennungen sind nicht im Repository enthalten.

| Prüfung | Beobachtung |
|---|---|
| Öffnen der normalen Vorhersageseite in Google Chrome | Die Website lud die Diagramme nach. Die zunächst übertragene Seite enthielt noch keine nutzbaren Temperaturreihen. Frühere Versuche mit anderen Abrufvarianten erhielten unter anderem HTTP 403 oder HTTP 200 mit einer JavaScript-Zwischenseite. |
| Vergleich der Antworten | Je ein direkter GET für Kompakt und Trend mit `curl_cffi` 0.16.3 im offiziellen HA-Image 2026.12.4. Beide Antworten hatten HTTP 200 und waren bytegleich mit den vom Browser empfangenen Diagrammen. Diese Vorprüfung verwendete die Produktparameter der geladenen Seite. |
| Unabhängige Auswertung | Die aus den Diagrammen gelesenen Werte wurden gegen die einzelnen Datenreihen verglichen. 854 Stundenfelder und 224 Tagesfelder stimmten mit einer zweiten Auswertung überein. Für die Kombination aus Niederschlagsmenge, Wahrscheinlichkeit und Sonnenscheindauer wurden zusätzlich die Anzeigetexte der 14 Tagesdiagramme geprüft. |
| Offline mit echten Daten | Parser, lokaler HTML-Import und HA-Tests lasen die Originaldokumente vom Datenträger. Die vollständigen gerenderten Seiten und die beiden separaten Diagrammantworten ergaben denselben normalisierten Bericht. |
| Zeitachse | 61 aufeinanderfolgende Stunden über den Jahreswechsel und 14 Tage. An vier Tagen fehlten zentrale Temperaturwerte. Die Bandbreiten blieben vorhanden. Beim ersten Einlesen vor der ersten Modellstunde waren die aktuellen Werte unbekannt. Die erste passende Stunde wurde anschließend aus dem Cache angezeigt. |
| Fehlerbehandlung | Die Tests entfernen Reihen und einzelne Werte aus den Dokumenten oder beschädigen sie gezielt. Bei fehlender Niederschlagsreihe bleiben auch die betroffenen Summen offen. Ungültige Dokumente ersetzten den vorherigen gültigen Stand nicht. |

Details zum [Datenformat der Diagramme](html.md) und zu den [Grenzen der Quellen](datenquellen.md). Die Abrufbarkeit kann sich mit Netz, Serverzustand, Standort und Websiteversion ändern.

### Kaltstart mit leerem HA-Speicher

Am 1. Januar um **01:24:40 UTC** richtete der Test den Web-Eintrag direkt aus einem Ortslink in Core 2026.12.4 ein. Die Integration lief mit dem Standardclient `curl_cffi` 0.16.3 im offiziellen HA-Container. Es gab weder einen vorbereiteten Cache noch einen vorherigen Seitenaufruf in dieser Instanz. Der Wetterabruf verwendete keinen Browser, keinen Proxy und keine Anmeldedaten.

- **62 Entitäten an einem Gerät**, Status `ok`. Die beiden Aktionen `weather.get_forecasts` lieferten **62 aufeinanderfolgende Stunden** und **14 lokale Tage**. Die fünf Niederschlagssummen stimmten mit den jeweiligen Stunden überein. Alle 14 Tage hatten ein passendes Wettersymbol.
- Der Modelllauf für die Stunden stammte vom 31. Dezember, 21 Uhr UTC. Die erste Stunde galt ab 02:00 UTC. Bis dahin blieben die aktuellen Werte unbekannt. Die Tagesprognose verwendete einen eigenen Lauf. Der Tageszeitstempel für den 1. Januar war 31. Dezember um 23:00 UTC, also Ortsmitternacht.
- Chrome stellte die stündliche und die tägliche HA-Wetterkarte dar. Nach einer gemeinsamen manuellen Aktualisierung aller 62 Entitäten und einem vollständigen Neustart stimmten alle 62 Zustände sowie jedes Feld beider Vorhersagen mit dem zuvor abgerufenen Stand überein.

### Automatische Aktualisierung mit Netzwerkzugriff

Um **02:00:00 UTC** wechselten Temperatur und Wetterzustand zur ersten gültigen Modellstunde aus dem Cache. Der Zeitstempel `last_changed` in HA bestätigt den Wechsel vor dem nächsten Abruf. Die zuvor erste Prognosestunde und die aktuellen Werte hatten dieselbe Gültigkeitszeit und denselben Modelllauf.

Um **02:24:40 UTC**, genau **3.600 Sekunden** nach dem ersten Abruf, aktualisierte sich der Eintrag automatisch. Der Status war erneut `ok`. Die Vorhersage enthielt **61 zukünftige Stunden und 14 Tage**. Bei gleichem Modelllauf änderten sich stündliche Niederschlagswahrscheinlichkeiten. Beide Wetterkarten zeigten den aktualisierten Stand.

Von den 62 Entitäten lieferten 60 einen Zustand. Zwei blieben `unknown`. Das Diagramm enthielt drei Wolkenschichten ohne Gesamtbewölkung, und für die Zahl der Hitzetage fehlten vier zentrale Tageshöchstwerte. Die Temperaturbandbreiten blieben erhalten.

Über beide Zyklen zählte der Test **zwei GETs für Kompakt und zwei für den Trend**. Auf manuelle Aktualisierung, Karten, Diagnosen und Neustart entfiel kein zusätzlicher Wetterabruf. Der DWD wurde nicht aufgerufen. Die Protokolle enthielten keine Fehler, Tracebacks oder Meldungen zu blockierenden Aufrufen. Anschließend wurde die isolierte Instanz entfernt.

### Echte HA-Instanzen mit gespeicherten Diagrammen

Die offiziellen Images `ghcr.io/home-assistant/home-assistant` waren zum Testzeitpunkt `2026.12.4` (`sha256:c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea`) und `2026.10.4` (`sha256:23f4dfbb69ce76315dbc4de7915504f1c2dcecd7ca2648113a493a385972e133`). Die Container starteten in temporären Verzeichnissen mit dem installierten ZIP und einem vom Betriebssystem vergebenen Port auf `127.0.0.1`. [Das Prüfskript](../scripts/smoke.py) legte in jeder Instanz einen neuen lokalen Nutzer an, richtete den Eintrag über den Config Flow ein und prüfte die Geräte- und Entity Registry über WebSocket. Es nutzte `weather.get_forecasts` für `hourly` und `daily`, die Diagnosefunktion, die fünf Zeitfenster für Niederschlag und die native Wetterkarte im deutschen Frontend.

- **Core 2026.10.4** las die lokalen Antworten am 31. Dezember um 20:30:36 UTC. Nach dem Neustart lief ohne Zeitmanipulation um **21:30:37 UTC** die automatische Aktualisierung. Abstand **3.601 Sekunden**. Die aktuelle Modellstunde war nun verfügbar. Die Zahl der zukünftigen Stunden sank von 61 auf 60. Die 14 Tagesprognosen blieben vorhanden.
- **Core 2026.12.4 und 2026.10.4** zeigten in einem weiteren Lauf den Einrichtungsdialog mit Orts- und Proxyfeld, fünf Clientoptionen und aktiviertem Trend. Beim Umbenennen und Abwählen der Gruppe „Weitere Wetterwerte“ blieben 57 Entitäten. Nach dem erneuten Aktivieren waren alle 62 ursprünglichen Entity-IDs demselben Gerät zugeordnet. Die gespeicherten Originale waren zu diesem Zeitpunkt älter als zwei Stunden. Die Integration meldete sie korrekt als veraltet.
- **Englische Oberfläche** auf beiden Versionen. In einer zweiten Testkonfiguration mit englischer HA- und Browsersprache wurden die übersetzten Sensor- und Formularnamen, die fünf Clients, das leere Proxyfeld und der aktivierte Trend geprüft. Die Änderung der Gruppe „Additional conditions“ und die anschließende Wiederherstellung ergaben dieselben Anzahlen und stabilen IDs wie im deutschen Test. Beide Wetterkarten und der Neustart funktionierten auch in dieser Konfiguration.
- Die beiden nativen HA-Wetterkarten und zwei Mushroom-Karten mit Temperatur und Dreistundensumme wurden auf beiden Versionen mit echten, gespeicherten Vorhersagen gerendert. Die Mushroom-Werte stimmten mit den HA-Sensoren überein.
- Der lokale Dateimodus verursachte **null Wetteranfragen**. Es gab in den erfolgreichen Containerläufen keine Fehler oder Meldungen zu blockierenden Aufrufen. Die übliche Warnung für Custom-Integrationen bleibt sichtbar. Die Container verwenden `--skip-pip`, da die getesteten offiziellen Images bereits `curl_cffi` 0.16.3 enthalten.

### Anfragezahl und Proxy

Der Standardclient lädt pro Zyklus ein Kompaktdiagramm und bei eingeschaltetem Trend ein Tagesdiagramm. Die Zähler im Containertest erfassen die Aufrufe des jeweiligen Abrufclients. Der direkte Client deaktiviert Weiterleitungen und Wiederholungen. Es gibt keinen Prüfabruf pro Ortslink, Karte oder Sensor.

Vollständige Chrome-Navigationen verursachten bei der Quellenprüfung bis zur betreffenden Diagrammantwort deutlich mehr Verkehr. Bei Kompakt wurden unter der eigenen Domain drei Dokumente, drei XHR-Antworten, 18 Bilder, zwölf Skripte, sieben Stylesheets und acht Schriften gezählt. Beim Trend waren es drei Dokumente, vier XHR-Antworten, 21 Bilder, zwölf Skripte, sieben Stylesheets, acht Schriften und eine weitere Ressource. Diese Beobachtung ist keine Obergrenze und enthält keine Drittanbieter.

Ein nur über Loopback erreichbarer HTTP-Proxy beantwortete die beiden echten CONNECT-Anfragen von `aiohttp` und `curl_cffi` mit 407. Beide erhielten `proxy_error`. Es folgte kein Direktversuch. Der [Test](../tests/test_transport.py) benötigt dafür keinen externen Dienst.

Bei einem weiteren lokalen Test luden beide HTTP-Clients die Originaldiagramme erfolgreich über einen CONNECT-Proxy mit TLS. Selbst bei einer gegenteiligen Umgebungsvariable `NO_PROXY` nutzte der Standardclient die ausdrücklich konfigurierte Route. Mit einem nicht vertrauenswürdigen Testzertifikat scheiterten beide Verbindungen vor der ersten GET-Anfrage.

Ein weiterer lokaler Proxy leitete am 1. Januar beide DWD-Produkte über einen HTTPS-Tunnel weiter. `aiohttp.TraceConfig` meldete zwei GETs. Modell- und Stationsdaten kamen getrennt an. Es wurde kein kommerzieller Proxy getestet.

Der [lokale Vergleich aller drei Clients](../tests/test_real_charts.py) mit echten Diagrammantworten ergab für `curl_cffi`, `aiohttp` und Playwright mit Google Chrome jeweils zwei Diagrammabrufe und identische normalisierte Daten. Der lokale Test prüft die tatsächliche Netzwerkübertragung, den Browser-Ereignislistener und den Parser. Die Website kann je Client unterschiedlich reagieren.

## Weitere HA-Tests

- **DWD live** mit der öffentlichen Station Leipzig-Holzhausen, WMO 10471. Der Containertest am 31. Dezember um 20:06 UTC in Core 2026.12.4 lieferte 100 Entitäten an einem Gerät, 242 zukünftige Stunden und zehn Tage. Er zählte je einen GET für MOSMIX_L und POI. Manuelle Aktualisierung und Neustart benutzten denselben Cache. Modell und Stationsmessung hatten unterschiedliche Mess- bzw. Gültigkeitszeiten.
- **Ausfall und Wiederherstellung** mit der separaten lokalen JSON-Schnittstelle. Für diese Prüfung gibt es künstliche Grenzfälle. Der Test richtet zwei Geräte mit je 141 Entitäten ein, verwirft ein Duplikat und überprüft beschädigte Eingaben, veraltete Daten, `unavailable` und Erholung. Der zweite Eintrag blieb verfügbar. Die Kurzvariante verändert im gestoppten Testcontainer das Cache-Alter, das Abrufintervall bleibt bei 60 Minuten. Es gab keine Wetteranfragen.
- **Upgrade von 0.1.1 auf 0.2.0** in Core 2026.12.4 und 2026.10.4 mit normaler Paketverwaltung ohne `--skip-pip`. Die Testinstanzen verwendeten den [öffentlichen DWD-Ausschnitt](../tests/fixtures/10471-15z.json) als lokale JSON-Datei. Nach dem Wechsel des Installationsordners und dem Neustart blieben Gerät, alle 141 Entity-IDs und die Prognosen für 237 Stunden und zehn Tage erhalten. Der Test löste keine Wetteranfragen aus.
- **Referenzintegration** im Quellstand `e51acd5` unter 2026.10.4 und 2026.12.4 ohne API-Aufruf. Die vier Konfigurationen erzeugten 52, 58, 91 und 95 eindeutige Entitäten. Die [Vergleichsmatrix](referenz.md) dokumentiert Eigenschaften und Umsetzbarkeit jeder Entität. Zusätzlich wurden 35 Zeilenverweise, die Lizenz und Prognosefelder geprüft.

DWD-Daten © [Deutscher Wetterdienst](https://www.dwd.de/copyright), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Die [Testdateien](../tests/fixtures/) enthalten unveränderte und gekürzte DWD-Produkte. Die Integration konvertiert Einheiten und bildet Summen und Tageswerte.

## Automatisierte Tests

Serverfehler, geändertes HTML und Zeitgrenzen sind reproduzierbare Offline-Tests. Die Tests von vollständigen Kachelmannwetter-Prognosen erfordern zusätzlich echte Diagramme. Ohne diese Dateien werden die betreffenden Fälle ausdrücklich übersprungen. `pytest-socket` sperrt externe Python-Netzwerkverbindungen. Der native HTTP-Client ist in den HA-Tests ersetzt. Der Test mit dem lokalen Proxy verwendet beide echten HTTP-Bibliotheken.

| Umgebung | Eingaben | Ergebnis | Gesamt | Provider |
|---|---|---:|---:|---:|
| macOS, Core und `pytest-homeassistant` 2026.12.4 | Inklusive lokaler Originaldiagramme | 430 bestanden | 99,66 % | 100 % |
| macOS, Core 2026.10.4 und `pytest-homeassistant-custom-component` 0.13.375 | Inklusive lokaler Originaldiagramme | 428 bestanden, 2 übersprungen | – | – |
| macOS, ohne HA | Inklusive lokaler Originaldiagramme | 325 bestanden | – | 100 % |
| macOS, Core 2026.12.4 | Nur Dateien aus dem Repository | 410 bestanden, 20 übersprungen | 95,62 % | 94,87 % |
| Linux, Core 2026.12.4 | Inklusive lokaler Originaldiagramme | 430 bestanden | 99,66 % | 100 % |
| Linux, Core 2026.10.4 | Inklusive lokaler Originaldiagramme | 428 bestanden, 2 übersprungen | – | – |
| Linux, ohne HA | Inklusive lokaler Originaldiagramme | 325 bestanden | – | 100 % |
| Linux, Core 2026.12.4 | Nur Dateien aus dem Repository | 410 bestanden, 20 übersprungen | – | 94,87 % |
| Linux, ohne HA | Nur Dateien aus dem Repository | 308 bestanden, 17 übersprungen | – | 94,87 % |
| Linux, Core 2026.10.4 | Nur Dateien aus dem Repository | 408 bestanden, 22 übersprungen | – | – |

Für macOS kam Python 3.14.11 auf ARM64 zum Einsatz. Die Linux-Prüfungen liefen mit Python 3.14.2 in frischen Containern auf ARM64 und emuliertem x86-64. Jede Linux-Zeile gilt pro Architektur. Bei der Prüfung mit Originaldiagrammen wurde die Netzwerkverbindung der Linux-Testcontainer nach der Paketinstallation getrennt. Erst danach wurden die privaten Eingaben hineinkopiert. Die Provider-Tests sind Teilmengen der Gesamtsuite. Die beiden zusätzlichen Überspringungen auf 2026.10.4 betreffen den erst später verfügbaren Marketplace. Die fünf Warnungen aus der aktuellen HA-Umgebung kommen aus `homeassistant.components.http.server` und `backoff`.

Die Abdeckung enthält Anweisungen und Verzweigungen des Integrationscodes. Die CI prüft die Untergrenze von 90 % für alle Module in `provider/` in der HA-Testumgebung und im isolierten Provider-Test. Eine hohe Abdeckung gibt keine Garantie für künftige Websiteänderungen.

| Bereich | Geprüfte Fälle |
|---|---|
| [Diagramme](../tests/test_charts.py), [fehlende Felder](../tests/test_incomplete_charts.py) und [Originalantworten](../tests/test_real_charts.py) | Skriptblöcke, Kommentare, doppelte Felder, falsche Einheiten oder Stadt, Zeitachsen, Lücken, Bandbreiten, Tagesgrenzen, ungültige Ausdrücke und Größenlimits. |
| [Webzugriff](../tests/test_website.py), [Browser](../tests/test_browser.py) und [Transport](../tests/test_transport.py) | Wechsel des Clients, feste Zieladresse, Proxy, Abbruch, Timeout, 302, 401, 403, 404, 407, 429, 451 und 500. Keine automatischen Folgeanfragen nach einer Ablehnung. |
| [DWD](../tests/test_dwd.py) und [JSON](../tests/test_parser.py) | 28 Zeitreihen für 247 Modelltermine, 25 Messmeldungen, unbekannte Felder, negative Temperaturen, Dezimalstellen, fehlende und echte Nullwerte, abweichende Einheiten und fehlerhafte Archive. |
| [Zeitreihen](../tests/test_forecast.py) und [Wetterentität](../tests/test_weather.py) | Jahres- und Tageswechsel, Berliner Tage mit 23 und 25 Stunden, beide 02-Uhr-Zeitpunkte im Herbst, unvollständige Zeitfenster, Kartenabonnements, Anzeigeeinheiten. |
| [HA-Webeintrag](../tests/test_web_ha.py), [Konfiguration](../tests/test_config_flow.py) und [Sensoren](../tests/test_sensor.py) | Einrichtung, Duplikate, mehrere Orte, optionale Gruppen, Registry, Einheiten, Quellenattribute, Namensänderungen, Wechsel des Clients, Entfernen eines Proxys und Reload. |
| [Coordinator](../tests/test_coordinator.py), [Speicherung](../tests/test_cache.py) und [Diagnostik](../tests/test_diagnostics.py) | Simulierter Stundentakt, parallele manuelle Aktualisierung, Ablauf, Wiederverbindung, `Retry-After`, Unload bei laufendem Abruf, Neustart und Ausschluss von Orts- und Proxyangaben aus dem Diagnoseinhalt. |
| [Katalog](../tests/test_catalog.py), [Dokumentation](../tests/test_documentation.py) und [Paket](../tests/test_distribution.py) | Beide Sprachen, Entitätenlisten, Links, Prüfsummen, Beispielaktionen, Automation mit und ohne veraltete Daten, ZIP und lokale Marketplace-Installation. |

## Validierung für HACS und Marketplace

- Ruff, striktes mypy für alle 26 Integrationsmodule, `uv lock --check` und actionlint bestanden.
- Hassfest meldete eine geprüfte und null ungültige Integrationen. Die lokale HACS-Prüfung mit dem offiziellen Action-Image validierte die Metadaten und installierte alle 36 Dateien aus einem simulierten Hauptzweig und Release in leere Verzeichnisse. Der HA-Loader fand in beiden Fällen den Config Flow.
- Die beiden Marketplace-Tests in Core 2026.12.4 verwenden den echten Installationscode und nachgebildete GitHub-Antworten. Die öffentliche [GitHub Actions-Historie](https://github.com/sibbl/ha-kachelmannwetter-scraper/actions) zeigt die Ergebnisse im GitHub-Dienst. `workflow_dispatch` ergänzt die Offline-Installation über HACS und beide Containerprüfungen mit `--outage`. Die CI verwendet keine Live-Wetterdaten.

## Auslieferung

[scripts/package.py](../scripts/package.py) erstellt das [Installations-ZIP 0.2.0](https://github.com/sibbl/ha-kachelmannwetter-scraper/releases/download/0.2.0/ha-kachelmannwetter-scraper-0.2.0.zip) einschließlich Lizenz, Quellenhinweisen und Übersetzungen. Es enthält genau 36 Dateien unter `custom_components/kachelmannwetter_scraper/`. Das Skript nimmt nur explizit aufgelistete Dateien auf und verwirft symbolische Links. Der Quellstand und das ZIP wurden auf private Kennungen, Dateipfade, Zugangsdaten und Bildmetadaten geprüft.

Die Linux-Container und macOS erzeugten bytegleiche Installationsarchive. SHA-256

```text
f807c2b3a8a2ed1edbed4125ce4dcf14d3a87c11a348dab988e9623379901a0a  ha-kachelmannwetter-scraper-0.2.0.zip
```

## Tests wiederholen

### Installation, Prüfungen und Paket

Die [Entwicklungsbefehle der README](../README.md#entwicklung) verwenden die festgeschriebenen Versionen in [uv.lock](../uv.lock). Die erstmalige Installation von Paketen und Container-Images kann Internetzugang benötigen. Ergänzende Prüfungen für Workflows, Mindestversion und die eigenständige Provider-Umgebung ohne Home Assistant laufen so.

```sh
uv lock --check
actionlint
uv run --no-project --python 3.14 --isolated \
  --with-requirements tests/requirements-minimum.txt python -m pytest -q
COVERAGE_FILE=.coverage-provider uv run --isolated --no-project --python 3.14 \
  --with-requirements tests/requirements-provider.txt python -m scripts.test_provider
```

### Kachelmannwetter im Container

Für den Offline-Test siehe [Vorbereitung der lokalen Diagramme](html.md#lokal-prüfen). Für den Live-Test ist `KWS_LOCATION` erforderlich. `--kachelmann-live` löst beim Einrichten einen echten Abruf aus. `--real-hour` wartet auf einen weiteren regelmäßigen Zyklus nach einer Stunde. Die Browseroption `--cards` öffnet ausschließlich das lokale Dashboard der Testinstanz. Sie ändert den ausgewählten Wetterclient nicht.

```sh
uv run --locked --with playwright==1.66.1 python -m scripts.smoke \
  --replay --cards dist/karten.png --options
uv run --locked --with playwright==1.66.1 python -m scripts.smoke \
  --replay --minimum --cards dist/karten-minimum.png --options \
  --mushroom-js /pfad/zu/mushroom.js
uv run --locked --with playwright==1.66.1 python -m scripts.smoke \
  --kachelmann-live --real-hour --cards dist/karten-live.png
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
      COVERAGE_FILE=.coverage-provider uv run --no-project --python 3.14 --isolated \
        --with-requirements tests/requirements-provider.txt python -m scripts.test_provider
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
