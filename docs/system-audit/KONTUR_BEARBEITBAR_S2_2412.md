# Jede Kontur bearbeitbar, Stufe 2: Abnahme (24.12.2026)

Auftrag Patrick 16.12.2026 15:26 UTC: „Plan Weiterentwickeln und noch detaillierter ausarbeiten“. Plan (Claude Doc)
https://claude.ai/artifact/FMr8fXupZhN8fn9bF6E8vC, freigegeben 16.12. 15:43 UTC: Pakete S1 bis S9 und Entscheidungen E4
bis E7 nach Empfehlung, ohne Zwischenfragen. Am 24.12. 10:50 UTC: „Alles überwachen und Fertigstellen“.
Vorher/Nachher je Paket: https://claude.ai/artifact/MtLQdPxN6hjQNzvzAGVa3b

## Pakete

| Paket | PR | Inhalt |
|---|---|---|
| S1 | #941 (0.9.742) | Griffe für Lochfeld, Senk-Ø, Ausschnitt mit Tiefe, Durchbruch, V-Ausschnitt, Schrifthöhe (Rohr und Blech) |
| S2 | #946, #948, #950, #1016 | Enden: Gegenrohr/Sattel, zweiachsig, Ausklinkung; Y/K-Knoten (B07); Flachoval (B08); offene Profile mit Gegenrohr (GK09 121,8614 = Soll 121,8616) |
| S5 | #952, #973, #1015 | Abgleich 2D-Abwicklung gegen STEP (werkzeuge/schnittweg_2d_step.py), offene Profile, Schneidfolge in 2D für Blech und STEP-Teile |
| S3 | #1017 | Live-Prüfung beim Ziehen (Steg, Rand, Überlappung) mit Fangen am Mindestabstand, Alt = frei (E4) |
| S4 | #1018, #1019 | Maßkette ab Ende A/B/Teilmitte/Nachbar, Fangpunkte, Mehrfachauswahl (ausrichten, verteilen), Messen in der Abwicklung |
| S7 | #1020 | Rundreise Editor → STEP → Messung (0,01 mm); G04-Rest E08, T09, K05, S10, K06 behoben; Preise von 235 Prüfpositionen bitgleich |
| S6 | #1021 | Biegerohr im 3D aus den Eingaben gebogen (Hülle wie STEP 0,005 mm), Griffe am gebogenen Rohr |
| S8 | #1023 | Konturen in „Satz in 3D“ und in der Schweißbaugruppe direkt am Teil bearbeiten, Nachbarn mit nicht mehr passender Durchdringung rot |
| S6 Teil 2, S9 | dieser PR | Regel „Kontur in der Biegezone“ live beim Ziehen; Abnahmetest erweitert; dieser Bericht |

## Entscheidungen

| Nr. | Entscheidung | Umsetzung |
|---|---|---|
| E4 | Live-Prüfung warnt und fängt am Mindestabstand, Alt geht darunter | S3, auch die Biegezone (S6 Teil 2) |
| E5 | Biegerohr im 3D bearbeitbar | S6 |
| E6 | Im Satz und in der Baugruppe direkt bearbeiten, Konflikte rot | S8: nur das gewählte Teil ändert sich, Nachbarn nie nachgezogen |
| E7 | Neue Enden (Y/K, Oval, offen) rechnen ihre echte Schnittlänge | S2; Teile aus der STEP behalten den gemessenen Umriss, bestehende Angebote bitgleich |

## Stand nach Stufe 2

Gemessen wie im Plan (Prüfskript wählt in 7 Profilformen jede Kontur und jedes Ende und zählt die Griffe; die Tests
der Pakete prüfen dasselbe dauerhaft):

| Kontur oder Ende | vor Stufe 2 | nach Stufe 2 |
|---|---|---|
| Bohrung, Flowdrill, Langloch, Rechteck, Polygon, Sonderkontur | Griffe | Griffe, live geprüft, Maßkette, Mehrfachauswahl |
| Senkung | Senk-Ø fehlte | Ø d und D (S1) |
| Lochfeld | Ø, Reihen, Teilung quer fehlten | alle Maße (S1) |
| Ausschnitt mit Tiefe, Durchbruch, V-Ausschnitt | keine Maßgriffe | Maße, Tiefe, Gegenrohr-Ø, Winkel, β (S1) |
| Text-Gravur | Schrifthöhe fehlte | Schrifthöhe (S1) |
| Sattel/Gegenrohr, zweiachsig, Ausklinkung am Ende | keine Griffe | alle Maße (S2) |
| Y/K-Knoten, Flachoval, offene Profile mit Gegenrohr | nicht baubar | baubar, echte Schnittlänge (S2, E7) |
| Biegerohr im 3D | STEP-Körper ohne Griffe | gebogenes Modell mit Griffen (S6), Biegezone live (S6 Teil 2) |
| Blech-Editor | Senkung, Lochfeld, Gravur fehlten; keine Schneidfolge in 2D | Griffe (S1), Schneidfolge in 2D (S5) |
| Satz in 3D, Schweißbaugruppe | nur „Im Editor öffnen“ | Konturen bearbeiten am Teil, Konflikte rot (S8) |

Editor gegen STEP (Geometrie-Katalog, Spalte Ed, Grenze 0,1 mm): vor S7 lagen 7 Positionen darüber (E08 3,0, K06 2,08,
T09 2,0, P03 1,8, REF08 0,43, K05 0,19, S10 0,12 mm). Nach S7: E08 0,03, T09 0, K05 0,02, S10 0,02, K06 0,26 mm.

## Abnahme (`tests/test_abnahme_p6_1612.py`)

- A1 bis A4 wie in Stufe 1 (Rohr-, Blech-Editor, Biegerohr ohne Mittellinie, Satz/Baugruppe öffnen den Editor).
- A5 Biegerohr: eine Kontur im Bogen wird beim Ziehen gemeldet („Kontur in der Biegezone (Biegung 1)“) und aus der
  Zone gefangen; auf der Geraden kommt keine Meldung.
- A6 Werkzeuge je Editor: Live-Prüfung, Maßkette, Mehrfachauswahl und Schneidfolge in der Abwicklung von Rohr- und
  Blech-Editor, Live-Prüfung auch im 3D, Biegerohr-3D, „Konturen bearbeiten“ in Satz in 3D und Schweißbaugruppe.
- Die Einzelheiten prüfen die Tests der Pakete: test_konturgriffe_s1_1612, test_enden_s2_1612, test_yk_knoten_s2_1612,
  test_offen_gegen_s2d_2412, test_schnittweg_2d_step, test_folge_2d_s5c_2412, test_live_pruefung_s3_2412,
  test_bezug_s4_2412, test_mehrfach_s4b_2412, test_rundreise_s7_2412, test_biegerohr_3d_s6_2412,
  test_satz_direkt_s8_2412. Auf einem Stand mit allen PRs der Reihe zusammen liefen alle grün (24.12.).

## Rechnung

Keine Änderung an Schnittlängen oder Preisen bestehender Teile. S7 hat die Preise von 235 Prüfpositionen (177 STEP-
Dateien) gegen main verglichen: alle Felder bitgleich, nur Hinweise und die Editor-Abweichung wurden besser. Neue
Rechnung gibt es nur für Enden, die im Editor neu gebaut werden (E7). Im Satz/in der Baugruppe bearbeitete Teile rechnet
mit OK der Schneidweg-Rechner wie nach OK im Rohr-Editor.

## Offen (braucht Patrick bzw. später)

1. **P03 U-Profil mit Steg 4 mm und Flansch 8 mm**: das Modell kennt nur eine Wandstärke. Ein Umbau ändert die
   Schnittlänge (Preis) solcher Profile, deshalb nur mit Freigabe von Patrick. Abweichung Editor gegen STEP 1,8 mm.
2. **REF08 Längsfasen**: Fasen entlang des Rohrs erkennt die Messung nicht als eigene Art (0,43 mm). Sache der
   Erkennung (Geometrie-Thread), keine Editor-Frage.
3. **Kant-C (C-Profil mit Lippen) Biegeradien**: die Skizze zeichnet die Lippen ohne Biegeradien. Mit Radien ändert
   sich der Umfang, damit verschieben sich die Lagen s der Konturen gespeicherter Positionen. Erst nach Rückfrage.
4. Gravur ohne STEP-Umriss bleibt ein Kreuz ohne Maßgriff (Verschieben geht), Sonstige Kontur hat keine Lage (gewollt).
5. Satz/Baugruppe: Biegerohre, Knickrahmen und Teile mit Anbauteilen bearbeitet weiter der Editor (kein Rohr aus den
   Eingaben im Verbund-3D).
