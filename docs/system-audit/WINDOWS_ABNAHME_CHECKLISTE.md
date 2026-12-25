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
| W8 | Server-Platte künstlich füllen (Datei bis unter 10 % frei), dann wieder freigeben (ab 0.9.831) | Ampel gelb an allen Plätzen innerhalb 1 Minute; Windows-Ereignisprotokoll Quelle Rohrlaser Nummer 410, danach 400 „behoben“ | |
| W9 | WAL-Archiv: Sicherungsziel (NAS) kurz trennen, arbeiten, wieder verbinden (ab 0.9.830) | Arbeit geht weiter, Ampel gelb (Nummer 440), danach holt das Archiv nach; `--server wal` zeigt „an“ | |
| W10 | Netzkabel eines Platzes ziehen, 2 Minuten warten, „Im Notbetrieb weiterarbeiten …“, ein Angebot mit PDF und einen Kunden anlegen; Kabel stecken, übertragen (ab 0.9.829/0.9.834) | Wechsel ohne Neustart; PDF liegt danach in der Ablage am Server unter der endgültigen Nummer; Kunde erscheint in „Notbetrieb-Listen …“ und wird erst nach „Gewählte übernehmen“ angelegt | |
| W11 | Test-VM (eigenes Netz), Assistent „Server wiederherstellen“ vom NAS, einmal mit Zeitpunkt (ab 0.9.835) | Assistent ohne Fehler; Arbeitsplatz mit alter Zugangsdatei (hosts-Eintrag auf die Test-VM) verbindet sich, Angebot öffnet; Dauer notieren | |
| W12 | `--server hauptversion` und mit `--neu-bin` auf ein installiertes PostgreSQL 17 (ab 0.9.836) | Version wird angezeigt; Prüfung „geht“, Server läuft danach weiter mit 16, Daten unverändert | |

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
