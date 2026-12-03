# Plan B bei Server- oder Netzausfall – Paket 1: Bestandsaufnahme (Stand 02.12.2026, main 0.9.612)

Auftrag: Patrick 02.12.2026, Datei „NexTube_Plan_B_Server_und_Netzwerkausfall.md“. Dieses Dokument erfüllt Paket 1
(Abhängigkeiten inventarisieren, je Funktion lokal / serverabhängig / nur online, versteckte Abhängigkeiten, Ist/Soll).

Vorrang der Projektregeln vor dem Auftragsdokument (AGENTS.md Abschnitt 5):

- PostgreSQL ist die einzige Hauptdatenbank (je PC eingebettet oder zentraler Server). Die im Auftrag genannte
  „lokale SQLite-Datenbank“ wird **nicht** gebaut; „gleichwertige transaktionssichere lokale Datenbank“ = das
  eingebettete PostgreSQL je PC (`pg_lokal`, `datenspeicher`), das es schon gibt.
- Keine Verbindung nach außen (`netzschutz`), Updates nur per `.rlupdate`. Der Notbetrieb braucht beides nicht.
- Keine zweite Datenhaltung blind daneben: vorhandene Wege (Ordner-Abgleich `teilen`/`austausch`, Änderungsprotokoll
  `teilen_aenderungen`, uid je Angebot/Position, `server_uebertragen`) werden genutzt.

## 1. Die zwei Betriebsarten heute

| | Betriebsart **Ordner** (PG je PC + gemeinsamer Ordner) | Betriebsart **Server** (zentrales PG seit 29.11.) |
|---|---|---|
| Hauptdaten | eigenes PostgreSQL auf jedem PC (127.0.0.1) | eine PostgreSQL-Datenbank am Server, Client per TLS direkt |
| Austausch | Dateien `Rohrlaser_<Kürzel>/…` im gemeinsamen Ordner, Abgleich beim Start/Takt/Beenden | sofort (alle in einer DB), Puls alle 15 s |
| Anmeldung | lokal (Zugangssystem in der eigenen DB, Hauptadmin-Tresor) | PostgreSQL-Login am Server (Kürzel + Passwort, scram) |
| Server weg | **schon heute local first**: alles läuft, Abgleich wartet, vorläufige Nummern `V-…` | **Programm startet nicht** (nur „Noch einmal“, „Lokal arbeiten“, „Beenden“) |
| Netz weg | wie Server weg | wie Server weg |

Kernbefund: Die Betriebsart Ordner erfüllt den Plan B schon weitgehend. Die Lücke ist die **Betriebsart Server**:
dort hängt jeder Arbeitsplatz vollständig an der zentralen Datenbank.

## 2. Abhängigkeitsliste (Ist)

Legende: **L** = läuft lokal, **S** = braucht Server/Netz (fällt aus), **H** = Hängegefahr (wartet ohne kurzes
Zeitlimit), **V** = Datenverlust- oder Überschreibgefahr.

### 2.1 Datenbank und Anmeldung

| # | Stelle | Ordner | Server | Befund |
|---|---|---|---|---|
| D1 | `datenspeicher.bereitstellen` → `server_betrieb.oeffnen` | L | **S** | Ohne Server keine Datenbank, kein Programm. |
| D2 | `__main__` Startschleife → `server_dialog.fehler_beim_start` | – | **S/V** | Knopf „Lokal arbeiten (eigene Daten dieses PCs)“ stellt die Merkdatei **dauerhaft** auf die lokale Datenbank von **vor** der Umstellung zurück (`server_betrieb.zurueck_lokal`). Stand dort = alt; was dort geändert wird, kommt nie zum Server; beim nächsten Start ist der Platz nicht mehr am Server. Genau der Fall „Wechsel auf nicht aktuelle Datenbank“ aus Kap. 6 des Auftrags. |
| D3 | Anmeldung `server_betrieb._probe` (PG-Login, `connect_timeout` 8 s) | – | **S** | Keine Offline-Anmeldung. Gutes Zeitlimit, aber ohne Server keine Prüfung möglich. |
| D4 | `db_verbindung.PostgresVerbindung._verbinden_einmal` | L | **H** | `connect_timeout` 5 s und `statement_timeout` 30 s (serverseitig) – aber **keine TCP-Keepalives / `tcp_user_timeout`**. Reißt das Netz mitten in einer Abfrage, merkt der Server nichts und der Client wartet auf das Betriebssystem (Windows: Minuten). |
| D5 | `verbindung_waechter` (gemerkte Eingaben bei Verbindungsabbruch) | L | **V** | Gemerkte Eingaben liegen nur im Arbeitsspeicher (`db._ausstehend`). Absturz/Beenden = weg. Gedacht für kurze Abbrüche des lokalen PG. |
| D6 | Puls `server_dialog.puls`/`server_mehrplatz.puls` im GUI-Faden alle 15 s | – | **H** | Mit D4 kann der Puls die Oberfläche einfrieren, solange das Netz „halb“ weg ist. |
| D7 | Reservierungen, Übergaben, Notizen (`server_mehrplatz`, `server_zusammenarbeit`) | – | S | Nur online sinnvoll (Auftrag Kap. 16: darf entfallen). |
| D8 | Nummern im Serverbetrieb (`server_betrieb.nummer_vergeben`) | – | S | Im Ordnerbetrieb gibt es vorläufige Nummern `V-<Kürzel>-n`; im Serverbetrieb nicht nötig, solange alles online ist. |
| D9 | Zugangssystem Entwickler am Server (`zugang_server`, Datei in `<Ablage>/_Zugang`) | – | S | Nur online (zentrale Benutzerverwaltung – Kap. 16). |
| D10 | Lizenz (`lizenz.py`, signierte Datei, Sperrliste nur per Update-Datei) | L | L | **Schon offline.** Keine Netzprüfung, kein Ablauf durch fehlendes Netz. |
| D11 | Hauptadmin-Anmeldung (`hauptadmin.py`, lokaler Tresor) | L | L | Offline. |

### 2.2 Dateien und Ablage

| # | Stelle | Ordner | Server | Befund |
|---|---|---|---|---|
| F1 | `teilen.dateiordner` = Ablage am Server bzw. gemeinsamer Ordner: Angebotsordner, Angebotsakte, Anfrage-Akten, Austausch, Admin-Vorgaben, Rechenmerker | S | S | Fehlt das Netz: Ordner öffnen/Speichern melden Fehler (`ablage_zustand`). Kein Datenverlust, aber PDFs/Akte können nicht abgelegt werden. |
| F2 | `austausch.OrdnerWeg.erreichbar` → `Path.is_dir()` auf UNC | **H** | **H** | Unter Windows kann `is_dir` auf einen nicht erreichbaren Server 20–60 s blockieren (SMB-Zeitlimit); läuft u. a. im Puls (`teilen_fenster.puls` → `ordner_assistent.zustand`) im GUI-Faden. |
| F3 | STEP-Datei liegt im Netz und wird direkt gemessen | **H** | **H** | Der Messprozess liest die Quelle selbst. Bei Anfragen gibt es schon eine Arbeitskopie (`anfragen_seite`), beim freien STEP-Import nicht durchgängig geprüft. |
| F4 | STEP-Zwischenspeicher im Serverbetrieb in `<Ablage>/STEP-Cache`, Rechenaufträge am Server (`server_rechnen`, `step_einstellungen.cache_ordner`, Einstellung `rechnen_ort`) | – | **S/H** | **Wird im Thread „Rechenfunktionen aus Serverversion entfernen“ entfernt** (Cache wieder lokal, keine Rechenaufträge am Server). Hier nicht doppelt bauen. |
| F5 | Rechenmerker teilen (`dauermerker`, „Mit Kollegen abgleichen“) | L | L | Liest lokale Kopie, eigener Platz schreibt nur seine Datei. Unkritisch. |
| F6 | Update-Ordner im Firmennetz (`update_verteilen`) | S | S | Nur online sinnvoll; `.rlupdate` lokal/USB geht immer. |
| F7 | Auslastung-Austausch (`auslastung_austausch`) | S | S | Nur online; eigenes Programm, nicht Teil der Kalkulation. |
| F8 | Netzlaufwerk nach Neustart getrennt (`netzpfad`) | L | L | Schon gelöst (UNC-Ersatz). |

### 2.3 Rechnen (STEP, Geometrie, Abwicklung, 3D, Nesting, Kalkulation)

| # | Stelle | Befund |
|---|---|---|
| R1 | STEP-Messung (`STEP-Import.exe` als lokaler Prozess, `parallel.py`) | L – rechnet lokal; nur F3/F4 berühren das Netz. |
| R2 | Abwicklung, Konturen, 3D-Editor, Nesting, Laserzeit, Kalkulation (`rechnen`, `nesting*`, `ansicht3d` …) | L – reiner Rechenkern, liest Einstellungen/Stammdaten **aus der Datenbank**. Im Serverbetrieb ist das die zentrale DB: ohne Server keine Stammdaten → keine Rechnung (folgt aus D1). |
| R3 | Vormessung neuer Anfragen am Server (`anfrage_vorab`, `server_rechnen`) | S – siehe F4, wird im anderen Thread entfernt. |
| R4 | Outlook (klassisch per COM) | L – Outlook selbst braucht für Senden/Abruf das Netz, das Programm wartet mit Zeitlimit (60 s). |

### 2.4 Sicherung, Wiederanlauf, Speicherplatz

| # | Stelle | Befund |
|---|---|---|
| B1 | Tägliche Sicherung je PC (`sicherung_heute`, SQLite-Datei + `.pgdump`, geprüft) | L, auch im Ordnerbetrieb. Im Serverbetrieb sichert der Server (12:30/22:30, NAS-Ziel) plus Notsicherung am Platz vor Updates. |
| B2 | Sicherung vor Schemaänderung (`vor_Schema_<n>`) | vorhanden. |
| B3 | Unerwartetes Ende (`laufwaechter`, Reste nach `Sicherung/Unvollstaendig`) | vorhanden. |
| B4 | Speicherplatz | nur in der Systemprüfung (Anzeige); **keine Warnung vor dem Speichern/Sichern**, wenn die Platte fast voll ist. |
| B5 | Statusanzeige | Datenbank-Status (`datenspeicher.status_zeilen`), Ablage erreichbar/nicht (`ablage_zustand`), Ordner-Leiste „Ordner weg“ (`ordner_assistent`). **Kein gemeinsamer Ampel-Status** Server / Netz / ausstehend / Konflikt. |

## 3. Funktionen im Notbetrieb heute (Soll-Tabelle des Auftrags, Ist eingetragen)

| Funktion | Ordner: Server/Netz weg | Server-Betrieb: Server weg | Server-Betrieb: Netz weg |
|---|---|---|---|
| Programm starten, anmelden | ✅ | ❌ (D1, D3) | ❌ |
| STEP importieren, Geometrie, Abwicklung, 3D, Nesting, Kalkulation | ✅ (F3 bei STEP im Netz) | ❌ (keine DB) | ❌ |
| Angebot lokal erstellen und speichern | ✅ (vorläufige Nummer) | ❌ | ❌ |
| Lokal verfügbare Aufträge öffnen | ✅ (eigene + zuletzt abgeglichene der Kollegen) | ❌ | ❌ |
| Änderungen später übertragen | ✅ (Abgleich, Änderungsprotokoll, uid) | ❌ | ❌ |
| Konflikt statt still überschreiben | teilweise (Feld-Rückfrage `konflikt_dialog`; Angebote haben nur einen Schreiber = Besitzer) | – | – |
| Benutzer/Rollen zentral ändern | nur am Admin-Platz, verteilt per Admin-Vorgaben | ❌ (richtig so) | ❌ |
| Lizenz | ✅ offline | ✅ offline | ✅ offline |

## 4. Architektur Ist / Soll

```mermaid
flowchart LR
  subgraph IST_Server["IST – Betriebsart Server"]
    A1[Arbeitsplatz<br/>Oberfläche + Rechenkern] -- "jede Abfrage, TLS" --> PG[(PostgreSQL<br/>am Server)]
    A1 -- "Login (PG-Rolle)" --> PG
    A1 -- "Akte, PDFs, STEP-Cache" --> AB[[Ablage am Server<br/>UNC-Freigabe]]
    A1 -. "Server weg" .-> X[Startabbruch oder<br/>Rückfall auf ALTE lokale DB]
  end
```

```mermaid
flowchart LR
  subgraph SOLL_Server["SOLL – Betriebsart Server mit Notbetrieb"]
    B1[Arbeitsplatz<br/>Oberfläche + Rechenkern] -- "online: wie heute" --> PG2[(PostgreSQL<br/>am Server)]
    B1 -- "laufend gespiegelt:<br/>Stammdaten, Einstellungen,<br/>eigene + zuletzt geöffnete Angebote" --> SP[(Notbetriebs-Spiegel<br/>eingebettetes PG dieses PCs)]
    B1 -. "Server/Netz weg:<br/>Notbetrieb" .-> SP
    SP -- "Ausgang: Änderungen mit uid +<br/>Ausgangsrevision" --> SY{{Rückübertragung<br/>idempotent, Konflikt-Rückfrage}}
    SY --> PG2
    B1 -- "Dateien nur über Ausgang<br/>mit Prüfsumme" --> AB2[[Ablage am Server]]
  end
```

Grundsätze Soll:

1. **Ordnerbetrieb bleibt, wie er ist** (schon local first); nur Härtung (Zeitlimits F2, F3, Speicherplatz B4, Status B5).
2. **Serverbetrieb bekommt einen Notbetrieb** auf dem eingebetteten PostgreSQL des PCs (kein SQLite, keine neue
   Datenbankart). Online wird nichts anders: Server bleibt die führende Datenbank.
3. Der heutige Knopf „Lokal arbeiten“ (D2) verschwindet zugunsten des Notbetriebs: nie mehr unbemerkt auf alte Daten.
4. Rückübertragung nur über einen Ausgang mit eindeutiger Änderungs-ID (Idempotenz) und Ausgangsrevision; bei
   veralteter Revision Konflikt mit beiden Fassungen, nie still überschreiben (Geometrie/Kalkulation nie automatisch).
5. Netzwege nie im GUI-Faden ohne kurzes Zeitlimit (D4, D6, F2); STEP immer aus lokaler Arbeitskopie (F3).

## 5. Was wo gebaut wird (Abstimmung)

| Thema | Wo |
|---|---|
| Server-Rechenaufträge, zentraler STEP-Cache, `rechnen_ort` (F4, R3) | Thread „Rechenfunktionen aus Serverversion entfernen“ |
| Anfrage-Akten in PG (nur Serverbetrieb) | Thread „Anfrageverwaltung Next Level“ – fällt im Notbetrieb unter „nur online“, Akte-Dateien bleiben in der Ablage |
| Alles andere aus diesem Dokument | dieser Thread (Plan B) |

## 6. Offene Entscheidungen für Patrick (Datenverlust-/Sicherheitsfolgen)

1. **Notbetrieb im Serverbetrieb**: lokaler Spiegel + Rückübertragung (Empfehlung) oder nur Lesespiegel ohne Speichern
   oder kein Notbetrieb (nur Härtung).
2. **Offline-Anmeldung im Serverbetrieb**: Wie lange gilt eine Anmeldung ohne Server? (Empfehlung 7 Tage seit der
   letzten erfolgreichen Server-Anmeldung; gespeichert wird nur ein scrypt-Prüfwert, durch Windows-DPAPI an den PC
   gebunden, nie das Passwort; Rechte = zuletzt vom Server gelesene.)

Lizenz braucht keine Entscheidung: sie ist schon vollständig offline (D10).
