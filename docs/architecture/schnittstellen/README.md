# Schnittstellen (M1.3)

Jede Schnittstelle zwischen Komponenten hat hier eine Beschreibung mit **Schnittstellenversion**. Version `1.0` ist der
Ist-Stand von Programm 0.9.825; jede verträgliche Erweiterung zählt die zweite Stelle hoch, eine unverträgliche die
erste (dann muss die Gegenseite gleichzeitig angepasst und im PR begründet werden). Wer eine Schnittstelle ändert,
ändert im selben PR ihre Beschreibung.

| Nr. | Schnittstelle | Version | Datei |
|---|---|---|---|
| IF-1 | Desktop ↔ STEP-Engine (STEP-Import.exe) | 1.0 (Ergebnisformat 1.32) | [IF-1_STEP_ENGINE.md](IF-1_STEP_ENGINE.md) |
| IF-2 | Anwendung ↔ Kalkulations-Engine | 1.0 | [IF-2_KALKULATION.md](IF-2_KALKULATION.md) |
| IF-3 | Programm ↔ PostgreSQL | 1.0 (Schema 116) | [IF-3_DATENBANK.md](IF-3_DATENBANK.md) |
| IF-4 | Notbetrieb/Offline ↔ Server | 1.0 | [IF-4_OFFLINE.md](IF-4_OFFLINE.md) |
| IF-5 | Programm ↔ Ablage am Server | 1.0 | [IF-5_ABLAGE.md](IF-5_ABLAGE.md) |
| IF-6 | Update (`.rlupdate`) | 1.0 | [IF-6_UPDATE.md](IF-6_UPDATE.md) |
| IF-7 | Kalkulation ↔ Auslastung | Format 2 | [../../schnittstelle-auslastung.md](../../schnittstelle-auslastung.md) |
| IF-8 | Programm ↔ klassisches Outlook | 1.0 | [IF-8_OUTLOOK.md](IF-8_OUTLOOK.md) |
| IF-9 | Programm ↔ ERP (CSV) | 1.0 | [IF-9_ERP.md](IF-9_ERP.md) |
