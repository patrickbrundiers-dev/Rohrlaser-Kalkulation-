# TESTPLAN T-2026-003: Packplan, Packeditor und Fracht-Realitätstest

| Feld | Inhalt |
|---|---|
| Grundlage | [A-2026-003](../ANALYSEN/A-2026-003_frachtkosten_ist_analyse.md), [K-2026-003](../KONZEPTE/K-2026-003_frachtkosten_zielarchitektur.md) |
| Stand | Entwurf 03.12.2026, Code `main` `43670a2` (0.9.618) |
| Grundsatz | Bestehende Tests bleiben unverändert; neue Tests in `tests/alle.py` eintragen. Ohne echte Daten gilt nichts als realitätsgeprüft. |

## Teil A – Automatische Tests (ohne Betriebsdaten)

### A1 Regression „ohne Packplan bitgleich“
- Alle vorhandenen Tests (`test_packkern`, `test_pack_rechner`, `test_fracht*`, `test_palettenschein`) unverändert grün.
- Gespeicherte Angebote ohne `packplan` liefern dieselbe Packliste und dieselbe Fracht wie 0.9.618 (Vergleich über
  `pickle` wie bei `paletten.packen`-Merker).
- Alte Angebote mit `palette_hand` (Rezept) ergeben beim ersten Öffnen dieselbe Packung wie heute.

### A2 Invarianten (P-04), je Aktion und als Zufallstest (≥ 1.000 Fälle, fester Seed)
| Nr. | Fall | Erwartung |
|---|---|---|
| A2.1 | Position 100 Stück auf 3 Packstücke verteilen | 34/33/33, Bilanz 100, offen 0 |
| A2.2 | Zwei Packstücke zusammenführen, passt | ein Packstück, Gewicht = Summe, neue Außenmaße |
| A2.3 | Zusammenführen, Höhe/Gewicht zu groß | abgelehnt mit Grund, Plan unverändert (Vergleich vorher/nachher) |
| A2.4 | Ein Teil aus Bündel lösen, separat packen | Bündel −1, neues Packstück +1, Bilanz gleich |
| A2.5 | Mehrere Positionen zusammenpacken, wieder trennen | Ausgangszustand bitgleich (Rückgängig) |
| A2.6 | Ungültige Verschiebung (Gewicht, Höhe, Breite, Überstand, Werkstoff) | abgelehnt, Zustand unverändert, Grund im Klartext |
| A2.7 | Fehler mitten in einer Aktion (Ausnahme eingeschleust) | Plan unverändert, keine verlorenen/doppelten Teile |
| A2.8 | Zufallsfolgen aus allen Aktionen | nach jedem Schritt Σ gepackt + offen = Soll je Position |

### A3 Speichern und Wiederherstellen
| Nr. | Fall | Erwartung |
|---|---|---|
| A3.1 | Plan bearbeiten, speichern, Dialog schließen, neu öffnen | identischer Plan (JSON gleich), Status „bearbeitet“ |
| A3.2 | Wie A3.1 nach Programmneustart (neue DB-Verbindung) | identisch |
| A3.3 | Versandart wechseln (Palette ↔ Paket) | bestätigter Plan bleibt; Paket unzulässig → Hinweis, kein Verlust |
| A3.4 | Stückzahl einer Position ändern | Status „veraltet“, Konfliktliste, offene Menge sichtbar, Fracht-Status „Unvollständig“ |
| A3.5 | Neuberechnung bei bestätigtem Plan | Rückfrage; ohne Zustimmung keine Änderung |
| A3.6 | Staffelmenge rechnen | Staffel nutzt Vorschlag, Plan des Angebots unverändert |

### A4 Gleichheit der Wege (Auftrag 8, Abnahme)
| Nr. | Fall | Erwartung |
|---|---|---|
| A4.1 | Gleiche Ware/Sendung in Rechner und Automatik | gleicher Betrag, gleiche Ladung, gleicher Tarif |
| A4.2 | Zwei Tarife, Langgut nur beim zweiten Dienstleister günstig | beide Wege wählen dieselbe Variante (H6) |
| A4.3 | Alternative Versandart gewinnt | Betrag, Ladung und Tarifkopie gehören zusammen |
| A4.4 | Plan bearbeitet → Fracht, Palettenschein, Packmittel | alle drei zeigen dieselben Packstücke (K3) |
| A4.5 | 2D/3D und Packliste | gleiche Teile je Packstück (Zählung aus `teile`) |

### A5 Regeln und Grenzfälle
| Nr. | Fall | Erwartung |
|---|---|---|
| A5.1 | 6.000-mm-Rohre, Langgut vorhanden (K1) | nach D-1: Langgut oder Hinweis „Überlänge“ |
| A5.2 | Teile verschiedener Höhe in einer Lage (H7) | Warnung „Auflage“ bzw. getrennte Lagen |
| A5.3 | Maße fehlen / Gewicht fehlt | Status „Unvollständig“, kein belastbarer Preis |
| A5.4 | Teil länger als Langgut | Sonderladung, sichtbar, nie verloren |
| A5.5 | Nie Rohr in Rohr; U in U, Winkel ineinander | wie `test_packkern` |
| A5.6 | Stahl und Edelstahl | nie gemeinsam ohne bewusste Freigabe (D-4) |
| A5.7 | Schweißbaugruppe ohne Abmessungen | „nur nach Gewicht“ + Status „Unvollständig“ |

## Teil B – Reale Packfälle (P-06, mindestens 10)

Je Fall erfassen: Angebotsnummer (intern), Positionen (Profil, Länge, Stück), **tatsächliche** Packstücke (Typ,
Außenmaß, Gewicht, Inhalt je Position, Bündel, Sicherung), Foto. Vergleich:

| Kennzahl | Formel | Bewertung |
|---|---|---|
| Δ Anzahl Packstücke | Programm − real | 0 erwartet |
| Δ Gewicht je Packstück | (Programm − real) / real | Toleranz nach Sichtung festlegen |
| Δ Außenmaß | je Achse mm | Länge entscheidet Langgut/Überlänge |
| Mischung | gleiche Positionen je Packstück? | ja/nein + Grund |
| Korrekturaufwand | Anzahl Editor-Aktionen bis real | Ziel: ≤ 5 je Sendung |

Abdeckung: kurze Rohre auf Europalette, 6-m-Langgut, schwere Palette, mehrere Paletten, gemischte Profile,
Schweißbaugruppe, Kleinteile im Karton, Überlänge.

## Teil C – Reale Frachtrechnungen (mindestens 20)

Je Fall: Versandart, Absender-/Ziel-PLZ (2 Ziffern genügen), Netto/Brutto, Packstücke, Dienstleister, Tarif,
Grundpreis, Zuschläge einzeln, Rechnungsbetrag, Programmvorschlag mit Rechenweg (Snapshot).

| Kennzahl | Formel |
|---|---|
| Abweichung € | Programm − Rechnung |
| Abweichung % | (Programm − Rechnung) / Rechnung |
| Ursache | genau eine Prüfschicht aus A-2026-003 Abschnitt 6 (Versandart, Ziel, Zone, Ware, Packung, Tarif, Staffel, Zuschlag, Umlage) |
| Mit Packplan „wie real“ | Abweichung nach Korrektur der Packung im Editor → trennt Pack- von Tariffehlern |

Toleranz: **erst nach Sichtung** der Rechnungen gemeinsam mit Patrick festlegen (nicht vorab erfinden).

## Abnahmekriterien

1. A1–A5 automatisch grün in `tests/alle.py`, Laufzeit Packplan-Prüfung < 50 ms je Aktion bei 1.000 Teilen.
2. Keine Mengenabweichung in A2.8 (Zufallstest).
3. Rechner und Automatik gleich (A4.1–A4.3).
4. Teil B: Programm erreicht nach Editor-Korrektur die reale Packung in allen Fällen; Liste der Fälle, in denen schon der
   Vorschlag stimmt.
5. Teil C: Abweichungen je Ursache dokumentiert, Toleranz von Patrick bestätigt.
6. Alte Angebote und Tarif-Snapshots reproduzierbar (A1).
