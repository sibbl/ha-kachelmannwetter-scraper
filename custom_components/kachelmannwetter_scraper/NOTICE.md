# Nutzung, Datenschutz und Lizenzen

## Nutzung auf eigene Verantwortung

[§ 2 Abs. 2 der Nutzungsbedingungen von Kachelmannwetter](https://kachelmannwetter.com/de/site/nutzungsbedingungen) untersagt automatisierte Zugriffe mit Software, Skripten und Robots. Die Nutzung erfolgt auf eigene Verantwortung. Die MIT-Lizenz gilt für die Software.

Wetterdaten können fehlen, verspätet eintreffen, unzutreffend sein oder vom Wetter an deinem Standort abweichen. Stationsmessungen, Modellprognosen und berechnete Werte haben unterschiedliche Aussagekraft. Bei einem Ausfall kann Home Assistant zeitweise ältere Werte anzeigen. Prüfe Herkunft, Zeitstempel und die Warnung für veraltete Daten.

**Verwende die Integration niemals als alleinige Grundlage für Entscheidungen, bei denen Menschen, Tiere oder Sachen zu Schaden kommen könnten.** Beachte amtliche Unwetterwarnungen. Verwende insbesondere für Frostschutz, Markisen, Fenster oder Pumpen unabhängige Schutzvorrichtungen, sichere Ausfallzustände und eine manuelle Eingriffsmöglichkeit.

Die Software wird unentgeltlich im vorliegenden Zustand bereitgestellt. Es werden keine Garantien für Richtigkeit, Vollständigkeit, Aktualität, Verfügbarkeit, Eignung für einen bestimmten Zweck oder eine fortlaufende Wartung übernommen. Die Gewährleistungs- und Haftungsbeschränkungen der [MIT-Lizenz](LICENSE) gelten nur, soweit das anwendbare Recht dies zulässt.

**Zwingende gesetzliche Rechte bleiben unberührt.** Insbesondere werden die Haftung für Vorsatz und grobe Fahrlässigkeit, für schuldhaft verursachte Schäden an Leben, Körper oder Gesundheit sowie eine zwingende gesetzliche Produkthaftung weder ausgeschlossen noch beschränkt. Diese Hinweise ändern die MIT-Lizenz und die Lizenzen der jeweiligen Datenquellen nicht.

## Datenschutz im Betrieb

- **Kachelmannwetter Kompakt 1×1 und Trend.** Nur wenn du den Online-Abruf wählst, sendet die Integration die Ortskennung über HTTPS an `kachelmannwetter.com`. Der Dienst kann den Ort, die öffentliche IP-Adresse, den Zeitpunkt und technische Angaben sehen. Der angegebene Ort kann Rückschlüsse auf deinen Wohnort zulassen. Der Abruf benötigt keine Anmeldung. Es werden keine Cookies aus einem persönlichen Browserprofil übernommen. Playwright startet bei Auswahl einen separaten Browserkontext. Die Website kann darin Ressourcen von Drittanbietern laden, JavaScript ausführen und vorübergehend Cookies setzen. Die Integration speichert weder HTML noch Browserprofile als Wettercache.
- **Proxy.** Die Adresse wird in den lokalen HA-Optionen gespeichert. Verwende nur vertrauenswürdige Proxys. Der Betreiber kann unter anderem deine IP-Adresse, Zielhost und Zeitpunkt erfahren. Bei TLS-Inspektion kann auch der Inhalt sichtbar sein. Adressen mit Anmeldedaten werden abgelehnt. Stelle keine Proxy-Adressen, besuchten Orts-URLs oder Seitenkopien in öffentliche Issues.
- **Lokale JSON- oder HTML-Datei.** Die Integration liest die ausgewählte Datei in Home Assistant. Sie sendet den Inhalt an keinen Wetterdienst. Verwende neutrale Kennungen und speichere keine Zugangsdaten in der Wetterdatei.
- **DWD Open Data.** Home Assistant berechnet die Entfernung zu öffentlichen Stationen lokal. Die Integration sendet weder die konfigurierten HA-Koordinaten noch den Anzeigenamen an den DWD. Bei der Abfrage von `opendata.dwd.de` sieht der Dienst unter anderem die gewählte Stationskennung im Dateipfad, die öffentliche IP-Adresse des Anschlusses oder Proxys, den Zeitpunkt und technische HTTP-Angaben. Daraus kann sich die ungefähre Region ergeben. Siehe die [Datenschutzhinweise des DWD](https://www.dwd.de/DE/service/datenschutz/datenschutz_node.html).
- **Speicherung.** Home Assistant speichert Einstellungen, Namen und Kennungen lokal. Der Integrationscache in `.storage` enthält den normalisierten Wetterbericht, Zeitstempel und Fehlerstatus. Der Cache ist keine verschlüsselte Ablage. Beim Entfernen des Eintrags löscht die Integration ihren Cache. Eigene JSON- oder HTML-Dateien, HA-Verlauf, Protokolle und Sicherungen können separat erhalten bleiben. Prüfe die Aufbewahrung und Zugriffsrechte in deiner Installation.
- **Weitergabe.** Die Integration enthält keine eigene Telemetrie und sendet keine Diagnosen an die Projektbetreiber. Andere von dir aktivierte Dienste, Dashboards oder Automationen können HA-Daten weitergeben. Bei Installation und Updates über GitHub, HACS oder Marketplace gelten zusätzlich die Bedingungen dieser Dienste.
- **Hilfe und Fehlermeldungen.** Der eigene Diagnoseabschnitt enthält unter anderem Datenquelle, Zeitpunkte, Sensorgruppen und Fehlerstatus. Home Assistant kann allgemeine Systeminformationen ergänzen. Öffentliche Issues und Anhänge sind weltweit lesbar. Teile nur die zur Fehlersuche nötigen, von dir geprüften Ausschnitte. Entferne Namen, Pfade, Standortangaben, Kennungen, Adressen, Tokens und sonstige Geheimnisse. Veröffentliche keine kompletten HA-Konfigurationen, Sicherungen oder Diagnosearchive.

## English summary

[Section 2(2) of the website terms](https://kachelmannwetter.com/de/site/nutzungsbedingungen) prohibits automated access using software, scripts and robots. Use this integration at your own risk. Weather data may be inaccurate, missing or stale. Follow official warnings and use independent safety controls. The software is provided as is under the [MIT License](LICENSE), subject to applicable law. Mandatory rights and liabilities remain unaffected.

Local weather files stay in Home Assistant. The online HTML option sends the selected location ID to Kachelmannwetter, which can also see network metadata. Optional browser mode can load scripts and resources from third parties. A configured proxy sees connection details and potentially the content if it inspects TLS. Its address is stored in your HA options. Do not share URLs, proxy details or page captures. If you select DWD, it receives the public station ID and network metadata including the public IP address. Distances are calculated locally. The integration does not transmit your HA coordinates or device name to DWD. Home Assistant can retain location data in settings, history and backups. Removing an entry deletes the integration cache. Review and redact diagnostics before sharing.

## Unabhängigkeit und Rechte

Dies ist ein unabhängiges Community-Projekt. Es besteht keine offizielle Verbindung zu Kachelmannwetter, Meteologix, dem Deutschen Wetterdienst, Home Assistant oder HACS. Die Bezeichnungen dienen der Identifikation der betreffenden Angebote. Die Rechte an Namen und Marken liegen bei den jeweiligen Rechteinhabern.

Der eigene Programmcode steht unter der [MIT-Lizenz](LICENSE). Für Wetterdaten und die Stationsliste gelten die folgenden eigenen Quellen- und Lizenzhinweise.

## Offene Daten

© Deutscher Wetterdienst (DWD), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Es gelten die [Quellenhinweise des DWD](https://www.dwd.de/copyright).

* Die lokale Stationsauswahl beruht auf dem [Verzeichnis deutscher Synop-Stationen](https://opendata.dwd.de/weather/weather_reports/stationlist_synoptic_germany.csv) vom 31.12.2026. Übernommen wurden Kennung, Name und auf fünf Nachkommastellen gerundete Koordinaten. Enthalten sind Stationen mit fünfstelliger Kennung beginnend mit 10, die an diesem Tag sowohl in MOSMIX_L als auch im POI-Verzeichnis standen. Doppelte Kennungen wurden zusammengefasst.
* [MOSMIX_L](https://opendata.dwd.de/weather/local_forecasts/mos/MOSMIX_L/single_stations/) und [Stationsberichte](https://opendata.dwd.de/weather/weather_reports/poi/) werden bei Auswahl von DWD gefiltert, in andere Einheiten umgerechnet und zu Zeitreihen und Kennzahlen verarbeitet. Die Dateien in tests/fixtures/10471.kmz und tests/fixtures/10471.csv sind unveränderte Ausschnitte des Angebots für eine Station, abgerufen am 31.12.2026. Für die daraus oder aus späteren Abrufen abgeleiteten JSON-Beispiele und die DWD-Werte in Screenshots gelten dieselben Quellenhinweise.
* Bei öffentlicher Weitergabe der DWD-Daten beachte insbesondere die Namensnennung, den Lizenzhinweis und die Kennzeichnung von Änderungen. Ein Beispiel für eine bearbeitete Darstellung ist „Daten © Deutscher Wetterdienst, CC BY 4.0, Einheiten umgerechnet und zu Tageswerten zusammengefasst“. Füge die oben verlinkte Quelle und Lizenz bei.
* Die Urheber des Projekts verantworten die Verarbeitung. Der DWD ist weder Herausgeber noch Unterstützer der Integration.

## Referenz

Die kompatiblen Feldnamen orientieren sich an [globus243/kachelmannwetter-ha](https://github.com/globus243/kachelmannwetter-ha/tree/e51acd5568f288de16312e4337f8c52a6a5beb8b). Es werden keine Zugangsdaten oder proprietären Wetterdaten mitgeliefert. Für die Referenz gilt folgende Lizenz.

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
