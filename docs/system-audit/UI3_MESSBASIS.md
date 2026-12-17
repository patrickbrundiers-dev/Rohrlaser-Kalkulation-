# UI 3.0 – Paket U0: Messbasis (16.12.2026)

Grundlage für alle weiteren UI-3.0-Pakete (Plan: https://claude.ai/artifact/R5tmeUE2TUXusyNjfKv6N7, Freigabe Patrick
16.12.2026 15:46 UTC „Alles umsetzen nach Empfehlungen ohne Rückfragen“). Nur Entwicklungswerkzeuge, das Programm
ändert sich nicht.

## Werkzeuge

| Werkzeug | Zweck |
| --- | --- |
| `werkzeuge/ui_fotos.py ZIEL [--thema Hell/Dunkel] [--groesse 1366x728]` | Fotos aller Hauptbereiche, Unterreiter, Angebotsreiter und Einstellungsseiten mit stabilen Namen + `fotos.json` |
| `werkzeuge/dialog_direkt.py BERICHT.json --fotos ORDNER` | zusätzlich ein Foto je direkt gebautem Dialog (`dialog_Modul.Klasse.png`) |
| `werkzeuge/ui_bildvergleich.py VORHER NACHHER ZIEL` | Vergleich Bild für Bild: `vergleich.html` (Vorher, Nachher, geänderte Pixel rot) + `vergleich.json` |

Alle drei laufen lokal ohne Netz, mit erfundenen Testdaten (Abnahmeangebote, Kunde „(erfunden)“). Fotos brauchen
PostgreSQL und laufen nicht als root (`werkzeuge/mit_pg.py`).

## Ablauf je UI-PR

1. Vor der Änderung: `ui_fotos.py vorher/Hell_1366x728` (und Dunkel, 1920x1040 bei Bedarf), Dialoge mit `--fotos`.
2. Nach der Änderung: dasselbe nach `nachher/…`.
3. `ui_bildvergleich.py vorher/… nachher/… vergleich/…` – jede Abweichung muss zur Änderung passen; die Seite ist
   die Grundlage der Vorher/Nachher-Bilder für Patrick.

Zwei Läufe ohne Änderung weichen nur in Uhrzeit-/Pfadanzeigen ab (gemessen: 2 von 125 Bildern, unter 0,3 %).

## Basis 0.9.737

500 Seitenfotos (Hell/Dunkel × 1366/1920, je 125) und 100 Dialogfotos (Hell 1366) liegen im Projektordner
`ui3-1612/basis-0.9.737/` (nicht im Repo).

| Kennzahl (test_ui_obergrenzen) | Stand | Richtung |
| --- | --- | --- |
| FARBEN feste Farbwerte | 1.111 | nur sinken, Ziel unter 300 |
| STYLESHEETS setStyleSheet( | 227 | nur sinken, Ziel unter 80 |
| MELDUNGEN QMessageBox-Aufrufe | 228 | nur sinken, Ziel unter 90 |
| SEITENKOPF Dateien mit Seitenkopf | 4 | nur steigen (neu) |
| DETAILPANEL Dateien mit Detailbereich | 1 | nur steigen (neu) |
| Fensterregister geprüft | 94 von 341 | Ziel 341 |

Test: `tests/test_ui_messbasis.py` (M1 Bildvergleich, M2 Seitenfotos stabil).
