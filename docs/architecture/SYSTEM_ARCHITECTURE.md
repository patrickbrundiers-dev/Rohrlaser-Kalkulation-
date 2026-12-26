# Systemarchitektur „Desktop Next Generation“ (M0, Schritt 5)

Grundentscheidung Patrick 25.12.2026: **installierbare Windows-Desktopsoftware (.exe), keine Webplattform.**
Rechnen und CAD am Arbeitsplatz, zentrale Daten und Dienste am Server, Betrieb auch bei Serverausfall.

Diese Architektur baut auf dem vorhandenen Programm auf (siehe `docs/migration/LEGACY_ANALYSIS.md`): Fast alle Bausteine
des Zielbilds existieren schon in einer ersten Form. Neu ist vor allem die **Ordnung** (Schichten, versionierte
Schnittstellen) und das **Schließen der Lücken** G-01…G-08 aus `FEATURE_INVENTORY.md`.

## 1. Gesamtbild

```
┌──────────────────────── Arbeitsplatz (Windows, je Benutzer) ─────────────────────────┐
│  NexTube Desktop (.exe, Qt)                                                           │
│   ├ Oberfläche: Fenster, Editoren, 3D-Ansicht                                         │
│   ├ Anwendung: Abläufe (Anfrage → Angebot → Auftrag → Produktion)                     │
│   ├ Fachlogik + Kalkulations-Engine (ohne Qt/OCCT, bitgleich wie heute)               │
│   ├ Daten-Zugang: Online → Server | Offline → lokaler Cache + Vorgangs-Warteschlange  │
│   └ Update-Client (.rlupdate, signiert)                                               │
│  Lokaler Rechendienst („Local Agent“): STEP-Import.exe je Datei, Optimierer-Prozess   │
│  Lokaler Cache: eingebettetes PostgreSQL (Teilspiegel) + Datei-Cache nach SHA-256     │
└───────────────────────────────┬───────────────────────────────────────────────────────┘
                                │ Firmennetz, TLS verify-full (libpq 5432, Dateifreigabe)
┌───────────────────────────────┴──────────────── Server (Windows Server) ──────────────┐
│  PostgreSQL 16 (zentral): Hauptdaten, Rechte (Rollen, Serverfunktionen, RLS), Audit    │
│  NexTube-Serverdienst (Windows-Dienst, gleiche Codebasis, rechnet nie CAD):           │
│   ├ Dateispeicher (Originale nach SHA-256, Dokumente versioniert)                      │
│   ├ Synchronisierung (Vorgänge annehmen, genau einmal anwenden, Konflikte ablegen)     │
│   ├ Update-Bereitstellung (.rlupdate-Ordner, Pflichtversion, Server-Update)            │
│   ├ Sicherung (WAL-Archiv + tägliche Vollsicherung mit Rücksicherungsprobe)            │
│   └ Monitoring + zentrale Protokolle (Ampel, Windows-Ereignisprotokoll)                │
└────────────────────────────────────────────────────────────────────────────────────────┘
Kein Internet: weder Arbeitsplatz noch Server bauen Verbindungen nach außen auf.
```

## 2. Aufgabenverteilung (wie vom Auftrag verlangt)

| Arbeitsplatz | Server |
|---|---|
| Oberfläche, STEP-Import, 3D-Editor, Geometrie-/Kontur-/Normteilerkennung, Rohrlaser-Berechnung, Material-/Maschinenzeit, Schweißbaugruppen, PDF, lokale Zwischenspeicherung | PostgreSQL, Benutzer, Rechte, zentrale Daten, gemeinsame Dokumente, Synchronisierung, Auftragsverwaltung (Daten), Updatebereitstellung, Backup, Monitoring, zentrale Protokolle |

Der Server übernimmt **keine** STEP-/CAD-Berechnung (bestehende Regel #767, durch Test `test_server_audit_2911` geprüft).

## 3. Komponenten und Schnittstellen

Jede Schnittstelle bekommt eine Versionsnummer und eine Beschreibung unter `docs/architecture/schnittstellen/` (M1).

| Nr. | Schnittstelle | Zwischen | Heute | Ziel |
|---|---|---|---|---|
| IF-1 | Engine-Aufruf STEP | Desktop ↔ STEP-Import.exe | Kommandozeile + Fortschrittszeilen auf stdout + Ergebnis-JSON (Format versioniert, `step_ergebnis.SCHEMA_VERSION` 1.32), Zeitlimit je Körper (Einstellung `step_zeitlimit`, 600 s) | Aufrufprotokoll beschrieben ([IF-1](schnittstellen/IF-1_STEP_ENGINE.md)), Fehlercodes, Speichergrenze je Prozess |
| IF-2 | Kalkulation | Anwendung ↔ Engine | Funktionsaufruf `rechnen.kalkulation` | stabile Bibliotheks-API mit Eingabe-/Ergebnis-Datenklassen und Stammdaten-Stempel |
| IF-3 | Datenbank | Desktop ↔ PostgreSQL | SQL direkt aus 131 Modulen | Zugriff über Repository-Schicht; kritische Schreibwege als Serverfunktionen |
| IF-4 | Vorgangs-Warteschlange | Desktop ↔ Serverdienst/DB | zustandsbasiert je Angebot (Notbetrieb) | Vorgang = UUID, Basis-Version, Inhalt; Antwort angenommen/Konflikt |
| IF-5 | Dateispeicher | Desktop ↔ Server | Netzwerkfreigabe „Ablage am Server“ | inhaltsadressiert (SHA-256), Verweise in der DB |
| IF-6 | Update | Server/Ordner → Desktop | `.rlupdate` + Update.json (Ed25519) | unverändert weiterverwenden, Protokoll zentral |
| IF-7 | Auslastung | Kalkulation ↔ Auslastung | gemeinsamer Kern (E-14), Übergabe beim Beauftragen | unverändert |
| IF-8 | Outlook | Desktop ↔ klassisches Outlook | PowerShell/COM | unverändert; Graph nur bei M365-Admin-Zugang |
| IF-9 | ERP | Desktop ↔ PPEASE | CSV | unverändert, Import-Protokoll zentral |

## 4. Mehrbenutzerbetrieb (10–50 Benutzer)

Vorhanden: DB-Login je Mitarbeiter, Advisory-Lock-Nummern, Reservierung (90-s-Lease), LISTEN/NOTIFY, Zeilenversion mit
Konfliktdialog, Vorgänge/Übergaben, Lasttest 25 simuliert (p95 641 ms).

Ziel:

1. **Versionskontrolle je Datensatz** überall (heute `zeilen_version` nicht in jeder Tabelle): optimistisches Sperren,
   Schreiben nur mit erwarteter Version, sonst Konflikt mit beiden Fassungen.
2. **Definierte Bearbeitungssperren** für Angebot/Auftrag (bestehende Reservierung), sichtbar wer bearbeitet.
3. **Rechte in der Datenbank erzwingen** (SYS-001/L05): Systemtabellen nur über Serverfunktionen, Massenlöschen und
   Protokoll-Manipulation gesperrt, Einzelrechte (z. B. Einkaufspreise) als Row-/Column-Level-Rechte.
4. **Verbindungen begrenzen**: je Login `CONNECTION LIMIT`, `lock_timeout`, `statement_timeout`; Messung, ob bei 50
   Plätzen ein Verbindungspool (PgBouncer am Server) nötig ist – erst nach Messung (Grundregel „keine Optimierung ohne
   Messung“).
5. **Nachweis** mit Lasttest 50 simulierte Plätze und Feldtest mit echten Plätzen (M8).

## 5. Offlinebetrieb

Vorhanden: Notbetrieb mit lokalem Spiegel (pg_dump alle 2 h), Arbeitsdatenbank im eingebetteten PostgreSQL,
vorläufige Nummern `V-<Kürzel>-n`, Offline-Anmeldung 14 Tage, Rückübertragung je Angebot mit drei Fingerabdrücken,
Konflikte als Dateien mit beiden Fassungen, idempotent (außer SYS-013).

Ziel (M3, aufbauend auf dem laufenden Plan S2/S4):

| Anforderung | Umsetzung |
|---|---|
| Start ohne Server | Programm startet mit dem lokalen Cache, wenn der Server nicht erreichbar ist (heute nur nach Neustart in den Notbetrieb) |
| lokale Berechnung | unverändert lokal |
| verfügbare Daten weiterverwenden | Teilspiegel: Stammdaten vollständig, eigene und zuletzt geöffnete Angebote/Aufträge (S4) |
| lokale Änderungen zwischenspeichern | **Vorgangs-Warteschlange** (Outbox) im lokalen PostgreSQL: je Vorgang UUID, Zeit, Benutzer, Objekt, Basis-Version, Inhalt |
| eindeutige Vorgangs-IDs | UUID je Vorgang; vorläufige Nummern wie heute |
| Synchronisierung | Serverdienst/Serverfunktion wendet jeden Vorgang genau einmal an (UUID als Schlüssel), Reihenfolge je Objekt |
| Konflikte sichtbar | Basis-Version ≠ Server-Version → Konflikt mit beiden Fassungen, Entscheidung je Objekt; nie still überschreiben |
| keine stillen Verluste | Vorgang erst nach Bestätigung aus der Warteschlange; Warteschlange in Sicherung enthalten |

Der Übergang von „zustandsbasiert je Angebot“ zu „Vorgang je Änderung“ erfolgt schrittweise: zuerst Angebote (größter
Nutzen), dann Anfragen, Aufträge, Stammdaten (Stammdaten offline nur lesen, Empfehlung).

## 6. Dokumente und Dateien

- Originale (STEP, Mail, PDF der Kunden) **einmal** im zentralen Speicher, Name = SHA-256, Verweise in der DB
  (Anfrage, Angebot, Auftrag). Erzeugte Dokumente (Angebots-PDF, Akte) versioniert mit Verweis auf den
  Kalkulationsstand; Vorschaubilder/Netze getrennt und neu erzeugbar.
- Große Dateien nie in der relationalen DB (heute `netze.daten`, `angebote.ergebnis` als bytea: prüfen und auslagern, M6).
- Speicherwachstum überwacht (Werkzeug `speicheranalyse`, Kennzahlen im Monitoring); alte temporäre Dateien mit fester
  Frist bereinigt.

## 7. Update-System

Das `.rlupdate`-Konzept wird **weiterverwendet** (erfüllt Signatur, Versions- und Integritätsprüfung, Journal und
Rückweg der Programmdateien, Sicherung vor Server-Update). Ergänzungen:

| Anforderung | Stand | Ergänzung |
|---|---|---|
| Updateprotokoll | lokal je Platz | zusätzlich zentral (Server) |
| Sicherung vor Update | Server: Pflicht; Arbeitsplatz: lokale Sicherung `vor_update` | im Serverbetrieb reicht die Serversicherung + lokale Warteschlange sichern |
| Rollback | Programmdateien ja (Journal); Datenbank über Sicherung | **getrennte Programm- und Datenbankmigration**: Schema nur vorwärts mit Prüfung, Programm darf eine Version zurück, solange das Schema verträglich ist (Schema-Verträglichkeit in der Dateiliste) |
| zentrale Verteilung | Update-Ordner im Firmennetz, Server-Fernupdate, Pflichtversion | Serverdienst stellt die freigegebene Version bereit, Plätze holen sie beim Start |
| keine Zerstörung laufender Arbeit | Austausch erst nach geordnetem Ende, Update-Sperre | Update nur, wenn keine Rechnung läuft und nichts ungespeichert ist; sonst später erinnern |

## 8. Sicherheit und Betrieb

TLS verify-full (vorhanden), Rollen und Einzelrechte serverseitig (Ausbau), MFA/TOTP für Verwalter (vorhanden für Konten,
Pflicht für Verwalter einschalten), Passwörter nur als scrypt/Hash, Audit-Log zentral, verschlüsselte Sicherungen auf
dem Zweitziel (SYS-016), getrennte Test- und Produktivumgebung (Staging-PC, Testkanal), keine Zugangsdaten im Code
(Test), kein Internet (Netzschutz in allen Prozessen, auch STEP-Import.exe über `step_netz`; Rest SYS-002), dokumentierte Wiederherstellung (S8 Notfallkarte).

## 9. Abgrenzung zum laufenden Plan „Serverbetrieb robuster“ (S0–S10)

Die Pakete S0–S10 (freigegeben 25.12.2026) sind **Teil dieses Zielbilds** und werden nicht doppelt geplant:
S0 Serverbericht + Rechte Stufe A → Abschnitt 4.3; S1 WAL/PITR → Abschnitt 8; S2 Eingaben als Datei + Notbetrieb ohne
Neustart → Grundlage Abschnitt 5; S3 Puls im Hintergrund + Grenzen je Login → Abschnitt 4.4; S4 Teilspiegel → lokaler
Cache; S5/S6 Ampel, Ereignisprotokoll, Leistung → Monitoring; S7 Ablage prüfen; S8 Wiederherstellen; S9 PG-Lebenszyklus.
Vereinbart mit dem Thread: Vorgänge in S2 mit UUID ablegen, Konflikte in S4/S8 sichtbar.
