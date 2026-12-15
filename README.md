# easyVerein für Home Assistant

Integration für die Vereinssoftware [easyVerein](https://easyverein.com). Zeigt Kennzahlen als Sensoren und die Termine als Kalender in Home Assistant an.

[![Repository in HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SD-Software-Design-GmbH&repository=easyverein-homeassistant&category=integration) [![Integration einrichten](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=easyverein) [![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

Die Werte werden über die API (v3.0) abgefragt, standardmäßig alle 30 Minuten. Echtzeit ist nicht gedacht.

## Entitäten

Sensoren:

- Mitglieder (ohne Ausgetretene und ohne Anträge)
- Offene Mitgliedsanträge
- Kündigungen (Kündigung liegt vor, Mitglied ist noch nicht ausgetreten)
- Neue Mitglieder der letzten 30 Tage
- Nächster Termin (Zeitstempel, mit Name und Ort als Attribute)
- Ein Sensor pro gespeichertem Filter aus easyVerein (Custom Filter) mit der Trefferzahl. Unterstützt sind Filter auf Mitglieder, Kontakte, Buchungen, Rechnungen, Termine, Inventar und Aufgaben. Neue Filter erscheinen beim nächsten Abruf, gelöschte verschwinden.

Kalender:

- "Termine" mit allen Terminen
- Je ein Kalender pro easyVerein-Kalender

Der Zustand eines Kalenders ist der laufende oder nächste Termin (Stand des letzten Abrufs). Damit lassen sich Automationen auf Terminbeginn bauen.

## Installation

1. In HACS nach **easyVerein** suchen und die Integration herunterladen. Wird sie nicht gefunden, dieses Repository in HACS als benutzerdefiniertes Repository (Typ Integration) hinzufügen.
2. Home Assistant neu starten.
3. Unter Einstellungen → Geräte & Dienste die Integration easyVerein hinzufügen und den API-Schlüssel eintragen.

Benötigt Home Assistant 2025.12 oder neuer.

| Eingabe beim Einrichten | Bedeutung |
|---|---|
| API-Token | der API-Schlüssel aus easyVerein, siehe [API-Schlüssel und Berechtigungen](#api-schlüssel-und-berechtigungen) |

## Optionen

| Option | Standard | Bedeutung |
|---|---|---|
| Abfrageintervall | 30 Minuten | 5 bis 1440 Minuten. Jeder Sensor und jeder Kalender kostet pro Abruf eine Anfrage, easyVerein erlaubt 100 pro Minute. |
| Filter ohne Sensor | keine | gespeicherte Filter, die keinen Sensor bekommen sollen |

## Entfernen

1. In Home Assistant unter Einstellungen → Geräte & Dienste die Integration easyVerein öffnen und über das Menü mit den drei Punkten löschen. Damit verschwinden alle Sensoren und Kalender.
2. In HACS das Repository easyVerein entfernen und Home Assistant neu starten.
3. Den API-Schlüssel in easyVerein unter [Einstellungen, API](https://easyverein.com/app/settings/easyVereinApi/) löschen, wenn ihn nichts anderes mehr braucht.

## API-Schlüssel und Berechtigungen

Den Schlüssel erzeugst du in easyVerein unter [Einstellungen, API](https://easyverein.com/app/settings/easyVereinApi/). Er hat genau die Rechte des Benutzers, als der du beim Erzeugen angemeldet bist. Am besten legst du dafür einen eigenen Benutzer an, der nur lesen darf.

Der Benutzer braucht Vorstandsrechte, weil die gespeicherten Filter nur für Vorstände abrufbar sind. Dazu kommen Leserechte (Schreiben wird nie benötigt) auf die Bereiche, die du anzeigen willst:

- Mitglieder: die Zähler und Filter auf Mitglieder
- Adressen: Filter auf Kontakte
- Termine: Kalender, Nächster Termin und Filter auf Termine
- Mitgliederbereich: die einzelnen easyVerein-Kalender
- Buchungen: Filter auf Buchungen und Rechnungen
- Aufgaben und Inventar: Filter auf Aufgaben bzw. Inventar

Fehlt das Recht für einen Bereich, fehlen nur die zugehörigen Sensoren. Die Integration läuft normal weiter.

Der Schlüssel ist 30 Tage gültig. Die Integration erneuert ihn selbst und speichert den neuen Wert.

## Wenn etwas nicht klappt

- **Alle Werte sind nicht verfügbar:** easyVerein war beim letzten Abruf nicht erreichbar oder die Grenze von 100 Anfragen pro Minute war erreicht. Die Integration versucht es von selbst wieder, bei der Grenze einmal nach der Wartezeit, die easyVerein vorgibt, danach im normalen Abrufintervall.
- **Home Assistant fragt nach einem neuen Token:** Der Schlüssel wurde gelöscht oder ist abgelaufen, zum Beispiel weil Home Assistant länger als zwei Wochen aus war. Neuen Schlüssel anlegen und eintragen, die Sensoren bleiben erhalten.
- **Ein Sensor oder Kalender fehlt:** Dem Benutzer des Schlüssels fehlt das Leserecht für den Bereich.

## Entwicklung

```bash
pip install -r requirements_test.txt
pytest
```

Die Tests laufen gegen eine simulierte API.

---

[easyVerein](https://easyverein.com) ist ein Produkt der [SD Software-Design GmbH](https://software-design.de) · [Apache-2.0-Lizenz](LICENSE)
