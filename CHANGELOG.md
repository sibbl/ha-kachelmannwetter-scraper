# Änderungsprotokoll

## 0.2.0 · 1. Januar 2027

### Kompaktvorhersage, Trend und Proxy

- Kachelmannwetter als eigene Datenquelle mit Orts-URL oder Ortskennung. Stündliche Modellwerte und optionaler 14-Tage-Trend mit Bandbreiten.
- `curl_cffi` im dynamischen Chrome-Profil als Standard. Alternativ `aiohttp` oder lokales Playwright mit Chromium oder Google Chrome. Optionaler fester HTTP(S)-Proxy für beide Online-Quellen.
- Lokaler Import gespeicherter Diagramme. Der Parser wertet statische Daten in Skriptblöcken aus, trennt fehlende Werte von echten Nullwerten und ignoriert auskommentierte Reihen.
- Eigene Sensorgruppen und Diagnosen für die neuen Quellen. Ein gemeinsamer Cache versorgt bis zu 62 Entitäten je Kachelmannwetter-Standort. Bestehende DWD- und JSON-Einträge behalten ihre Kennungen.
- Private Wiedergabetests für Originalantworten, Containerprüfungen und aktualisierte Vergleichsmatrix.

## 0.1.1 · 31. Dezember 2026

Erste öffentliche Version. Die Wetterberechnung ist gegenüber 0.1.0 unverändert.

- Hinweise zur Eigenverantwortung und zum Datenverkehr auf Deutsch und Englisch im Einrichtungsdialog.
- Ausführliche Angaben zu Datenschutz, Haftungsgrenzen, Quellen und Lizenzen im Installationsordner.
- Synthetische Ortsnamen und öffentlich dokumentierte Stationskoordinaten in den Testbeispielen.
- Installationsarchiv mit SHA-256-Prüfsumme.

## 0.1.0 · 31. Dezember 2026

Erster lokaler Teststand für Home Assistant ab 2026.10.4.

### Funktionen

- Einrichtung und Optionen auf Deutsch und Englisch mit unabhängigen Standorten, einem Gerät je Standort und stabilen Entitätskennungen.
- Lokale Wetterdateien im JSON-Format mit Herkunft, Einheitenprüfung, Zeitstempeln und optionalen Prognosebandbreiten.
- Getrennt wählbarer DWD-Provider für MOSMIX_L und optionale POI-Stationsberichte. Lokale Auswahl aus 206 deutschen Stationen.
- Native Wetterentität mit stündlicher und täglicher Vorhersage, zwei Binärsensoren und bis zu 138 Sensoren einschließlich Diagnose.
- Gemeinsamer Aktualisierungszyklus, privater HA-Speicher, Wiederherstellung, Wartezeiten nach Fehlern und Kennzeichnung veralteter Daten.
- Installationsarchiv, lokale Datenbeispiele, vollständige Referenzmatrix und automatisierte Prüfungen einschließlich eines isolierten HA-Container-Tests.

### Grenzen

- Version 0.1.0 unterstützte DWD und lokale JSON-Dateien. Der Web-Client kam mit 0.2.0 hinzu.
- Der DWD-Modus liefert Modellvorhersagen für rund zehn Tage und nur die vom gewählten Stationsprodukt unterstützten Felder. Für die vollständige 14-Tage-Funktion sind geeignete lokale Daten erforderlich.
- Die Installation erfolgt als benutzerdefiniertes Repository. Eine Aufnahme in einen öffentlichen Katalog wurde nicht beantragt.
