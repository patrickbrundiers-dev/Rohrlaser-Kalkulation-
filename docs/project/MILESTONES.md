# Meilensteine „Desktop Next Generation“

Patrick gibt nur Meilensteine frei. Innerhalb eines freigegebenen Meilensteins arbeitet Claude selbstständig in kleinen
PRs (Merge nach AGENTS.md Abschnitt 6). Jeder Meilenstein endet mit Codex-Prüfbericht (KRITISCH/HOCH behoben) und
Abnahme durch Patrick.

| MS | Ziel | Arbeitspakete | Ergebnis / Abnahme |
|---|---|---|---|
| M0 | Bestandsanalyse, Architektur | dieses Dokumentpaket | Patrick entscheidet D1–D4, Codex-Prüfbericht |
| M1 | Fundament | M1.1 Paket `programm/nextube` + Regeln in AGENTS.md (E-15) · M1.2 Architekturtests (Schichtregeln, Sperrklinke Kern → Oberfläche auf 0) · M1.3 Schnittstellen IF-1…IF-9 beschrieben und versioniert · M1.4 Golden Master R1–R8 mit Versionsstempel · M1.5 zentrale Toleranztabelle (ohne Wertänderung) | alle Tests grün, bitgleich, keine sichtbare Änderung |
| M2 | Server gehärtet | laufender Plan S0–S10 · M2.1 Rechte serverseitig (SYS-001 Rest, L05) · M2.2 Versionsspalte in allen schreibbaren Tabellen · M2.3 MFA Pflicht für Verwalter · M2.4 zentrales Audit-Protokoll | Rechte-Probe ohne Befund, Wiederherstellungsübung |
| M3 | Offline nahtlos | M3.1 Start ohne Server mit lokalem Cache · M3.2 Vorgangs-Warteschlange (UUID) für Angebote · M3.3 dann Anfragen/Aufträge · M3.4 Konfliktansicht · M3.5 Abbruch-/Wiederholungstests | Ausfalltests (Netz weg mitten im Speichern) ohne Verlust |
| M4 | Kalkulations-Engine | M4.1 Datenklassen Ein-/Ausgabe (Adapter, bitgleich) · M4.2 StammdatenStand + Stempel je Kalkulation · M4.3 Stammdaten-Stände (gültig ab) · M4.4 Längenbilanz Welt A ↔ B · M4.5 Praxisfälle RS-3 | R1–R8 bitgleich, Praxisfälle bestätigt |
| M5 | CAD-Engine | M5.1 IF-1 Fehlercodes · M5.2 Speichergrenze je Prozess, Zeitlimit je Datei · M5.3 Netzschutz-Probe im Messprozess als Test (SYS-007 behoben, Nachweis halten) · M5.4 Speichermessung große Baugruppen | Katalog-Wache grün, Speicher bei großer Baugruppe begrenzt |
| M6 | Dokumente/Dateien | M6.1 Prüfsummen-Inventar (nur lesen) · M6.2 zentraler Speicher nach SHA-256 · M6.3 Dokumentversionen an Kalkulationsstand · M6.4 Bereinigung/Fristen · M6.5 bytea auslagern nach Messung | Speicher am PC gemessen kleiner, keine Datei verloren |
| M7 | Update + Betrieb | M7.1 Update-Bereitstellung über Serverdienst · M7.2 Programm-/Schema-Verträglichkeit, Rückweg eine Version · M7.3 zentrales Update- und Fehlerprotokoll · M7.4 Monitoring-Kennzahlen | Update-Probe mit Abbruch und Rückweg auf Staging-PC |
| M8 | Stabilisierung | M8.1 Lasttest 50 simuliert · M8.2 Feldtest echte Plätze · M8.3 Windows-Abnahme (Checkliste) · M8.4 Sicherheitsprüfung · M8.5 Wiederherstellung auf Ersatzhardware | Release-Kandidat |
| M9 | Einführung | Pilot, Serverbetrieb als Standard, Schulung, Ordnerabgleich eingefroren | 1.0.0 (E-03) nach Patricks Entscheidung |
