# Validierungsstrategie für Berechnungen (M0)

Ziel: Keine Berechnungslogik geht verloren, jede Ablösung ist belegt (Grundregeln 3, 4, 7 des Auftrags).

## 1. Regeln

1. **Golden Master vor jeder Änderung.** Referenzsätze R1–R8 (`REFERENCE_CASES.md`) laufen im Pflicht-Check `tests`;
   der Geometrie-Katalog hält jedes Sammel-Release an.
2. **Bitgleich oder begründet.** Technische Umbauten (Schichten trennen, Module verschieben, Engine kapseln) müssen
   bitgleiche Ergebnisse liefern. Fachliche Änderungen nur mit Vorher/Nachher, Begründung im PR und Patricks Freigabe;
   dann wird die Solldatei bewusst neu geschrieben (`--neu`) und der Grund in `KALKULATION_FORMELN.md` protokolliert.
3. **Parallelbetrieb Alt/Neu.** Wird ein Rechenteil ersetzt, laufen beide Wege eine Zeit nebeneinander
   („Schatten-Rechnung“): das Programm rechnet mit dem alten Weg, der neue rechnet mit und schreibt Abweichungen ins
   Protokoll. Umschalten erst nach null ungeklärten Abweichungen über den Referenzsatz und eine Praxisphase.
4. **Zwei Rechenwelten gegeneinander prüfen.** Für jeden Katalogfall Schnittlänge aus STEP-Kanten (Welt A) gegen Formel
   (Welt B); Abweichungen über Toleranz werden Befund, nicht stillschweigend akzeptiert.
5. **Toleranzen zentral.** Eine Tabelle (Name, Wert, Einheit, Begründung, Modul) ersetzt verstreute Konstanten; Tests
   lesen sie von dort.
6. **Versionsstempel.** Jede gespeicherte Kalkulation trägt Programmversion, Schema und Prüfsumme der benutzten
   Stammdaten (Material, Maschine, Schneiddaten, Einstellungen). Ein festgeschriebenes Angebot rechnet immer mit seinem
   Stand; ein Test beweist, dass eine Preisänderung es nicht verändert.
7. **Unabhängige Prüfung.** Codex prüft jede Änderung an Rechenkern, CAD und Migration mit Prüfbericht; KRITISCH/HOCH
   vor Meilensteinabnahme beheben.

## 2. Prüfebenen

| Ebene | Was | Wann |
|---|---|---|
| Einheit | reine Funktionen (Schneidweg, Optimierung, Kostenarten) | jeder PR |
| Referenz | R1–R5 | jeder PR (`tests`) |
| Katalog | R6 Geometrie-Katalog mit Rundreise | Sammel-Release (LANGSAM) |
| Schatten | Alt/Neu parallel mit Abweichungsprotokoll | während einer Ablösung |
| Praxis | RS-3 Praxisfälle am PC | vor Umschaltung, Patrick |
| Mehrplatz | RS-4 | M8 |

## 3. Abnahme einer Ablösung

Referenz grün, Schattenlauf ohne offene Abweichung, Codex-Prüfbericht ohne KRITISCH/HOCH, Praxisfälle bestätigt,
Rückweg (Schalter auf alten Weg) vorhanden, Bedienungsanleitung aktualisiert, Patricks Freigabe.
