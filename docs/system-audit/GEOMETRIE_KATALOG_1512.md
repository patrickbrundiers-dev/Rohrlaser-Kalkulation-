# Geometrie-Katalog: jede Rohrgeometrie erkannt und dargestellt? (Paket G0, 15.12.2026)

Plan: https://claude.ai/artifact/J6Y6GE2a4XjN8qaWnYjv94, freigegeben von Patrick am 15.12.2026 („Ganzen Plan
freigeben“). G0 misst nur, es ändert keinen Rechenweg und keinen Preis.

## Stand 16.12.2026 (Phase 2, Paket H0)

Plan Phase 2: https://claude.ai/artifact/LZnyL7Kic5iPPDoScJ8pVZ, freigegeben von Patrick am 16.12.2026 („Alle
Empfehlungen“). H0 zieht den Katalog auf den Stand nach G2–G5 (bis 0.9.737) nach; kein Rechenweg und kein Preis ändert sich.

- Gemessen mit `--editor`: 33 erkannt und dargestellt, 12 teilweise, 3 Lücken (D04 Prägung, E03/E04 brauchen
  echte STEPs), 6 Grenzen mit Meldung (54 Einträge; seit 16.12. 55 mit B12 offenes Profil als Sattel, GK09).
- Neu erkannt mit unabhängigem Sollwert, jeweils 0,00 mm daneben: B10 abgeflachtes und B11 eingezogenes Ende
  (gerades Rohr vor dem Umformen, π · 42,4 = 133,20 mm, Umformung als Zusatzarbeit gemeldet), C11 Schweißfase
  (Laser schneidet Ø 18 innen, 56,55 mm), neuer Eintrag C12 Zylinderfläche ohne Loch (RP04, Sonderkontur 87,91 mm
  statt „Bohrung Ø 8“).
- B07 Ende an zwei Rohren ist jetzt erkannt und gemeldet; offen bleibt die eigene Endart „Knoten“ (H3).
- D04 bleibt Lücke, bis die Prägung an Quadratrohren (REF12) erkannt wird (H4).
- Die Befundtabelle unten ist der Stand vom 15.12. (vor Phase 1).

## Ergebnis (15.12.2026)

- 53 Geometriearten im Katalog `tests/daten/geometrie_katalog.json`, gemessen über 201 Prüf-STEPs (193 bisherige und 8
  neue Katalogteile `tests/step_katalog/`, erzeugt mit `tests/erzeuge_katalog_teile.py`), Laufzeit rund 80 s.
- Erkennung, Lage und Schnittlänge (E/L/S): 28 belegt, 12 teilweise, 7 Lücken, 6 bewusste Grenzen mit Meldung.
- Konturlinie im 3D: 129 von 246 gemessenen Rohren lagen mehr als 0,02 mm neben der exakten Kante, höchstens
  0,161 mm (R11, QR 100). Das ist nur das Bild; Schnittlänge und Messung rechnen mit der exakten Kurve.
  **G1 (0.9.727):** die Anzeige zeichnet eine genaue Linie (`netz["lg"]`), jetzt 0 von 246 über 0,02 mm (höchstens
  0,0199 mm); alle Messwerte, `netz["l"]` (Schneidfolge, Abwicklung), Konturen und Bilanzen über 201 Prüf-STEPs
  bitgleich, Laufzeit +1,5 % (im Rauschen).
- Wo es einen unabhängigen Sollwert gibt (Integral der Schnittkurve, Formel), trifft die Messung ihn auf 0,00 mm:
  Ende an zwei Rohren 137,90, Flachoval-Sattel an Ø88,9 162,93, Ausschnitt über die Ecke 94,85, aufgebohrte Enden
  78,54 mm.

## Befunde aus den neuen Katalogteilen

| Nr. | Prüfteil | Heute | Richtig wäre | Paket |
| --- | --- | --- | --- | --- |
| B11 | GK02 Rundrohr, Ende eingezogen auf Ø30 | Rundrohr mit „Kopfplatte“, Ende B gerade 133,20 mm | Ende B 94,25 mm, Hinweis „eingezogenes Ende, Umformung“ | G5 |
| B10 | GK03 Rundrohr, Ende abgeflacht | Rundrohr mit „Kopfplatte“, Ende B gerade 133,20 mm | Hinweis „abgeflachtes Ende“, Umformung als Zusatzarbeit | G5 |
| C11 | GK05 Rechteckrohr, kegelige Bohrung durch die ganze Wand (Schweißfase 45°) | „Senkung“, also nicht gelasert: das Durchgangsloch fehlt im Schneidweg | 3D-Schnitt (Bohrung mit Fase), im Schneidweg | G4 |
| D04 | GK07 Rundrohr mit Sicke | „Drehteil“ (Zukauf), kein Rohr | Rundrohr mit Hinweis „Sicke“ | G4 |
| D04 | REF12 Quadratrohr mit Sicke | nur „Wandstärke nicht einheitlich“ | Hinweis „Sicke“ | G4 |
| B07 | GK01 Ende an zwei Rohren | Schnittlänge exakt, Ende nur „komplex“, Sicherheit „wahrscheinlich“ | eigene Rolle „Anschluss an zwei Rohre“ | G2 |
| B09 | GK08 aufgebohrte Enden | richtig gerechnet, Endform heißt „komplex“ | Endform „gerade“ | G2 |

Die ersten vier sind still falsch oder fehlen im Schneidweg und haben deshalb Vorrang innerhalb ihrer Pakete.

## Abweichungen vom geschätzten Plan-Status

- A04 Vieleckrohr, A05 Kegelrohr, A06 Mehrkammer: das Programm meldet sie sauber („Grenze, wird gemeldet“), still
  falsch ist keines davon.
- C11 Schweißfase: schlechter als geschätzt (Lücke statt teilweise), siehe oben.

## Nachweis und Wiederholung

- `python werkzeuge/geometrie_katalog.py --bericht DATEI.md [--json DATEI]` misst alle Prüfteile neu und schreibt die
  Tabelle unten. Rückgabe 1, wenn ein als belegt geführter Eintrag nicht mehr belegt ist.
- `tests/test_geometrie_katalog.py` (Pflichtlauf, rund 3 s) prüft den Katalog, die Bewertung und die vier Sollwerte.
- Die Spalten 2D-Abwicklung und Export kommen mit G1, echte Dateien je Eintrag mit G6 (`pruefsammlung.py --katalog`).

## Messmatrix (mit dem Werkzeug erzeugt, Stand G1)

Gemessen: 29 erkannt und dargestellt, 11 teilweise, 7 Lücke, 6 Grenze, wird gemeldet. Spalten: E Erkennung, L Lage/Abdeckung der Schnittkanten, S Schnittlänge, 3D angezeigte Konturlinie gegen exakte Kante (Ziel 0,02 mm, seit G1 die genaue Anzeige-Linie, zählt nicht in den Status).


### Profilarten

| Nr. | Geometrie | Plan | gemessen | E | L | S | 3D | Beobachtet / Notiz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A01 | Rundrohr | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 133.2, B gerade 133.2 |
| A02 | Quadrat- und Rechteckrohr mit Eckradius | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rechteckrohr · Enden A gerade 193.13, B gerade 193.13 |
| A03 | Flachoval, Halbflachoval, Elliptisch | teilweise | teilweise | ok | ok | ok (Bilanz) | ok | Flachoval · Enden A gerade 154.25, B gerade 154.25 · Konturen Bohrung – Editor: nur Flachoval geprüft (#734) |
| A04 | Vieleckrohr 6- oder 8-kant | teilweise | Grenze, wird gemeldet | ok | ok | ok (Bilanz) | ok | Sonderprofil · Enden A gerade 138.56, B gerade 138.56 · Konturen Bohrung · Hinweis: Vieleckrohr erkannt: 6-kant, Schlüsselweite 40,0 mm, Seite 2 – kein Stammdatenprofil, keine Editor-Abwicklung |
| A05 | Kegelrohr (Konus) | Lücke | Grenze, wird gemeldet | ok | – | – | – | ? · Hinweis: Erkennung unsicher: Schnittflächen größer als der Außenmante |
| A06 | Mehrkammerprofil | Lücke | Grenze, wird gemeldet | ok | ok | ok (Bilanz) | ok | Sonderprofil · Enden A gerade 161.99, B gerade 161.99 · Hinweis: Mehrkammerprofil (2 Kammern): Profil nicht erkannt, Fläche m; Wandstärke nicht einheitlich: 2.00 bis 4.00 mm an 40 Messste |
| A07 | RP-Profil mit Anschlag | teilweise | teilweise | ok | ok | ok (Bilanz) | ok | RP-Profil · Enden A gerade 161.99, B gerade 161.99 · Hinweis: RP-Profil RP 0106-35 erkannt, gleicher Querschnitt: RP 0143- – Editor-3D nur Querschnittslinien |
| A08 | Offene Profile U, C, L, T, I/H, Flachstahl | teilweise | teilweise | ok | – | – | ok | U-Profil · Enden A gerade 107.0, B gerade 107.0 – keine Schnittlängen-Bilanz bei offenen Profilen |
| A09 | Halfenschiene | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: tests/test_halfenschiene.py |
| A10 | Vollmaterial Rundstahl, Vierkant | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rechteckrohr · Enden A gerade 193.13, B gerade 193.13 |
| A11 | Freier Sonderquerschnitt | Grenze, wird gemeldet | Grenze, wird gemeldet | ok | – | – | – | offenes Sonderprofil · Hinweis: Offenes Profil nicht erkannt, Fläche manuell prüfen; offenes Sonderprofil: wird noch nicht kalkuliert, Konturen n |

### Enden

| Nr. | Geometrie | Plan | gemessen | E | L | S | 3D | Beobachtet / Notiz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B01 | Gerade, Gehrung, Schrägschnitt zweiachsig | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A Gehrung 165.01, B Gehrung 165.01 |
| B02 | Sattel / Fischmaul an Rund- oder Kastenrohr | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 133.2, B komplex 138.66 |
| B03 | Endkonturen V, U, S, Bogen, Stufen, Freiform | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A gerade 200.0, B komplex 242.81 |
| B04 | Ausklinkung, Freimachung | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A komplex 157.13, B gerade 153.13 |
| B05 | Fase am Ende | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A gerade 189.7, B gerade 189.7 · Hinweis: Ende B: Fase erkannt, wird nicht gelasert; Länge und Schneid |
| B06 | Mehrflächen- oder Freiform-Ende | teilweise | teilweise | ok | ok | ok (Bilanz) | ok | Rechteckrohr · Enden A gerade 200.0, B komplex 240.0 · Konturen Bohrung – Umriss wie STEP, Enden nur „wahrscheinlich“ (AA-11) |
| B07 | Ende an zwei Rohren (Y- oder K-Knoten) | Lücke | Lücke | nein | ok | ok 137.90 gegen Soll 137.90 mm (0.00) | ok | Rundrohr · Enden A gerade 133.2, B komplex 137.9 – Schnittlänge stimmt, aber keine eigene Rolle, im Editor nicht baubar |
| B08 | Ende an Ovalrohr, Vieleck oder offenem Profil | teilweise | teilweise | ok | ok | ok 162.93 gegen Soll 162.93 mm (0.00) | ok | Flachoval · Enden A gerade 154.25, B komplex 162.93 – STEP exakt; Editor-Durchdringung nur rund/rechteckig |
| B09 | Aufgebohrte Enden | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok 78.54 gegen Soll 78.54 mm (0.00) | ok | Rundrohr · Enden A komplex 78.54, B komplex 78.54 – Endform heißt „komplex“ statt gerade |
| B10 | Abgeflachte oder gequetschte Enden | Lücke | Lücke | nein | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 133.2, B gerade 133.2 · Hinweis: Mehrere Teile in einem Körper? Rohr mit angeschweißtem Blech – heute: Rohr mit „Kopfplatte“, Ende B gerade 133,2 mm – still falsch |
| B11 | Eingezogene oder aufgeweitete Enden | Lücke | Lücke | nein | ok | nein 133.20 gegen Soll 94.25 mm (38.95) | ok | Rundrohr · Enden A gerade 133.2, B gerade 133.2 · Hinweis: Mehrere Teile in einem Körper? Rohr mit angeschweißtem Blech – heute: Rohr mit „Kopfplatte“, Ende B 133,2 statt 94,25 mm – still falsch |

### Konturen in der Wand

| Nr. | Geometrie | Plan | gemessen | E | L | S | 3D | Beobachtet / Notiz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C01 | Bohrung, auch schräg (3D) | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 133.2, B gerade 133.2 · Konturen Bohrung |
| C02 | Langloch, Rechteck, Vieleck-Ausschnitt | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rechteckrohr · Enden A gerade 240.0, B gerade 240.0 · Konturen Langloch |
| C03 | Schlitz, Steckverbindung Nase/Schlitz | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A gerade 400.0, B gerade 400.0 · Konturen Bohrung, Langloch, Rechteckausschnitt |
| C04 | Durchbruch gegenüber, Stutzenloch | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 279.29, B gerade 279.29 · Konturen Bohrung |
| C05 | Sonderkontur, Freiform | teilweise | teilweise | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A gerade 189.7, B gerade 189.7 · Konturen Sonderkontur – echte Dateien ungeprüft |
| C06 | Kontur über Eckradius | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: tests/test_konturen_matrix.py |
| C07 | Kontur über die Naht | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 189.44, B gerade 189.44 · Konturen Bohrung |
| C08 | Kontur über mehrere Wände | teilweise | teilweise | ok | ok | ok 94.85 gegen Soll 94.85 mm (0.00) | ok | Quadratrohr · Enden A gerade 149.7, B gerade 149.7 · Konturen Sonderkontur |
| C09 | Lochbild, Muster | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A gerade 400.0, B gerade 400.0 · Konturen Bohrung, Langloch, Rechteckausschnitt |
| C10 | Kerben für Kerbbiegen | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: tests/test_kerbbiegen.py |
| C11 | Schräge Schnittkante an Kontur (Schweißfase) | teilweise | Lücke | nein | ok | ok (Bilanz) | ok | Rechteckrohr · Enden A gerade 191.42, B gerade 191.42 · Konturen Senkung – heute: „Senkung“ (nicht gelasert) – Durchgangsloch fehlt im Schneidweg |

### Merkmale ohne Durchschnitt

| Nr. | Geometrie | Plan | gemessen | E | L | S | 3D | Beobachtet / Notiz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D01 | Gravur Linie und Text | teilweise | teilweise | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A gerade 149.7, B komplex 179.7 · Konturen Bohrung, Gravur, Rechteckausschnitt – 3D nur als Linie |
| D02 | Gewinde modelliert, kosmetisch, Creo | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: tests/test_gewinde_modelliert.py |
| D03 | Senkung, Flowdrill, Sackbohrung, Einnietmutter | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rechteckrohr · Enden A gerade 200.0, B gerade 200.0 · Konturen Bohrung, Fließloch, Senkung |
| D04 | Sicke, Prägung, Körnung | Lücke | Lücke | nein | ok | ok (Bilanz) | ok | Drehteil – heute: Rundrohr mit Sicke = „Drehteil“, Quadratrohr nur „Wandstärke nicht einheitlich“ |

### Umgeformte Rohre

| Nr. | Geometrie | Plan | gemessen | E | L | S | 3D | Beobachtet / Notiz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E01 | Gebogen RE/QR, auch mehrere Ebenen | erkannt und dargestellt | erkannt und dargestellt | ok | – | – | – | Rundrohr · Enden A gerade 133.2, B gerade 133.2 · Hinweis: Biegerohr: 1 Biegung(en), Länge auf der Mittellinie 314.2 mm |
| E02 | Eingeschnitten und gebogen (RE) | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: tests/test_kerbbiegen.py |
| E03 | Radius und Knick gemischt | Lücke | Lücke | – | – | – | – | extern: kein Prüfteil – nur Hinweis (B2); Prüfteil braucht echte STEP |
| E04 | Rundrohr eingeschnitten und gebogen | Lücke | Lücke | – | – | – | – | extern: kein Prüfteil – nur Hinweis (B4); Prüfteil braucht echte STEP |
| E05 | Knickrahmen aus Blechmodell | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: tests/test_knickrahmen.py |
| E06 | Aufgeschnitten oder offen gezeichnet | erkannt und dargestellt | erkannt und dargestellt | ok | – | – | – | Blech gekantet · Hinweis: Kantteil (gekantet, 2 Kantungen): Zuschnitt 400.0 × 128.5 mm; Offenes Rohr als Auswahl: RE 60x50x3 – Rohr wäre größer als  |

### Dateiqualität

| Nr. | Geometrie | Plan | gemessen | E | L | S | 3D | Beobachtet / Notiz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F01 | Alle Kurvenarten (Spline, Ellipse, Hyperbel …) | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Quadratrohr · Enden A gerade 189.7, B gerade 189.7 · Konturen Rechteckausschnitt |
| F02 | Facettierte STEP | Grenze, wird gemeldet | Grenze, wird gemeldet | ok | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 188.36, B gerade 188.36 · Hinweis: Maße netzbegrenzt: die Datei enthält nur Facetten/Netz ohne  |
| F03 | Reines Netz | Grenze, wird gemeldet | Grenze, wird gemeldet | ok | – | – | – | ? · Hinweis: nur Netz ohne exakte Flächen (Maße netzbegrenzt): nicht mess |
| F04 | Große Koordinaten, gespiegelt | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok | Rundrohr · Enden A gerade 133.2, B gerade 133.2 · Konturen Bohrung |
| F05 | Grobe Toleranzen aus fremdem CAD | teilweise | teilweise | ok | ok | ok (Bilanz) | ok | Rechteckrohr · Enden A gerade 200.02, B gerade 200.02 – Heilungsgrenze E-2 offen |

### Darstellung

| Nr. | Geometrie | Plan | gemessen | E | L | S | 3D | Beobachtet / Notiz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G01 | 3D-Netz aus der STEP | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: Netz-Sehnenabweichung 0,02–0,5 mm (step_netz, Kantenkatalog K1) |
| G02 | Konturlinien im 3D | erkannt und dargestellt | erkannt und dargestellt | ok | ok | ok (Bilanz) | ok (0 von 246 über 0,02) | Rundrohr · Enden A gerade 133.2, B gerade 133.2 – Grenze 0,02 mm; seit G1 genaue Anzeige-Linie (netz lg), alle Prüfteile darunter |
| G03 | 2D-Abwicklung | teilweise | teilweise | – | – | – | – | extern: G1: Rückwickel-Prüfung |
| G04 | Editor-3D gegen STEP | teilweise | teilweise | – | – | – | – | extern: G1: tests/test_step_editor_wie_step.py nur Einzelteile |
| G05 | STEP-Export gegen Mutter-STEP | erkannt und dargestellt | erkannt und dargestellt | – | – | – | – | extern: tests/test_step_mutter.py |

## G1b: Rohr-Editor gegen STEP (Spalte Ed)

`python3 werkzeuge/geometrie_katalog.py --editor` übernimmt jedes lesbare Prüfteil wie der Import ins Programm
(`step.uebernehmen`) und liest die Gegenprobe des Programms (`step_gegenprobe`, Grenze 0,1 mm) je Position.
Stand 15.12.: 239 Positionen, 219 vergleichbar, davon 212 bis 0,1 mm. Darüber:

| Prüfteil | Merkmal | Abweichung |
|---|---|---|
| E08 | Rundrohr 60,3, Gehrung 80° | ≥ 3,0 mm (Suchgrenze) |
| K06 | U-Profil mit Senkung | 2,07 mm |
| T09 | Fase am Ende | 2,0 mm |
| P03 | U-Profil | 1,8 mm |
| REF08 | Fasen | 0,43 mm |
| K05 | Rundrohr mit Senkung | 0,19 mm |
| S10 | Quadratrohr, Ausklinkung am Sattel | 0,12 mm |

Eintrag G04 (Editor-3D gegen STEP) folgt jetzt dieser Spalte (`pruefe_ed`) und bleibt „teilweise“, bis diese
Teile behoben sind (G2/G4). Die 2D-Abwicklung wird noch nicht gegen die STEP verglichen: sie zeigt absichtlich den
radialen Schnitt (Bohrungen innen maßhaltig, ebene Gehrungen um Wand·tan kürzer); dafür braucht es eine eigene
Bezugsabbildung (später G1c).

## G6: echte Dateien

`python werkzeuge/pruefsammlung.py katalog ORDNER [--editor]` misst eine lokale Sammlung echter STEP-Dateien
(außerhalb des Repositorys, Kunden-STEPs nie einchecken) wie das Programm und ordnet jedes Rohr den Katalogeinträgen
zu, deren Treffer es erfüllt (`werkzeuge/geometrie_sammlung.py`). Einträge, deren Treffer nur Profil oder Typ nennt
(z. B. B09 aufgebohrte Enden, G02/G04), zählen außerhalb der Profilarten nicht, weil sie ein echtes Teil nicht
kennzeichnen; Einträge mit gleichem Treffer stehen in einer Zeile. Der Bericht zeigt:

- Vorkommen je Eintrag (Rohre, Dateien, davon auffällig: 3D-Linie über 0,02 mm, Bilanz, mit `--editor` Ed über 0,1 mm),
- Rohre ohne eigenen Eintrag, gruppiert nach Profil, Enden und Konturen (Kandidaten für neue Einträge),
- Teile, die nicht als Rohr erkannt wurden (z. B. Rohr als Drehteil), und nicht lesbare Dateien.

Bericht und `ergebnis.json` bleiben in `ORDNER/_ergebnisse/<Zeit>_katalog/`. Damit entscheidet Plan E3
(Vieleck, Konus, Mehrkammer nur bauen, wenn sie in echten Dateien vorkommen). Probe mit 42 Prüf-STEPs: 40 s mit
Editor-Gegenprobe; Kegelrohr K1 und das Flächenmodell REF14 kommen als „?“, das Sicken-Rundrohr GK07 als Drehteil.
