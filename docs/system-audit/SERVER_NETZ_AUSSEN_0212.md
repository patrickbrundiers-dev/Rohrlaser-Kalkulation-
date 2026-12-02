# Audit Server: keine Kommunikation nach außen, keine eigenständigen Aktionen (02.12.2026)

Auftrag Patrick 02.12.2026: „Server überprüfen keine Kommunikation nach außen keine eigenständigen Aktionen“.
Grundlage: Stand main 0.9.611 (nach #752 Netzschutz, #757 Zertifikate). Behoben in 0.9.612.

## Teil 1: Verbindungen nach außen

| Nr | Datei | Befund | Schwere | Stand |
|----|-------|--------|---------|-------|
| N-01 | `db_verbindung.py` `_verbinden_einmal`, `server_betrieb.py` `_probe` | PostgreSQL (libpq) läuft nicht über Python-Sockets, der Netzschutz griff dort nicht. Eine Zugangsdatei mit öffentlicher Adresse hätte eine Verbindung ins Internet aufgebaut (Passwort-Hash-Austausch). | hoch | behoben: `netzschutz.ziel_pruefen` vor jedem Verbinden |
| N-02 | `server_dienst.py` `netz_pruefen` | Freigabe „alle“ (0.0.0.0/0, ::/0) und beliebige öffentliche Netze in pg_hba.conf möglich: Server nimmt Anmeldungen aus dem Internet an. | hoch | behoben: nur samenet/samehost und interne Netze (+ Netz-intern.txt); alte Einträge werden nicht freigegeben |
| N-03 | `server_assistent.py` Firewall-Quelle | Freitext, „Any“ oder öffentliche Adressen öffneten die Firewall eingehend aus dem Internet. | mittel | behoben: `quelle_fehler` im Prüfschritt |
| N-04 | `server_betrieb.ablage_setzen`, `server_sicherung.ziel2_setzen`, Assistent NAS | UNC-Pfade (SMB, nicht über Python-Sockets) zu öffentlichen Rechnern möglich. | mittel | behoben: `netzschutz.pfad_pruefen` |
| N-05 | `server_finden.py` Antworter | Serversuche hätte Absendern aus dem Internet Servername, Adressen und CA geantwortet (sendto wurde vom Netzschutz zwar abgewiesen, aber erst nach dem Zusammenbauen). | niedrig | behoben: nur interne Absender |
| N-06 | `server_dienst.py` samenet | Hat der Server-Rechner eine öffentliche Adresse, umfasst samenet/LocalSubnet dieses Netz. | niedrig | Warnung in Serververwaltung und `--server status` |
| – | alle Server-Module | Kein HTTP, kein Download, keine Telemetrie, kein Update aus dem Netz (Scan im Test). | – | in Ordnung |

## Teil 2: Eigenständige Aktionen am Server

| Ablauf | Auslöser | Wirkung | Entscheidung |
|--------|----------|---------|--------------|
| Server und Rechner-Dienst starten | Aufgabenplanung beim Hochfahren | nur Start | bleibt |
| Lebenszeichen | Rechner-Dienst alle 30 s | schreibt Systemwerte in eigene Tabelle | bleibt |
| Anmeldeschutz | Fehlversuche im PG-Protokoll | Sperre in pg_hba.conf, max. 60 min | bleibt (Patrick 02.12.: „Behalten wie bisher“) |
| Zertifikat-Namen ergänzen | Serverstart | gleicher Schlüssel, gleiche CA | bleibt (Patrick 02.12.) |
| Sicherung 12:30/22:30 + Aufräumen | Aufgabenplanung | sichert, löscht alte Sicherungen nach Aufbewahrungsregel | bleibt (Patrick 02.12.) |
| Update | nur Verwalter mit .rlupdate | – | kein automatisches Update, keine Startsuche |
| Aufträge (Sicherung, Update, Übernahme, Rechnen) | angemeldeter Mitarbeiter | – | in Ordnung |

Test: `tests/test_server_netz_aussen.py`.
