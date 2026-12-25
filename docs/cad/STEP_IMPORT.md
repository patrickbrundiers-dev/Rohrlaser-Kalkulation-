# STEP-Import: Ist und Ziel (M0)

## 1. Ablauf heute

1. **Auswahl** (Dialog, Drag & Drop, Anfrage-Akte, Outlook-Anhang). Doppelte Dateien: Ergebnis-Cache über SHA-256 der
   Datei + Programmversion + Einstellungen; Lese-Cache (BinTools) für das zweite Lesen.
2. **Lesen** im Prozess `STEP-Import.exe`: Einheit erkennen (auch Meter-STEP), Heilen ≤ 1 mm, Nähen 0,01 mm,
   unlesbare Körper zählen und melden.
3. **Zerlegen**: Körper → Teilearten (Rohr, Blech, Dreh-/Frästeil, Normteil, Schweißnaht-Körper, Gravurkörper).
4. **Messen** je Rohr: Achse, Querschnitt, Wand, Abwicklung, Konturen, Enden, Schneidweg-Bilanz, Bohrbild.
5. **Prüfen**: Kantenkatalog, Qualitätsstatus je Teil, Fertigbarkeit, Gegenprobe STEP ↔ Editor (0,1 mm).
6. **Übernehmen** (`step.uebernehmen`): Positionen, Sätze/Baugruppen, Zusatzarbeit-Vorschläge, Importbericht und
   Protokoll (`step_protokoll`); Original-STEP in die Angebotsablage.
7. **Schnellimport** (optional): gleiche Werte ohne 3D für Schnellkalkulation.

Protokolle: `step_importbericht`, Tabelle `step_protokoll`, Tempo-Zeile `ZEITEN {json}` je Lauf, Supportpaket.

## 2. Bewertung gegen den Auftrag

| Anforderung | Stand |
|---|---|
| STEP und weitere Formate | erfüllt (STEP, IGES, DXF, LST, TubeX, BLM) |
| Rohrgeometrie/Bauteile erkennen | erfüllt, mit dokumentierten Grenzen |
| Geometrie validieren, Fehler anzeigen | erfüllt (Status, Bilanz, Kantenkatalog, Bericht) |
| Importprotokolle | erfüllt (Tabelle + Bericht), aber je PC, nicht zentral |
| Mehrfachimporte vermeiden | Cache verhindert Doppelrechnung; dieselbe Datei kann aber mehrfach abgelegt werden (DH-03/04) |
| Originaldateien unverändert archivieren | Original wird nicht verändert; Ablage dateibasiert ohne Prüfsummen-Archiv |
| komplexe/fehlerhafte Dateien | Heilung, Rechenschrittgrenzen, Zeitlimit je Körper (600 s), Abbruch durch Benutzer; kein Limit für die ganze Datei |

## 3. Ziel (M3/M6)

- **Engine-Schnittstelle festschreiben**: das Ergebnis-JSON ist schon versioniert (`step_ergebnis.py`); das
  Aufrufprotokoll (Argumente, Fortschrittszeilen, Rückgabewerte) ist jetzt in
  [IF-1](../architecture/schnittstellen/IF-1_STEP_ENGINE.md) beschrieben und bekommt Fehlercodes.
- **Original-Archiv nach Prüfsumme** im zentralen Dateispeicher: jede Datei genau einmal (SHA-256 als Name),
  Verweise aus Anfrage, Angebot und Auftrag; Vorschaubilder und Netze getrennt und jederzeit neu erzeugbar.
- **Importprotokoll zentral** (Server), lokal gepuffert im Offline-Fall.
- **Speichergrenze** je Messprozess und ein Zeitlimit für die ganze Datei zusätzlich zum Limit je Körper.
