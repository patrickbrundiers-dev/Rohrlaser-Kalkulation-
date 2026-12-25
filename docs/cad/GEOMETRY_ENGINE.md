# Geometrie- und CAD-Engine: Zielbild (M0)

## 1. Entscheidung zur Technik

Der Auftrag nennt „Open CASCADE“ und „Geometrie in C++“. Ist-Zustand: OCCT 8.0.1 (C++) über die Python-Bindung OCP,
eigene Algorithmen in Python, rechenintensive Module per Cython als Maschinencode. Empfehlung:

- **OCCT bleibt** (Patrick 24.11.2026).
- **Keine Neuprogrammierung der Geometrie in C++.** Die rund 23.000 Zeilen STEP-Messung plus die Rechenmodule tragen
  Monate an Fachregeln (Gehrung, Sattel, Endkonturen, offene Profile, Normteile) und sind durch Katalog und
  Referenzen abgesichert. Eine Übersetzung würde genau diese Regeln riskieren (Grundregel 3/8). C++ nur dort, wo eine
  Messung einen Engpass belegt, der sich in Cython/OCCT nicht lösen lässt (bisher keiner, Algorithmus-Audit 1).
- Die Engine wird **gekapselt**, nicht ersetzt: eigener Prozess mit versionierter Schnittstelle.

## 2. Aufbau der Engine

| Schicht | Inhalt | Module heute |
|---|---|---|
| E1 Lesen | STEP/IGES lesen, Einheit, Heilen, Nähen, Lese-Cache | `step_geometrie` (Lesen), `step_heilung`, `step_lesecache` |
| E2 Fertigungsgeometrie | Achse, Querschnitt, Wand, Enden, Konturen, Sonderwege | `step_abwicklungskern`, `_profil_messen_kern`, `step_offenes_rohr`, `step_biegerohr` … |
| E3 Abgeleitete Daten | Abwicklung, Schneidweg, Bohrbild, Normteil-Zuordnung, Nähte | `step_abwicklung`, `step_kantenkatalog`, `step_normersatz`, `step_nahtkoerper` |
| E4 Darstellung | Netze, Vorschau, Export | `step_netz`, `step_vorschau3d`, `step_export` |
| Schnittstelle | Aufruf, Fortschritt, Ergebnis-JSON, Fehlercodes | `step_start`, `step_messen`, `step_ergebnis` |

Formel-Welt (ohne STEP) bleibt in der Rechenbibliothek: `schneidweg`, `endkontur`, `durchdringung`, `skizze`, `rohr3d`.

## 3. Anforderungen aus dem Auftrag und Antwort

| Anforderung | Antwort im Zielbild |
|---|---|
| Normteile nur bei ausreichender Sicherheit | Sicherheitsstufe je Erkennung bleibt; unsicher = „prüfen“, nie automatische Zuordnung |
| Toleranzen definiert | zentrale Toleranztabelle (M4), heute verstreut (siehe `CALCULATION_INVENTORY.md` 3) |
| große Baugruppen ohne unkontrollierten Speicher | Prozess je Datei, Speichergrenze je Prozess (Windows Job Object) und Teil-Netze statt Gesamtnetz in der Ansicht; Messung im Dauerlauf |
| Importfehler verständlich | Fehlercodes in der Schnittstelle, Text im Bericht, Supportpaket |
| CAD-Dateien unverändert | Messung liest nur; Archiv nach Prüfsumme |

## 4. Was der Server nie tut

Keine STEP-Messung, keine Abwicklung, keine Vorschauen, keine Kalkulation am Server (Regel #767, Zielbild Abschnitt 2).
Der Server speichert Originale und von Arbeitsplätzen erzeugte Ergebnisse.
