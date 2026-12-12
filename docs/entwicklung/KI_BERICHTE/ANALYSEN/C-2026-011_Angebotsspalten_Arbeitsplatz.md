# C-2026-011 Angebotsspalten je Arbeitsplatz – Bericht Phase 0–3, Empfehlung Phase 4

Auftrag: [C-2026-011](../../KI_AUFTRAEGE/CLAUDE/C-2026-011_Angebotsspalten_je_Arbeitsplatz.md) · Stand 11.12.2026 ·
Version 0.9.704 · Claude

## Ergebnis in einem Satz

Die Positionsliste nutzt jetzt die vorhandene Spaltenverwaltung (`spaltenbreite.AutoGroesse`): Spalten am Kopf
ziehen, per Rechtsklick jede Spalte ein-/ausblenden, Breite ziehen, Standardansicht/Reihenfolge/Breiten zurücksetzen.
Gemerkt wird über die vorhandenen Einstellungen, die nachweislich je Arbeitsplatz gelten; kein neuer Speicherort,
keine zweite Spaltenverwaltung, kein Schema.

## Phase 0 – Bestandsaufnahme

### Bisherige Sonderbehandlung „Weitere Spalten“

- `angebot_fenster._tabelle` hängt an jede Tabelle `AutoGroesse`. Die Positionsliste rief direkt danach
  `auto_groesse.ohne_spaltenwahl()` auf (nicht `spalten_selbst`): Menü „Spalten ein-/ausblenden“ und „Spalten-
  reihenfolge zurücksetzen“ wurden entfernt, `setSectionsMovable(False)`. Nur „Spaltenbreiten zurücksetzen“ blieb.
- Sichtbarkeit regelt allein `AngebotSeite._spalten_zeigen()` nach jedem Neuladen für **alle** Spalten:
  Standardspalten immer, `OPTIONALE_SPALTEN` nur mit Werten (Automatik) oder nach Wahl, STEP-Felder/Abweichung und
  berechnete Werte über die (versteckten) Häkchen, `satz`/`je_satz`/`art` mit eigenen Regeln, dazu die Ansichten
  Alle/Erfassen/Prüfen/Preis (`SPALTEN_ANSICHTEN`).
- „Weitere Spalten“ speichert die Wahl als `{Spaltenname: True/False}` in `ansicht_positionsspalten`
  (`SPALTEN_EINSTELLUNG`), die Ansicht in `ansicht_positionen_ansicht`. Schlüssel sind schon die festen Namen
  (`pos_modell.name`).
- `leere_ausblenden`/`gleiche_ausblenden` betreffen andere Tabellen (Teile, Stangen), nicht die Positionsliste.
- `AutoGroesse` merkte Breiten unter dem **Titel**, Reihenfolge/Ausblenden ebenfalls unter Titeln
  (`ansicht_spaltenbreiten`, `ansicht_spalten`); Tabellenschlüssel der Positionsliste war „PositionenModell:Pos.“
  (Titel der ersten Spalte).
- `AutoGroesse` entsteht in `_tabelle` mit fertigem Modell (Spalten fest im Konstruktor von `PositionenModell`);
  das erste Einpassen läuft per Zeitgeber, wenn die Tabelle sichtbar ist. Qt behält Reihenfolge, Ausblenden und
  Breiten über `beginResetModel/endResetModel` (geprüft), solange die Spaltenzahl gleich bleibt.

### Speicherweg bis zum Speicherort

`spaltenbreite.speicher_setzen(db)` (Hauptfenster) → `_db.einstellung(name)` / `_db.einstellung_setzen(name, wert)`
→ `Datenbank._einstellung_schreiben` → Tabelle `einstellungen` der geöffneten Datenbank.

| Betriebsart | Wo landet `ansicht_spalten` & Co.? | Getrennt je Arbeitsplatz? |
|---|---|---|
| Lokal (PostgreSQL je PC) | eigene Datenbank im Datenordner (`orte.py`: `%LOCALAPPDATA%\…\Daten`, portabel neben dem Programm; Sperrdatei verhindert zweiten Rechner) | ja (je Windows-Profil, wie alle Daten) |
| Gemeinsamer Ordner (`teilen.py`) | geteilt werden nur `EINSTELLUNGEN_GETEILT` = registrierte Einstellungen außer `LOKAL` + Gelerntes; die vier Ansichtsnamen sind nicht registriert, die Protokoll-Trigger erfassen sie nicht | ja, nie geteilt |
| Serverbetrieb (zentrale PG) | `server_betrieb.bereich(name)` = „platz“ → Zeile `@platz:<RECHNERNAME>:ansicht_spalten`; `sicht()` zeigt jedem Platz nur seine Zeilen | ja, je Rechner (nicht je Benutzer) |
| Notbetrieb-Spiegel | `_einstellungen_fuer_platz` übernimmt nur die eigenen Platzwerte; `einstellungen` gehört zu `_NICHT_MELDEN`, wird nicht zurückübertragen | ja |
| Lesemodus | `nur_lesen`: nichts wird geschrieben, Ansicht gilt nur für die Sitzung | – |

**Entscheidung:** vorhandene Speicherung weiterverwenden, kein eigener Speicherort. Identität bleibt wie bisher:
Serverbetrieb je Rechner, lokal je Datenordner (Windows-Profil). Es wurde nicht zwischen Benutzer- und
Arbeitsplatzebene gewechselt. Ein Test sichert ab, dass die vier Namen nie in `EINSTELLUNGEN_GETEILT` geraten und
im Serverbetrieb „platz“ bleiben.

## Phase 1–3 – Umsetzung

- `spaltenbreite.AutoGroesse` (eine Spaltenverwaltung für alle Tabellen) kann jetzt:
  - **feste Kennung** je Spalte über `ansicht.spalten_kennung(c)` (ohne: Titel wie bisher, andere Tabellen
    unverändert); Breiten, Reihenfolge, Ausblenden unter der Kennung. Alte Titel-Einträge gelten weiter, wenn der
    Titel eindeutig ist, und werden beim nächsten Merken umgestellt; unbekannte/doppelte/falsch typisierte
    Einträge werden ignoriert und beim Merken bereinigt; kaputte Einstellung = Standardansicht.
  - **neue Spalten** kommen gleich hinter ihren Vorgänger in der Standardfolge (`reihenfolge_ziel`).
  - **eigene Sichtbarkeitsregel** per `spalte_waehlen_hook(kennung, an)` und `sichtbarkeit_standard_hook()`:
    das Menü schaltet über den Speicher der Tabelle (Positionsliste: `spalten_wahl`) statt über `ansicht_spalten`.
  - **Untermenüs** für lange Listen (`spalten_gruppe`), **Standardansicht wiederherstellen**, Rückmeldung im
    Fenster (`meldung`), **gebündeltes Speichern** der Reihenfolge (400 ms, wie die Breiten) und sofortiges
    Speichern beim Verbergen der Tabelle (Angebot schließen, Reiterwechsel).
  - die letzte sichtbare Spalte lässt sich nicht ausblenden.
- Positionsliste (`AngebotSeite._spalten_einrichten`): Name `angebot_positionen` (alter Schlüssel wird einmal
  übernommen), Kennung = `pos_modell.name`, Ein-/Ausblenden = `spalte_waehlen` (dieselbe Wahl wie „Weitere
  Spalten“), Gruppen „STEP-Werte (aus CAD)“ und „Berechnete Werte (Programm)“. „Weitere Spalten“ bleibt mit allen
  Funktionen, dazu „Standardansicht wiederherstellen“.

### Stabile Kennungen

69 Spalten, alle eindeutig: Feldnamen (`pos`, `artikel`, `bezeichnung`, `profil_id`, `werkstoff_id`, `laenge`,
`stueck`, …), `status`, `sicherheit`, `arbeitsgaenge`, `ek_blech`, `abweichung`, berechnete als
`berechnet:<schlüssel>` (z. B. `berechnet:laenge_gesamt`). Keine Titel, keine Nummern, keine Funktionsnamen.

### Vorrangregeln Sichtbarkeit (`_spalten_zeigen`)

1. Fachlich nicht verfügbar: gibt es in der Positionsliste derzeit nicht (jede Spalte hat immer ein Feld); die
   gespeicherte Ansicht kann keine Spalte erzwingen, die das Modell nicht hat (unbekannte Kennung wird ignoriert).
2. Benutzerwahl (`spalten_wahl`, über Rechtsklick oder „Weitere Spalten“): gilt für jede Spalte, in jeder Ansicht,
   auch nach dem Neuladen.
3. Automatik: Ansicht Erfassen/Prüfen/Preis, Häkchen STEP-/berechnete Werte, leere optionale Spalten ausblenden.

„Automatisch: Spalten mit Werten zeigen“ und „Standardansicht wiederherstellen“ löschen die Benutzerwahl.
Doppelklick auf einen Status, der eine vom Benutzer ausgeblendete Spalte braucht, blendet sie (wie bisher bei
optionalen Spalten) über die Wahl wieder ein.

## Tests

`tests/test_angebotsspalten_arbeitsplatz.py` (neu, in `tests/alle.py`): Speicherort/Bereich; alte Titel-Breite
übernommen; 69 eindeutige Kennungen; Kopfmenü und Untermenüs; Verschieben (5 Züge = 1 Schreibvorgang),
Ausblenden einer Standardspalte, Einblenden einer leeren optionalen Spalte, Breite; Neuladen; Neustart; zweites
Angebot, Wechsel, Wiederöffnen; Vorrang vor Ansicht/Häkchen; letzte sichtbare Spalte; nur Reihenfolge / nur Breiten
/ Standardansicht; neue Spalte und ungültige/doppelte Kennungen; vier Arten kaputter Einstellungen; Angebotsdaten
unverändert, Ausgabe-Module lesen keine Bildschirmansicht; **Arbeitsplatz A/B** an derselben Datenbank mit dem
Speicherweg des Serverbetriebs (`_einst_sicht` → `server_betrieb.sicht`, `_einstellung_schreiben` →
`gespeicherter_name`): A zieht Bezeichnung nach vorn, blendet Werkstoff aus, Breite 190; B zieht Stückzahl nach
vorn, blendet Profil aus, Breite 260; beide neu gestartet → jeder exakt seine Ansicht, Zeilen
`@platz:PC-A:…`/`@platz:PC-B:…`, keine Firmenzeile, Angebotsdaten unverändert. Ergebnis: alle bestanden (~52 s).

Bestehende Tests grün: `test_spaltenbreite`, `test_spaltenbreite_merken`, `test_werkzeugleiste` (Erwartung
„Positionsliste nicht verschiebbar“ bewusst auf „verschiebbar“ geändert), `test_ansicht`, `test_layout_platz`,
`test_doppelklick`, `test_drei_spalten`, `test_satz_optik`, `test_tabellen_eingabe` (Tab/Enter folgen der
sichtbaren Reihenfolge), `test_positionsmenue`, `test_anleitung`. ruff ohne Befund.

## Performance (Angebot öffnen bis eingepasst / Neuladen, offscreen, Bestwert aus 3–5 Läufen)

| Positionen | vorher öffnen | nachher öffnen | vorher neu laden | nachher neu laden |
|---|---|---|---|---|
| 1 | 0,61 s | 0,64 s | 0,066 s | 0,070 s |
| 50 | 2,56 s | 2,57 s | 0,32 s | 0,33 s |
| 200 | 8,09 / 8,20 s | 7,93 / 8,24 s | 0,71 / 0,70 s | 0,70 / 0,68 s |
| 1.000 | 5,58 s | 5,77 s | 1,37 s | 1,51 s |

Unterschiede liegen im Rauschen (200 Positionen zweimal abwechselnd nachgemessen: nachher 7,93 und 8,24 s gegen
vorher 8,20 s). Ohne gespeicherte Ansicht kehrt `_spalten_anwenden` nach einem gemerkten Lesezugriff sofort zurück;
Schreiben nur gebündelt.

## Bekannte Einschränkungen

- Zwei gleichzeitig offene Angebote übernehmen eine Änderung im jeweils anderen erst beim nächsten Öffnen (jede
  Liste behält bis dahin ihre Anordnung; nichts wird zurückgesetzt).
- Mehrere Windows-Benutzer an einem PC: lokal je Windows-Profil (eigener Datenordner), im Serverbetrieb je Rechner
  – unverändert die bestehende Identitätslogik.
- Die Ansichten Erfassen/Prüfen/Preis bleiben bei „Standardansicht“ stehen (eigene Knöpfe über der Liste).
- Spalte „Status“ und „Pos.“ sind wie jede andere verschieb- und ausblendbar.

## Phase 4 – weitere Angebotstabellen (umgesetzt nach Patricks Dauerfreigabe 11.12.2026 19:08)

Kalkulation, Kompakt, Schnittplan (Stangen, Teile), Auswertung, Fehler, Zukauf, STEP-Protokoll und in den Staffeln
Kompakt/Kalkulation liefen schon über `_tabelle` → `AutoGroesse` (Verschieben, Ein-/Ausblenden, Breiten je
Arbeitsplatz), gemerkt aber unter Spaltentitel und dem Schlüssel „Liste:Pos.“, den sich mehrere Tabellen teilten.

- `_tabelle(…, name=…)`: feste Namen (`angebot_kalkulation`, `angebot_kalk_kompakt`, `angebot_stangen`,
  `angebot_teile`, `angebot_auswertung`, `angebot_fehler`, `angebot_zukauf`, `angebot_step_protokoll`,
  `staffel_kalk_kompakt`, `staffel_kalkulation`); alte Einträge werden kopiert (der alte Schlüssel bleibt, weil er
  mehreren Tabellen gehören konnte).
- `Liste.kennung(c)`: Spaltenschlüssel; berechnete Spalten tragen eine feste Kennung über `angebot_spalten._k`
  (z. B. `ertrag_einkauf_anteil`); doppelte Schlüssel `#2`. STEP-Protokoll: Titel aus `step.PROTOKOLL` (keine
  Schlüssel), dort gilt weiter der Titel.
- Benannte Tabellen merken zusätzlich vom Benutzer **eingeblendete** Spalten (`an`): `leere_ausblenden` und
  `gleiche_ausblenden` blenden nur vorübergehend aus, die Benutzerwahl geht vor. In diesen Tabellen blendet das
  Programm sonst keine Spalten fachlich aus (geprüft: nur leer/gleich und „Satz“ ohne Sätze im Kompakt).
- Test: Kennungen aller Spaltenlisten vollständig und eindeutig; Kalkulation: verschieben, berechnete Spalte
  ausblenden, leere Spalte einblenden – bleibt nach Neuladen und Neustart; Standardansicht.

Nicht umgestellt: Tabellen außerhalb des Angebots (Kunden, Stammdaten, Anfragen …) behalten Titel als Kennung.
