# Proben zum Algorithmus-Audit 11.12.2026

Nur lesen und messen, ändern nichts am Programm. Bericht: [../ALGORITHMUS_AUDIT_2026.md](../ALGORITHMUS_AUDIT_2026.md).

| Skript | Abschnitt | Zweck |
|---|---|---|
| `probe_schnitt.py` | 7.1 | Schnittlängen Gehrung, Durchdringung, Endkontur gegen OpenCascade (Länge mit Toleranz 1e-9) |
| `kantenlaenge.py` | AA-01 | Kantenlängen aller Prüf-STEPs: Standardgenauigkeit gegen Toleranz 1e-9 |
| `fuzz_opt.py` | 7.4 | 400 zufällige Stangengruppen gegen Schranke und Überbelegung |
| `neu_teile.py` | 7.5 | erzeugt Polygonrohre, Kegelrohr, verschobenes Rundrohr (nur im Zielordner, nicht im Repository) |
