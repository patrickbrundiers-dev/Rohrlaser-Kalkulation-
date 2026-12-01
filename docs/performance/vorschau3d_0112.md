# Sofortige STEP-3D-Vorschau: Audit, Messungen und Umsetzung (01.12.2026)

Auftrag: „Entwicklungsauftrag: STEP-Import mit sofortiger 3D-Vorschau und progressiver Geometrieverarbeitung“
(Patrick, 01.12.2026). Werkzeug der Messreihe: `werkzeuge/step_vorschau_messen.py`.

## 1. Ist-Ablauf (vor der Änderung)

Eingesetzte Technik: OpenCascade 8.0 über `cadquery-ocp==8.0.1.1.0` (nur in der eigenen STEP-Import.exe, nie im
Programmprozess), Oberfläche PySide6 6.12, 3D-Ansicht eigener Zeichner (`ansicht3d.py`, QPainter, wahlweise OpenGL).

```text
Angebot: STEP importieren (AngebotFenster.step_messen)
  -> Dateiwahl (QFileDialog)
  -> cad_import.vorbereiten          ZIP entpacken, Formate/leere/doppelte Dateien melden      (ms)
  -> _step_vorschau                  Textübersicht vor dem Messen (step_vorschau.py, nur Text) (ms, ab 20 Körpern)
  -> _messen: QProgressDialog (fensterweit modal) + QProcess STEP-Import.exe (step_messen.main)
        Prozess: step_geometrie.datei_lesen      STEP lesen + heilen (ShapeFix), Struktur, Kopien, Lese-Speicher
                 analysiere_datei / koerper_messen  je Körper Profil, Konturen, Enden, Abwicklung, Netz (dreiecksnetz)
                 datei_abschliessen               Anbauteile, Verbund, Nähte
                 Netze je Teil als JSON (--netze), Messwerte (--ausgabe), JSON (--json)
  -> step.lies_messwerte + lade_netze + struktur_anhaengen
  -> StepPruefDialog                 HIER erscheint das erste 3D-Bild
  -> Übernahme in das Angebot

STEP-Viewer (StepViewer.oeffnen): Kopf lesen (step_viewer.kopf) -> Messung im Hintergrund-Thread
  (sv.messen, gleicher Prozess) -> fertig(): erst jetzt 3D-Bild
```

Threading: Die Oberfläche friert nicht ein (Messung im eigenen Prozess, Ereignisschleife läuft), aber das
Fortschrittsfenster ist modal und zeigt nur Text. Das 3D-Netz entsteht in der Messung je Körper aus der exakten
Geometrie (`step_geometrie.dreiecksnetz`), erst nach der Analyse des Körpers.

## 2. Ursache der Wartezeit (gemessen)

Zeitanteile in der Messung (Profil `profil.py` der Messreihe, ein Prozess, Python 3.13, 4 Kerne):

| Datei | Körper | STEP lesen + heilen | Körper messen + Abschluss |
|---|---:|---:|---:|
| K07_U80x40x4_Lage | 1 | 0,03 s | 14,9 s (Einzelprozess, ohne Abwicklungskern) |
| RP04_0106-35_2xD8_L700 | 1 | 0,35 s | 4,1 s |
| I05_Baugruppe_48Teile | 48 | 0,9 s | 12,4 s |

Aus der Benchmark-Suite 0.9.452 (echte Baugruppen): MASTER_TOWER 291 s gesamt, davon Lesen/Heilen 5,6 s; Lift_Cart
662 s, Lesen 1,1 s; Pizza_oven 134 s, Lesen 2,2 s. Einzige Ausnahme U_29MB (Heilen 341 s von 1578 s).

**Befund:** Das Lesen der STEP-Datei braucht meist nur einen kleinen Bruchteil. Die Wartezeit bis zum ersten Bild ist
die ganze Messung aller Körper, weil das Programm das 3D-Netz erst im Prüfdialog zeigt und das Netz in der Messung erst
nach der Analyse jedes Körpers entsteht. Die Hypothesen des Auftrags im Einzelnen:

| Hypothese | Ergebnis |
|---|---|
| STEP im UI-Thread eingelesen | nein, eigener Prozess (QProcess) |
| vollständige B-Rep-Verarbeitung vor dem ersten Rendern | **ja**: erstes Bild erst nach der ganzen Messung |
| Tessellierung erst nach der Geometrieanalyse | **ja**: je Körper nach seiner Messung, gezeigt erst am Ende |
| Abwicklungskern vor der ersten Vorschau | **ja**, als Teil der Messung |
| große Baugruppen ohne progressive Verarbeitung | **ja** (Fortschritt nur als Text) |
| Geometrie mehrfach konvertiert | nein (Kopien werden übernommen, Lese-Speicher seit #651) |
| kein persistenter Mesh-Cache | Ergebnis-Speicher der Messung vorhanden (mit Netzen); für eine Vorschau fehlte er |
| 3D-Fenster wartet auf mehrere unabhängige Schritte | **ja**: Prüfdialog wartet auf Messung + Netze + Struktur |

## 3. Umsetzung

```text
STEP-Datei gewählt
   |
   +--> Messung (STEP-Import.exe, unverändert)          +--> Vorschau (STEP-Import.exe --vorschau, NEU)
   |      lesen/heilen, Körper messen, Abwicklung        |      lesen/heilen (ohne Struktur), BRepMesh grob
   |      Netze aus der exakten Geometrie                |      -> VORSCHAU-Zeile -> 3D zeigt das Modell
   |                                                     |      BRepMesh fein -> Netz getauscht, Blick bleibt
   v                                                     v      Prozess endet (bzw. wird beendet)
Prüfdialog / STEP-Viewer mit den gemessenen Teilen   (Vorschau = nur Bild, Messen gesperrt)
```

- `programm/step_messung/step_vorschau3d.py`: eigener Prozess (Prozess-Isolation statt Threads: OpenCascade-Objekte
  werden nie geteilt, die Messung bleibt bitgleich, ein Absturz trifft nur die Vorschau). Grobe Stufe: Sehnenabweichung
  1/300 der Körperdiagonale, Winkel 0,6 rad; feine Stufe 1/1500, 0,3 rad. Je Körper eine Farbe. Feine Stufe entfällt bei
  sehr großen Modellen (über 400.000 Dreiecke zu erwarten).
- `programm/rohrlaser/vorschau_netz.py`: Dateiformat (zlib-JSON mit Kopf), Schreiben über `.neu` + Umbenennen,
  Prüfung vor dem Zeigen (keine halben oder beschädigten Netze).
- Zwischenspeicher: Einträge `vorschau_<SHA-256>` im Ordner des Messungs-Zwischenspeichers (gleiche Größengrenze);
  Schlüssel = Inhalt der Datei + Verfahren + Stufe mit Parametern + OpenCascade-Version + Leser-Einstellung, nie der
  Dateiname. Beschädigte Einträge werden gelöscht und neu gerechnet.
- `programm/rohrlaser/sofort3d.py`: `VorschauLauf` (QProcess, Generation je Lauf, Meldungen alter Läufe verworfen,
  `beenden()` = Prozess beenden + Ordner löschen) und `ImportFenster` (Fortschritt des Imports mit 3D-Vorschau, API wie
  QProgressDialog, Zustände nach Abschnitt 5.2, Prozent nur bei mehreren Dateien).
- `ansicht3d.py`: `nur_bild()` bei Netzen mit Schlüssel `vorschau`: Messen, Winkel und „Teil messen“ gesperrt;
  `setzen(…, kamera_behalten=True)` tauscht das Netz ohne den Blick zurückzusetzen.
- Angebot (`AngebotSeite._messen`) und STEP-Viewer zeigen die Vorschau; Einstellung `step_3d_vorschau` (Vorgabe ja).
- Serverbetrieb und Messung bleiben unverändert (keine neue Abhängigkeit, kein Netzwerk).

## 4. Messreihe

Siehe `vorschau3d_0112_messreihe.md` (gleiche Dateien, gleicher Rechner, je Lauf leerer Zwischenspeicher).

## 5. Grenzen

- Die Vorschau liest die Datei ein zweites Mal (eigener Prozess). Bei Dateien, deren Heilung selbst sehr lange dauert
  (U_29MB: 341 s), kommt auch die Vorschau erst danach. Ein Lesen ohne Heilung ist mit der eingesetzten
  OpenCascade-Anbindung nicht einstellbar (ShapeProcess-Flags nicht zugänglich) und würde Flächen ohne Flächenkurven
  nicht vernetzen.
- Der Vorschau-Prozess braucht wie jeder OpenCascade-Prozess rund 300 MB Arbeitsspeicher, solange er läuft (wenige
  Sekunden); bei sehr großen Dateien mehr (G01, 28 MB: 516 MB).
- Das Fortschrittsfenster im Angebot bleibt für das Angebotsfenster modal (der Messablauf liefert sein Ergebnis an
  dieser Stelle zurück); andere Fenster und der STEP-Viewer bleiben bedienbar. Im STEP-Viewer läuft alles ohne Sperre.
- Die Vorschau zeigt die Lage wie in der Datei; der Prüfdialog zeigt danach jedes Teil in seiner Messlage
  (Rohrachse = Z). Der Blick wird beim Wechsel zum Prüfdialog darum neu gesetzt.
