# Plan B bei Server- oder Netzausfall – Konzept, Umsetzung, Abnahmebericht (0.9.616)

Auftrag Patrick 02.12.2026 („NexTube_Plan_B_Server_und_Netzwerkausfall.md“). Bestandsaufnahme (Paket 1):
[BESTANDSAUFNAHME_0212.md](BESTANDSAUFNAHME_0212.md).

## Entscheidungen

| Frage | Entscheidung (Patrick 02.12.2026, 16:50 UTC) |
|---|---|
| Was passiert im Serverbetrieb bei Ausfall? | **Notbetrieb mit lokalem Spiegel**, später Rückübertragung mit Konfliktprüfung |
| Wie lange gilt die Anmeldung ohne Server? | **14 Tage** seit der letzten erfolgreichen Anmeldung am Server |

Projektregeln mit Vorrang vor dem Auftragsdokument: keine SQLite-Hauptdatenbank (der Spiegel ist eine
Sicherungsdatei, die Notbetriebs-Datenbank ist das eingebettete PostgreSQL wie in der lokalen Betriebsart), keine
Verbindung nach außen, Updates nur per `.rlupdate`. Server-Rechenaufträge und zentraler STEP-Cache werden im Thread
„Rechenfunktionen aus Serverversion entfernen“ ausgebaut.

## Datenhaltung und Synchronisation

| Baustein | Umsetzung | Datei |
|---|---|---|
| Lokale Datenhaltung | Notbetriebs-Datenbank = eingebettetes PostgreSQL in `Daten/Notbetrieb/pg` (transaktionssicher, WAL), aus dem Spiegel per `pg_restore` | `notbetrieb.anlegen` |
| Spiegel | `pg_dump -Fc` vom Server mit dem Login des Mitarbeiters über TLS verify-full, im Hintergrund, geprüft (Tabellenliste), SHA-256 + Angaben-Datei, 2 behalten | `notbetrieb.spiegel_schreiben`, `notbetrieb_fenster.spiegel_starten` |
| Outbox | **zustandsbasiert** statt Ereignisliste: je Angebot (uid) Fingerabdruck der Basis (Spiegel) und der Notbetriebs-Fassung; „übertragen“ je uid erst nach erneutem Lesen am Server mit gleichem Fingerabdruck | `notbetrieb.aenderungen`, `uebertragen` |
| Idempotenz | Schlüssel = uid + Fingerabdruck; Wiederholung nach Abbruch findet „Server = Notbetrieb“ und überträgt nichts doppelt | `uebertragen` |
| Revision/Konflikt | Basis-Fingerabdruck = Ausgangsrevision; Server ≠ Basis und ≠ Notbetrieb → Konflikt, beide Fassungen als JSON in `Daten/Notbetrieb/Konflikte`, Entscheidung je Angebot (Server behalten / Notbetrieb übernehmen / als neues Angebot); reserviertes Angebot (Kollege hat es offen) → Konflikt | `uebertragen`, `KonfliktDialog` |
| Nummern | Notbetrieb: vorläufig `V-<Kürzel>-n`; endgültig vergibt der Server beim Übertragen (`nummern.endgueltig`), belegte Nummer → neue Nummer, nie ersetzen | `nummern.neue_nummer` |
| Offline-Anmeldung | scrypt-Prüfwert (nie Passwort), Windows-DPAPI, 14 Tage, Sperre nach 5 Fehlversuchen (60 s verdoppelt, max. 1 h), am Server gesperrt → vergessen, Uhr-Rückstellung erkannt | `notbetrieb.anmeldung_*` |
| Lizenz | unverändert: signierte Datei, ohnehin offline (getrennt von der Anmeldung) | `lizenz.py` |
| Datenbankschema | **kein Schema-Sprung**: alle Notbetriebs-Angaben liegen in Dateien unter `Daten/Notbetrieb` | – |

## Härtung (beide Betriebsarten)

- PostgreSQL-Client: TCP-Keepalives (10 s/5 s/3) und `tcp_user_timeout` 30 s an jeder Verbindung und an der
  Anmeldeprüfung: ein Netzriss mitten in einer Abfrage hält den Arbeitsplatz höchstens rund 30 s statt Minuten.
- Ordnerprüfung (`austausch.OrdnerWeg.erreichbar`, `netzpfad.ersatz`) mit 3 s Zeitlimit in einem Hilfsfaden; je
  Pfad höchstens ein hängender Faden.
- Speicherplatz im Datenordner alle 5 Minuten: Hinweis unter 2 GB, Warnung unter 1 GB, je Stufe einmal; Spiegel
  wird bei weniger als 1 GB ausgelassen.
- `pg_abbild` (Notsicherung, Spiegel) nutzt im Serverbetrieb dieselbe TLS-Prüfung wie das Programm.
- Startdialog: „Lokal arbeiten (eigene Daten dieses PCs)“ entfällt (öffnete den alten Stand von vor dem Umstellen,
  Änderungen kamen nie zum Server). Bewusst zurück zur lokalen Datenbank: weiter unter Datei → Datenbank.

## Oberfläche

- Anmeldefenster am Server: ist der Server nicht erreichbar, Hinweis mit Stand des Spiegels und Knopf
  „Im Notbetrieb arbeiten …“ (Offline-Anmeldung mit den eingegebenen Daten).
- Statusanzeige unten rechts (Klartext + Farbe): „● Server verbunden“, „● Server nicht erreichbar – Eingaben werden
  nachgetragen“, „● NOTBETRIEB (offline) · Stand … · n nicht übertragen“, „● Notbetrieb: Übertragung ausstehend“;
  Klick = Details (Server, Spiegel, Offline-Anmeldungen, Speicher, Konfliktdateien) mit „Spiegel jetzt erstellen“
  und „Änderungen übertragen …“.
- Nach dem Start mit Server und vorhandenem Notbetrieb: Frage „Änderungen übertragen?“, danach Bericht bzw.
  Konflikt-Dialog.

## Tests (automatisiert, `tests/test_notbetrieb.py`, mit echtem zentralem Server)

| Szenario aus Kap. 14 | Abdeckung |
|---|---|
| A Serverausfall vor dem Start | Server gestoppt → Öffnen am Server scheitert → Offline-Anmeldung → Notbetrieb aus Spiegel (≈2 s) → Angebot neu (vorläufige Nummer), ändern, löschen → schließen und wieder öffnen → alles da |
| B Netzausfall, später Synchronisation genau einmal | Rückübertragung: neu/ersetzt, zweiter Lauf überträgt nichts doppelt |
| C Ausfall während der Synchronisation | Fortsetzung über Idempotenz (Zustand je uid nach jeder bestätigten Übertragung atomar gespeichert); Dateiübertragung mit Resume gibt es nicht (Dateien werden nicht synchronisiert, siehe Grenzen) |
| D gleichzeitige Offline-Änderungen | Kollege ändert dasselbe Angebot am Server → Konflikt, nichts überschrieben, beide Fassungen als Datei, Entscheidung „als neues Angebot“ |
| E Absturz beim Speichern | PostgreSQL-Transaktionen (WAL) und vorhandener `laufwaechter`; Zustandsdateien atomar (`.neu` + fsync + replace) |
| F Langzeittest | manuell vor Ort (siehe unten) |

Außerdem: Offline-Anmeldung (falsch, Sperre, 14 Tage, unbekanntes Kürzel, vergessen), Notbetrieb gehört einem
Kürzel, Spiegel abschaltbar, Statusanzeige, Zeitlimits, Speicherwarnung.

## Manuelle Abnahme vor Ort (nach dem Sammel-Update)

1. Server-Dienst stoppen, Arbeitsplatz starten, „Im Notbetrieb arbeiten …“, STEP importieren, rechnen, speichern,
   Programm neu starten – alles da.
2. Während einer großen STEP-Berechnung das Netzkabel ziehen: Berechnung läuft lokal zu Ende; Statusanzeige rot
   nach höchstens ~30 s, keine Hänger.
3. Server wieder starten, Programm neu starten, „Änderungen übertragen?“ → Ja; auf einem zweiten PC prüfen.
4. Zwei PCs: dasselbe Angebot offline am einen und online am anderen ändern → Konflikt-Dialog.
5. Einen Arbeitstag ohne Server arbeiten (Neustarts, wenig Platz auf dem Laufwerk).

## Bekannte Grenzen

- Stammdaten und Einstellungen, die im Notbetrieb geändert werden, werden nicht übertragen (gemeldet je Tabelle);
  offline gelöschte Angebote werden am Server nicht gelöscht (gemeldet).
- Dateien (Angebots-PDF, Akte, Anhänge), die im Notbetrieb entstehen, liegen auf dem PC und kommen nicht von selbst
  in die Ablage am Server; ebenso keine Datei-Synchronisation mit Resume (Kap. 9 nur teilweise).
- Fällt der Server während der Arbeit aus, bleibt der Arbeitsplatz online-Betrieb (Eingaben werden nachgetragen,
  sobald er zurück ist); für den Notbetrieb ist ein Neustart nötig.
- Der Notbetrieb kennt nur Daten, die im letzten Spiegel waren (Vorgabe: höchstens 2 Stunden alt).
- Offline-Sperre eines Benutzers wirkt erst, wenn er sich am Server anmeldet oder die Datei am PC gelöscht wird.
