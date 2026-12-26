# Kalkulationsarchitektur (M0)

## 1. Ziel

Eine lokale, deterministische Kalkulations-Engine mit stabiler Schnittstelle, die heute schon bitgleich rechnet und
dabei bleibt. Kein zweiter Rechenweg, keine Rechnung am Server.

## 2. Aufbau

```
Anwendung ──▶ KalkulationsEingabe (Positionen, Mengen/Staffeln, Kopf)
             + StammdatenStand (Prüfsumme + Werte: Material, Preise, Maschinen, Schneiddaten, Einstellungen)
                    │
                    ▼
     nextube.kalkulation  (heute: rechnen, optimierung, nesting, schneidfolge, dynamik, staffeln)
                    │
                    ▼
     KalkulationsErgebnis (Stangen, Zeiten je Zeitart, Kostenarten, Preise, Hinweise, Versionsstempel)
```

- **Eingabe und Ergebnis als Datenklassen** mit Versionsnummer; heute arbeitet die Kalkulation auf Positionsfeldern
  (dict-artig). Die Umstellung erfolgt per Adapter, bitgleich geprüft über R1–R8.
- **StammdatenStand**: die Engine bekommt die Stammdaten schon heute als Abbild übergeben (`tabellen`,
  `einstellungen` aus `Datenbank.tabellen()`); neu ist, dass das Abbild eine Prüfsumme trägt, die mit der Kalkulation
  gespeichert wird. Damit: Angebote reproduzierbar, offline rechenbar, Preisänderungen
  verändern festgeschriebene Angebote nachweislich nicht (Regel 9, Modul 06).
- **Versionsstempel** in jedem Ergebnis: Engine-Version, Programmversion, Prüfsumme StammdatenStand.

## 3. Versionierung von Material- und Maschinenparametern

| Heute | Ziel |
|---|---|
| Preisverlauf (`preis_verlauf`), Stammdaten-Stand (`stammdaten_stand`), Festschreiben (`preisbasis`/`freigabe`), Änderungsverlauf feldweise 365 Tage | jede Änderung an Preis/Maschine/Schneiddaten erzeugt einen neuen gültigen Stand (gültig ab, Benutzer, Grund); Kalkulation speichert die Stand-ID; alte Stände bleiben lesbar |

## 4. Änderungen an Kalkulationsregeln

Nachvollziehbar über: Änderungsprotokoll in `KALKULATION_FORMELN.md`, Solldatei-Neuschreibung nur mit Begründung im PR,
Engine-Version hochzählen, Vorher/Nachher an R2, Codex-Prüfbericht, Patricks Freigabe.

## 5. Leistung

Gemessen (Algorithmus-Audit): Kalkulation 0,8 s, Stangenoptimierung ≤ 6,8 s bei 500 Positionen (kalt), STEP-Messung
Median 1,8 s je Datei. Kein Engpass verlangt einen Umbau; Optimierungen nur bitgleich und nach Messung.
