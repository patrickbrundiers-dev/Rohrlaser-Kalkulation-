# A-2026-004 Ergänzung A, Pakete M2/M3 – Module ausblenden: Umsetzung

| | |
|---|---|
| Auftrag | A-2026-004 Ergänzung A, Freigabe Patrick 03.12.2026 „alle Empfehlungen“ |
| Grundlage | [M1-Lückenliste](A-2026-004_M1_Modul_Rundgang.md) (L1–L11, K1–K4) |
| Test | `tests/test_module_ausblenden.py` (in `tests/alle.py`), Werkzeug `werkzeuge/modul_rundgang.py` |
| Daten | keine Änderung, kein Schema-Sprung; zwei bisher interne Schalter jetzt auf der Seite Funktionen |

## M2: eine Quelle

`funktionen.an(name)` ist die einzige Prüfung für Funktionen **und** Bereiche. Neu in `funktionen.py`:

| Neu | Zweck |
|---|---|
| `BEREICHE` / `BEREICH` | Aufträge und Produktion, Rahmenaufträge, Versand, Fertigung, Lager, Reststücke, Anfrageverwaltung, Austausch; gleiche Einstellungsnamen und Vorgaben wie bisher (Lager und Reststücke „nein“), Reststücke nur mit Lager (`voraus`) |
| `REITER` / `reiter_an(attr)` | welche Seite des Hauptfensters zu welchem Schalter gehört (Reiter, Aktionen, direkte Aufrufe) |
| `EINSTELLUNG_ZU` / `einstellung_an(name)` | Einstellungen, die nur zu einem Bereich oder einer Funktion gehören (z. B. Füllteile → Lager, Angebotsvergleich-Schwellen → Angebotsvergleich) |
| `einstellung_zeigen(name, seite)` | Zeile auf einer Einstellungsseite zeigen; der Schalter eines ausgeschalteten Bereichs steht nur noch auf der Seite Funktionen |
| `seite_an` | blendet zusätzlich Seiten aus, deren Einstellungen alle zu ausgeschalteten Bereichen gehören (z. B. „Lager“) |

`fenster.auftraege_an/versand_an/fertigung_an/lager_an/rahmen_an`, `anfragen_akten.aktiv` und
`anfragen_anzeige.an` fragen jetzt `funktionen.an`; `rechte_anwenden` nimmt die Reiter aus `funktionen.reiter_an` und
prüft die Rechte zusätzlich. „Anfrageverwaltung“ und „Rahmenaufträge“ (bisher ohne Schalter in der Oberfläche) stehen
jetzt auf der Seite Funktionen und beim Thema (Ablage und Teilen → Anfragen, Fertigung → Aufträge).

## M3: Lücken geschlossen

| # | Lücke | Lösung |
|---|---|---|
| L1–L4 | Aktionen Aufträge, Produktion, Auswertungen, Lager, Zukaufartikel, Anfragen nur grau | `aktionen.sichtbar` blendet jede Aktion aus, deren Seite laut `funktionen.reiter_an` aus ist |
| L5 | Startseite „Neue Anfragen“ bei Anfrageverwaltung aus | Karte liest den Anfrage-Ordner nur mit Anfrageverwaltung; Anzeige über der Taskleiste aus |
| L6 | Einstellungsseiten Lager/Versand/Fertigung | Zeilen der Bereiche weg, Seite „Lager“ ganz weg; Versand/Fertigung behalten Paletten- bzw. Laser-Einstellungen, die auch ohne den Bereich gelten |
| L7 | Befehlssuche findet Einstellungen ausgeschalteter Module | nur Einstellungen, die auf einer sichtbaren Seite sichtbar sind; Frachteinstellungen nur mit Frachtkosten; ausgeblendete Menüpunkte nicht |
| L8 | Bearbeiten → „Materialanfrage (E-Mail) …“ | Menüpunkt und Strg+Umschalt+M mit `funktion_materialanfrage` |
| L9 | Aktion „Angebotsvergleich …“ | an `funktion_vergleich` gebunden |
| L10 | „Auftrag übergeben …“, „Produktionsstatus“, „Aufträge des Kunden“ | Aktion an Aufträge, Produktionsstatus an Aufträge oder Fertigung; beim Kunden Menüpunkt, Bereich, Reiter, Kacheln, Spalte und Kartenzeile „Aufträge“ |
| L11 | „Dateien im Austausch“ | an `austausch_aktiv` gebunden |
| K1 | Neue Kalkulation (Schnellpreis) | an `funktion_schnellpreis` gebunden (Empfehlung) |
| K2 | Lernzentrale | bleibt (gewollt, `DATEI_ODER`) |
| K3 | Rahmenaufträge bei Aufträge aus | eigener Schalter bleibt maßgeblich (Empfehlung), jetzt auf der Seite Funktionen |
| K4 | Kachel „Aufträge (90 Tage)“ | heißt „Beauftragt (90 Tage)“ (zählt beauftragte Angebote) |
| – | „Materialpreise aktualisieren …“ | an `funktion_onlinepreise` gebunden (beim Nachlauf gefunden) |

Direkte Aufrufe: `aktionen._seite_zeigen`, `fenster.kuerzel("material")`, `fenster.einstellung_zeigen`,
`KundenBereich.aktion("auftraege")` und `Profil.zeigen` (Reiter Aufträge) tun bei ausgeschaltetem Schalter nichts;
die schon vorhandenen Prüfungen (`auftrag_zeigen`, `in_auftrag_uebernehmen`, `fertigung_zeigen`, `palettenschein`,
`rahmen_aus_angebot`, `austausch_angebot`) laufen jetzt über dieselbe Quelle.

## Testmatrix A.5 (automatisch)

`tests/test_module_ausblenden.py` geht alle 38 Schalter durch (30 Funktionen, 8 Bereiche):

| Fall | Prüfung |
|---|---|
| Modul aktiviert | Ausgangsstand mit allen Einstiegen (Rundgang `einsammeln`) |
| Modul deaktiviert (in der Sitzung) | Reiter weg; keine Aktion mit dieser Funktion oder Seite sichtbar; keine graue Aktion „ausgeschaltet“; Einstellungszeilen, -seiten und Treffer der Befehlssuche weg; der Schalter selbst bleibt auf der Seite Funktionen |
| Neustart deaktiviert | Beispiel aus A.6: Aufträge und Lager aus, frisches Hauptfenster ohne jede Spur („Lager“, „Aufträge“, „Auftrag übergeben“, „Produktion“, „Auswertungen“) |
| Wieder aktiviert | dieselben Einstiege wie im Ausgangsstand, Beispielangebot unverändert |
| Direkter Aufruf | Seite zeigen, Kürzel, Einstellung zeigen, „Aufträge des Kunden“: kein Fensterwechsel, kein Fehler |
| Ohne Recht, Modul an | Reiter Aufträge bleibt für einen Benutzer ohne Recht verborgen |
| Andere Module | Angebote und Kunden bleiben sichtbar, Versand bleibt bei Aufträge/Lager aus |

## Manuelle Prüfschritte (nicht automatisch abgedeckt)

1. Einstellungen → Funktionen: „Aufträge und Produktion“ und „Lager“ ausschalten.
2. Geöffnetes Angebot: Menü „Vorgang ▾“ zeigt kein „In Auftrag übernehmen …“; Rechtsklick in der Angebotsliste
   ebenso.
3. Kunden → einen Kunden öffnen: keine Kachel „Aufträge“/„Laufende Aufträge“, kein Reiter „Aufträge“.
4. Programm schließen und neu starten: Zustand bleibt.
5. Beide Schalter wieder ein: alles wieder da, Aufträge und Lagerbestand unverändert.
