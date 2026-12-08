# C-2026-001 Paket 4: Lasttest Anfragenverwaltung (Bericht)

Stand 03.12.2026 (Abschlussprüfung C-2026-003). Werkzeug `werkzeuge/anfragen_last.py`, nachgebautes Outlook
`tests/outlook_nachbau.py`. Nur erfundene Mails, kein Netz, keine Rechnung.

## Messumgebung

- Container in der Cloud: Intel Xeon 2,30 GHz, 4 virtuelle Kerne, 15,7 GB RAM, Linux 6.18, Python 3.12.3,
  PostgreSQL 16.15 (lokal im Container), Overlay-Dateisystem, Datei-Cache nicht leerbar.
- **Kein echtes Outlook**: die Zeit, die Outlook/PowerShell für das Auflisten und Sichern der Mails braucht, ist nicht
  enthalten und im Container nicht messbar. Gemessen ist der Weg im Programm: Mail lesen, Doppel-/Antwortprüfung, Akte
  anlegen (Dateien kopieren, Prüfsummen, Anhänge auspacken, Verlauf).
- Kein Netzlaufwerk, kein Virenscanner. Werte sind Vergleichswerte, keine Zusage für die Firmen-PCs.
- „kalt“ = neue Ablage ohne Zwischenspeicher des Programms; „warm“ = dieselbe Ablage mit schon angelegten Akten.
- Perzentile: die Werte in diesem Bericht sind nach dem Rangverfahren ohne Zwischenrechnung gemessen (p50 von 50
  Werten = 26. Wert). Das Werkzeug rechnet seit dem Codex-Hinweis an #783 mit `leistung.perzentil` (lineare
  Zwischenrechnung wie die übrigen Leistungsberichte); der Unterschied ist höchstens ein Abstand zwischen zwei
  benachbarten Messwerten und ändert keine Bewertung.
- Speicher: höchster belegter Arbeitsspeicher des Messprozesses (VmHWM, alle Profile nacheinander, 10.000 Akten im
  Speicher und Anfragen-Seite geöffnet): **1,10 GB**.

## Korrektur am Outlook-Nachbau

Der Nachbau holte beim „Nachholen“ den ganzen Rückstau in einem Abruf, statt wie das PowerShell-Skript höchstens
`HOECHSTENS = 50` Mails je Abruf. Behoben in `tests/outlook_nachbau.py`; erst danach zeigen die Messungen den echten
Ablauf in vielen Abrufen. Frühere Rückstau-Zahlen mit dem alten Nachbau sind ungültig.

## Befunde

| Befund | Stufe | Ergebnis |
|---|---|---|
| P-1 Jeder Abruf las jede Akte neu (Kategorie-Abgleich) | mittel | behoben in Paket 4 (Test L2) |
| P-2 Doppelprüfung las je neuer Mail die Dateien **aller** Akten (`mail_zuordnung.dublette` → `Akte.internet_ids` → `dateien`); Laufzeit je Abruf wuchs mit der Zahl der Akten | hoch bei Rückstau | behoben: Message-IDs je Akte und Stand gemerkt (`anfragen_akten.Akte.internet_ids`), Test L3 (alt rot: 600 Dateilesungen bei 20 Prüfungen, neu 0) |
| P-3 Anfragen-Seite mit 10.000 **neuen** Akten: Laden 6,6 s, Suche 5,7 s, „Wichtig zuerst“ 5,3 s | mittel | nicht geändert; 10.000 gleichzeitig offene neue Anfragen sind kein Alltag (erledigte zeigt der Zeitraum-Filter nicht). Folgeauftrag möglich |
| P-4 Nummernvergabe liest das Jahresverzeichnis (`_neue_nummer`) | niedrig | bewusst so (Nummern über mehrere Plätze eindeutig); Anteil bei 10.000 Akten unter 1 s je Abruf |

Profil (1.000er Rückstau, Ordner, vor P-2): 45 von 57 s in `dublette` → `internet_ids` → `dateien` (499.500 Aufrufe).

## Wirkung von P-2 (2.000er Rückstau, je 40 Abrufe)

| Stand | Ablage | Gesamt s | Abruf p50 / p95 / p99 ms | letzter Abruf ms |
|---|---|---|---|---|
| vor Paket 4 (0.9.625) | ordner | 87,9 | 1796 / 4381 / 4640 | 4640 |
| vor Paket 4 (0.9.625) | datenbank | 107,5 | 2722 / 4647 / 4957 | 4957 |
| Paket 4 ohne P-2 | ordner | 77,6 | 1916 / 3490 / 3792 | 3486 |
| Paket 4 ohne P-2 | datenbank | 87,9 | 2046 / 3678 / 3859 | 3859 |
| Paket 4 mit P-2 | ordner | 15,0 | 357 / 550 / 698 | 490 |
| Paket 4 mit P-2 | datenbank | 19,8 | 496 / 646 / 659 | 489 |

10.000er Rückstau: ohne P-2 1.861 s (Ordner) / 1.689 s (Datenbank), letzter Abruf 17,4 s / 15,7 s; mit P-2 317 s /
281 s, letzter Abruf 3,6 s / 1,4 s. Alle 10.000 Mails in 200 Abrufen zu Akten, 0 Fehler.

## Endmessung (mit P-1 und P-2)

| Ablage | Profil | Lauf | Akten | MB | Gesamt s | Mails/min | je Mail p50 / p95 / p99 ms | Abruf p50 / p95 / p99 ms | erster / letzter Abruf ms | Fehler |
|---|---|---|---|---|---|---|---|---|---|---|
| ordner | standard | 1 kalt | 50/50 | 94.5 | 0.76 | 3934.6 | 14.3 / 15.7 / 27.7 | 757.7 / 757.7 / 757.7 | 757.7 / 757.7 | 0 |
| ordner | standard | 2 warm | 50/50 | 94.5 | 0.93 | 3209.9 | 16.4 / 22.1 / 35.3 | 926.9 / 926.9 / 926.9 | 926.9 / 926.9 | 0 |
| ordner | standard | 3 warm | 50/50 | 94.5 | 0.91 | 3288.4 | 16.7 / 18.2 / 28.9 | 904.7 / 904.7 / 904.7 | 904.7 / 904.7 | 0 |
| ordner | a | 1 kalt | 50/50 | 29.3 | 0.71 | 4204.3 | 13.2 / 14.0 / 17.7 | 707.9 / 707.9 / 707.9 | 707.9 / 707.9 | 0 |
| ordner | a | 2 warm | 50/50 | 29.3 | 0.64 | 4707.7 | 11.4 / 12.2 / 12.4 | 629.9 / 629.9 / 629.9 | 629.9 / 629.9 | 0 |
| ordner | a | 3 warm | 50/50 | 29.3 | 0.72 | 4194.1 | 12.6 / 13.8 / 34.5 | 705.6 / 705.6 / 705.6 | 705.6 / 705.6 | 0 |
| ordner | b | 1 kalt | 5/5 | 95.0 | 0.21 | 1404.9 | 42.3 / 43.8 / 43.8 | 211.4 / 211.4 / 211.4 | 211.4 / 211.4 | 0 |
| ordner | b | 2 warm | 5/5 | 95.0 | 0.21 | 1395.4 | 41.2 / 46.0 / 46.0 | 212.0 / 212.0 / 212.0 | 212.0 / 212.0 | 0 |
| ordner | b | 3 warm | 5/5 | 95.0 | 0.22 | 1372.8 | 42.8 / 44.6 / 44.6 | 215.1 / 215.1 / 215.1 | 215.1 / 215.1 | 0 |
| ordner | rueckstau | 1 kalt | 10000/10000 | 97.7 | 317.36 | 1890.6 | 11.9 / 21.0 / 29.2 | 1347.7 / 3661.3 / 4033.9 | 209.2 / 3635.1 | 0 |
| datenbank | standard | 1 kalt | 50/50 | 94.5 | 1.2 | 2497.0 | 21.5 / 26.0 / 33.3 | 1197.9 / 1197.9 / 1197.9 | 1197.9 / 1197.9 | 0 |
| datenbank | standard | 2 warm | 50/50 | 94.5 | 1.14 | 2630.8 | 19.4 / 25.5 / 27.3 | 1135.1 / 1135.1 / 1135.1 | 1135.1 / 1135.1 | 0 |
| datenbank | standard | 3 warm | 50/50 | 94.5 | 1.18 | 2550.2 | 20.2 / 23.7 / 31.5 | 1162.7 / 1162.7 / 1162.7 | 1162.7 / 1162.7 | 0 |
| datenbank | a | 1 kalt | 50/50 | 29.3 | 0.91 | 3303.3 | 14.0 / 19.3 / 25.8 | 903.0 / 903.0 / 903.0 | 903.0 / 903.0 | 0 |
| datenbank | a | 2 warm | 50/50 | 29.3 | 0.88 | 3421.4 | 12.5 / 20.0 / 21.1 | 868.0 / 868.0 / 868.0 | 868.0 / 868.0 | 0 |
| datenbank | a | 3 warm | 50/50 | 29.3 | 0.84 | 3574.7 | 13.0 / 17.0 / 18.3 | 825.3 / 825.3 / 825.3 | 825.3 / 825.3 | 0 |
| datenbank | b | 1 kalt | 5/5 | 95.0 | 0.28 | 1073.2 | 52.0 / 62.8 / 62.8 | 277.1 / 277.1 / 277.1 | 277.1 / 277.1 | 0 |
| datenbank | b | 2 warm | 5/5 | 95.0 | 0.24 | 1239.2 | 45.0 / 49.1 / 49.1 | 239.9 / 239.9 / 239.9 | 239.9 / 239.9 | 0 |
| datenbank | b | 3 warm | 5/5 | 95.0 | 0.24 | 1233.5 | 45.4 / 49.1 / 49.1 | 240.7 / 240.7 / 240.7 | 240.7 / 240.7 | 0 |
| datenbank | rueckstau | 1 kalt | 10000/10000 | 97.7 | 281.26 | 2133.3 | 6.5 / 9.8 / 13.6 | 1276.4 / 2557.6 / 3011.9 | 445.0 / 1375.9 | 0 |

## Anfragen-Seite mit 10.000 Akten (Qt offscreen, Ordnerbetrieb, alle Akten „neu“)

| Vorgang | p50 ms | p95 ms | p99 ms | max ms |
|---|---|---|---|---|
| laden kalt | 6601.0 | 6867.1 | 6867.1 | 6867.1 |
| laden warm | 4174.7 | 4715.8 | 4715.8 | 4715.8 |
| ordner neu | 2457.9 | 2650.6 | 2650.6 | 2650.6 |
| ordner alle | 194.3 | 222.1 | 222.1 | 222.1 |
| ordner meine | 13.8 | 20.3 | 20.3 | 20.3 |
| suche | 5687.5 | 6240.4 | 6240.4 | 6240.4 |
| schnellfilter dringend | 297.7 | 303.8 | 303.8 | 303.8 |
| wichtig zuerst | 5340.4 | 5345.4 | 5345.4 | 5345.4 |
| nächste aktion alle | 95.6 | 95.7 | 95.7 | 95.7 |

## Bewertung

- Profile standard, a, b: je Mail p95 unter 65 ms, Abruf von 50 Mails unter 1,3 s, kalt und warm gleich, 0 Fehler.
- Rückstau 10.000: vollständig in mehreren Abrufen verarbeitet, keine Mail verloren oder doppelt, rund 5 Minuten
  Programmzeit (ohne Outlook). Der Abruf läuft im Hintergrund, das Programm bleibt bedienbar.
- Offen: Echtmessung an einem Firmen-PC mit Outlook und Netzlaufwerk (Zeit von Outlook selbst, Virenscanner).

Aufruf der Messung:
`python werkzeuge/mit_pg.py -- python werkzeuge/anfragen_last.py --profile standard,a,b,rueckstau --ablagen ordner,datenbank --rueckstau 10000 --oberflaeche`
