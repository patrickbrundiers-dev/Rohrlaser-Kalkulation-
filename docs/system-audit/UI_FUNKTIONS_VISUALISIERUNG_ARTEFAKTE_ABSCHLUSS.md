# UI-Funktionsprüfung, Visualisierung und Artefaktfreiheit – Abschlussbericht

Auftrag: „Entwicklungsauftrag UI-Funktionsprüfung, Visualisierung und Artefaktfreiheit“ (Patrick, 13.12.2026),
Pakete A–H. Plan und Inventar: [UI_FUNKTIONS_VISUALISIERUNG_ARTEFAKTE_PLAN.md](UI_FUNKTIONS_VISUALISIERUNG_ARTEFAKTE_PLAN.md).
Stand dieses Berichts: 13.12.2026. **Nicht gemergt, kein Release** – beides nur nach ausdrücklicher Freigabe.

Keine Aussage „komplett fehlerfrei“: geprüft ist, was unten mit Zahl und Test steht; Grenzen in Abschnitt 4 und 12.

## 1. Geprüfter Stand

| | |
|---|---|
| Basis | `main` 94f519a = Version 0.9.719 |
| Branch | `claude/project-thread-800k8u`, Entwurfs-PR #906 |
| Umgebung | Linux-Container, Python 3.13, PySide6 6.12, Qt offscreen, PostgreSQL 16 über `werkzeuge/mit_pg.py` |
| Nicht geprüft in dieser Umgebung | echtes Windows-DPI-Verhalten, OpenGL-Hardware (3D läuft offscreen per Software) |

## 2. Umfang (Inventar aus Paket A, `werkzeuge/fenster_inventar.py`)

| Art | Anzahl |
|---|---|
| Fensterregister (`tests/ui_fensterregister.json`) | 338 Einträge (198 Fensterklassen, 74 Ad-hoc-Fenster, 66 Menüorte) |
| Dialogklassen (QDialog-Unterklassen im Programm) | 208 |
| Hauptmenü-Befehle | 130 |
| zentrale Befehle (Befehlssuche, `aktionen.AKTIONEN`) | 79 |
| Unterreiter | 74 |
| interaktive Elemente (statisch gezählt) | 2.412 (929 Knöpfe, 358 Auswahllisten, 316 Felder, 197 Menüpunkte, 185 Häkchen, 182 Tabellen, 153 Reiter, 92 sonstige) |
| Hauptbereiche mit Unterseiten (zur Laufzeit) | 17 Bereiche, 183 Seiten/Unterseiten |

## 3. Geprüfte Funktionen und Abdeckung

| Prüfung | geprüft | von | Test |
|---|---|---|---|
| Menüpunkt hat Funktion | 130 | 130 | `test_ui_funktionspruefung` U2 |
| Befehl der Befehlssuche aufrufbar | 79 | 79 | U3 |
| sichtbarer Knopf hat Funktion (alle Bereiche + Angebotsreiter) | 227 | 227 sichtbare | U4 |
| Seite passt in 1024 px | 183 | 183 | B2 |
| Angebots-Kernaktionen (Schnellzeile, Löschen, Duplizieren, Rückgängig, Optimieren, Ansichten, Detailbereich) bitgleich | 4 Abläufe | – | C1–C4 |
| Dialog direkt gebaut und geprüft (Texte, Überlappung, Mindestgröße, Escape, Elternfenster) | 99 | 208 | `test_dialog_direkt`, `werkzeuge/dialog_direkt.py` |
| Fenster über echte Knöpfe/Menüs geöffnet (Rundgang) | 45 Klassen, 486 Auslöser | – | `werkzeuge/dialog_rundgang.py` |
| Editoren 25-mal öffnen/abbrechen | 4 (Blech, Rahmen-/Gestellgenerator, Schweißbaugruppe, Schneidweg) | – | `test_editoren_wiederholung` |
| Layout-Rundgang (alle Reiter, Einstellungsseiten, 130 Menübefehle) | 8 Themen/Größen | – | `test_layout_rundgang` |

Abdeckung Dialoge: 99 von 208 Klassen (48 %) direkt; die übrigen 109 brauchen Fachobjekte (Messwerte, STEP-Geometrie,
Baugruppen, Gewinde, Rahmen …), die ohne echte Daten nicht sinnvoll erfunden werden können (Grund je Klasse im
Bericht von `dialog_direkt.py`).

## 4. Nicht automatisiert / nur teilweise

- Windows-Bildschirmskalierung (125/150/175 %) nur über logische Fenstergrößen nachgestellt (1536×824, 1280×720,
  1097×577), nicht mit echtem DPI-Wechsel.
- Drag & Drop, Tastaturfokus-Reihenfolge, Tooltips am echten Bildschirm, Outlook/Explorer-Aufrufe.
- 109 Dialogklassen ohne Testdaten (Abschnitt 3), STEP-Import mit echten Kundendateien.
- Bereiche anderer Aufträge bewusst nur gemessen, nicht geändert: Staffeln 2.0, Nachkalkulation 2.0,
  Rahmengenerator 2.0 (Ausnahme D-01: zentrale Fensterfreigabe, nicht der Generator selbst).

## 5. Befunde

| Nr. | Prio | Befund | Reproduktion | Status |
|---|---|---|---|---|
| A-01 | P3 | 128 Qt-Warnungen „mapTo(): parent must be in parent hierarchy“ je Layout-Rundgang (Prüfwerkzeug maß ein Fenster an seinen Eltern) | `test_layout_rundgang` | behoben (d1709d6), U1 |
| B-02 | P2 | Produktion (1.094 px), Aufträge (1.042), Zukaufartikel (1.050), Material (1.176) breiter als die kleinste Breite 1024 px; rechts abgeschnitten (z. B. „Ausschuss / Nacharbeit …“), auch Stammdaten-Leiste „Preise“ gequetscht | Hauptfenster 1024 × 640, Bereich öffnen | behoben (d1709d6), B2 + Rundgang 1024 × 640 |
| F-01 | P2 | Dialoge größer als ein 1366 × 768-Bildschirm, Knöpfe unten bzw. rechts außerhalb: Rahmen-/Gestellgenerator 1.714 px breit, PPEASE-Ablage 1.137 × 802, Normteilkatalog 828 px hoch | Dialog öffnen am Laptop | behoben (0809b5f), F2 |
| F-02 | P3 | gekürzte Spaltenköpfe (Absagen-Auswertung, Preisverlauf, Server-Verwaltung, Zugangsübersicht) und Platzhalter (Auftrag, Benutzer, Normteil-Alias) | `dialog_direkt.py` | behoben (0809b5f), F3 |
| D-01 | P1 | Speicherleck: jedes Öffnen des Rahmen- und Gestellgenerators ließ das Fenster samt 3D-Ansicht zurück (+222 Elemente je Öffnen, nach 25-mal 25 verborgene Fenster) | Generator öffnen/abbrechen, `QApplication.allWidgets()` | behoben (9e3553c), `test_editoren_wiederholung` |
| G-01 | P3 | Testläufe ließen Tausende Arbeitsordner in /tmp liegen (78 `rundgang_*`, über 2.000 `tmp*`) | `ls /tmp` nach Testlauf | behoben (d1709d6): Temp-Ordner je Test |
| B-01 | P3 | Schrittanzeige im Angebot einmal 9 px schmaler als nötig (Dunkel 1920 × 1040, langer Lauf) | nicht wieder auslösbar (5 Läufe) | offen, beobachten |
| F-03 | P3 | Blech-Editor: Bandknöpfe „Ausschnitt mit Tiefe“, „Bohrung“, „Langloch“ gekürzt bei Startgröße | `dialog_direkt.py` | offen (Editor öffnet maximiert, dort voll sichtbar; Startgröße prüfen) |
| F-04 | P3 | Frachtdialog: zwei Auswahllisten gekürzt (Packvarianten-Texte) | `dialog_direkt.py` | offen |
| F-05 | P3 | Naht-Dialog und Preisverlauf: Bild überlappt Text um 8–9 px | `dialog_direkt.py` | offen |
| F-06 | P3 | Bauteil-Generator: langer Platzhalter gekürzt | `dialog_direkt.py` | offen (Rahmengenerator 2.0) |
| F-07 | P3 | Schnittschema-Fenster: Spaltenköpfe 8 px gekürzt | `dialog_direkt.py` | offen (Staffeln 2.0, nicht anfassen) |
| G-02 | P3 | `test_anfrage_loeschen`: Absturz (Segmentation fault) beim Beenden, nachdem alle Prüfungen bestanden sind; 1 von 4 Läufen, **auch auf main 94f519a** (1 von 4) | Test 4-mal laufen lassen | offen, nicht durch diesen PR verursacht |
| B-03 | P3 | `test_bedienung_0611`: Knopf der Schrittanzeige zeigt im Parallellauf schon „Weiter: Angebot (PDF)“ statt „Weiter: Optimieren“ (zeitabhängig, allein grün) | Gesamtlauf unter Last | offen, vorbestehend |
| E-01 | – | Auslastungs-Ansicht verlangt 1.189 px, liegt aber in einem Rollbereich (kein Zwang aufs Fenster) | B2-Messung | kein Fehler |

Keine P0-Befunde. Keine Fehler beim Auslösen von 486 Knöpfen/Menüpunkten im Rundgang.

## 6. Korrekturen (Datei / Methode)

- `texte_pruefen.py` `_sichtbarkeit`: ein eigenes Fenster nicht an seinen Eltern messen (A-01).
- `produktion_seite.py`, `auftraege_seite.py`, `zukauf_seite.py`: Knopfzeilen als `bausteine.FlussLayout` (B-02).
- `material_seite.py`: Fußzeile mit Umbruch, kurzer Platzhalter der Suche (Beispiele im Tooltip) (B-02).
- `fenster.py` `StammdatenSeite`: Leiste als `leiste.UmbruchLeiste` (Suche in der Mitte, Filter/Anzahl rechts);
  `leiste.py` `_mitte_mindest`: ausdrückliche Mindestbreite der Mitte zählt zum Platzbedarf (B-02).
- `konstruktion_dialog.py` `_bauen`: Werkzeugzeile `FlussLayout` (F-01).
- `ppease_dialog.py` `_bauen`: Aktionen als `UmbruchLeiste`, Vorschau-Mindesthöhe 6 Textzeilen (F-01).
- `normteil_katalog_dialog.py`: Familie/Varianten im Rollbereich (F-01).
- `absage_dialog.py`, `preisverlauf_dialog.py`, `server_verwaltung_fenster.py`, `zugang_uebersicht_fenster.py`:
  `spaltenbreite.koepfe_ganz` (F-02).
- `bausteine.py` `platzhalter_lesbar` (neu, schriftabhängig) in `auftrag.py`, `rollen_seite.py`,
  `normteil_katalog_dialog.py`, `fenster.py` (F-02).
- `fenster_wache.py` `_intern`: Hilfsobjekte mit Attributen (Python ≥ 3.11 meldet das Objekt statt seines
  `__dict__`) zählen als innen, wenn nur der Dialog sie hält (D-01).
- `tests/alle.py` `ausfuehren`: eigener Temp-Ordner je Test, danach nur dieser gelöscht; `werkzeuge/mit_pg.py`:
  Temp-Dateien im Prüfordner (G-01).

Keine festen Pixel-Notlösungen, kein pauschales `deleteLater()`/`disconnect()`; alle Breiten aus Layout bzw.
Schriftmaß. Kein zweites Designsystem (nur `bausteine`, `leiste`, `spaltenbreite`, `design`/`stil`).

## 7. Layout-, DPI- und Theme-Matrix (`test_layout_rundgang`)

| Thema | Größe | entspricht | Ergebnis |
|---|---|---|---|
| Hell | 1024 × 640 | kleinste unterstützte Breite | grün (neu im Standardlauf) |
| Hell | 1097 × 577 | 1920 × 1080 bei 175 % | grün |
| Hell | 1280 × 680 | 1920 × 1080 bei 150 % / Laptop | grün |
| Hell | 1366 × 728 | Laptop 1366 × 768 | grün |
| Dunkel | 1366 × 728 | | grün |
| Hoher Kontrast | 1366 × 728 | | grün |
| Wie Windows | 1366 × 728 | | grün (Paket B, vor den Korrekturen) |
| Hell | 1536 × 824 | 1920 × 1080 bei 125 % | grün (Paket B) |
| Hell | 1706 × 920 | 2560 × 1440 bei 150 % | grün (Paket B) |
| Hell | 1920 × 1000 | Full HD | grün |
| Dunkel | 1920 × 1040 | Full HD | grün (B-01 einmal rot, nicht wiederholbar) |
| Hell | 2560 × 1400 | WQHD | grün (Paket B) |

## 8. Wiederholungs- und Ressourcenmessungen

| Ablauf | Runden | Zuwachs Elemente | Timer | Threads | Test |
|---|---|---|---|---|---|
| Angebot öffnen, optimieren, alle Reiter, Menü, schließen, Bereichswechsel | 10 | +0 | +0 | +0 | G1 |
| alle 17 Bereiche mit Unterseiten | 5 | +0 | −1 | +0 | G2 (3.162 Bedienelemente, keine doppelt verbundenen Signale) |
| Blech-Editor öffnen/abbrechen | 25 | +0 | +0 | +0 | `test_editoren_wiederholung` |
| Rahmen-/Gestellgenerator | 25 | +0 (vorher +4.884, 22 Fenster übrig) | +0 | +0 | dto. |
| Schweißbaugruppe | 25 | +0 | +0 | +0 | dto. |
| Schneidweg-Rechner | 25 | +0 | +0 | +0 | dto. |
| 18 Menüfenster (vorhanden) | 3 bzw. 100 | ≤ Toleranz | | | `test_fenster_stabilitaet` S1–S6 |

Gemessen wird nach einer Aufwärmrunde (Zwischenspeicher füllen sich beim ersten Mal). Warnungen „wrapped C/C++
object … deleted“ und „QObject::“ machen die Tests rot; es trat keine auf.

## 9. Artefaktprüfung

| Art | geprüft | gefunden | bereinigt |
|---|---|---|---|
| verwaiste Fenster nach Schließen | Editoren, Bereiche, Angebot | Rahmen-/Gestellgenerator (D-01) | ja |
| doppelt verbundene Signale bei erneutem Zeigen | 3.162 Bedienelemente | keine | – |
| Timer/Threads nach Schließen | G1, G2, Editoren | keine | – |
| Qt-Warnungen | Layout-Rundgang, alle neuen Tests | 128 × mapTo (A-01) | ja |
| Temp-Dateien der Tests | /tmp nach Testlauf | > 2.000 Ordner (G-01) | ja (nur eigene Testordner) |
| Programmdateien im Benutzerordner | nicht verändert | – | – |

Gelöscht wurde ausschließlich, was ein Testlauf selbst frisch angelegt hat (je Test ein `rl_<test>_*`-Ordner).

## 10. Vorher-/Nachher-Bilder

Projektordner `ui-pruefung-1312/`:
- `bilder-b02/`: Produktion, Aufträge, Zukaufartikel, Material, Material/Einkaufspreise bei 1024 × 640
  (vorher: Fenster auf 1.142–1.224 px gezwungen, rechts abgeschnitten).
- `bilder-f01/`: Rahmen-/Gestellgenerator, PPEASE-Ablage, Normteilkatalog bei 1366 × 728.
Ab 1280 px Breite sehen alle Seiten aus wie vorher (Umbruch nur bei Platzmangel).

## 11. Testbefehle und Ergebnisse

Alle Tests als Nicht-root mit PostgreSQL: `python werkzeuge/mit_pg.py -- python tests/<test>.py`.

| Test | Laufzeit | Ergebnis |
|---|---|---|
| `test_ui_funktionspruefung.py` (neu: U1–U4, B2, C1–C4, G1, G2) | ≈ 90 s | grün |
| `test_dialog_direkt.py` (neu: F1–F4) | ≈ 30 s | grün |
| `test_editoren_wiederholung.py` (neu) | ≈ 110 s | grün; ohne D-01-Korrektur rot |
| `test_layout_rundgang.py` (Standard jetzt mit 1024 × 640) + Matrix mit 8 Einträgen | 30–400 s | grün |
| betroffene Fachtests (Aufträge, Material, Zukauf, Stammdaten, Konstruktion, PPEASE, Normteil, Rollen, Zugang, Server-Verwaltung, Fensterstabilität, Anleitung …) | | grün |
| Gesamtlauf `tests/alle.py` (808 Tests, 4 gleichzeitig) | 56 min (Summe 3 h 42 min) | 806 grün; rot nur `test_ansicht_gl` und `test_schnittkoerper` (brauchen xcb-cursor, im Container nie lauffähig, auf GitHub grün); instabil (rot, allein wiederholt grün): `test_bedienung_0611`, `test_anfrage_loeschen` |
| `test_ui_fensterregister.py` nach Register-Stand | 20 s | grün |

## 12. Restpunkte

- B-01, F-03 bis F-07 (Abschnitt 5): kleine Darstellungsfunde, teils in Bereichen anderer Aufträge.
- 109 Dialogklassen ohne direkte Prüfung (fehlende Fachtestdaten); Ausbau der Testwerte in `dialog_direkt.Belegung`.
- Fensterregister: 93 von 338 Einträgen „geprüft“ (vorher 41; +52 aus `dialog_direkt.py --register`), 245 „offen“
  (Ad-hoc-Fenster, Menüorte und Dialoge ohne Testdaten).
- G-02, B-03: vorbestehende, zeitabhängige Testfälle.
- Echte Windows-Prüfung (DPI-Wechsel zur Laufzeit, Tooltips, Drag & Drop) nur am PC.

## 13. Kalkulation, STEP und Daten unverändert

Geändert wurden ausschließlich Oberflächen-Layouts, ein Prüfwerkzeug, die zentrale Fensterfreigabe und
Testinfrastruktur. Keine Änderung an Rechenkern, Preisen, Rundungen, STEP/Geometrie/Nesting, Datenbankschema oder
Server. Belegt durch C2/C4 (Preis 408,96 € und Kalkulationstabelle bitgleich nach Löschen/Rückgängig/Optimieren),
„Angebot unverändert“ in allen Editor-Wiederholungen und die Fachtests des Gesamtlaufs.

## 14. PR und Commits

PR [#906](https://github.com/patrickbrundiers-dev/Rohrlaser-Kalkulation-/pull/906): 691b97f (A),
d1709d6 (B/G), 0809b5f (F), 9e3553c (D), 8c2c2f2 (E/G), faf58dc Bericht + Register (H), ee228e9 Version 0.9.720 +
Neuerungen, af1d889 Codex-Review (fremde QObject-Halter von Hilfsobjekten zählen in fenster_wache als außen;
dialog_direkt ohne SIGALRM unter Windows lauffähig). Merge von Patrick am 13.12.2026 freigegeben (ohne Update).

Server-Teile: nur `server_verwaltung_fenster.py` (ganze Spaltenköpfe der Tabellen, F-02); Abläufe, Voraussetzungen
und Hinweise des IT-Handbuchs ändern sich dadurch nicht.
