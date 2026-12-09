# Entwicklungsauftrag C-2026-007: Alternativpositionen im Angebot

| Feld | Inhalt |
|---|---|
| Auftragsnummer | C-2026-007 |
| GitHub-Issue | – |
| Analyse | Phase 0 in [K-2026-007_alternativpositionen.md](../../KI_BERICHTE/KONZEPTE/K-2026-007_alternativpositionen.md) |
| Erstellt von / am | Patrick (Entwicklungsauftrag im Projekt-Thread) / 05.12.2026, übertragen von Claude |
| Verantwortlicher Entwickler | Claude |
| Risikostufe | hoch (Datenbankschema, Kalkulation, Angebotssumme, PDF) |
| Freigabestatus | freigegeben von Patrick am 05.12.2026 („Alle Empfehlungen freigeben“: E1a–E10a, Pakete P1–P6) |

## 1. Ziel

Zu einer Angebotsposition beliebig viele Alternativen (10A, 10B …) anlegen, jede mit eigener, vollständiger
Kalkulation durch den vorhandenen Rechenkern, im Angebot vergleichen, im PDF sauber als Alternative ausweisen (nie in
der Angebotssumme) und nach Kundenentscheidung kaufmännisch nachvollziehbar übernehmen.

## 2. Ausgangssituation

Es gibt keine Alternativpositionen. Vorhanden und wiederverwendbar: Position duplizieren (`position_kopie.py`),
Wandstärke ändern (`wand_aendern`, `wand_dialog.py`), Werkstoff/Oberfläche für markierte setzen, Fassungen
(`angebot_fassung`), Varianten A–E des ganzen Angebots (`angebot_varianten.py`, nur Kalkulationswerte),
Mengenläufe der Staffeln (`staffeln.stufe_lauf`). Bestandsaufnahme mit Fundstellen: Konzept Abschnitt 2.

## 3. Fehlerursache

Entfällt (neue Funktion).

## 4. Gewünschtes Verhalten

Vollständig im Auftragstext von Patrick (05.12.2026, Abschnitte 1–12 und Erweiterungsidee „Was-wäre-wenn“).
Kurzfassung: Alternative erstellen/bearbeiten/duplizieren/löschen/vergleichen/als Hauptposition übernehmen/in
eigenständige Position umwandeln; Zustände Hauptposition, Alternative, ausgewählt, abgelehnt, inaktiv; PDF-Darstellung
A (unter der Hauptposition) oder B (eigene Positionen); Angebotssumme nur aus Hauptpositionen; versendete Fassungen
bleiben unverändert.

## 5. Technische Lösung

Siehe Konzept Abschnitte 3–6 (Datenmodell, Rechenweg „Austauschlauf“, Oberfläche, PDF, Kaufmännisches,
Pakete P1–P6).

## 6. Betroffene Dateien und Module

Neu: `alternativen.py` (ohne Qt), `alternativen_dialog.py`, Tests `tests/test_alternativen*.py`.
Geändert: `angebot.py` (Felder, `aktiv`), `datenbank.py` (Schema, `positionen(mit_alternativen=…)`), Leser mit
eigenem SQL auf `positionen` (Liste im Konzept 2.6), `angebot_fenster.py`, `positionsmenue.py`, `ausgabe.py`,
`pdf.py`, `akte_pdf.py`, `angebotsakte.py`, `fassung_vergleich.py`, `anleitung/erzeuge_anleitung.py`,
`neuerungen.py`.

## 7. Änderungsumfang

Enthalten: Pakete P1–P5 (P6 Was-wäre-wenn nach E9). Nicht enthalten ohne gesonderte Freigabe: Alternativen für
ganze Sätze und Schweißbaugruppen (E7, eigenes Paket), Staffeln je Alternative (E8), Alternativen in Rahmen-/Abruf-
angeboten.

## 8. Technische Einschränkungen

- GRUNDREGEL: Konturen 100 % wie STEP, Geometrie nie verschieben oder skalieren (E10).
- Keine zweite Kalkulationslogik: jede Alternative rechnet über `rechnen.optimieren` + `rechnen.kalkulation`.
- Versendete Fassungen bleiben unverändert (Übernahme bei „Verschickt“ nur über neue Fassung).
- Muster aus C-2026-005 (Herkunft, Prüfsumme/Kennung, Fassung bei Übernahme) wiederverwenden.
- Schema eindeutig hochzählen, Version main + 1 direkt vor dem Merge; neue `@schreibt`-Funktionen in
  `zugang_rechte.py`.

## 9. Testanforderungen

Die 20 Szenarien aus dem Auftrag, Zuordnung zu Paketen im Konzept Abschnitt 7, dazu Regression
`tests/test_regression_ergebnisse.py` bitgleich für Angebote ohne Alternativen.

## 10. Abnahmekriterien

- [ ] Alternativen direkt aus einer Hauptposition, beliebig viele je Position
- [ ] Eigene vollständige Kalkulation je Alternative, Werkstoff/Wandstärke unabhängig änderbar
- [ ] Hauptposition und Alternativen beeinflussen sich nicht (Test auf gemeinsame Änderungen)
- [ ] Preisvergleich mit Differenz in € und %
- [ ] PDF korrekt (Darstellung A/B), Alternativen nie in der Angebotssumme
- [ ] Übernahme nach Kundenentscheidung, versendete Fassung unverändert
- [ ] Bestehende Angebote unverändert (Regression bitgleich), alle Tests grün

## 11. Risiken

Konzept Abschnitt 8.

## 12. Rückfallstrategie

Jedes Paket ein eigener PR. Ohne Alternativen im Angebot rechnet alles bitgleich wie vorher; die neuen Spalten sind
leer. Rückweg: PR zurücknehmen; vorhandene Alternativen bleiben als inaktive Zeilen in der Datenbank (nie in Summe,
weil `aktiv()` sie ausschließt), ein Werkzeug wandelt sie bei Bedarf in normale Positionen um.

## 13. Dokumentationsanforderungen

Bedienungsanleitung (neuer Abschnitt „Alternativpositionen“), Neuerungen, Vorher-Nachher-Bilder je sichtbarem
Paket, Abschlussbericht.
