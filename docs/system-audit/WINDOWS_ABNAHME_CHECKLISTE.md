# Windows-Abnahme Serverbetrieb (Systemaudit A-2026-008, SYS-021)

Was die CI nicht nachweisen kann, wird hier einmal je Sammel-Release mit Server-Änderungen am echten Windows-Rechner
geprüft und mit Datum, Version und Ergebnis eingetragen. Seit Paket G prüft der Job `windows` in `paket.yml`
automatisch: Server einrichten, `status`, `sichern`, `sicherungen`, `lasttest` (10 Plätze), `stoppen` mit der
fertigen `.exe` und dem mitgelieferten PostgreSQL (`werkzeuge/server_befehle_probe.py`).

## Am Server-Rechner (Windows 10/11 oder Server 2019/2022)

| Nr. | Prüfung | Erwartung | Ergebnis |
|---|---|---|---|
| W1 | Setup „NexTube Server“ installieren, Assistent Variante Standard | alle Schritte „gut“, Zusammenfassung ohne Fehler | |
| W2 | Rechner neu starten | Datenbank und Server-Dienst laufen ohne Anmeldung (Aufgabenplanung bzw. Windows-Dienst) | |
| W3 | Datenbank-Prozess im Task-Manager beenden | Windows-Dienst startet ihn neu (Neustart nach Absturz), `--server status` „läuft“ | |
| W4 | Firewall-Protokoll einschalten, von einem PC außerhalb des Subnetzes verbinden | Verbindung abgewiesen (Regel nur LocalSubnet/Firmennetz) | |
| W5 | `--server sichern`, dann `--server zurueckholen` in einen Probe-Ordner | Rücksicherungsprobe „Zeile für Zeile gleich“ | |
| W6 | `--server update` mit der `.rlupdate` des Releases, danach `--server rollback` | Version hoch und wieder zurück, Daten unverändert | |
| W7 | Deinstallation (Server-Daten behalten) | Programmdateien weg, Server-Ordner und Sicherungen bleiben | |

## Last (Lasttest am Server, echte Arbeitsplätze zusätzlich)

| Nr. | Prüfung | Erwartung | Ergebnis |
|---|---|---|---|
| L1 | `--server lasttest --plaetze 10 --runden 10` | bestanden, 95 % unter der Grenze, 0 doppelte Nummern | |
| L2 | `--server lasttest --plaetze 15 --runden 10` | wie L1 | |
| L3 | `--server lasttest --plaetze 25 --runden 10` | wie L1; „höchstens N Verbindungen“ notieren (SYS-024) | |
| L4 | 3–5 echte Arbeitsplätze gleichzeitig: Angebot öffnen, ändern, speichern; Anfragen abrufen | keine Wartezeit über 2 s, keine Fehlermeldung; `--server sitzungen` zeigt alle | |
| L5 | während L4 einen Arbeitsplatz hart vom Netz nehmen | übrige arbeiten weiter; der getrennte Platz wechselt in Lesemodus bzw. Notbetrieb | |

## Arbeitsplatz (A-2026-010, Befunde A9-09 und A9-14)

Was der Linux-Container der CI nicht nachweisen kann (Windows-Dateisystem, Qt unter Windows, echtes Netz).

| Nr. | Prüfung | Erwartung | Ergebnis |
|---|---|---|---|
| A1 | ERP-Prüfliste: in zwei Zeilen kurz hintereinander eine Zuordnung wählen, Fenster sofort schließen (A9-09, #819) | kein Absturz, beide Wahlen gespeichert | |
| A2 | Im Programmordner einen Unterordner durch eine Junction ersetzen (`mklink /J`), dann Update-Datei einspielen (A9-14) | Update bricht mit Hinweis „Verknüpfung“ ab, nichts außerhalb des Programmordners geschrieben (`update.links_pruefen`) | |
| A3 | `.rlupdate` aus einem Netzwerkordner einspielen, während ein zweiter Platz das Programm offen hat | Update läuft durch oder sagt verständlich, warum nicht; danach Version hoch, kein Lesemodus durch Reste alter Dateien | |
| A4 | Server aus (Dienst stoppen), Platz neu starten, Offline-Anmeldung, Notbetrieb anlegen, ein Angebot ändern, eins neu | Notbetrieb mit Daten des letzten Spiegels, vorläufige Nummer `V-<Kürzel>-n` | |
| A5 | Server wieder an, Übertragen; während der Übertragung kurz das Netzkabel ziehen und wieder stecken (A9-14, #843) | Übertragung meldet Abbruch; erneutes Übertragen legt nichts doppelt an, kein Konflikt; danach normales Arbeiten ohne Neustart | |
| A6 | Uhr des PCs 20 Tage vorstellen, Offline-Anmeldung; Uhr zurückstellen | abgelaufen bzw. „Uhr steht zurück“ – keine Anmeldung | |

## Eintragen

Datum, Programmversion, Rechner (Windows-Version), wer geprüft hat, Abweichungen mit Foto/Protokoll
(`Rohrlaser-Server-Befehl.txt` im Temp-Ordner, `Daten\Protokoll\fehler.log`).
