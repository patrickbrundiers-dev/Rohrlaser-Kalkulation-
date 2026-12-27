# M2 Server gehärtet – Plan (Stand 26.12.2026, main 0.9.839)

Auftrag: Patrick 25.12.2026 „Desktop Next Generation“, Meilenstein M2 ([MILESTONES.md](MILESTONES.md)); Start
26.12.2026 08:21 UTC „Ohne codex Prüfung fortfahren“. Grundlage Entscheidung E-16 (Rechte in der PostgreSQL
erzwingen, kein eigener API-Server).

## 1. Bestand

| Punkt | Heute | Lücke |
|---|---|---|
| Serverbetrieb-Plan S0–S10 | S0–S8 gemergt (0.9.826–0.9.835), S9 als PR #1043, S10 Doku offen | wird im eigenen Thread fertig |
| M2.1 Rechte | Trigger `rl_recht` (Stammdaten, Einstellungen, Löschen), `rl_system_schutz`, `rl_positionen_schutz`, `rl_ddl_schutz`, Löschprotokoll (L05) | Login „Bearbeiten“ kann mit eigener Verbindung fremde Angebote **ändern** und Positionen einzeln löschen; EK-Spalten liest jeder Login (L05, Konzept [KONZEPT_SCHREIBEN_UEBER_SERVERFUNKTIONEN.md](../system-audit/KONZEPT_SCHREIBEN_UEBER_SERVERFUNKTIONEN.md), Stufe A gemessen: 92 Schreibstellen) |
| M2.2 Versionen | Tabelle `zeilen_version` + Trigger für `angebote`, `positionen`, `staffel_stufen` und alle Stammdaten: 69 von 122 Tabellen | 53 ohne; davon Protokolle/Zähler (anfügen, keine Version nötig) und **schreibbare Fachtabellen ohne Version**: `staffeln`, `auftrag_kopf`, `auftrag_positionen`, `rahmen_kopf`, `lager_*`, `reklamationen`, `normteil_*`, `erp_zuordnung`, `automatik`, `einstellungen` (Schlüssel statt id) |
| M2.3 Zweiter Faktor | Einmalcode (TOTP) je Konto möglich, freiwillig; Entwickler-Zugang mit TOTP | keine Pflicht für Verwalter; der Datenbank-Login selbst hat keinen zweiten Faktor (Passwort, TLS verify-full) |
| M2.4 Protokoll | `server_protokoll` (anfügen), `zg_protokoll`, Änderungsverlauf vom Programm geschrieben | Änderungen am Programm vorbei sieht der Server nicht |

## 2. Pakete und Reihenfolge

| Paket | Inhalt | Risiko | Prüfung |
|---|---|---|---|
| M2.2 | Versionen für die schreibbaren Fachtabellen ohne Version; Test, der jede neue schreibbare Tabelle einer Klasse zuordnet (versioniert / Protokoll / Zähler) | niedrig | Mehrplatz- und Konflikttests, Rechentests bitgleich |
| M2.4 | Serverprotokoll für Änderungen an Angeboten und Positionen, die nicht vom Programm kommen (Trigger prüft die Programmkennung der Sitzung), plus Abfrage in der Serververwaltung | mittel (Last je Zeile) | Lasttest 25 Plätze, p95 nicht schlechter |
| M2.1 B | Serverfunktionen `rl_angebot_speichern`/`rl_angebot_loeschen` (SECURITY DEFINER: Recht, Sperre, Stand, Verlauf); Programm schreibt Angebotsköpfe im Serverbetrieb darüber | mittel | `test_server_audit_2911`, Mehrplatz, bitgleich |
| M2.1 C | Positionen als Stapel je Angebot über eine Funktion (eine Transaktion) | hoch (Tempo) | Messung vorher/nachher, Ziel nicht langsamer |
| M2.1 D | Schreibrecht der Mitarbeiter-Logins an `angebote`/`positionen` entziehen | hoch | voller Serverlauf, Notbetrieb, Rückkehr (S7) |
| M2.1 E | EK-Spalten hinter Sicht mit Recht `preise.ek_sehen` | mittel | Rechteprüfung, PDF/Export mit und ohne Recht |
| M2.3 | ~~Einmalcode Pflicht für Verwalter~~: entfällt, Patrick 26.12.2026 „Freiwillig lassen“ (Einmalcode bleibt je Konto freiwillig) | – | – |

### Umgesetzt statt M2.1 B–D (Stand 0.9.839)

M2.1 B–D (Schreiben nur über Serverfunktionen) hätte alle 92 Schreibstellen des Programms umgebaut. Umgesetzt ist
stattdessen derselbe Schutz mit Triggern, ohne das Programm umzubauen (Test `tests/test_server_rechte_m2.py`):

- `rl_angebot_recht` (BEFORE ROW, ALWAYS): neues Angebot nur mit „Angebote erstellen“, Änderung nur mit „Angebote
  bearbeiten“. Frei bleiben Systemspalten (`server_rechte.ANGEBOT_SYSTEMSPALTEN`: Rechenergebnis, Kennzahlen,
  Freigabe, ERP-Preise, Übergabe, Palettenschein), Maschine umbenennen mit Recht Maschinen, und mit „erstellen“ das
  Füllen eines Angebots, das dieselbe Verbindung angelegt hat, sowie `ersetzt_durch`/`versand` am bestehenden Angebot
  (neue Fassung, Einzelangebot einer Stufe).
- `rl_position_recht`, seit 0.9.840 auch `rl_staffel_recht`/`rl_stufe_recht` (`server_rechte.ANGEBOT_TEILE`):
  anlegen/ändern/löschen nur mit „bearbeiten“, mit „erstellen“ nur in Angeboten, die dieselbe Verbindung angelegt
  hat (an Stufen zusätzlich Status/Zeitstempel für das Einzelangebot); Löschen mit dem ganzen Angebot (Kaskade) prüft
  nur „Angebote löschen“.
- M2.4 `rl_ohne_programm` (AFTER ROW, SECURITY DEFINER): Änderung an Angeboten oder Positionen mit einer Verbindung,
  deren application_name nicht mit „Rohrlaser-Kalkulation“ beginnt, schreibt je Transaktion und Tabelle einen
  Eintrag `ohne_programm` ins Serverprotokoll. Grenze: Wer sich als Programm ausgibt, fehlt dort (Rechte gelten
  trotzdem).
- Weiter offen: Aufträge, Lager und Reklamationen haben noch keinen eigenen Rechte-Trigger (Recht je Bereich wie im
  Programm).
- M2.1 E (EK-Spalten am Server verbergen) geht nicht: jeder Platz rechnet selbst und braucht die Einkaufspreise.
  Patrick 27.12.2026 (Karte): „Im Programm ausblenden“ -> 0.9.841: `ek_anzeige.py` + `zugang_rechte.ek_sichtbar`;
  ohne Recht „–“ in Tabellen, reine Preisfenster gesperrt (`NurMitEk`), Kalkulations-PDF ohne Meterpreise/Zukauf-EK,
  Rechnung bitgleich (tests/test_ek_sichtbar.py E1–E9). Grenze psql/Excel im IT-Handbuch.

Jedes Paket ein PR über die Merge-Reihe, Einzelplatz-Betrieb unverändert. Abnahme M2: Rechte-Probe mit eigener
Verbindung eines Mitarbeiter-Logins ohne Befund, Wiederherstellungsübung (S8).
