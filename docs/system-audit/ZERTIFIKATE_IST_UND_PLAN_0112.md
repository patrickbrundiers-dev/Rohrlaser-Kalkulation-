# Zertifikate und Schlüssel: Ist-Zustand und Architekturvorschlag (01.12.2026)

Auftrag: „Entwicklungsauftrag NexTube – Automatische Zertifikatserstellung und sichere Zertifikatsverwaltung“
(Patrick, 01.12.2026). Dieses Dokument ist Phase 1 (Audit) und Phase 2 (Architekturvorschlag). Umgesetzt wird erst
nach Patricks Entscheidung.

## 1. Ist-Zustand

### 1.1 Welche Schlüssel und Zertifikate es gibt

| Material | Art | Wo es liegt | Wer es lesen kann | Austausch ohne Update |
|---|---|---|---|---|
| Update-Prüfschlüssel U1 | öffentlich (Ed25519) | fest im Programm, `programm/rohrlaser/update_schluessel.py` | alle | nein (Rotation U2 vorgesehen) |
| Update-Signaturschlüssel | privat | nur Herausgeber (Secret `UPDATE_SIGNATUR` im Build, Lizenzordner bei Patrick) | Patrick | – |
| Lizenz-Prüfschlüssel K1 | öffentlich (Ed25519) | fest im Programm, `lizenz_schluessel.py` | alle | nein (Rotation K2 vorgesehen) |
| Lizenz-Signaturschlüssel | privat | nur Lizenz-Werkzeug bei Patrick | Patrick | – |
| Admin-Schlüssel (Hauptadmin) | privat | verschlüsselt (scrypt + AES-256-GCM) im Tresor der Hauptadmin-Lizenz | Hauptadmin mit Passwort | ja |
| Entwickler-Ausweis | privat (Anmeldeschlüssel) | verschlüsselt im Tresor der Datei `entwickler.ausweis` | Patrick mit Passwort | ja |
| Server-CA `ca.crt` | öffentlich (ECDSA P-256, 10 Jahre) | Server-Ordner (frei gewählt, z. B. `D:\RohrlaserServer`) | Server-Ordner-Rechte | ja (neu erzeugen) |
| Server-CA `ca.key` | privat, unverschlüsselt (PEM) | Server-Ordner | SYSTEM, Administratoren, Dienst (nur lesen), Aufgaben-Konto (S-01) | – |
| Serverzertifikat `server.crt` | öffentlich (P-256, 10 Jahre, SAN: Rechnername, localhost, 127.0.0.1, angegebene Namen/IPs) | Server-Ordner und Kopie in `pg\` | wie oben | ja |
| Server-Schlüssel `server.key` | privat, unverschlüsselt | Server-Ordner und `pg\server.key` | wie `ca.key` | – |
| CA am Arbeitsplatz `server_ca.pem` | öffentlich | Datenordner des Arbeitsplatzes neben der Merkdatei | Benutzer | ja (Zugangsdatei neu einlesen) |
| Code-Signatur (.pfx) | privat | nur Secret `SIGNATUR_PFX` im Build | Build | – |

Im Repository liegt kein privater Schlüssel und keine Zertifikatsdatei (geprüft: `git ls-files` nach
.pem/.key/.pfx/.p12/.crt/.cer/.der und `git grep` nach PEM-Köpfen mit Inhalt: kein Treffer). Der Build bricht ab,
wenn ein privater Schlüssel oder ein Secret-Wert im Programmordner auftaucht (`programm/release_pruefen.py`).

### 1.2 Server-Erstinstallation (heute)

- `server_betrieb.zertifikate_erzeugen()` erzeugt beim ersten Anlegen (`ZentralerServer._nach_initdb`) eine eigene
  CA und ein Serverzertifikat mit `cryptography` (Zufall des Betriebssystems, ECDSA P-256, SHA-256), schreibt atomar
  (`.neu` + `os.replace`) und kopiert `server.crt`/`server.key` in den PostgreSQL-Datenordner.
- Jede Installation hat eigene Schlüssel; nichts ist eingebaut, kein Standardpasswort.
- PostgreSQL: `ssl = on`, mindestens TLS 1.2, `scram-sha-256`; `pg_hba.conf` lässt aus dem Netz nur `hostssl`
  aus freigegebenen Netzen zu; ohne TLS passt keine Zeile.
- Rechte (Befund S-01, 29.11.): Server-Ordner ohne Vererbung, nur SYSTEM, Administratoren, Dienst, Aufgaben-Konto;
  Schlüsseldateien zusätzlich einzeln eingeschränkt; der Assistent prüft die Rechte.
- Bei einer Reparatur/Neuinstallation über einen bestehenden Server-Ordner wird nichts neu erzeugt (nur beim
  ersten `initdb`).

### 1.3 Arbeitsplatz (heute)

- Die Arbeitsplätze bekommen nur das öffentliche `ca.crt`: über die Zugangsdatei `Arbeitsplatz-Zugang.rlserver`
  (vom Admin) oder über die Serversuche im Netz (UDP 45434, Antwort enthält dieselben Angaben).
- Der Fingerabdruck wird angezeigt mit dem Hinweis „mit der Anzeige auf dem Server vergleichen“. **Er wird nicht
  erzwungen**: ein Klick auf „Anmelden“ genügt.
- Verbindung: `sslmode=verify-ca` gegen genau diese CA. **Der Rechnername wird nicht gegen das Zertifikat geprüft**
  (kein `verify-full`).
- Kein Rückfall auf unverschlüsselt: `verify-ca` ist fest; der Server nimmt aus dem Netz ohnehin nur TLS an.
- Fehlermeldungen: alle Zertifikatsfehler ergeben dieselbe Meldung („weist sich nicht mit dem erwarteten Zertifikat
  aus“), ohne Unterscheidung abgelaufen/falsche Kette/falscher Name/Datei fehlt.
- Einzelplatz (lokales PostgreSQL am PC): `sslmode=disable` über 127.0.0.1. Das ist kein Netzverkehr und bleibt so.

### 1.4 Update, Sicherung, Deinstallation (heute)

- `.rlupdate` enthält keine Zertifikate oder Schlüssel; das Update tauscht nur Programmdateien im Programmordner,
  der Server-Ordner bleibt unberührt.
- Sicherung: `….konfiguration.zip` neben jedem Abbild enthält `ca.crt`, **`ca.key`**, `server.crt`,
  **`server.key`** und die Zugangsdatei, **unverschlüsselt**. Mit einem zweiten Sicherungsziel (NAS) liegen die
  privaten Schlüssel damit auch dort im Klartext.
- Deinstallation: das Setup löscht nur Programmdateien; der Server-Ordner (Daten, Zertifikate) bleibt.

### 1.5 Ablauf und Erneuerung (heute)

- CA und Serverzertifikat gelten 10 Jahre. Es gibt keine Ablaufwarnung, keine Statusanzeige der Zertifikate und
  keinen Befehl zum Erneuern oder Ergänzen von Adressen (ein neuer Servername verlangt heute eine neue Einrichtung).
- Unternehmens-PKI (eigenes Zertifikat der Firma) lässt sich nicht einspielen.

### 1.6 Weitere Befunde

- Code-Signatur: ohne Secret `SIGNATUR_PFX_PASSWORT` nimmt der Build das dokumentierte Kennwort
  `rohrlaser-signatur` (Audit B11: geheim ist vor allem das Secret selbst). Empfehlung an Patrick: eigenes
  Kennwort als Secret setzen. Secrets ändert die Entwicklung nicht.
- Private Server-Schlüssel liegen unverschlüsselt im Server-Ordner; PostgreSQL braucht die Schlüsseldatei lesbar.
  Schutz sind die Windows-Rechte (S-01). Das ist üblich und bleibt so.

## 2. Bewertung gegen den Auftrag

| Abnahmekriterium | Stand |
|---|---|
| Server-TLS-Zertifikate bei Erstinstallation sicher erzeugt | erfüllt |
| Keine privaten Schlüssel in EXE, Installer, Repository, `.rlupdate` | erfüllt (Build-Prüfung) |
| Sicherer Vertrauensaufbau am Arbeitsplatz | **teilweise**: Fingerabdruck nur Hinweis |
| Keine unbekannte/manipulierte CA automatisch | **teilweise**: Klick ohne Vergleich möglich |
| mTLS mit eigener Identität je Arbeitsplatz | nicht vorhanden (Entscheidung nötig) |
| PostgreSQL-TLS prüft Kette **und Serveridentität** | **teilweise**: Kette ja, Rechnername nein |
| Kein unsicherer Fallback | erfüllt |
| Zertifikate überstehen Updates und Reparatur | erfüllt |
| Windows-ACLs für private Schlüssel | erfüllt (S-01), Prüfung beim Start fehlt |
| Status, Ablauf, Fehler für Admins nachvollziehbar | **fehlt** |
| Backup und Wiederherstellung dokumentiert und getestet | **teilweise**: Schlüssel im Backup unverschlüsselt |
| Tests für gültige und ungültige Zertifikatsfälle | **teilweise** |
| Dokumentation | **teilweise** |

## 3. Architekturvorschlag (Empfehlung)

1. **Interne NexTube-CA bleibt Standard (Variante A).** Sie wird nur bei der Ersteinrichtung erzeugt und nie durch
   ein Update, eine Reparatur oder einen Neustart ersetzt. Zusätzlich: **Firmenzertifikat einspielen (Variante B)**
   als Admin-Befehl für Firmen mit eigener PKI (CA, Serverzertifikat und Schlüssel prüfen, dann übernehmen).
2. **Kein mTLS.** Jeder Mitarbeiter meldet sich mit eigenem Kürzel und Passwort (scram-sha-256) über TLS an, der
   Server lässt nur freigegebene Netze zu, Benutzer lassen sich einzeln sperren. Client-Zertifikate je PC brächten
   Ausstellen, Sperren und Erneuern je Arbeitsplatz, ohne dass ein Angriff verhindert wird, den die Anmeldung nicht
   schon verhindert. Der Auftrag sagt selbst: keine Client-Zertifikate nur der Vollständigkeit halber.
3. **`verify-full` statt `verify-ca`.** Der Rechnername bzw. die IP muss im Serverzertifikat stehen. Neuer Befehl
   „Adressen ergänzen“: stellt ein neues Serverzertifikat mit derselben CA aus; die Arbeitsplätze merken nichts.
   Übergang: Arbeitsplätze, deren Adresse nicht im Zertifikat steht, bekommen eine klare Meldung mit dem nächsten
   Schritt statt einer stillen Rückstufung.
4. **Vertrauensaufbau mit Server-Code.** Beim Verbinden eines Arbeitsplatzes muss der Server-Code (die ersten
   12 Zeichen des Fingerabdrucks, am Server und im Einrichtungsprotokoll angezeigt) eingetippt werden. Ohne
   passenden Code kein Verbinden, auch nicht über die Netzsuche. Die Zugangsdatei bleibt der bequeme Weg, der Code
   wird trotzdem verlangt.
5. **Zertifikatsordner im Server-Ordner**: `<Server-Ordner>\Zertifikate\ca\`, `…\server\`, `…\private\`,
   `…\status\zertifikate.json` (Manifest ohne Geheimnisse). Kein neuer Ort unter `C:\ProgramData`: der
   Server-Ordner ist schon durch Rechte geschützt, wird gesichert und von Updates nicht berührt. Bestehende
   Server werden einmal automatisch umgezogen (kopieren, prüfen, dann alte Dateien entfernen; idempotent).
6. **Status und Ablauf**: neuer Bereich „Zertifikate“ in der Serververwaltung und Befehl `zertifikate` am Server:
   Typ, Aussteller, gültig von/bis, Fingerabdruck, SAN, Schlüssel passt, Rechte in Ordnung. Warnung 90 Tage vor
   Ablauf (Verwalter-Hinweis und Windows-Ereignisprotokoll). Prüfung bei jedem Serverstart.
7. **Erneuerung**: Serverzertifikat (gleiche CA) per Knopf/Befehl erneuern, nur durch einen Admin; neues
   Serverzertifikat gilt 5 Jahre (Ablaufwarnung fängt es ab). CA-Wechsel nur als eigener, angekündigter Ablauf mit
   Übergangszeit (alte und neue CA in der Zugangsdatei), nie automatisch.
8. **Sicherung verschlüsselt**: `ca.key` und `server.key` kommen nur noch verschlüsselt (scrypt + AES-256-GCM) mit
   einem Sicherungskennwort in die Konfigurationssicherung; ohne Kennwort enthält sie nur die öffentlichen Teile und
   der Assistent warnt. Zurückholen verlangt das Kennwort.
9. **Klare Fehlermeldungen** je Ursache: Server nicht erreichbar, Zertifikat fehlt, abgelaufen, falsche Kette,
   Rechnername passt nicht, Schlüssel fehlt/nicht lesbar, Benutzer gesperrt.
10. **Tests** mit eigens erzeugten Testzertifikaten: alle Fälle aus Abschnitt 11 des Auftrags, soweit sie ohne
    Windows laufen; Windows-Rechte und Installer im Windows-Lauf des Builds.

Unverändert: Lizenz-, Update- und Admin-Schlüssel (sind kein TLS und bereits richtig getrennt), Einzelplatz mit
lokalem PostgreSQL, Updateweg `.rlupdate`.
