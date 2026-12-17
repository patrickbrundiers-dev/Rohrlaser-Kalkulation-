# Konzept: Schreiben nur über Serverfunktionen (Lückenplan L05, Paket 6)

Stand 17.12.2026. Nur Konzept, kein Umbau. Umsetzung nur nach eigener Freigabe (Hochrisiko: Rechte, Server,
Datenbank).

## Ausgangslage

Im Serverbetrieb verbindet sich jedes Programm mit dem Login des Mitarbeiters (`rl_<kürzel>`) und schreibt die
Tabellen direkt. Die Rechte prüft der Server heute so:

| Schutz | Wo | Seit |
|---|---|---|
| Tabellen mit eigenem Recht (Einstellungen, Stammdaten …) nur mit Recht | `server_rechte.tabellen_einrichten`, Trigger `rl_recht` | SA-01 (29.11.) |
| Angebote löschen und leeren nur mit Recht „Angebote löschen“ | `rl_recht` an `angebote` | SA-01 |
| Positionen mehrerer Angebote auf einmal löschen/leeren nur mit Recht | `rl_positionen_schutz` | C8-17 (09.12.) |
| Systemtabellen und Protokolle nur anfügen | `rl_system_schutz` | SYS-001 (03.12.) |
| Struktur ändern nur Verwalter | Ereignis-Trigger `rl_ddl_schutz` | SA-01 |
| **Jedes gelöschte Angebot im Serverprotokoll** (wer, Adresse, Nummern, Grund) | `rl_loeschprotokoll` | **L05 (17.12.)** |

## Restlücke

Ein Login mit Recht „Bearbeiten“ braucht Schreibrecht an `angebote` und `positionen`, sonst kann das Programm
nicht speichern. Mit eigener Verbindung (psql, Excel-ODBC) kann er daher am Programm vorbei

- fremde Angebote ändern (Preise, Kunde, Status) und
- Positionen eines Angebots nach dem anderen löschen.

Das Recht „Einkaufspreise anzeigen“ (`preise.ek_sehen`) prüft nur das Programm; die Spalten liest jeder Login.

Seit L05 bleibt das Löschen ganzer Angebote nicht mehr unbemerkt. Ändern bleibt unsichtbar (außer im
Änderungsverlauf, den das Programm schreibt, nicht der Server).

## Zielbild

1. Mitarbeiter-Logins bekommen an den Fachtabellen nur noch **Leserecht** (`SELECT`).
2. Jedes Schreiben läuft über **Serverfunktionen** (`SECURITY DEFINER`, Eigentümer `rohrlaser_app`), zum Beispiel
   `rl_angebot_speichern(uid, felder jsonb, stand)`, `rl_positionen_speichern(angebot, liste jsonb, stand)`,
   `rl_angebot_loeschen(uid, grund)`. Jede Funktion prüft das Recht, die Sperre (Bearbeitung durch einen
   Kollegen) und den Stand (keine verlorenen Änderungen) und schreibt den Änderungsverlauf selbst.
3. Spalten mit Einkaufspreisen liegen hinter einer **Sicht** (`rl_positionen_sicht`), die sie nur mit Recht
   `preise.ek_sehen` zeigt; das Leserecht an der Tabelle selbst entfällt.

## Weg in Stufen

| Stufe | Inhalt | Risiko | Prüfung |
|---|---|---|---|
| A | Messung: welche Programmstellen schreiben `angebote`/`positionen` direkt (Suche 17.12.: 91 SQL-Stellen in 11 Dateien, vor allem `datenbank.py`, Abgleich, Archiv)? | keins (nur lesen) | Liste im Bericht |
| B | Funktionen für Angebot speichern/löschen, Programm schreibt im Serverbetrieb über sie; Einzelplatz unverändert | mittel | Serverprüfung (`test_server_audit_2911.py`), Mehrplatztests, Rechentests bitgleich |
| C | Positionen speichern über Funktion (Stapel je Angebot, eine Transaktion) | hoch (Tempo bei großen Angeboten) | Messung vorher/nachher, Ziel: nicht langsamer |
| D | Schreibrecht der Mitarbeiter-Logins an `angebote`/`positionen` entziehen | hoch | voller Serverlauf, Notbetrieb, Abgleich |
| E | EK-Spalten hinter Sicht | mittel | Rechteprüfung, PDF/Export mit und ohne Recht |

## Offene Fragen an Patrick

- Lohnt der Umbau? Heute ist der Server nur im Firmennetz, die Logins gehören eigenen Mitarbeitern, und das
  Löschprotokoll zeigt Missbrauch beim Löschen. Empfehlung: erst Stufe A (Messung) und dann entscheiden.
- Soll das Ändern fremder Angebote ebenfalls ins Serverprotokoll (Trigger je Zeile, mehr Last)? Empfehlung: nein,
  erst mit Stufe B über die Funktionen.
