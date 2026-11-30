# STEP-Enden, Sonderkonturen und Wenden im Nesting (29.11.2026)

Auftrag Patrick 29.11.2026 „NexTube STEP-Import, Sonderkonturen und intelligente Rohrabwicklung“, freigegeben 19:57 UTC
„Freigeben wie empfohlen“:

- Ende A ist das aufwändigere Ende, Ende B der Abschnittsschnitt.
- Das Nesting darf Teile selbst wenden. Das ist neue Vorgabe, abschaltbar, und eine Ausnahme zur Regel vom 21.10.
- Die Drehung um die eigene Achse bleibt wie bisher.

Ergänzt am 29.11. 20:43 UTC: „Auch speziellere Konturen in die Test mit aufnehmen“.

Grundregeln gelten weiter: Konturen stimmen zu 100 % mit der STEP überein (Lage und Form), nichts wird verschoben.
Rohre mit Gravur bleiben Rohre.

## 1. Analyse vorher

- Ende A/B kam aus der Lage in der Datei (z = 0 oder z = L der gemessenen Achse). Dieselbe Datei in anderer Raumlage
  konnte Ende A und B tauschen.
  - Rotationstest mit 54 Prüf-STEPs in je 4 Lagen: nur 29 von 52 Lagen hatten das gleiche Ende A/B.
  - Rundrohr-Gehrung 45° wurde in 0 von 4 gedrehten Lagen als Gehrung erkannt.
- Es gab keine Prüfwerte je Ende. Unsichere Enden fielen nicht auf.
- Beim Nesting entschied nur die Position („Teil wenden“ legt ein Duplikat an). Der Optimierer selbst legte jedes Teil
  mit Ende A vorn. Ein komplexes Ende B (Sattel, 3D) wurde dadurch zum Abschnittsschnitt.
- Im Editor ließ sich Ende A/B nicht wählen. „STEP neu einlesen“ verlor Handwerte, wenn die Enden getauscht waren.

## 2. Lösung

### PR A und B (#729, 0.9.581)

- `step_geometrie.ende_a_wertung` bewertet beide Enden aus der Topologie (Flächen am Ende, Wandträger, Gehrung,
  Sattel, Ausklinkung). Das aufwändigere Ende wird Ende A, bei Gleichstand bleibt die Lage aus der Datei.
- Wandträger: Längsflächen eines Trägers zählen nur zusammen als Wand, wenn sie mehr als die Hälfte der Länge
  abdecken (`ENDE_WAND`). Das behebt Fehlalarme bei Stufe, I09 und RP04.
- `ende_pruefen`: Prüfwerte je Ende (sicher, wahrscheinlich, unsicher). Nur „unsicher“ kostet Vertrauen in der
  Bauteilanalyse.
  - Als Widerspruch gilt nur die gefährliche Richtung: Die Flächen am Ende sind aufwändiger als die gemessene Form.
    Misst die Messung mehr, zum Beispiel ein Anbauteil oder eine Stufe am Ende, schneidet sie trotzdem genau nach
    der STEP.
  - Ein unsicheres Ende hält das Teil nicht von der Übernahme zurück. Es gibt einen Hinweis und eine gelbe Ampel.
    Gefunden im CI: Sonst blieben D03 (2D-Gehrung) und vier Teile aus test_rohr_aufgeschnitten liegen.
- Rechenauftrag am Server: `--enden` ist eine erlaubte Angabe (datei, geometrie, umgekehrt).
- `neu_einlesen`: erkennt getauschte Enden und ordnet Handwerte über gespiegelte Konturen zu
  (x' = L − x − Ausdehnung, links ↔ rechts, w → 360° − w).
- 10 neue Prüf-STEPs mit spezielleren Enden in `tests/step_sonderkonturen` (Erzeuger `tests/erzeuge_spezialenden.py`):
  - Schlitz, Stufe, Sattel mit Gehrung 30°, V-Kerbe, Zapfen
  - Abzweig 45°, zweiachsig schräg mit Bohrung am Ende, Fischmaul mit Langloch, Halbkreis
  - ein Teil mit zwei komplexen Enden

### PR C (#733, 0.9.584)

- `optimierung`: Teile mit `wendbar` bekommen einen gewendeten Zwilling (`gewendet_teil`, zweimal gewendet = Original).
  - `_wenden_suchen` prüft vier Varianten (wie aus der STEP, komplexe Enden B nach vorn, ausgeglichene Paare, beides)
    und danach je Teil einzeln, ob Wenden besser ist (bis 40 Teile je Folge).
  - Bewertung je Stange nach Auftrag 7.3:
    1. zulässig
    2. kein komplexer Abschnittsschnitt (Gewicht `nesting_wenden_komplex`, Vorgabe 500 mm)
    3. wenig Umlegen (`nesting_wenden_strafe`, 1 mm je gewendetes Teil)
    4. Material
    5. bei Gleichstand die Lage aus der STEP
  - Ohne wendbare Teile läuft der alte Kern unverändert. Schlüssel und Merker bleiben dann gleich.
- `rechnen`: Schalter `nesting_wenden` (Einstellungen → Material → Verschachtelung, Vorgabe ja). Position „Wenden
  erlaubt: nein“ sperrt weiter. Schnittplan: „gewendet (Ende B vorn)“. Die Auswertung zählt gewendete Teile und nennt
  die Ersparnis.
- `wenden.aufteilen` (Knopf „Teil wenden“) vergleicht gegen das Nesting ohne Selbstwenden, damit das Duplikat
  weiter Sinn ergibt.
- Rohr-Editor: Auswahl „Ende A“ oben und Knopf „Ende A/B“ im Menüband „Ausgabe“, mit drei Möglichkeiten:
  - automatisch
  - Enden getauscht
  - wie in der STEP-Datei

  Der Wechsel misst neu und zeigt die Vorschau zum Übernehmen oder Ablehnen. Die Wahl steht in `technik["ende_a"]` und
  gilt bei jedem Neu-Einlesen, auch über „Art ändern“ aus Blech-, Baugruppen- und Satz-Editor.

## 3. Nachweise

| Prüfung | Vorher | Nachher |
|---|---|---|
| Rotationstest: Ende A/B gleich (13 Teile mit verschiedenen Enden, je 4 Lagen) | 29 / 52 | 52 / 52 |
| Rundrohr-Gehrung 45° in gedrehter Lage erkannt | 0 / 4 | 4 / 4 |
| Konturen an gleicher Stelle ab Ende A | nicht geprüft | 216 / 216 |
| Prüfwerte je Ende, 154 Prüf-STEPs (412 Enden) | – | 393 sicher, 19 wahrscheinlich, 0 unsicher |
| Nesting 16 × QR 40×40×3, 730 mm, Gehrung 45° | 3 Stangen | 2 Stangen, 8 gewendet |
| Regressionstest 20 Angebote | – | 7 geändert: gleiche Stangenzahl, weniger Laserzeit, etwas niedrigerer VK; mit `nesting_wenden = nein` bitgleich |

Tests (alle in `tests/alle.py`):

- `test_step_enden_lage.py`: Rotation und Sonderkonturen S01–S10
- `test_step_enden_pruefung.py`: Prüfwerte je Ende
- `test_neu_einlesen.py`: getauschte Enden
- `test_nesting_wenden.py`: W1–W7
- `test_step_enden_editor.py`: D1–D5
- `test_wenden_artube.py`: angepasst
- `test_regression_ergebnisse.py`: neu erzeugt nach Prüfung der 7 Änderungen

## 4. Laufzeit

- Rotationstest mit 216 gedrehten Dateien auf 4 Kernen: 52,2 s vorher, 47,8 s nachher.
- STEP-Messung je Teil: unverändert.
- Regressionstest mit 20 Angeboten: etwa 11 s mit und ohne Wenden (im Rauschen).
- Wenden wird nur gesucht, wenn eine Gruppe wendbare Teile hat.

## 5. Offen und Grenzen

- Mehr als 40 Teile je Stangenfolge: nur die vier Grundvarianten (wie aus der STEP, komplexe Enden B nach vorn,
  ausgeglichene Paare, beides zusammen), kein Einzelwechsel je Teil.
- Sichtseite, Satz und gleiche Enden: wird nie gewendet (wie bisher bei „Teil wenden“).

Vorher-Nachher: https://claude.ai/artifact/88q95EFdFHseWpshvdyW2k (Ende A/B) und
https://claude.ai/artifact/7uH8TxgHac3sWdS56go8N9 (Wenden im Nesting, Editor).
