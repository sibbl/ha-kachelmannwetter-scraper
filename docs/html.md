# Kompaktvorhersage und 14-Tage-Trend

Die Integration liest die eingebetteten Diagrammdaten von Kachelmannwetter. [§ 2 Abs. 2 der Nutzungsbedingungen](https://kachelmannwetter.com/de/site/nutzungsbedingungen) untersagt automatisierte Zugriffe mit Software, Skripten und Robots. Die Nutzung erfolgt auf eigene Verantwortung.

## Auswahl des Abrufs

| Auswahl im Dialog | Funktionsweise | Voraussetzungen |
|---|---|---|
| `curl_cffi` | Lädt jedes gewählte Diagramm direkt mit dem dynamischen Profil `chrome`. Die synchrone HTTP-Bibliothek läuft in einem Worker. | Standard. Die Abhängigkeit steht im Manifest. |
| `aiohttp` | Lädt dieselben Diagramme über eine von HA verwaltete Session ohne Cookie-Speicher. | Bestandteil von Home Assistant. Die Website kann unterschiedliche HTTP-Clients unterschiedlich behandeln. |
| Playwright mit Chromium oder Google Chrome | Öffnet je Produkt die normale Seite in einem temporären Browserkontext und liest die Antwort für dieses Diagramm. | Ein lokal installiertes Python-Paket `playwright`, der gewählte Browser, Systembibliotheken, eine grafische Sitzung und eine funktionierende Browser-Sandbox. |
| `curl_cffi` mit optionalem Chrome-Aufruf | Versucht zunächst den Direktabruf. Bei einer JavaScript-Zwischenseite mit HTTP 200 wird für dieses Produkt der Browser geöffnet. | Dieselben Voraussetzungen wie bei Playwright. |

Im Standardbetrieb sind es **ein GET für Kompakt** und **ein zusätzlicher GET bei aktiviertem Trend**. Weder der Dialog noch das Öffnen einer Wetterkarte machen zusätzliche Standortanfragen. Playwright lädt neben der eigentlichen HTML-Seite auch Skripte, Bilder, Schriftarten und weitere Ressourcen. Dabei sind Verbindungen zu Drittanbietern möglich. Es gibt keine feste Zahl an Browseranfragen. In normalen HA-Containern und auf HA OS ist die Playwright-Umgebung üblicherweise nicht vorhanden. Die Integration lädt keine Browser nach.

Der optionale Proxy gilt für den gewählten Online-Eintrag. Gib `http://host:port` oder `https://host:port` ohne Pfad, Zugangsdaten und Parameter an. Ein Beispiel ist `http://proxy.example:3128`. Der Host muss aus der HA-Umgebung erreichbar sein. Bei einem Proxyfehler gibt es keinen direkten Ersatzabruf. TLS-Zertifikate werden geprüft. Die Adresse bleibt in den lokalen HA-Optionen und fehlt im Diagnoseexport. Das Feld kann im Optionsdialog wieder geleert werden.

## Von der Orts-URL zur Prognose

1. Aus der deutschen Orts-URL übernimmt `site_id` nur die Kennung. Als Alternative akzeptiert das Formular direkt die Kennung. Der Zielhost ist fest. Abfrageparameter und Fragmente werden verworfen. Dieselbe numerische Kennung kann online nur einmal eingerichtet werden.
2. `ChartRequest` beschreibt die deutsche, metrische Kompaktvorhersage mit Modell `sui-hd` und optional den täglichen Trend. Die HTTP-Clients lesen die HTML-Fragmente `fccompact` und `weathertrend14days`. Der Browser beobachtet die Antworten der regulären Seite für das jeweilige Produkt und die ausgewählte Stadt. Wenn diese Seite die Diagrammdaten bereits selbst enthält und keine passende Diagrammanfrage folgt, kann er das geladene Dokument direkt auswerten.
3. Der [Skriptleser](../custom_components/kachelmannwetter_scraper/provider/charts.py) erkennt Inline-Skripte, überspringt JavaScript-Kommentare und isoliert statische Datenfelder. Er führt keine JavaScript-Ausdrücke aus. Die normale, optionale Browsernavigation selbst führt die Skripte der Website aus.
4. Der [Kompaktparser](../custom_components/kachelmannwetter_scraper/provider/compact.py) verbindet Serien über UTC-Zeitstempel in Millisekunden. Symbole und Richtungen ohne eigene Zeitachse müssen zur Temperaturachse passen. Ein fehlender Wert verschiebt die folgenden Stunden nicht. Die Umrechnung erfolgt vor der Übernahme in den Cache.
5. Der [Trendparser](../custom_components/kachelmannwetter_scraper/provider/trend.py) ergänzt die lokalen Kalendertage. Das Diagramm enthält Tag und Monat. Das Jahr ergibt sich aus dem Aufnahmedatum und der fortlaufenden Zeitachse. Wenn vorhanden, müssen die Wochentage dazu passen.
6. HA speichert den letzten vollständig geprüften Datenstand. Ein Fehler im gewählten Trend lässt den vorherigen gemeinsamen Stand bestehen. Nach einem Fehler im ersten Produkt startet kein zweiter Abruf.

Bei HTTP 401, 403, 451 oder erkanntem Zugriffshinweis startet kein Browser als Ersatz. Der Web-Eintrag stoppt weitere Anfragen. Bei HTTP 429 und `Retry-After` berücksichtigt HA die Wartezeit. Normale Übertragungsfehler werden im nächsten fälligen Zyklus mit wachsendem Abstand erneut geprüft. Es gibt keine Anmeldefunktion, Captcha-Lösung, Proxyrotation oder Übernahme von Browserprofilen.

## Zeitachsen, Einheiten und Grenzen

- Kompakt verwendet `hccompact_model_starttime` und die `hccompact_data_*`-Reihen. `model_run` bezeichnet den Modelllauf. `valid_at` gibt die Stunde an, für die die aktuellen Werte gelten. Fehlt die aktuelle Stunde, zeigt HA nur die Vorhersage. Beim Stundenwechsel ändert sich die Anzeige aus dem Cache, ohne einen zusätzlichen Abruf zu starten.
- Beginnt ein neuer Lauf erst mit der nächsten Stunde, übernimmt HA bereits vergangene und die aktuelle Modellstunde des lokalen Tages aus einem noch gültigen Cache. Lücken in der Zukunft bleiben offen. Wenn der Online-Trend schon mit morgen beginnt und heute fehlt, kann der letzte Tageswert für heute aus einem weniger als 24 Stunden alten Lauf erhalten bleiben. Der ursprüngliche Lauf bleibt am Wert sichtbar.
- Die Windreihen enthalten km/h. Der Parser rechnet vor der Übergabe an HA in m/s um. Die separate grafische Windpfeil-Reihe liefert keine Geschwindigkeitswerte für den Sensor. Die Luftdruckreihe bezieht sich auf Meereshöhe. Schneehöhe wird in cm, die Schneemenge als Wasseräquivalent in mm angegeben.
- Niederschlag je Stunde ist die Summe aus Regen und Schnee. Fehlt einer der beiden Summanden, bleibt die Summe unbekannt. Mehrstündige Balken werden nicht als Einzelstunden gezählt. `precipitation_probability` der Stundenprognose bezieht sich auf mehr als 0,1 mm. Die weiteren Schwellen stehen in `prec_prob_1mm` und `prec_prob_10mm`. Der Sensor der aktuellen Modellstunde enthält die weiteren Schwellen als Attribute. `rain_amount` und `snow_amount` stehen am Sensor `precipitation_1h` für Regen und Schnee. `prec_total` ist die fortlaufende Summe des Diagramms.
- Sonnenscheindauer wird aus Minuten in Stunden umgerechnet. Die drei Wolkenschichten sind unabhängige Prozentangaben. Nur eine ausdrücklich gelieferte vierte Reihe liefert die Gesamtbewölkung. Die gefühlte Temperatur verwendet dieselbe [Steadman-Näherung](datenquellen.md#berechnete-größen) wie der DWD-Modus.
- Die veröffentlichten Tageswerte aus `hc_data_14days_*` haben Vorrang. Der Trend nennt die Niederschlagswahrscheinlichkeit für die 1-mm-Schwelle pro Tag. Liegt nur die Kompaktvorhersage vor, zählen die Diagrammsummen `hccompact_rainsum` und `hccompact_sunsum` ausschließlich für vollständige lokale Tage. An Bruchstücken des ersten und letzten Tages sind solche Summen keine Tagesprognosen. Fehlen veröffentlichte Summen, gelten die Regeln für [vollständige Stundenreihen](datenquellen.md#berechnete-größen).
- Temperatur, Niederschlag, Sonnenscheindauer und Böen können Unter- und Obergrenzen enthalten. Die Grenzen werden aufsteigend geordnet. Fehlt ein zentraler Temperaturwert, wird kein Mittelwert eingesetzt. Daher kann die Anzahl der Hitzetage selbst bei 14 Trendtagen unbekannt sein.
- Bekannte Symbole werden in HA-Zustände übersetzt. Für das Tagessymbol hat ein verfügbarer Niederschlagscode Vorrang vor der Wolkengrafik. Ein positives Gewittersymbol (`tsym`) führt zum Tagesattribut `thunderstorm: true`. Ein leeres Symbol lässt das Attribut offen. Es ist keine Prozentangabe. Fehlt ein passender Zustand, kann bei vollständiger Temperaturprognose das vorhandene Symbol um 12 Uhr Ortszeit dienen. Die Integration gibt kein erfundenes Standardsymbol aus.
- Die [Entitätenliste](../README.md#alle-entitäten) enthält auch die Ergebnisse lokaler Berechnungen. Kompakt und Trend liefern Modellprognosen. Für separate Stationsmessungen gibt es den DWD-Modus.

## Lokal prüfen

Die positiv geprüften Kachelmannwetter-Dokumente sind kein Teil des Repositorys. Nutze für einen lokalen Vergleich ein privates Verzeichnis außerhalb des Projekts. Das Verzeichnis muss `compact.html` und `trend.html` mit den jeweiligen HTML-Antworten samt Inline-Skripten enthalten. Die optionalen Dateien `compact-dom.html` und `trend-dom.html` dienen dem Vergleich mit der vollständigen, gerenderten Seite desselben Abrufs. Behalte die ursprünglichen Änderungszeitpunkte bei. Eine bloße HTML-Hülle vor dem Laden des Diagramms reicht nicht aus.

Der lokale Strukturtest liest keine Links nach. Er gibt Status und Anzahlen aus. Die Umgebungsvariable `KWS_LOCATION` enthält die Ortskennung oder den vollständigen Link, `KWS_REAL_DIR` den Verzeichnispfad. Lege beides in deiner lokalen Umgebung fest. Verwende keine öffentlichen CI-Protokolle für diese Tests.

```sh
uv run --locked python -m scripts.check_html "$KWS_REAL_DIR/compact.html" \
  --trend "$KWS_REAL_DIR/trend.html"
uv run --locked pytest -q tests/test_real_charts.py tests/test_web_ha.py
uv run --locked python -m scripts.smoke --replay
```

Der Vergleich mit einem lokal gestarteten HTTP-Server verwendet für die beiden direkten Clients die Originalantworten. Wahlweise lässt sich auch der Playwright-Client mit installiertem Chrome testen. Der Test lädt die beiden gespeicherten Diagramme von `127.0.0.1`. Die darin enthaltenen Skripte führt er nicht aus.

```sh
KWS_TEST_CHROME=1 uv run --locked --with playwright==1.66.1 python -m pytest -q \
  tests/test_real_charts.py -k real_clients
```

Der Container-Test läuft mit der aktuellen Uhrzeit. Er benötigt Dokumente, die bei 60 Minuten Intervall jünger als sechs Stunden sind. Nach zwei Stunden muss der Warnsensor für veraltete Daten anschlagen. Die Parser- und HA-Tests in pytest verwenden dagegen den ursprünglichen Aufnahmezeitpunkt. Einige Prüfungen erwarten das vollständige Format mit 14 Trendtagen, stündlichen Daten, vollständigen Tagen und Bandbreiten. Ein anderer Modelltyp kann abweichen.

## Den Client austauschen

Das Protokoll [`PageLoader`](../custom_components/kachelmannwetter_scraper/provider/transport.py) verlangt eine Methode `async load(request: ChartRequest) -> bytes`. Ein weiterer Client erhält Produkt und Ziel als `ChartRequest`. Er liefert die begrenzte HTML-Antwort oder einen `ProviderError` mit stabilem Fehlercode und optionaler UTC-Wartefrist. Berücksichtige TLS-Prüfung, feste Zieladresse, Proxy und Zeitgrenzen. Registriere den Client in `provider_for`, im Selektor `ENGINES` und in beiden Übersetzungen. Der [WebsiteProvider](../custom_components/kachelmannwetter_scraper/provider/website.py), der Parser und die HA-Plattformen bleiben davon unabhängig.

Für eine andere Wetterquelle gibt es die übergeordnete [Provider-Schnittstelle](datenformat.md#einen-weiteren-provider-anbinden).
