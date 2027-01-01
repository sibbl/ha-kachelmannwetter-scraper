# Kachelmannwetter Scraper für Home Assistant

**Stündliche Vorhersagen und bis zu 14 Tage Wetter von Kachelmannwetter** auf den nativen Wetterkarten von Home Assistant. Gib die Orts-URL oder Ortskennung ein. Die Integration liest die Diagrammdaten von Kompakt 1×1 und dem 14-Tage-Trend. Sie braucht weder einen Meteologix-API-Schlüssel noch einen externen Dienst, MQTT oder einen Zeitplan außerhalb von HA.

> **Hinweis zu Kachelmannwetter** · [§ 2 Abs. 2 der Nutzungsbedingungen](https://kachelmannwetter.com/de/site/nutzungsbedingungen) untersagt automatisierte Zugriffe mit Software, Skripten und Robots. Die Nutzung erfolgt auf eigene Verantwortung.

- **Ein Gerät je Standort** mit eigener Wetterentität und bis zu 61 weiteren Entitäten für Wetterdaten und Diagnose. Einrichtung und Optionen gibt es auf Deutsch und Englisch.
- **Direktabruf mit `curl_cffi`** im dynamischen Chrome-Profil. Der Standardbetrieb benötigt keinen Browser. Optional kannst du `aiohttp`, Playwright oder einen festen HTTP(S)-Proxy auswählen.
- **Eine gemeinsame Aktualisierung** frühestens alle 60 Minuten. Die aktuelle Modellstunde, lokale Tagesgrenzen und Niederschlagssummen werden aus dem Cache nachgeführt.
- **Weitere Quellen** sind DWD Open Data mit optionalen Stationsmessungen sowie lokale Dateien. Die Integration wechselt die Quelle nie automatisch.

| Datenquelle | Inhalt | Wetter-GETs pro Standort und erfolgreichem Zyklus |
|---|---|---:|
| Kachelmannwetter Kompakt 1×1 | Stündliche Modellwerte und vollständige Tage | 1 |
| Kompakt 1×1 mit 14-Tage-Trend, Standard | Zusätzlich Tageswerte und Prognosebandbreiten | 2 |
| Gespeicherte HTML-Diagramme | Derselbe Parser für lokale Dateien | 0 |
| Lokale JSON-Datei | Eigene Wetterdaten im [dokumentierten Format](docs/datenformat.md) | 0 |
| DWD Open Data | Stündliche MOSMIX_L-Modellvorhersage für eine ausgewählte Station, meist rund 10 Tage | 1 |
| DWD mit Stationsmessungen | Zusätzlich POI-Stationsbericht | 2 |

Die Angaben gelten für die direkten HTTP-Clients. Playwright lädt die normale Webseite einschließlich weiterer Ressourcen. Ein Proxy kann eine zusätzliche `CONNECT`-Anfrage für den HTTPS-Tunnel benötigen. Die Installation selbst löst keinen Wetterabruf aus.

Wetterdaten können fehlen, falsch oder veraltet sein. Verlasse dich bei Gefahr auf amtliche Warnungen und sichere kritische Automationen unabhängig ab. [Hinweise zu Datenschutz, Haftung und Datenlizenzen](custom_components/kachelmannwetter_scraper/NOTICE.md) · [MIT-Lizenz](LICENSE)

[Installation](#installation) · [Einrichtung](#einrichtung) · [Karten und Aktionen](#karten-und-aktionen) · [Alle Entitäten](#alle-entitäten) · [Vergleich der 95 Referenzentitäten](docs/referenz.md) · [Quellenprüfung](docs/datenquellen.md) · [Testbericht](docs/testbericht.md)

## Installation

Die Integration benötigt **Home Assistant ab 2026.10.4**. Die offiziellen HA-Container 2026.10.4 und 2026.12.4 enthalten den Standardclient. Home Assistant verwaltet die im Manifest angegebene Python-Abhängigkeit. Playwright ist optional und nur in entsprechend ausgestatteten Umgebungen verfügbar.

### HACS als benutzerdefiniertes Repository

1. Öffne in [HACS](https://www.hacs.xyz/docs/marketplace/) das Menü **⋮ → Benutzerdefinierte Repositories**.
2. Trage `https://github.com/sibbl/ha-kachelmannwetter-scraper` ein und wähle **Integration**.
3. Füge das Repository hinzu, suche **Kachelmannwetter Scraper** und lade die Integration herunter.
4. Starte HA neu. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen**.

HACS und Marketplace verwenden den Quellordner im Repository. Das manuelle ZIP ist für die direkte Installation in `/config` gebaut.

### Manuelle Installation mit dem ZIP

1. Sichere eine eventuell vorhandene gleichnamige Custom-Integration. Lade das [Installations-ZIP](https://github.com/sibbl/ha-kachelmannwetter-scraper/releases/download/0.2.0/ha-kachelmannwetter-scraper-0.2.0.zip) und die [SHA-256-Datei](https://github.com/sibbl/ha-kachelmannwetter-scraper/releases/download/0.2.0/ha-kachelmannwetter-scraper-0.2.0.zip.sha256) aus dem [Release](https://github.com/sibbl/ha-kachelmannwetter-scraper/releases/latest) herunter.
2. Entpacke `ha-kachelmannwetter-scraper-0.2.0.zip` **in den Konfigurationsordner** von Home Assistant, üblicherweise `/config`. Das ZIP enthält bereits `custom_components/`. Wenn du stattdessen den Quellcode heruntergeladen hast, kopiere nur den Ordner `custom_components/kachelmannwetter_scraper` aus dem Repository in den gleichnamigen Unterordner deines Konfigurationsverzeichnisses.
3. Prüfe, dass `/config/custom_components/kachelmannwetter_scraper/manifest.json` direkt an dieser Stelle liegt. Die Datei darf nicht eine weitere Verzeichnisebene tiefer liegen.
4. Starte Home Assistant neu. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und suche nach **Kachelmannwetter Scraper**.

Zur Integritätsprüfung vor dem Entpacken kannst du im Downloadordner auf macOS oder Linux `shasum -a 256 -c ha-kachelmannwetter-scraper-0.2.0.zip.sha256` ausführen. Die erwartete Prüfsumme steht im [Testbericht](docs/testbericht.md#auslieferung).

Bei einem Update ersetze nur den Integrationsordner. Die lokalen Wetterdateien liegen separat. Einträge, Geräte und Entitäten bleiben beim Update über ihre Kennungen zugeordnet.

### Marketplace ab Home Assistant 2026.11

Öffne das [Repository direkt im Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=sibbl&repository=ha-kachelmannwetter-scraper&category=integration) oder füge es über den Link zu GitHub hinzu.

1. Öffne **Einstellungen → Marketplace → Über Link hinzufügen** (*Add from link*). Verbinde GitHub, falls Home Assistant dich dazu auffordert.
2. Gib `https://github.com/sibbl/ha-kachelmannwetter-scraper` ein. Falls du einen Typ auswählen musst, wähle **Integration**.
3. Wähle **Hinzufügen**, öffne den Eintrag und installiere ihn. Folge einem eventuellen Hinweis zum Neustart.
4. Füge die Integration über **Geräte & Dienste** hinzu.

Details in der [offiziellen Marketplace-Anleitung für eigene Repositories](https://www.home-assistant.io/integrations/marketplace/#custom-repositories). Die GitHub-Verbindung dient der Installation und Updates. Für den Wetterabruf wird sie nicht verwendet.

## Einrichtung

### Kachelmannwetter Kompakt 1×1

Nach Installation und Neustart kannst du [die Einrichtung in Home Assistant öffnen](https://my.home-assistant.io/redirect/config_flow_start/?domain=kachelmannwetter_scraper) oder den folgenden Menüweg nutzen.

1. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen → Kachelmannwetter Scraper**. Wähle **Kachelmannwetter · Kompakt 1×1 und Trend**.
2. Kopiere den Link zur Kompaktvorhersage deines Orts oder die Ortskennung aus dem Link. Das Format lautet `https://kachelmannwetter.com/de/vorhersage/<Ortskennung>/kompakt1x1`. Die Kennung besteht aus einer Zahl, einem Bindestrich und dem Ortsnamen aus der URL. Die Integration verwendet die Zeitzone `Europe/Berlin`.
3. Behalte **curl_cffi · Chrome-Profil ohne Browser** bei. Der **14-Tage-Trend** ist voreingestellt. Wenn du nur die Kompaktvorhersage brauchst, schalte ihn aus. Damit entfällt der zweite GET.
4. Lass **Proxy für Kachelmannwetter** leer oder gib einen vertrauenswürdigen Proxy mit Port ein, beispielsweise `http://proxy.example:3128`. Zugangsdaten gehören nicht in dieses Feld.
5. Lege bei Bedarf Anzeigename, Sensorgruppen und Intervall zwischen 60 und 1.440 Minuten fest. Prüfe nach dem Speichern am Gerät den **Verbindungsstatus**, den **Prognoselauf** und die **Vorhersagedauer**.

Der Dialog extrahiert die Kennung lokal und verwirft angehängte URL-Parameter. Der erste reguläre Abruf erfolgt nach dem Speichern. Es gibt keine zusätzliche Ortsabfrage.

<details>
<summary>Einrichtungsdialog mit Trend und Proxy anzeigen</summary>

![Leerer Einrichtungsdialog in Home Assistant mit Ortslink, Abrufintervall, Sensorgruppen, optionalem Proxy und Wahl des Clients](docs/einrichtung.png)

</details>

**Warum die Karte anfangs „Unbekannt“ anzeigen kann** · Die Kompaktvorhersage beginnt gelegentlich erst zur nächsten vollen Stunde. Die Vorhersagen stehen dann bereits zur Verfügung. HA übernimmt Temperatur und Zustand automatisch, sobald die erste Modellstunde gilt. Spätere Aktualisierungen behalten die passende Stunde aus dem Cache. Mit `show_current: false` kannst du den Kopfbereich einer Vorhersagekarte ausblenden.

**Was die Daten bedeuten** · Kompakt und Trend sind Modellprodukte. Das stündliche Niederschlagsrisiko bezieht sich auf Mengen über 0,1 mm, der Trend auf die 1-mm-Schwelle pro Tag. Der Trend hat bei Tageswerten Vorrang. Die Produkte können unterschiedliche Mengen nennen. Bei fehlender zentraler Temperatur bleiben die verfügbaren Bandbreiten erhalten. [Details zu den Diagrammen, zum Proxy und zum Browser](docs/html.md).

### Gespeicherte HTML-Diagramme

Lege die Kompaktvorhersage als `/config/kachelmannwetter_scraper/<Ortskennung>.html` ab. Eine zweite Datei `<Ortskennung>.trend.html` im selben Ordner ergänzt die Tageswerte. Verwende die Diagrammantwort oder das vollständig geladene HTML mit eingebetteten Daten. Wähle **Gespeicherte HTML-Diagramme** und gib die Kennung ein. Das Änderungsdatum dient als Bezugszeit. Die Dateien werden ohne Netzwerkzugriff und ohne Ausführung der eingebetteten Skripte eingelesen.

### Live mit dem Deutschen Wetterdienst

1. Wähle **DWD Open Data über das Internet**. Die Standortliste umfasst 206 deutsche Stationen. Die Reihenfolge und die ungefähren Entfernungen berechnet HA aus dem eigenen Standort. Die Koordinaten deines Zuhauses bleiben in Home Assistant.
2. Wähle die Station anhand von Name, Kennung und Entfernung, beispielsweise `Leipzig-Holzhausen · 10471`. Die nächste Station ist vorausgewählt. Auf der Tastatur kannst du bei geöffnetem Menü den Namensanfang tippen und mit der Eingabetaste auswählen.
3. Lass den Namen für die automatische Benennung leer oder gib einen eigenen Namen mit höchstens 80 Zeichen ein. Ein aussagekräftiger Name wäre `DWD Leipzig-Holzhausen`.
4. Belasse das Intervall bei 60 Minuten oder wähle bis zu 1.440 ganze Minuten. Aktiviere **Stationsmessungen**, wenn du zusätzlich Messwerte brauchst. Die übrigen vier Gruppen sind standardmäßig aktiviert.
5. Wenn du einen Proxy benötigst, trage ihn wie beim HTML-Abruf ein. Beim Speichern prüft HA die DWD-Daten und verwendet das Ergebnis gleich für die Entitäten. Die übliche Startabfrage entfällt dadurch.

Die Wetterkarte zeigt im DWD-Modus die Modellwerte. Die Sensoren mit dem Namensanfang **Station** zeigen separat die Messungen samt Messzeit. Gelegentlich gemeldete Werte, etwa 24-Stunden-Summen, bleiben zwischen Meldeterminen unbekannt. Für die Beispiele weiter unten ersetzt du die lokale Wetterentität durch die deiner Station. Mit dem Standardnamen ergab der Test für Holzhausen `weather.dwd_leipzig_holzhausen`.

![Native HA-Wetterkarten für Stunden und Tage mit der DWD-Prognose für Leipzig-Holzhausen](docs/dwd-wetterkarten.png)

Die Abbildung zeigt die Modellvorhersage für Leipzig-Holzhausen aus dem Live-Test vom 31.12.2026 um 20:05 Uhr MEZ. Daten © [Deutscher Wetterdienst](https://www.dwd.de/copyright), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), umgerechnet und zu Tageswerten zusammengefasst.

**Welche Angaben gelten für welchen Zeitraum?**

| Gesuchte Angabe | Passender Wert |
|---|---|
| Aktuelle Temperatur | Die Wetterkarte und der Sensor `temperature` zeigen die Modelltemperatur zur letzten vollen Stunde. Für die jüngste Stationsmessung verwende `station_temperature` und das Attribut `measured_at`. |
| Wird es in den nächsten Stunden nass? | `prec_sum_1h`, `prec_sum_3h`, `prec_sum_6h`, `prec_sum_12h` und `prec_sum_24h` summieren zukünftige Stundenabschlüsse. Die zugehörigen Wahrscheinlichkeiten stehen in der stündlichen Vorhersage. |
| Wie viel hat es geregnet? | `station_precipitation_1h` ist die gemeldete Niederschlagsmenge der zurückliegenden Stunde. `precipitation_1h` ist die Modellmenge zur Gültigkeitszeit des Modells. Niederschlag kann auch Schnee enthalten. |
| Steigt oder fällt der Luftdruck? | `station_pressure_change` vergleicht den auf Meereshöhe reduzierten Luftdruck der Station mit dem Wert genau drei Stunden zuvor. Positive Werte zeigen einen Anstieg. Fehlt eine der beiden Meldungen, bleibt der Sensor unbekannt. |
| Wie warm wird es morgen? | `temp_min_tomorrow` und `temp_max_tomorrow` sind die kleinste und größte stündliche Modelltemperatur des nächsten lokalen Kalendertags. |

Die aktuelle DWD-Auswahl liefert keine Bodentemperaturen in der Erde, keine Schneefallgrenze, keinen UV-Index, keine Frostwahrscheinlichkeit und keine Luftmassentemperatur. Diese Felder können über die lokale Datei bereitgestellt werden. Die Temperatur in 5 cm Höhe ist ein eigener Lufttemperaturwert. Die [Quellenbeschreibung](docs/datenquellen.md#modellparameter-und-zeitlicher-bezug) erklärt unter anderem, was die Temperaturunsicherheit und die Sonnenwahrscheinlichkeit bedeuten.

### Offline mit einer lokalen Datei

1. Lege eine aktuelle UTF-8-Datei wie `/config/kachelmannwetter_scraper/musterstadt.json` an. Beachte das [Dateiformat](docs/datenformat.md).
2. Wähle **Lokale JSON-Datei ohne Netzwerkzugriff** und die Kennung `musterstadt`. Der Wert von `location` und der Dateiname ohne `.json` müssen übereinstimmen.
3. Vergib beispielsweise den Namen `Kachelmannwetter Musterstadt` und wähle die gewünschten Gruppen. Die Datei wird vor dem Speichern geprüft.

Die Integration liest die Datei in jedem Zyklus neu. Sie beschafft dafür keine Wetterdaten. Ersetze eine Datei nur durch einen neuen vollständigen Datenstand mit den tatsächlichen Zeitstempeln. Das [historische DWD-Beispiel](tests/fixtures/10471.json) ist eine Formatvorlage und wird nach Ablauf absichtlich abgelehnt. Ein leerer Ordner reicht zum Einrichten nicht aus.

Die Integrationsseite kann auch bei lokalen Dateien **Erfordert Internet** anzeigen. Home Assistant leitet diesen Hinweis aus der gemeinsamen Manifestangabe `cloud_polling` für die Online-Quellen ab. Der Dateimodus selbst benötigt keinen Internetzugriff.

### Mehrere Standorte und spätere Änderungen

Richte weitere Orte über **Integration hinzufügen** ein. Die Kombination aus Quelle und Ortskennung ist eindeutig. Jeder Eintrag erhält **ein Gerät**, eine eigene Wetterentität und einen eigenen Cache. Unter **Geräte & Dienste → Kachelmannwetter Scraper → Konfigurieren** änderst du Name, Intervall und Sensorgruppen. Bei Online-Quellen ist auch der Proxy änderbar, bei Kachelmannwetter zusätzlich der HTTP-Client und der Trend. Ein Wechsel erhält den Cache und den nächsten zulässigen Abrufzeitpunkt. Die interne `unique_id` setzt sich aus der unveränderlichen Eintrags-ID und dem Feldschlüssel zusammen. Umbenennung und Neustart erhalten die Registry-Zuordnung.

Für eine andere Quelle oder Ortskennung lege einen eigenen Eintrag an. Beim Entfernen löscht HA den privaten Cache des Eintrags. Die Quelldatei bleibt erhalten. Wenn du Stationsmessungen beim DWD später aktivierst, kommen neue Messwerte beim nächsten fälligen Abruf.

Abgewählte Sensorgruppen verschwinden aus der Liste. Beim erneuten Aktivieren nutzt HA wieder dieselben eindeutigen Kennungen. Automationen für abgewählte Entitäten erhalten bis dahin keine neuen Werte.

## Karten und Aktionen

Die folgenden IDs entstanden in einer deutschsprachigen Testinstanz mit dem Gerätenamen `Kachelmannwetter Musterstadt`. In deiner Instanz hängen sie von Name, Sprache und Entity Registry ab. Kopiere bei Bedarf die tatsächlichen IDs aus **Einstellungen → Geräte & Dienste → Entitäten**.

| Inhalt | Beispiel-Entity-ID |
|---|---|
| Wetter | `weather.kachelmannwetter_musterstadt` |
| Temperatur | `sensor.kachelmannwetter_musterstadt_temperatur` |
| Messung | `sensor.kachelmannwetter_musterstadt_station_temperatur` |
| Niederschlag nächste 3 h | `sensor.kachelmannwetter_musterstadt_niederschlag_nachste_3_stunden` |
| Veraltet | `binary_sensor.kachelmannwetter_musterstadt_daten_veraltet` |
| Letzter Erfolg | `sensor.kachelmannwetter_musterstadt_letzte_erfolgreiche_aktualisierung` |

### Native Lovelace-Wetterkarten

```yaml
type: vertical-stack
cards:
  - type: weather-forecast
    entity: weather.kachelmannwetter_musterstadt
    forecast_type: hourly
    show_current: true
    show_forecast: true
  - type: weather-forecast
    entity: weather.kachelmannwetter_musterstadt
    forecast_type: daily
    show_current: true
    show_forecast: true
```

### Mushroom Cards

Ein [Screenshot mit separaten Testdaten für die lokalen Karten](docs/wetterkarten.png) zeigt die beiden Zusatzkarten. Für dieses optionale Dashboard-Beispiel muss [Mushroom](https://github.com/piitaya/lovelace-mushroom) installiert sein. Die Integration selbst benötigt keine Zusatzkarten.

```yaml
type: horizontal-stack
cards:
  - type: custom:mushroom-entity-card
    entity: sensor.kachelmannwetter_musterstadt_temperatur
    name: Temperatur
    icon: mdi:thermometer
  - type: custom:mushroom-entity-card
    entity: sensor.kachelmannwetter_musterstadt_niederschlag_nachste_3_stunden
    name: Niederschlag in 3 h
    icon: mdi:weather-rainy
```

### Vorhersage mit weather.get_forecasts

Unter **Entwicklerwerkzeuge → Aktionen** kannst du beide Beispiele einzeln ausführen. In einem Skript liest du beispielsweise `stunden['weather.kachelmannwetter_musterstadt'].forecast`. Eine Abfrage der Prognose löst keine zusätzliche HTTP-Anfrage aus.

```yaml
action: weather.get_forecasts
target:
  entity_id: weather.kachelmannwetter_musterstadt
data:
  type: hourly
response_variable: stunden
```

```yaml
action: weather.get_forecasts
target:
  entity_id: weather.kachelmannwetter_musterstadt
data:
  type: daily
response_variable: tage
```

Die Wetterentität benutzt die nativen HA-Vorhersagemethoden. Die Ergebnisse enthalten ISO-8601-Zeitstempel in UTC. Der Tageszeitpunkt entspricht Mitternacht am Standort. Bei deutscher Winterzeit erscheint er in UTC als 23 Uhr des Vortags. Home Assistant rechnet Standardfelder in die Anzeigeeinheiten der Instanz um. Zusätzliche Felder wie `temp_max_low`, `prec_high` oder `sun_hours` behalten ihre dokumentierten Einheiten.

### Automation für Niederschlag

Dieses Beispiel erzeugt beim Überschreiten von 2 mm in den nächsten drei Stunden einen Hinweis in HA. Die Bedingung schließt veraltete Daten aus. Ein fehlender Zahlenwert erfüllt den Auslöser nicht.

```yaml
alias: Niederschlag in den nächsten drei Stunden
triggers:
  - trigger: numeric_state
    entity_id: sensor.kachelmannwetter_musterstadt_niederschlag_nachste_3_stunden
    above: 2
conditions:
  - condition: state
    entity_id: binary_sensor.kachelmannwetter_musterstadt_daten_veraltet
    state: "off"
actions:
  - action: persistent_notification.create
    data:
      title: Regenschutz einplanen
      message: >-
        Die Vorhersage meldet
        {{ states('sensor.kachelmannwetter_musterstadt_niederschlag_nachste_3_stunden') }}
        mm Niederschlag für die nächsten drei Stunden.
mode: single
```

## Aktualisierungen und Datenqualität

- **Eine gemeinsame Aktualisierung je Standort** über einen `DataUpdateCoordinator`. Keine einzelnen Sensorabrufe. Manuelle Aktualisierungen mit `homeassistant.update_entity`, Kartenaufrufe und Neuladen respektieren den nächsten fälligen Zeitpunkt.
- **Fehler** führen zur Kennzeichnung als veraltet. Der letzte gültige Stand bleibt erhalten. Bei 60 Minuten Intervall liegen zwischen weiteren Versuchen 1, 2, 4, 8, 16 und danach höchstens 24 Stunden. Ein längeres `Retry-After` hat Vorrang. Bei einer Sekundenangabe zählt die Wartefrist ab Empfang der Antwort. Die direkten HTTP-Clients haben höchstens 15 Sekunden pro Anfrage. Playwright hat einschließlich Browserstart ein Zeitlimit von 45 Sekunden pro Seite. Bei verweigertem Zugriff auf die Kompaktseite (z. B. HTTP 403) setzt der Eintrag weitere Abrufe aus. Ein Proxywechsel setzt diese Sperre nicht zurück.
- **Alter** bezieht sich auf den Gültigkeitszeitpunkt des zuletzt eingelesenen Datenstands. Ein wiederholtes Lesen derselben Datei setzt dieses Alter nicht zurück. Ab zwei Intervallen gilt der Stand als veraltet. Ab drei Intervallen, frühestens nach sechs Stunden, werden Wetterentität und Wetterwerte `unavailable`. Diagnosewerte bleiben zugänglich. Stationswerte besitzen zusätzlich eine eigene Altersprüfung nach Messzeit.
- **Speicherung** über HA Storage mit privater Datei und atomarem Schreiben. Der letzte gültige Stand, der Fehlerzähler und die nächste zulässige Abrufzeit überstehen einen Neustart. Läuft beim Neuladen gerade eine Aktualisierung, wartet HA auf die Antwort und das Speichern. So bleibt auch eine verspätete Wartefrist erhalten.
- **Zeit und Prognose** werden lokal nachgeführt. Die nächste Stunde bezeichnet den nächsten vollen Stundenzeitpunkt samt der dort endenden Niederschlagsperiode. Lokale Tage können 23, 24 oder 25 Stunden haben. Fehlende Stunden verhindern die betroffenen Summen und Extremwerte. 14-Tage-Kennzahlen erfordern 14 vollständige Tageswerte.
- **Heute bei Kachelmannwetter und DWD** kann nach der Ersteinrichtung unvollständig sein. Spätere Modellläufe ergänzen bereits verstrichene Stunden des Tages aus dem Cache. `model_runs` kennzeichnet gemischte Läufe. Zu jeder vollen Stunde wechselt die Ansicht zur passenden bereits geladenen Modellstunde. Messzeit und Cache-Alter bleiben davon unabhängig.
- **Herkunft** steht in `provider` und `source`. `model` bezeichnet die Modellprognose, `station` eine Messung, `analysis` eine angelieferte Analyse und `calculated` eine Berechnung. Lokale Himmelsereignisse können `astronomy` tragen. `valid_at`, `measured_at`, `date`, `model_run` und `stale` ordnen die Werte zeitlich ein.
- **Fehlende Werte** erscheinen als `unknown` oder fehlen in der Prognose. Der Zahlenwert `0` gilt nur für explizite oder vollständig berechnete Nullwerte. Eine ausdrücklich leere Risikoliste ergibt null Risiken.

## Alle Entitäten

| Quelle mit allen unterstützten Gruppen | Sensoren | Binärsensoren | Wetter | Insgesamt |
|---|---:|---:|---:|---:|
| Kachelmannwetter, online oder lokal | 59 | 2 | 1 | **62** |
| DWD Open Data mit Stationsmessungen | 97 | 2 | 1 | **100** |
| Lokale JSON-Datei mit Stationsmessungen | 138 | 2 | 1 | **141** |

Ohne Stationsgruppe entstehen beim DWD 79 und bei JSON 97 Entitäten. Gezählt sind die angelegten Entitäten. Welche davon tatsächlich einen Wert liefern, hängt von den Quelldaten ab.

| Plattform und Schlüssel | Bedeutung |
|---|---|
| `weather` · `weather` | Wetterzustand, Standardattribute, stündliche und tägliche Vorhersage |
| `binary_sensor` · `is_day` | Tag bei Sonnenaufgang bis Sonnenuntergang oder nach mitgeliefertem Tag/Nacht-Wert |
| `binary_sensor` · `stale` | Diagnose der Klasse `problem`, eingeschaltet bei Fehler oder veralteten Wetterdaten |

Alle folgenden Schlüssel gehören zu `sensor`. Die Spalte **Kachelmannwetter** nennt das jeweilige Diagramm oder eine Berechnung aus den Modellwerten. Manche Modelle liefern nur die drei Wolkenschichten. Die Gesamtbewölkung bleibt dann unbekannt. Ohne vollständige 14 Tageshöchstwerte bleibt auch die Anzahl der Hitzetage offen. Die Spalte **DWD** beschreibt die unterstützten Datenprodukte. MOSMIX steht für Modellwerte, POI für Stationsmeldungen. Ein Strich bedeutet, dass die jeweilige Quelle dieses Feld nicht unterstützt. Die Einheiten sind die nativen Einheiten vor einer eventuellen HA-Umrechnung.

<!-- catalog:start -->

### Aktuelles Wetter

20 Sensoren mit JSON, 15 mit Kachelmannwetter, 17 mit DWD.

| Anzeigename | Schlüssel | Einheit oder Typ | Kachelmannwetter | DWD |
|---|---|---|---|---|
| Temperatur | `temperature` | °C | Kompakt | MOSMIX |
| Taupunkt | `dew_point` | °C | Kompakt | MOSMIX |
| Relative Luftfeuchtigkeit | `humidity` | % | Kompakt | Berechnet |
| Luftdruck auf Meereshöhe | `pressure_msl` | hPa | Kompakt | MOSMIX |
| Windgeschwindigkeit | `wind_speed` | m/s | Kompakt | MOSMIX |
| Windböe | `wind_gust` | m/s | Kompakt | MOSMIX |
| Windrichtung | `wind_direction` | ° | Kompakt | MOSMIX |
| Bewölkung | `cloud_coverage` | % | Kompakt | MOSMIX |
| Niederschlag letzte Stunde | `precipitation_1h` | mm | Berechnet | MOSMIX |
| Sonnenscheindauer letzte Stunde | `sun_hours_1h` | h | Kompakt | MOSMIX |
| Neuschnee als Wasseräquivalent | `snow_amount` | mm | Kompakt | MOSMIX |
| Schneehöhe | `snow_height` | cm | Kompakt | – |
| WMO-Wettercode | `wmo_code` | Code | – | MOSMIX |
| Wettersymbol der Quelle | `weather_symbol` | Text | Kompakt | – |
| Aktuelle Niederschlagsmenge | `precipitation_current` | mm | – | – |
| Niederschlag letzte 6 Stunden | `precipitation_6h` | mm | – | MOSMIX |
| Niederschlag letzte 24 Stunden | `precipitation_24h` | mm | – | MOSMIX |
| Stärkste Böe letzte 3 Stunden | `wind_gust_3h` | m/s | – | MOSMIX |
| Wetterzustand | `condition` | Text | Berechnet | Berechnet |
| Windrichtung als Himmelsrichtung | `wind_cardinal` | Text | Berechnet | Berechnet |

### Weitere Wetterwerte

17 Sensoren mit JSON, 5 mit Kachelmannwetter, 12 mit DWD.

| Anzeigename | Schlüssel | Einheit oder Typ | Kachelmannwetter | DWD |
|---|---|---|---|---|
| Gefühlte Temperatur | `apparent_temperature` | °C | Berechnet | Berechnet |
| Lufttemperatur 5 cm über Grund | `air_temperature_5cm` | °C | – | MOSMIX |
| Bodentemperatur | `soil_temperature` | °C | – | – |
| Temperaturunsicherheit | `temperature_uncertainty` | K | – | MOSMIX |
| Luftmassentemperatur | `air_mass_temperature` | °C | – | – |
| Niederschlagswahrscheinlichkeit | `precip_probability` | % | Kompakt | MOSMIX |
| Regenwahrscheinlichkeit | `rain_probability` | % | – | MOSMIX |
| Schneefallgrenze | `snow_line` | m | – | – |
| Gewitterwahrscheinlichkeit | `thunderstorm_probability` | % | – | MOSMIX |
| Sonnenwahrscheinlichkeit | `sun_probability` | % | – | MOSMIX |
| Tiefe Bewölkung | `cloud_coverage_low` | % | Kompakt | MOSMIX |
| Mittelhohe Bewölkung | `cloud_coverage_medium` | % | Kompakt | MOSMIX |
| Hohe Bewölkung | `cloud_coverage_high` | % | Kompakt | MOSMIX |
| UV-Index | `uv_index` | Index | – | – |
| Globalstrahlung | `global_radiation` | W/m² | – | MOSMIX |
| Sichtweite | `visibility` | km | – | MOSMIX |
| Frostwahrscheinlichkeit | `frost_probability` | % | – | – |

### Vorhersage und Summen

33 Sensoren mit JSON, 31 mit Kachelmannwetter, 27 mit DWD.

| Anzeigename | Schlüssel | Einheit oder Typ | Kachelmannwetter | DWD |
|---|---|---|---|---|
| Niederschlag nächste Stunde | `prec_sum_1h` | mm | Berechnet | Berechnet |
| Niederschlag nächste 3 Stunden | `prec_sum_3h` | mm | Berechnet | Berechnet |
| Niederschlag nächste 6 Stunden | `prec_sum_6h` | mm | Berechnet | Berechnet |
| Niederschlag nächste 12 Stunden | `prec_sum_12h` | mm | Berechnet | Berechnet |
| Niederschlag nächste 24 Stunden | `prec_sum_24h` | mm | Berechnet | Berechnet |
| Globalstrahlung nächste 24 Stunden | `radiation_sum_24h` | Wh/m² | – | Berechnet |
| Tiefsttemperatur nächste 24 Stunden | `temp_min_24h` | °C | Berechnet | Berechnet |
| Höchsttemperatur nächste 24 Stunden | `temp_max_24h` | °C | Berechnet | Berechnet |
| Stärkste Böe nächste 24 Stunden | `gust_max_24h` | m/s | Berechnet | Berechnet |
| Niederschlag in 14 Tagen insgesamt | `trend_precip_sum_14d` | mm | Berechnet | – |
| Heiße Tage in den nächsten 14 Tagen | `trend_heat_days` | d | Berechnet | – |
| Tiefsttemperatur heute | `temp_min_today` | °C | Trend / Kompakt | Berechnet |
| Höchsttemperatur heute | `temp_max_today` | °C | Trend / Kompakt | Berechnet |
| Niederschlag heute | `precipitation_today` | mm | Trend / Kompakt | Berechnet |
| Niederschlagswahrscheinlichkeit heute | `precip_probability_today` | % | Trend | – |
| Sonnenscheindauer heute | `sun_hours_today` | h | Trend / Kompakt | Berechnet |
| Stärkste Böe heute | `wind_gust_today` | m/s | Trend / Kompakt | Berechnet |
| Wetterzustand heute | `condition_today` | Text | Berechnet | Berechnet |
| Tiefsttemperatur morgen | `temp_min_tomorrow` | °C | Trend / Kompakt | Berechnet |
| Höchsttemperatur morgen | `temp_max_tomorrow` | °C | Trend / Kompakt | Berechnet |
| Niederschlag morgen | `precipitation_tomorrow` | mm | Trend / Kompakt | Berechnet |
| Niederschlagswahrscheinlichkeit morgen | `precip_probability_tomorrow` | % | Trend | – |
| Sonnenscheindauer morgen | `sun_hours_tomorrow` | h | Trend / Kompakt | Berechnet |
| Stärkste Böe morgen | `wind_gust_tomorrow` | m/s | Trend / Kompakt | Berechnet |
| Wetterzustand morgen | `condition_tomorrow` | Text | Berechnet | Berechnet |
| Tiefsttemperatur übermorgen | `temp_min_day_after_tomorrow` | °C | Trend / Kompakt | Berechnet |
| Höchsttemperatur übermorgen | `temp_max_day_after_tomorrow` | °C | Trend / Kompakt | Berechnet |
| Niederschlag übermorgen | `precipitation_day_after_tomorrow` | mm | Trend / Kompakt | Berechnet |
| Niederschlagswahrscheinlichkeit übermorgen | `precip_probability_day_after_tomorrow` | % | Trend | – |
| Sonnenscheindauer übermorgen | `sun_hours_day_after_tomorrow` | h | Trend / Kompakt | Berechnet |
| Stärkste Böe übermorgen | `wind_gust_day_after_tomorrow` | m/s | Trend / Kompakt | Berechnet |
| Wetterzustand übermorgen | `condition_day_after_tomorrow` | Text | Berechnet | Berechnet |
| Wetterrisiken heute | `risks_today` | Anzahl | – | – |

### Sonne und Mond

16 Sensoren mit JSON, 0 mit Kachelmannwetter, 12 mit DWD.

| Anzeigename | Schlüssel | Einheit oder Typ | Kachelmannwetter | DWD |
|---|---|---|---|---|
| Nächster Sonnenaufgang | `next_sunrise` | Zeitstempel | – | Berechnet |
| Nächster Sonnenuntergang | `next_sunset` | Zeitstempel | – | Berechnet |
| Nächster Sonnenhöchststand | `next_solar_noon` | Zeitstempel | – | Berechnet |
| Nächste bürgerliche Morgendämmerung | `next_civil_dawn` | Zeitstempel | – | Berechnet |
| Nächste bürgerliche Abenddämmerung | `next_civil_dusk` | Zeitstempel | – | Berechnet |
| Nächste nautische Morgendämmerung | `next_nautical_dawn` | Zeitstempel | – | Berechnet |
| Nächste nautische Abenddämmerung | `next_nautical_dusk` | Zeitstempel | – | Berechnet |
| Nächste astronomische Morgendämmerung | `next_astronomical_dawn` | Zeitstempel | – | Berechnet |
| Nächste astronomische Abenddämmerung | `next_astronomical_dusk` | Zeitstempel | – | Berechnet |
| Nächster Mondaufgang | `next_moonrise` | Zeitstempel | – | – |
| Nächster Monduntergang | `next_moonset` | Zeitstempel | – | – |
| Nächster Vollmond | `next_full_moon` | Zeitstempel | – | – |
| Nächster Neumond | `next_new_moon` | Zeitstempel | – | – |
| Mondphase | `moon_phase` | % | – | Berechnet |
| Beleuchteter Mondanteil | `moon_illumination` | % | – | Berechnet |
| Tageslänge | `day_length` | h | – | Berechnet |

### Stationsmessungen

44 Sensoren mit JSON, 0 mit Kachelmannwetter, 21 mit DWD.

| Anzeigename | Schlüssel | Einheit oder Typ | Kachelmannwetter | DWD |
|---|---|---|---|---|
| Station Temperatur | `station_temperature` | °C | – | POI |
| Station Taupunkt | `station_dew_point` | °C | – | POI |
| Station Feuchtkugeltemperatur | `station_wet_bulb_temp` | °C | – | – |
| Station Temperatur 5 cm über Grund | `station_temp_5cm` | °C | – | POI |
| Station Tiefsttemperatur 5 cm über Grund | `station_temp_5cm_min` | °C | – | POI |
| Station Tiefsttemperatur 12h | `station_temp_min_12h` | °C | – | POI |
| Station Höchsttemperatur 12h | `station_temp_max_12h` | °C | – | POI |
| Station Tiefsttemperatur 1h | `station_temp_min_1h` | °C | – | – |
| Station Höchsttemperatur 1h | `station_temp_max_1h` | °C | – | – |
| Station Bodentemperatur 10 cm | `station_soil_temp_10` | °C | – | – |
| Station Bodentemperatur 20 cm | `station_soil_temp_20` | °C | – | – |
| Station Bodentemperatur 80 cm | `station_soil_temp_80` | °C | – | – |
| Station Bodentemperatur 120 cm | `station_soil_temp_120` | °C | – | – |
| Station Relative Luftfeuchtigkeit | `station_humidity` | % | – | POI |
| Station Bewölkung | `station_cloud_coverage` | % | – | POI |
| Station Sichtweite | `station_visibility` | km | – | POI |
| Station Sonnenscheindauer letzte Stunde | `station_sun_hours_1h` | h | – | POI |
| Station Luftdruck auf Meereshöhe | `station_pressure_msl` | hPa | – | POI |
| Station Luftdruck am Messort | `station_pressure_qfe` | hPa | – | – |
| Station Luftdruckänderung (3 h) | `station_pressure_change` | hPa | – | Berechnet |
| Station Windgeschwindigkeit | `station_wind_speed` | m/s | – | POI |
| Station Windrichtung | `station_wind_direction` | ° | – | POI |
| Station Windböe | `station_wind_gust` | m/s | – | – |
| Station Böe letzte 10 Minuten | `station_wind_gust_10m` | m/s | – | – |
| Station Böe letzte Stunde | `station_wind_gust_1h` | m/s | – | POI |
| Station Schneehöhe | `station_snow_height` | cm | – | POI |
| Station Niederschlag im Messzeitraum | `station_precipitation` | mm | – | – |
| Station Niederschlag letzte 10 Minuten | `station_precipitation_10m` | mm | – | – |
| Station Niederschlag letzte Stunde | `station_precipitation_1h` | mm | – | POI |
| Station Niederschlag letzte 3 Stunden | `station_precipitation_3h` | mm | – | POI |
| Station Niederschlag letzte 6 Stunden | `station_precipitation_6h` | mm | – | POI |
| Station Niederschlag letzte 12 Stunden | `station_precipitation_12h` | mm | – | POI |
| Station Niederschlag letzte 24 Stunden | `station_precipitation_24h` | mm | – | POI |
| Station Globalstrahlung 10 min | `station_global_radiation_10m` | kJ/m² | – | – |
| Station Globalstrahlung 1 h | `station_global_radiation_1h` | kJ/m² | – | – |
| Station Globalstrahlung 24 h | `station_global_radiation_24h` | J/cm² | – | – |
| Station Blattnässe | `station_leaf_wet` | % | – | – |
| Station Bodenfeuchte 10 cm | `station_soil_humidity_10` | % | – | – |
| Station Bodenfeuchte 20 cm | `station_soil_humidity_20` | % | – | – |
| Station Bodenfeuchte 30 cm | `station_soil_humidity_30` | % | – | – |
| Station Bodenfeuchte 60 cm | `station_soil_humidity_60` | % | – | – |
| Station Bodenwasserspannung 10 cm | `station_soil_water_pot_10` | kPa | – | – |
| Station Bodenwasserspannung 30 cm | `station_soil_water_pot_30` | kPa | – | – |
| Station Bodenwasserspannung 60 cm | `station_soil_water_pot_60` | kPa | – | – |

### Diagnose

8 Sensoren mit JSON, 8 mit Kachelmannwetter, 8 mit DWD.

| Anzeigename | Schlüssel | Einheit oder Typ | Kachelmannwetter | DWD |
|---|---|---|---|---|
| Letzte erfolgreiche Aktualisierung | `last_success` | Zeitstempel | Diagnose | Diagnose |
| Letzter Aktualisierungsversuch | `last_attempt` | Zeitstempel | Diagnose | Diagnose |
| Alter der Wetterdaten | `data_age` | min | Diagnose | Diagnose |
| Prognoselauf | `model_run` | Zeitstempel | Diagnose | Diagnose |
| Verbindungsstatus | `connection_status` | Status | Diagnose | Diagnose |
| Aufeinanderfolgende Fehler | `consecutive_errors` | Anzahl | Diagnose | Diagnose |
| Datenquelle | `data_source` | Quelle | Diagnose | Diagnose |
| Lückenlose Vorhersagedauer | `forecast_hours` | h | Diagnose | Diagnose |

<!-- catalog:end -->

## Diagnose und Fehlerbehebung

Öffne unter **Geräte & Dienste** das Menü des Eintrags und wähle **Diagnose herunterladen**. Die Integration gibt Quelltyp, Sensorgruppen, Zeitpunkte, Anzahl der Prognosezeilen und Fehlerstatus aus. Ortskennungen, Anzeigenamen, Koordinaten, Proxy-Adressen, URLs, Pfade, Rohdaten und Messwerte sind von ihrem Diagnoseinhalt ausgeschlossen. Prüfe einen Export vor dem Teilen auch auf allgemeine HA-Systeminformationen.

| Beobachtung | Was du prüfen kannst |
|---|---|
| Integration fehlt nach Installation | Pfad zu `manifest.json` kontrollieren, HA neu starten und das Frontend neu laden. |
| `invalid_location` | Dateikennung, Dateiname und `location` vergleichen. Beim DWD eine Station aus der Liste auswählen. |
| `invalid_data` | Zeitzone, UTC-Offsets, Einheit und Dateigröße prüfen. Beim HTML-Abruf können Diagrammdaten fehlen oder sich die Bezeichner geändert haben. Doppelte Zeitstempel und widersprüchliche Einheiten werden abgelehnt. |
| `expired` | Tatsächlichen Datenstand und Systemzeit prüfen. Historische Daten behalten ihren ursprünglichen Zeitstempel. |
| `cannot_connect` oder `http_error` | Bei Dateien die Leserechte prüfen, beim DWD die Erreichbarkeit von `opendata.dwd.de`. Der nächste Abruf erfolgt automatisch. |
| `forbidden` | Die Website verweigert den Zugriff. Der Web-Eintrag hat weitere Abrufe gestoppt. Ein Wechsel des Clients oder Proxys löst keinen neuen Versuch aus. |
| `rate_limited` | Die Quelle begrenzt die Anfragen. HA wartet die serverseitige Frist und das lokale Intervall ab. |
| `invalid_proxy` oder `proxy_error` | Prüfe Schema, Host, Port und Erreichbarkeit aus der HA-Umgebung. Bei Ablehnung durch den Proxy erfolgt kein Direktversuch. |
| `browser_required` | Die Antwort enthält eine JavaScript-Zwischenseite anstelle der Diagrammdaten. Der direkte HTTP-Client führt kein JavaScript aus. |
| `client_unavailable` | Prüfe die HA-Protokolle zur Installation von `curl_cffi` und die Unterstützung deiner Plattform. |
| `browser_unavailable` | Playwright, Browser oder benötigte Systemunterstützung fehlen. Der in HA enthaltene Client `aiohttp` ist in den Optionen wählbar. |
| Einzelner Sensor ist unbekannt | Prüfe Feld, Messzeit, Prognosevollständigkeit und aktive Gruppe. Der DWD meldet manche Werte nur an einzelnen Terminen. |
| Tagesprognose beginnt morgen | Am ersten Tag fehlen möglicherweise die frühen Stunden. Nach einer vollständigen Nacht kann die Integration sie aus dem vorherigen Lauf nutzen. |
| Letzter Prognosetag zeigt Temperaturen, aber keine Niederschlagsmenge | Die Temperatur um 23 Uhr ist der letzte Temperaturwert des Tages. Für die Niederschlagsmenge von 23 bis 24 Uhr wird noch der Stundenabschluss um Mitternacht benötigt. Fehlt er, bleibt die Tagessumme offen. |
| Karte hat keine Prognose | Mit `weather.get_forecasts` das Ergebnis für den richtigen Typ prüfen. Lokale Daten benötigen zukünftige `hourly`-Zeilen oder datierte `daily`-Werte. |

## Grenzen und Herkunft

Die [Vergleichsmatrix](docs/referenz.md) enthält alle 95 möglichen Entitäten der untersuchten Meteologix-Integration. Für 94 gibt es ein fachlich entsprechendes Feld im lokalen Modus. Der API-Kontingentsensor entfällt. Die Kachelmannwetter-Diagramme und die abgeleiteten Werte decken 32 der 95 Entsprechungen ab, sofern die hierfür benötigten Felder vorliegen. Im DWD-Modus sind 58 der 95 Entsprechungen grundsätzlich verfügbar. Die tatsächlichen Meldezeiten, Modellläufe und Zusatzattribute unterscheiden sich. Bestehende Automationen müssen auf die neuen Entity-IDs umgestellt werden.

Kachelmannwetter liefert in den ausgewerteten Diagrammen keine verifizierten Stationsmessungen. Die Integration berechnet aus dem Modell eine gefühlte Temperatur. Sie leitet aus den Wolkenschichten keine Gesamtbewölkung und aus den Temperaturbandbreiten keine punktgenaue Temperatur ab. Der [Quellenbericht](docs/datenquellen.md) dokumentiert die untersuchten Daten, Bibliotheken und Berechnungen.

DWD-Daten © [Deutscher Wetterdienst](https://www.dwd.de/copyright), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Die Integration wählt Stationen und Felder aus, konvertiert Einheiten und leitet zusätzliche Werte ab. Programmcode unter [MIT](LICENSE). Weitere Urheber- und Lizenzhinweise stehen in [NOTICE.md](custom_components/kachelmannwetter_scraper/NOTICE.md). Unabhängiges Projekt ohne Verbindung zu Kachelmannwetter, Meteologix oder DWD.

## Datenschutz und Meldungen

Bei lokalen Dateien gibt es keine Wetteranfragen. Bei der Online-Auswahl für Kompakt 1×1 erhält Kachelmannwetter die Ortskennung und Verbindungsdaten. Ein Proxy sieht mindestens Verbindungsinformationen. Seine Adresse bleibt in den lokalen HA-Optionen gespeichert. Bei der Auswahl von DWD erhält der Dienst die Stationskennung und sieht die öffentliche IP-Adresse. Die Entfernung zum HA-Standort wird lokal berechnet. Die Integration hat keine eigene Telemetrie. Details zu Speicherorten, Löschung und Weitergabe stehen in den [Datenschutzhinweisen](custom_components/kachelmannwetter_scraper/NOTICE.md#datenschutz-im-betrieb).

**GitHub-Issues sind öffentlich.** Bitte verwende erfundene Ortsnamen und geschwärzte Fehlermeldungen. Veröffentliche keine echten Orts-URLs, HTML-Dateien, Proxy-Adressen, Koordinaten deines Zuhauses, Zugangsdaten, vollständigen Protokolle oder HA-Sicherungen. Für Sicherheitsprobleme nutze den [vertraulichen Meldeweg](SECURITY.md).

## Entwicklung

Für die Entwicklung brauchst du Python 3.14 und `uv`. Die Tests laufen offline mit dem offiziellen `pytest-homeassistant` für Core 2026.12.4. Der [Testbericht](docs/testbericht.md) enthält die Ergebnisse und die getrennten Befehle für den Container-, Browser- und Live-Test.

```sh
uv sync --locked --group dev
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest -q --cov --cov-report=term-missing
uv run --locked coverage report --include='*/provider/*' --fail-under=90
uv run --locked python -m scripts.package
```

Die Dateien unter `provider/` übernehmen Einlesen, Netzwerkzugriff und Parsing ohne HA-Abhängigkeit. `models.py` definiert den normalisierten Datenstand. `forecast.py` verarbeitet Zeitreihen, `coordinator.py` steuert Abrufe und Verfügbarkeit, `cache.py` verwaltet HA Storage. Die HA-Plattformen lesen denselben Datenstand. Nach Änderungen am Katalog aktualisiert `python -m scripts.catalog` die Tabellen dieser README und die Kachelmannwetter- und DWD-Spalten der Vergleichsmatrix.
