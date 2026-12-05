# C-2026-004 Phase 0: Bestandsprüfung Packplan und Frachtberechnung

**Auftrag:** C-2026-004 „Packplan und Frachtberechnung: Integration, Variantenvergleich und Praxisabnahme“
**Phase:** 0 (Bestandsprüfung). Es gibt nur Doku und Nachstellung, keinen Programmcode.
**Entwickler:** Claude · **Stand:** 05.12.2026
**Geprüfter Stand:** `main` 1f88e0f0d60ad99c3ee62478d4d530441b20fa8a, Version 0.9.651, mit dem Gitterbox-Fix aus
PR #821 (Version 0.9.652).
**Nachstellung:** [`C-2026-004_phase0_nachstellung.py`](C-2026-004_phase0_nachstellung.py). Sie arbeitet nur mit
synthetischen Daten (Beispielangebot der Tests), enthält keine Kundendaten und ändert keine Programmdatei.
**Grundlagen:** A-2026-003 (Ist-Analyse), K-2026-003 (Packplan-Konzept), T-2026-003 (Testplan), PR #785 (Packplan und
Packeditor, 0.9.627).

---

## 1. Kurzfassung

Der Packplan aus A-2026-003 ist da, er ist sicher in der Mengenbilanz und wird von Fracht, Palettenschein und
Packmitteln gemeinsam genutzt, **sobald er wirksam ist**. Die Lücken liegen an zwei anderen Stellen:

1. **Was passiert, wenn kein oder kein wirksamer Plan da ist.** Hier gehen die Wege auseinander:
   - Der Palettenschein packt auf den Betriebsstandard, die Fracht auf die günstigste Ladung (R2).
   - Die automatische Neuberechnung wirft gewählte Zusatzleistungen weg (R3).
   - Das Nachführen ändert den Betrag, lässt aber den alten Text stehen (R6).
2. **Was der Benutzer sieht.** Gründe werden oft nicht gezeigt:
   - Ein veralteter, beschädigter oder bei einer anderen Staffelmenge nicht genutzter Plan fällt still auf die
     Automatik zurück (R4, R6, R9).
   - Eine Gewichtsänderung wird erkannt, aber nicht angezeigt (R5).
   - Einen Vertrauensstatus für den Frachtbetrag gibt es nicht.

**Nebenbei behoben:** Patricks Meldung vom 04.12. „Gitterboxen bei mehreren Sätzen, obwohl die Teile nicht
hineinpassen“ steckt in PR #821. Teile ohne Querschnittsmaße wurden ohne Länge auf einen Ladungsträger gelegt.

**Empfehlung:** P1 (ein gemeinsamer Frachtweg) und P2 (Vertrauensstatus) bauen. P3 und P4 brauchen erst echte Daten von
Patrick. P5 (Tempo) ist nötig, weil eine Editor-Aktion bei vielen Positionen das Ziel von 50 ms deutlich verfehlt
(Abschnitt 6).

---

## 2. Datenfluss

```mermaid
flowchart TD
    POS[Positionen + Werte<br/>Gewicht, Profil, Länge] --> PK[paletten.packen<br/>Packvorschlag]
    LHT[Ladungsträger-Stamm] --> PK
    PK -->|Vorschlag übernehmen| PP[(fracht_sendung.packplan<br/>JSON im Angebot)]
    ED[Packeditor<br/>packplan.ausfuehren] --> PP
    PP --> W{packplan.wirksam?<br/>Mengen gleich, keine Fehler/<br/>Konflikte/offenen Teile}
    W -->|ja| PLAN[Ladung aus dem Plan]
    W -->|nein, Grund| AUTO[Automatik]
    AUTO --> VAR[_varianten:<br/>alle Standards durchrechnen,<br/>günstigste gewinnt]
    VAR --> GUEN[günstigste Ladung]
    PLAN --> FR[fracht.rechnen<br/>aktuelle Tarife]
    GUEN --> FR
    FR --> SN[(fracht_sendung:<br/>gesamt, Text, snapshot,<br/>leistungen)]
    SN --> NF[db.fracht_auto_nachfuehren<br/>fracht.nachrechnen mit Tarifkopie]
    SN --> ST[Staffeln:<br/>sendung_der_menge / stufe_details]
    PP --> ST
    PP --> PS[Palettenschein]
    PS -.ohne wirksamen Plan.-> STD[paletten.packen<br/>auf dem Standard]
    PP --> PM[Packmittel-Zeilen]
    SN --> KOP[db.angebot_kopieren<br/>kopiert fracht_sendung]
```

Die gestrichelte Linie ist der Weg, der von der Fracht abweicht (R2).

## 3. Programmwege und ihre tatsächlichen Datenquellen

| Weg | Einstieg | Ladung kommt aus | Tarif | Zusatzleistungen | Grund bei Rückfall sichtbar? |
|---|---|---|---|---|---|
| Fracht berechnen … (Dialog) | `fracht_seite.FrachtDialog` | wirksamer Plan, sonst `_varianten` (günstigste) | `fracht.rechnen` (aktuell) | wie im Dialog gewählt | ja (Packliste zeigt Grund) |
| Automatische Fracht (Haken) | `angebot_fenster._fracht_auto_rechnen` → `fracht_angebot.auto_rechnen` | wirksamer Plan, sonst günstigste | `fracht.rechnen` | **immer `{}`** (R3) | im Dialog ja, im Angebot nein |
| Nachführen nach Änderung | `datenbank.fracht_auto_nachfuehren` | wie Staffel (`fracht_angebot.stufe`) | `fracht.nachrechnen` (Tarifkopie) | aus der Kopie | **nein**, und der Text bleibt alt (R6) |
| Staffelspalte Fracht | `staffeln` → `fracht_angebot.stufe_details` / `sendung_der_menge` | Plan nur bei gleicher Menge, sonst Automatik bzw. altes Rezept (R10) | `fracht.nachrechnen` | aus der Kopie | **nein** (R4) |
| Palettenschein | `palettenschein.zusammenstellen` | wirksamer Plan, sonst `paletten.packen` auf **dem Standard** | – | – | – |
| Packmittel | `fracht_angebot.packmittel` | Plan bzw. Packliste | – | – | – |
| Angebot kopieren | `datenbank.angebot_kopieren` | Plan wird kopiert, Positions-IDs sind neu, Plan also veraltet (R7) | – | kopiert | ja (Grund „veraltet“) |

## 4. Abgleich mit T-2026-003

| Nr. | Stand | Beleg / Lücke |
|---|---|---|
| A1 Regression ohne Plan | **erfüllt** | `test_packkern`, `test_pack_rechner`, `test_fracht*`, `test_palettenschein` grün; Merker-Vergleich in `test_packkern` |
| A1 altes Rezept `palette_hand` | **teilweise** | wird im Angebot weiter angewendet; in der Staffel ohne Vergleich (R10), kein eigener Test |
| A2.1–A2.6 | **erfüllt** | `test_packplan` |
| A2.7 Ausnahme mitten in Aktion | **erfüllt durch Bauart, ohne Test** | `ausfuehren` arbeitet auf einer Kopie; ein Test mit eingeschleuster Ausnahme fehlt |
| A2.8 Zufallsfolgen ≥ 1.000 | **nicht erfüllt** | 60 Fälle × 8 Schritte (≈ 480 Aktionen), gefordert sind ≥ 1.000 Folgen |
| A3.1 Speichern/Laden | **erfüllt** | `test_packplan`, `test_packplan_editor` |
| A3.2 nach Neustart | **teilweise** | über die DB im Editor-Test, nicht mit neuer Verbindung |
| A3.3 Versandart wechseln | **offen** | kein Test |
| A3.4 Stückzahl geändert | **teilweise** | Plan veraltet mit Grund, ja; Status „Unvollständig“ gibt es noch nicht (P2) |
| A3.5 Gewicht geändert | **teilweise** | mit Konflikt: veraltet (Test); ohne Konflikt: bleibt wirksam, Änderung unsichtbar (R5) |
| A3.6 Staffelmenge | **erfüllt** | Plan bleibt unverändert (R4), Grund im Text fehlt |
| A4.1 Rechner = Automatik | **erfüllt** bei gleichen Leistungen | R1 |
| A4.2 / A4.3 Variantenwahl | **teilweise** | beide Wege gleich, aber die günstigste statt des Standards (D-3 offen, R1b) |
| A4.4 Plan → Fracht, Palettenschein, Packmittel | **erfüllt mit Plan**, **verletzt ohne Plan** | R4, R11 / R2 |
| A4.5 2D/3D = Packliste | **erfüllt** | `test_packplan_editor` |
| A5.1 6-m-Rohre (D-1) | **erfüllt** | `test_packplan` |
| A5.2 verschiedene Höhen | **offen** | keine Warnung „Auflage“ |
| A5.3 / A5.7 Maße fehlen | **teilweise** | Hinweis „nur nach Gewicht“, seit #821 mit Länge; Status „Unvollständig“ fehlt (P2) |
| A5.4 länger als Langgut | **erfüllt** | Sonderladung sichtbar |
| A5.5 nie Rohr in Rohr | **erfüllt** | `test_packkern` |
| A5.6 Stahl/Edelstahl | **erfüllt** | abgelehnt ohne Sonderladung (`test_packplan`) |
| Abnahme 1: < 50 ms je Aktion | **nicht erfüllt** bei vielen Positionen | Abschnitt 6 |
| Teil B / Teil C | **offen** | braucht 10 Packfälle und 20 Frachtrechnungen von Patrick |

## 5. Befunde aus der Nachstellung

Die Nachstellung lief am 05.12.2026 auf 0.9.651 mit dem Fix aus #821 und meldet 23 Befunde. Jeder ist mit einem
`assert` festgehalten, damit ein späterer Fix die Änderung sichtbar macht.

### Bestätigte Fehler

| Nr. | Befund | Folge | Paket |
|---|---|---|---|
| R2 | Ohne Plan packt der Palettenschein auf den Standard (z. B. Industriepalette), die Fracht auf die günstigste Ladung (z. B. Europalette) | Palettenschein und Fracht passen nicht zusammen | P1 |
| R3 | Die automatische Neuberechnung setzt die Zusatzleistungen auf `{}` (180 € → 155 €) | Avis, Hebebühne usw. fallen still weg | P1 |
| R6 | Nach einer Stückzahländerung zeigt das Feld den neuen Betrag (155 €), der gespeicherte Text nennt noch 195,50 € und 2 × EUR; der Grund „Plan veraltet“ wird nicht gespeichert | Angebotsakte und Feld widersprechen sich | P1 |
| R1b | Beide Wege nehmen die günstigste Ladung, auch wenn der Betrieb einen Standard eingestellt hat | Entscheidung D-3 ist nicht umgesetzt | P1 (D-3) |
| G1 | Gitterbox für Teile ohne Querschnittsmaße, obwohl sie zu lang sind | **in PR #821 behoben** | – |

### Risiken (keine falschen Beträge, aber nicht sichtbar)

| Nr. | Befund | Paket |
|---|---|---|
| R4 | Bei einer anderen Staffelmenge rechnet die Staffel automatisch (richtig), der Text sagt aber nicht warum | P2 |
| R5 | Gewicht +10 %: die Änderung wird erkannt, der Plan bleibt wirksam, angezeigt wird nichts | P2 |
| R8 | Ein Plan auf einem inzwischen deaktivierten Ladungsträger bleibt wirksam | P2 (Hinweis) |
| R9 | Ein beschädigter Plan fällt ohne Grund auf die Automatik zurück | P2 |
| R10 | Ein altes Rezept `palette_hand` wird in der Staffel weiter angewendet, ohne Vergleich | P1 (Altbestand) |
| R7 | In einer Kopie ist der Plan veraltet, weil die Positionen neue IDs bekommen | P1 (IDs umschlüsseln) |

### Geprüft und in Ordnung

| Nr. | Befund |
|---|---|
| R1 | Mit gleichen Eingaben rechnen Dialog und Automatik denselben Betrag (155 €) mit derselben Ladung |
| R4 | Ein bestätigter Plan ergibt im Palettenschein und in der Fracht dieselben Packstücke; die Staffel mit gleicher Menge nutzt ihn (195,50 €); der Plan selbst bleibt unverändert |
| R11 | Packmittel kommen aus dem Plan (30 €, 1 Zeile) |
| R12 | Dialog und Automatik rechnen mit den aktuellen Tarifen, Staffel und Nachführen mit der Tarifkopie. Das ist gewollt: eine Tarifänderung soll alte Angebote nicht verändern |

## 6. Tempo des Packeditors

Gemessen am 05.12.2026 im Container: 20 Aktionen „1 Stück auf ein neues Packstück“, jeweils 1.000 Teile.

| Positionen × Stück | Vorschlag | Aktion Median | Aktion max |
|---|---|---|---|
| 10 × 100 | 35 ms | 26 ms | 46 ms |
| 40 × 25 | 77 ms | 64 ms | 82 ms |
| 200 × 5 | 503 ms | 186 ms | 426 ms |

Ursache: Jede Aktion kopiert den ganzen Plan, prüft alle Packstücke und rechnet die Konflikte der geänderten
Packstücke neu, und diese Arbeit wächst mit der Zahl der Positionen. Das Ziel von < 50 ms je Aktion (Abnahme 1) wird
erst bei wenigen Positionen erreicht. Daraus folgt P5.

## 7. Empfehlung: Welche Pakete noch nötig sind

| Paket | Nötig? | Inhalt | Braucht Patrick |
|---|---|---|---|
| **P1 Gemeinsamer Frachtweg** | **ja, zuerst** | Eine Funktion wählt die Ladung für Dialog, Automatik, Nachführen, Staffel und Palettenschein. D-3: der Betriebsstandard gewinnt, die günstigere Variante erscheint nur als Hinweis mit Ersparnis. Gewählte Zusatzleistungen bleiben bei jeder Neuberechnung erhalten. Beim Nachführen werden Text und Grund mit dem Betrag zusammen gespeichert. Bei der Kopie werden die Positions-IDs im Plan umgeschlüsselt. Altes Rezept: einmal in einen Plan umwandeln und dann wie ein Plan behandeln. | Freigabe D-3 (Standard vor günstigster) |
| **P2 Vertrauensstatus** | **ja** | Jeder Frachtbetrag bekommt einen Status (Vertragspreis, Berechnet, Richtwert, Unvollständig, Manuell bestätigt) mit Grund, im Angebot, in der Staffel und in der Akte. Unvollständig heißt: Maße oder Gewicht fehlen, Plan veraltet, beschädigt oder offen. Plus Hinweis bei deaktiviertem Ladungsträger und bei Gewichtsänderung. Kein Schema-Sprung, alles in `fracht_sendung`. | Freigabe der fünf Bezeichnungen |
| P3 Praxisdaten | ja, aber Daten zuerst | Teil B (10 Packfälle) und Teil C (20 Frachtrechnungen) auswerten, Abweichung je Ursache. Dazu eine Erfassungsvorlage im Repo. | 10 Packfälle mit Foto, 20 Rechnungen (anonymisiert) |
| P4 Packregeln | **erst nach P3** | Regeln nur ändern, wenn reale Fälle es belegen (z. B. Auflage bei verschiedenen Höhen, A5.2) | Freigabe je Regel |
| **P5 Tempo** | **ja** | Prüfung und Konflikte nur für die betroffenen Packstücke rechnen, keine Vollkopie je Aktion; Ziel < 50 ms bei 200 × 5. Bitgleiche Ergebnisse. | – |
| Testmatrix | ja, mit P1 | A2.8 auf ≥ 1.000 Zufallsfolgen (fester Seed), dazu A2.7, A3.2, A3.3 und je ein Test für R2, R3, R6, R7, R10 | – |

**Vorgeschlagene Reihenfolge:** P1 und die Testmatrix, danach P2, dann P5. P3 und P4 kommen, sobald die Daten da sind.
P1 und P2 werden je ein eigener PR mit Version main+1, Anleitung und Vorher-Nachher-Bildern für sichtbare Änderungen.

**Abhängigkeit:** C-2026-005 „Staffeln als vollständige Einzelangebote“ (PR #820) will den einen Frachtweg aus P1
nutzen. Den Einstieg (`stufe_details`, `sendung_der_menge`) stimme ich vor jeder Änderung mit diesem Thread ab.

**Ausdrücklich nicht geplant:** ein Neubau des Packeditors, Änderungen an Tarifen, Vorgaben oder Packregeln ohne
Freigabe, Änderungen am Datenbankschema, Änderungen am Rechenkern und an der STEP-Geometrie.
