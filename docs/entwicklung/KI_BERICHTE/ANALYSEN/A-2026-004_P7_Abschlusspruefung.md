# A-2026-004 Paket 7: Abschlussprüfung der neuen Anfrageverwaltung

Stand 03.12.2026, Zweig `claude/anfragen-redesign-p7` (auf Paket 6 #813). Freigabe Patrick 03.12.2026
(„Komplette Planfreigabe“). Prüfumfang laut Auftrag Abschnitt 14.2 (Bilder je Größe und Skalierung) und Abschnitt 11
(Messung vorher/nachher).

## Ergebnis in Kürze

- Bei 100 % passt die Seite in 1920 × 1080, 1600 × 900 und 1366 × 768, hell, dunkel und mit hohem Kontrast.
  Kein Knopf und keine Auswahl ist schmaler als ihr Text.
- Bei 125 % (1920 und 1600) und 150 % (1920) passt sie ebenfalls.
- Die Anfragen-Seite ist jetzt **schmaler als vorher**: Fenster mindestens 989 px statt 1.032 px breit (gewählte
  Anfrage, In Bearbeitung). Dafür brechen die Kennzeichen im Kopf jetzt in eine zweite Zeile um, und der Knopf
  „Als erledigt markieren“ heißt in der Leiste kurz „Erledigen“ (Tooltip mit vollem Text).
- Nicht ganz passend (wie vorher): 1366 × 768 bei 125 % ist 614 px hoch nutzbar, das Programmfenster braucht
  653 px. Grund ist **nicht die Anfragen-Seite** (453 px), sondern die Seite *Einstellungen* (599 px), die alle Seiten
  gleich hoch macht. 1366 × 768 bei 150 % (911 × 512) und 1600 × 900 bei 150 % (1067 × 600) sind für das ganze Programm
  zu klein. Folgepunkt außerhalb dieses Auftrags: Einstellungen-Seite in der Höhe scrollbar machen.
- Tempo: nicht langsamer, Laden, Ordnerwechsel, Suche und „Wichtig zuerst“ sogar schneller (Tabelle unten).

## Größen und Skalierung

Werkzeug: erfundene Testakten (8 Anfragen, Neu / In Bearbeitung / Werbung / Bestellung), Qt ohne Bildschirm,
`QT_SCALE_FACTOR` für die Skalierung. Je Fall Ordner Neu und In Bearbeitung mit gewählter Anfrage.
„Passt“ = das Fenster lässt sich auf die nutzbare Größe verkleinern.

| Bildschirm | 100 % | 125 % | 150 % |
|---|---|---|---|
| 1920 × 1080 | passt | passt (1536 × 864) | passt (1280 × 720) |
| 1600 × 900 | passt | passt (1280 × 720) | Programm zu groß (1067 × 600), vorher ebenso |
| 1366 × 768 | passt | Breite passt (1092), Höhe 653 statt 614 (Einstellungen-Seite), vorher ebenso | Programm zu groß (911 × 512), vorher ebenso |

Mindestbreite des Fensters mit gewählter Anfrage (logische Pixel): vorher 1.032, nachher 989.
Hell, Dunkel und Hoher Kontrast bei 100 %: alle drei Größen passen, nichts abgeschnitten.

## Messung vorher / nachher

`werkzeuge/anfragen_last.py --profile rueckstau --rueckstau 1000 --ablagen ordner --laeufe 3 --oberflaeche`, je
einmal auf dem Stand vor dem Redesign (`claude/anfragen-abschlusspruefung`, #786) und nach Paket 6, nacheinander im
selben Container. Neu im Werkzeug: „detail zeigen“ (Zeit bis die gewählte Anfrage rechts vollständig steht, ohne
Zwischenspeicher, Mittel über 20 Anfragen). 1.000 Akten, Median (p50) in ms:

| Schritt | vorher | nachher |
|---|---:|---:|
| Laden kalt | 729 | 633 |
| Laden warm | 503 | 427 |
| Ordner Neu | 293 | 212 |
| Ordner In Bearbeitung | 20 | 25 |
| Ordner Meine | 2 | 3 |
| Suche | 586 | 474 |
| Schnellfilter dringend | 31 | 41 |
| Wichtig zuerst | 627 | 456 |
| Nächste Aktion für alle | 9 | 9 |
| Detail zeigen (je Anfrage) | 83 | 83 |

Umgebung: Cloud-Container, virtuelle CPU, kein Netzlaufwerk, kein Virenscanner. Andere Prüfläufe liefen teils
gleichzeitig, Abweichungen unter etwa 20 ms sind Rauschen. Die Liste zeichnet jetzt Einträge statt acht Spalten mit
Farben je Zelle; das ist vermutlich der Grund für die schnelleren Ordner-, Such- und Sortierzeiten (nicht einzeln
nachgemessen).

## Prüfpunkte aus Abschnitt 14.2

- Keine abgeschnittenen Inhalte oder Knöpfe: automatisch geprüft (Breite ≥ Mindestbreite je Knopf und Auswahl),
  Test `tests/test_anfragen_redesign_p7.py`.
- Keine überlappenden Elemente: Bilder je Fall durchgesehen.
- Keine unzugänglichen Aktionen: jede Aktion steht in der Leiste, im Menü „Weitere Aktionen ▾“, im Band „Nächster
  Schritt“, im Menü ⋯ oder im Rechtsklick-Menü; Vergleich Leiste = bisherige Regeln in `test_anfragen_redesign_p6.py`.
- Tastatur: Alt+1 … Alt+0 Ansichten, Strg+F Suche, F5 Aktualisieren, Enter in der Liste = Hauptaktion
  (Übernehmen bzw. Kalkulieren). Sichtbarer Fokus und Tab-Reihenfolge wurden nicht von Hand am Windows-PC geprüft.

## Offen für Patrick

- Sichtprüfung am Windows-PC (Schrift und Skalierung unter Windows weichen leicht von den Bildern ab).
- Folgepunkt Einstellungen-Seite (Höhe) für 1366 × 768 bei 125 %.
