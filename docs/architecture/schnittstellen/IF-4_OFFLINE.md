# IF-4 Notbetrieb/Offline ↔ Server – Version 1.0

Ist (`notbetrieb.py`, Konzept `docs/notbetrieb/KONZEPT_0212.md`):

- Spiegel: `pg_dump -Fc` vom Server mit dem Login des Mitarbeiters, alle 2 h, SHA-256 + Angaben, 2 behalten.
- Notbetrieb: Arbeitsdatenbank im eingebetteten PostgreSQL aus dem Spiegel; vorläufige Nummern `V-<Kürzel>-n`.
- Rückübertragung je Angebot (`uid`) über drei Fingerabdrücke (Basis, Notbetrieb, Server): unverändert / schon
  übertragen / ersetzen / Konflikt (beide Fassungen als JSON in `Daten/Notbetrieb/Konflikte`).
- Offline-Anmeldung 14 Tage (scrypt-Prüfwert, DPAPI).

Gemerkte Eingaben bei Server- oder Netzausfall (Serverbetrieb-Plan Paket S2, eigener PR, vorläufig 0.9.828; Format
der Datei 1, festgelegt 25.12.2026):

- Datei `Daten\ausstehende_eingaben.json` am Arbeitsplatz, atomar geschrieben; eine unlesbare Datei wird als
  `.defekt-…` beiseitegelegt.
- Je Vorgang: `id` (UUID4), `zeit` (UTC, ISO 8601 mit ms), `kuerzel`, `platz`, `art` (`feld` = `db.aendern` auf einer
  Tabelle, `position` = `position_aendern`, `angebot` = `angebot_aendern`), `tabelle` (nur bei `feld`), `zeile` (id),
  `feld`, `wert`, `version` (beim Lesen), `erwartet` (angezeigter Wert; fehlt der Schlüssel, keine Prüfung),
  `erzwingen` (nach Rückfrage „meine Eingabe“), `text`.
- Nachtragen in Reihenfolge, nur Vorgänge des angemeldeten Kürzels. Genau einmal: steht der neue Wert schon in der
  Datenbank, gilt der Vorgang ohne Rückfrage als erledigt. Konflikte gehen über die bestehende Rückfrage; verworfene
  Vorgänge stehen mit Grund in `verworfene_eingaben.jsonl` (nie still weg).
- Funktionen: `verbindung_waechter.vorgang()`, `ausfuehren()`, `nachtragen()`. Notbetrieb nach 2 Minuten Ausfall per
  Knopf ohne Neustart (`server_dialog.notbetrieb_wechseln`).
- Grenze: nur Feldänderungen (Feld, Position, Angebotskopf), kein Anlegen und Löschen.

Teilspiegel (Serverbetrieb-Plan Paket S4, eigener PR; Format 1, festgelegt 25.12.2026):

- Je Platz in `Daten/Notbetrieb/Spiegel` ein Vollspiegel (`pg_dump`, einmal am Tag je Platz versetzt 6–10 Uhr,
  spätestens nach 26 h) plus Teilspiegel `teil_<Zeit>.json.gz`: `{format, voll (Name des Vollspiegels), nr, vorher,
  zeit, angebote: [{uid, inhalt (wie teilen.angebot_inhalt, ohne IDs), netze (base64 je Positionsindex)}],
  geloescht: [uid], tabellen: {Name: {spalten, zeilen}}}`; daneben `.json` mit `bytes`, `sha256`, `voll`.
- Erkennung: Angebote am Änderungszähler `angebot_aenderungen` plus md5 der Staffeln/Stufen, Stammdaten-Tabellen an
  `pg_stat_user_tables` (Änderungen höchstens verspätet, nie verloren). Stand je Platz in `spiegel_stand.json`
  (id → [uid, Zähler, Staffeln, Stufen]): Grundlage für den späteren lokalen Cache je Platz (M3.1).
- Konflikte bleiben sichtbar (beide Fassungen als Datei, Entscheidung von Hand); ein beschädigter Teil beendet die
  Kette.

Geplant (M3): die Offline-Warteschlange erweitert dieses Format um Anlegen und Löschen (neue Werte für `art`, Objekt
mit Basis-Version und Inhalt) und hebt es auf Version 2.0; `id` bleibt der Schlüssel für „genau einmal“. Dazu Start
ohne Server mit Teilspiegel (S4).
