# A-2026-004 Ergänzung A, Paket M1 – Modul-Rundgang: Lückenliste

| | |
|---|---|
| Auftrag | A-2026-004 Ergänzung A (deaktivierte Module vollständig ausblenden), Freigabe Patrick 03.12.2026 „alle Empfehlungen“ |
| Werkzeug | `werkzeuge/modul_rundgang.py` (neu, nur Entwicklung) |
| Stand | `main` 0.9.618 (`43670a2`) |
| Lauf | 03.12.2026, Cloud-Container, 38 Schalter, 2 min 46 s; Rohdaten: [A-2026-004_M1_Rundgang_Rohdaten.md](A-2026-004_M1_Rundgang_Rohdaten.md) |
| Programmänderung | keine |

## Vorgehen

Das echte Hauptfenster startet einmal mit allen Modulen an (786 sichtbare Einstiege) und danach je Schalter einmal mit
genau diesem Schalter aus, jeweils frisch gestartet (Fall „Neustart“ aus A.5). Eingesammelt werden Seitenleiste/Reiter,
Menüleiste, alle Ziele der Befehlssuche, die Aktionsbibliothek (Befehle, Werkzeugleiste), Beschriftungen der
Startseite, „Meine Werkzeugleiste“ und die Seiten der Einstellungen. Was bei ausgeschaltetem Schalter sichtbar bleibt und
ein Schlagwort des Moduls trägt, ist ein Verdacht; jeder Verdacht unten ist von Hand gegen den Code geprüft.

Nicht abgedeckt (bleibt für M3 als manuelle Prüfschritte bzw. eigene Tests): Knöpfe in einem geöffneten Angebot,
Kontextmenüs der Listen, Dialoge.

## Bestätigte Lücken

| # | Art | Schalter aus | Sichtbar bleibt | Ursache (Fundstelle) |
|---|---|---|---|---|
| L1 | grau statt weg | `auftraege_aktiv` | Aktionen „Aufträge“, „Produktion“, „Auswertungen“ in Befehlssuche/Werkzeugleiste mit Grund „Diese Seite ist ausgeschaltet …“ | Aktionen ohne Funktionsbindung, `aktionen.py:400-405`; `sichtbar()` 467 prüft nur `a.funktion`, `grund()` 477 meldet |
| L2 | grau statt weg | `lager_aktiv` | Aktion „Lager“ | `aktionen.py:360`, wie L1 |
| L3 | grau statt weg | `funktion_zukauf` | Aktion „Zukaufartikel“ | `aktionen.py:406`, wie L1 |
| L4 | grau statt weg | `anfragen_verwaltung` | Aktion „Anfragen“ | `aktionen.py:398`, wie L1 |
| L5 | Startseite | `anfragen_verwaltung` | Kachel/Karte „Anfragen“ | Startseite ohne Schalterprüfung |
| L6 | Einstellungsseite | `lager_aktiv`, `versand_aktiv`, `fertigung_aktiv` | Seiten „Lager“, „Versand und Paletten“, „Fertigung“ in den Einstellungen | Einzelschalter stehen nicht in `funktionen.FUNKTIONEN`, `seite_an` kennt sie nicht |
| L7 | Befehlssuche | jede Funktion mit eigenen Einstellungen (z. B. Auslastung 13, Aufträge 24, Abruf 12, Blech 11, Fracht 7) | Einzelne Einstellungen des ausgeschalteten Moduls als Treffer „Einstellung: …“ | `befehlspalette.eintraege` 84-90 prüft nicht `funktionen.seite_an` der Zielseite |
| L8 | Menü/Befehl | `funktion_materialanfrage` | „Materialanfrage (E-Mail) …“ (Strg+Umschalt+M) | Menüpunkt `fenster.py:3996` ohne Funktionsbindung |
| L9 | Aktion | `funktion_vergleich` | Aktion „Angebotsvergleich …“ | `aktionen.py:282` ohne `funktion` (Datei-Menü ist gebunden) |
| L10 | Aktion | `auftraege_aktiv` | „Auftrag übergeben …“, „Produktionsstatus“, „Aufträge des Kunden“ | Aktionen/Menüpunkte ohne Schalter |
| L11 | Aktion | `austausch_aktiv` | Aktion „Dateien im Austausch“ | Aktion ohne Schalter |

## Zu klären (kein eindeutiger Fehler)

| # | Befund | Frage |
|---|---|---|
| K1 | `funktion_schnellpreis` aus: „Neue Kalkulation (Schnellpreis) …“ bleibt (Aktion, Startseite, Befehlssuche) | Ist die „Neue Kalkulation“ (`aktionen.py:291`) Teil des Schnellpreises (Funktionstext nennt nur Datei → Schnellpreis)? Empfehlung: ja, mit ausblenden |
| K2 | „Lernzentrale …“ bleibt bei `funktion_lernen` aus | gewollt: `funktionen.DATEI_ODER`, sichtbar solange Regelvorschläge an sind |
| K3 | Reiter „Rahmenaufträge“ bleibt bei `auftraege_aktiv` aus; er hat einen eigenen Schalter `rahmen_aktiv` (`fenster.py:3529, 5240`), der richtig wirkt | Soll er zusätzlich mit „Aufträge“ verschwinden? Empfehlung: nein, eigener Schalter bleibt maßgeblich |
| K4 | Startseiten-Kachel „Aufträge (90 Tage)“ bleibt bei `auftraege_aktiv` aus | Die Kachel zählt beauftragte **Angebote** (`kacheln.py:18`), nicht die Seite Aufträge. Empfehlung: bleibt, nur Beschriftung „Beauftragt (90 Tage)“ |

Falschtreffer der Schlagwortsuche (z. B. „Gewinn gestaffelt bis Auftragswert“, „Stundensatz-Ermittlung: Auslastung“,
der Schalter selbst auf der Seite Funktionen) sind in den Rohdaten enthalten und hier nicht aufgeführt.

## Folgerung für M2/M3

1. **Eine Quelle:** die Einzelschalter (`auftraege_aktiv`, `versand_aktiv`, `fertigung_aktiv`, `lager_aktiv`,
   `reste_aktiv`, `rahmen_aktiv`, `austausch_aktiv`, `anfragen_verwaltung`) als Einträge in `funktionen.FUNKTIONEN` führen (gleiche Einstellungsnamen und
   Vorgaben, keine Datenänderung); `funktionen.an()` ist dann die einzige Prüfung.
2. **Jede Aktion, jeder Reiter, jede Kachel, jeder Menüpunkt trägt seine Funktion**; `aktionen.sichtbar`,
   `fenster.rechte_anwenden`, Startseite, Befehlssuche und Einstellungsseiten fragen nur `funktionen.an` (L1-L11).
3. **Direkte Aufrufe** (`_seite_zeigen`, Tastenkürzel, Links) prüfen ebenfalls `funktionen.an` und tun bei „aus“
   nichts (kein halbes Fenster).
4. **Test:** der Rundgang wird mit einer festen Erwartungsliste zum automatischen Test (Testmatrix A.5), damit neue
   Einstiege ohne Funktionsbindung auffallen.
