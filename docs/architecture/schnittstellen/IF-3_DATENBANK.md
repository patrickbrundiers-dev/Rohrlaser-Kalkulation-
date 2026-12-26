# IF-3 Programm ↔ PostgreSQL – Version 1.0 (Schema 116)

- Schicht: `db_verbindung.py` (psycopg 3, Transaktionen wie `sqlite3`, `with db.con:`), Klasse `datenbank.Datenbank`;
  daneben SQL direkt in 131 Modulen.
- Betriebsarten: eingebettet je PC (`pg_lokal`) oder zentral (`server_betrieb`, TLS `verify-full`, Login je Mitarbeiter).
- Schema: `datenbank.SCHEMA_VERSION`, Hebung beim Öffnen mit Sicherung `vor_schema`; im Serverbetrieb nur Verwalter;
  Pflichtversion `server_info.programm`.
- Mehrplatz: `zeilen_version` (optimistisch), Reservierung (90-s-Lease, `server_mehrplatz`), LISTEN/NOTIFY
  `rl_aenderung`, Nummern über `server_nummern` (Advisory-Lock).
- Rechte am Server: Rollen `rohrlaser_*`, Trigger auf Stammdatentabellen, SECURITY-DEFINER-Funktionen (`server_rechte`).

Geplant (M2): Rechte für alle schreibbaren Tabellen in der Datenbank, Versionsspalte überall, Repository-Schicht.
