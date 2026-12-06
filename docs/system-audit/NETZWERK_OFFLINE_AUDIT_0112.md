# Netzwerk- und Offline-Sicherheits-Audit – NexTube

**Stand:** 01.12.2026  
**Geprüfter Repository-Stand:** `main`, Commit `296a703595c957c8b438a9500f981fd8815d91e3`  
**Ziel:** Desktop und insbesondere der zentrale Server sollen im normalen Betrieb keine Verbindung ins öffentliche Internet aufbauen. Interne LAN-Kommunikation, PostgreSQL-Clientverbindungen und bewusst gestartete lokale Schnittstellen müssen weiter funktionieren.

## 1. Ergebnis in Kürze

**Der gewünschte Zustand ist im aktuellen Code noch nicht gewährleistet.** Es gibt keinen gefundenen Hinweis auf eine allgemeine Telemetrie- oder Analytics-Übermittlung im normalen Programmcode. Es gibt aber bewusst implementierte ausgehende Netzwerkpfade:

1. **Desktop-Programm – automatische Update-Suche:** Beim Start wird standardmäßig still nach Updates gesucht. `update_beim_start` hat den Vorgabewert `ja`. Der Quellmodus `automatisch` fällt – wenn kein freigegebener Update-Ordner vorhanden ist – auf GitHub/Internet zurück. Dadurch kann das Desktop-Programm ohne aktiven Klick eine externe Verbindung aufbauen.
2. **Server – Fernupdate:** Ein vom Verwalter ausgelöster Auftrag `server_update` verwendet im normalen Pfad `InternetQuelle()`. Der Rechner-Dienst des Servers lädt dann Update-Dateiliste und Pakete von GitHub. Das ist eine echte ausgehende Internetverbindung des Servers, auch wenn sie erst nach einem expliziten Update-Auftrag erfolgt.
3. **Optionale Lieferanten-/Fracht-Schnittstellen:** OCI-Onlinepreissuche und Fracht-APIs können bei Nutzung Daten an externe Lieferanten bzw. Dienstleister übertragen. Fracht-API ist laut Modulbeschreibung standardmäßig ausgeschaltet; OCI wird über konfigurierte Lieferantenadressen angesprochen.
4. **Lokale KI:** Die untersuchten KI-Module sind auf lokale bzw. private Endpunkte ausgerichtet. Ollama wird mit `127.0.0.1` und `OLLAMA_NO_CLOUD=1` gestartet; Proxy-Variablen werden für Ollama entfernt. Die Anfrage-KI sperrt öffentliche Internetadressen. Konfigurierbare KI-Server im privaten Netz bleiben dennoch Netzwerkkommunikation innerhalb des Firmennetzes.
5. **Server-Netzwerk:** PostgreSQL lauscht mit `listen_addresses='*'` und der Server bindet einen Port an `0.0.0.0`. Das ist eingehende Erreichbarkeit auf Netzwerkinterfaces, nicht automatisch ein ausgehender Internetaufruf. Der tatsächliche Zugriff hängt zusätzlich von `pg_hba.conf`, Windows-Firewall, Netzwerksegmentierung und Routerkonfiguration ab.

**Wichtig:** Dieser Bericht ist ein statischer Repository-Audit. Es wurde kein installierter Windows-Server gestartet und kein Paketmitschnitt des realen Builds durchgeführt. Deshalb ist die Aussage „es fließt garantiert kein Internetverkehr“ noch nicht bewiesen.

## 2. Konkrete Befunde

### NET-01 – Desktop-Updateprüfung beim Programmstart

- Dateien: `programm/rohrlaser/update_fenster.py`, `programm/rohrlaser/update_quellen.py`, `programm/rohrlaser/__main__.py`
- `Updater.beim_start()` plant bei aktivierter Einstellung eine Suche im Hintergrund.
- `update_quellen.einstellungen()` verwendet ohne gespeicherte Einstellung `beim_start="ja"`.
- Der Quellmodus ist standardmäßig `automatisch`. Ist kein nutzbarer Update-Ordner vorhanden und wurde keine Admin-Vorgabe `nur_ordner` gesetzt, wird eine `InternetQuelle` ergänzt.
- Ziel ist das GitHub-Release-Repository `patrickbrundiers-dev/Rohrlaser-Updates`; die Diagnose dokumentiert zusätzlich GitHub-Release-Asset-Hosts.
- Die Dateiliste wird signaturgeprüft; Pakete werden auf HTTPS, erlaubte Quelle und Prüfsummen geprüft. Das schützt die Integrität des Updates, verhindert aber nicht die externe Verbindung.

**Bewertung:** Hohe Priorität. Das Verhalten widerspricht „offline by default“.

**Sollzustand:** Vorgabe `update_beim_start=nein`; automatische Quelle ausschließlich lokaler Update-Ordner. Kein stiller Internet-Fallback. Internet-Update nur als bewusst aktivierte, sichtbare Aktion mit klarer Anzeige der Zieladresse.

### NET-02 – Server-Fernupdate lädt aus dem Internet

- Dateien: `programm/rohrlaser/server_fernupdate.py`, `programm/rohrlaser/server_rechnen.py`
- `server_fernupdate.starten()` reicht im Standardfall einen Auftrag mit `--quelle online` ein.
- `server_fernupdate.ausfuehren()` erstellt für diesen Pfad eine `update_quellen.InternetQuelle()` und ruft `quelle.liste()` sowie später `update.laden()` auf.
- Die Update-Adresse liegt unter `github.com/patrickbrundiers-dev/Rohrlaser-Updates`.
- Ein alternativer Pfad für eine lokal bereitgestellte `.rlupdate`-Datei existiert (`--quelle datei`) und prüft die SHA256-Prüfsumme sowie die signierte Dateiliste. Die Tests bestätigen diesen Offline-Pfad. Die Auswahl/Übernahme der Update-Datei ist in der aktuellen Oberfläche jedoch auf den Entwicklermodus beschränkt.

**Bewertung:** Kritisch im Hinblick auf die Vorgabe „Server darf nicht nach außen kommunizieren“. Der Server kann bei einer Verwalteraktion selbst eine Internetverbindung aufbauen.

**Sollzustand:** Server-Fernupdate ausschließlich über eine zuvor am Arbeitsplatz heruntergeladene und geprüfte `.rlupdate`-Datei oder über einen internen Update-Ordner. Der Serverdienst darf keine `InternetQuelle` mehr erzeugen. Falls ein Online-Download am Arbeitsplatz gewünscht ist, muss der Arbeitsplatz das Paket laden und über die interne Ablage an den Server übergeben. Die Verwalteroberfläche soll den Offline-Pfad regulär anbieten. Keine direkte Internetverbindung des Servers.

### NET-03 – Normalbetrieb des Server-Dienstes

- Dateien: `programm/rohrlaser/server_dienst.py`, `programm/rohrlaser/server_betrieb.py`
- Die untersuchte Wächter-Runde verwaltet Lebenszeichen, PostgreSQL-Zugänge, Fehlanmeldeschutz und Verwaltungsaufträge. Die sichtbare Standard-Auftragsverarbeitung behandelt Sicherungen; der Server-Fernupdate-Auftrag wird separat vom Rechner-Dienst in `server_rechnen.py` verarbeitet.
- In den geprüften Dienstpfaden wurde kein periodischer HTTP-/HTTPS-Aufruf oder Telemetrie-Upload gefunden.
- Lokale Verbindungen zu `127.0.0.1` dienen dem Prüfen/Ansprechen des lokalen PostgreSQL-Dienstes.
- `server_finden.py` verwendet UDP-Broadcast zur Suche im lokalen Netz. Das ist LAN-Kommunikation und kein Internet-Upload.

**Bewertung:** Im normalen Datenbankdienst-Betrieb wurde kein absichtlicher Internet-Call identifiziert. Der Server-Fernupdate-Pfad aus NET-02 bleibt jedoch vorhanden und muss beseitigt oder technisch blockiert werden.

### NET-04 – PostgreSQL-Eingangsfläche

- Dateien: `programm/rohrlaser/server_betrieb.py`, `programm/rohrlaser/server_dienst.py`
- PostgreSQL wird auf allen Interfaces gebunden (`listen_addresses='*'`); der Port wird auf `0.0.0.0` gebunden.
- `pg_hba.conf` soll TLS und SCRAM-Passwortauthentifizierung verwenden und die erlaubten Firmennetze begrenzen.
- Der Code enthält alte `0.0.0.0/0`-/`::/0`-Zeilen, die beim Aktualisieren des HBA-Abschnitts entfernt werden. Außerdem kann die Netzwerkauswahl den Wert `alle` abbilden, der zu `0.0.0.0/0` und `::/0` führt. Das ist eine bewusste weitreichende Freigabe und muss in der Oberfläche klar als unsicher gekennzeichnet bzw. im Produktivbetrieb verhindert werden.
- Ein Listener auf `0.0.0.0` ist nicht automatisch aus dem Internet erreichbar. Router-Portweiterleitungen, IPv6-Firewall, VPN und Windows-Firewall entscheiden mit.

**Bewertung:** Hohe Priorität für die Eingangsabsicherung. Nicht mit ausgehendem Traffic verwechseln.

**Sollzustand:** Nur explizit eingetragene private Firmennetze zulassen; die Auswahl „alle Netze“ im Produktivbetrieb nicht anbieten. Eingehende PostgreSQL-Regel nur für benötigte LAN-/VPN-Subnetze und den festgelegten Port. Keine Router-Portweiterleitung aus dem Internet.

### NET-05 – Optionale externe Geschäftsschnittstellen

- `programm/rohrlaser/fracht_api.py`: UPS, FedEx, DHL Express und Cargoboard. Modulbeschreibung: standardmäßig AUS; Datenübertragung nur bei aktivierter Einstellung und Abruf. Übertragene Frachtangaben umfassen u. a. Postleitzahl, Land, Gewicht und Maße.
- `programm/rohrlaser/onlinepreise_adapter.py`: OCI-Punchout sendet eine Suchanfrage und Zugangsdaten per HTTPS an die konfigurierte Lieferantenadresse; Warenkorb-/Antwortdaten kommen zurück. Der Shop-Aufruf ist benutzer- bzw. lieferantenkonfigurationsabhängig.
- `programm/rohrlaser/onlinepreise_dialog.py`: Onlinepreisabrufe werden aus der Oberfläche ausgelöst.
- `programm/rohrlaser/mail.py` und Outlook-Integrationen: Mailversand erfolgt über Outlook/MAPI. Das ist kein versteckter HTTP-Aufruf des Servers, kann aber durch Outlook externe Kommunikation auslösen.
- `programm/rohrlaser/entfernung.py` verwendet lokale PLZ-Daten und beschreibt ausdrücklich einen Betrieb ohne Internet.

**Bewertung:** Diese Funktionen sind keine Telemetrie, aber sie übertragen bei Nutzung betriebliche Daten an Dritte. Für einen vollständig offline betriebenen Server müssen sie auf Arbeitsplätzen bleiben und dürfen nicht vom Serverdienst aufgerufen werden.

**Sollzustand:** Jede externe Schnittstelle bleibt standardmäßig deaktiviert, wird nur nach expliziter Aktion verwendet und zeigt vor dem ersten Einsatz Anbieter, Zieladresse und Datenfelder. Serverseitige Dienste erhalten keine Zugangsdaten zu externen Lieferanten-APIs.

### NET-06 – KI und Lizenz

- `programm/rohrlaser/anfrage_ki_lokal.py`: lokale/private Endpunkte, öffentliche Internetziele werden abgelehnt; Proxy wird deaktiviert.
- `programm/rohrlaser/ki_modelle.py`: Ollama wird lokal an `127.0.0.1:11434` gestartet; `OLLAMA_NO_CLOUD=1`; Proxy-Umgebungsvariablen werden entfernt; Cloud-Modelle werden nicht angeboten.
- `programm/rohrlaser/ki_hilfe.py`: Dokumentation sagt ausdrücklich, dass nichts ins Internet geht.
- In den geprüften Lizenzmodulen wurde kein HTTP-/HTTPS-Lizenzserver-Aufruf identifiziert. Die Sperrliste/der zusätzliche Zeitstempel wird im Update-Kontext verarbeitet.

**Bewertung:** Positiv, aber lokale/private KI-Server können innerhalb des LANs Daten erhalten. Die Konfiguration muss deshalb auf localhost oder ausdrücklich freigegebene interne Adressen begrenzt bleiben. Keine Cloud-Modelle.

### NET-07 – Entwickler-/Buildwerkzeuge

- `werkzeuge/lizenz_werkzeug.py` und Update-/Release-Skripte nutzen GitHub-APIs bzw. GitHub-Releases für Entwickler- und Veröffentlichungsaufgaben.
- GitHub Actions benötigen Netzwerkzugriff für CI, Downloads und Releases.
- Diese Werkzeuge sind von der installierten Endnutzer-Anwendung und vom laufenden Datenbankserver zu trennen. Sie dürfen nicht als Beleg für normalen Programmverkehr gewertet werden.

## 3. Statische Suchabdeckung und Grenzen

Auf dem geprüften Commit wurde der Repository-Baum mit 1.792 Dateien (davon 1.491 Python-Dateien) ermittelt. Ergänzend wurden GitHub-Code-Suchen nach u. a. `urlopen`, `requests`, `urllib.request`, `http.client`, `https://`, `http://`, `socket.socket`, `getaddrinfo`, `create_connection`, `smtplib`, `SMTP`, `websocket`, `QNetworkAccessManager`, `WinHttp`, `subprocess.Popen`, `powershell`, `telemetry` und `analytics` ausgeführt. Die Treffer wurden stichprobenartig durch vollständige Modultexte und Aufrufpfade geprüft.

Das ist eine breit angelegte statische Suche, aber keine formale Vollständigkeitsgarantie: dynamische Imports, native DLLs, Abhängigkeiten, indirekte Aufrufe, Betriebssystemdienste und nicht indizierte Dateien können damit nicht abschließend ausgeschlossen werden. Die Suchtrefferzahl ist keine Zählung tatsächlicher Netzwerkverbindungen.

**Nicht durchgeführt:** vollständiger lokaler Quellcode-Checkout mit AST-/Semgrep-Scan, Paketmitschnitt des installierten Builds, Windows-Firewall-Laufzeittest, Test des Servers ohne WAN-Verbindung. Dafür ist Zugriff auf die reale Windows-Installation bzw. einen reproduzierbaren Build erforderlich.

## 4. Bestehende Tests und CI

Vorhandene einschlägige Tests im Repository:

- `tests/test_update_offline.py`: Update-Ordner, USB-/Datei-Update und Offline-Update-Pfade.
- `tests/test_update_haertung.py`, `tests/test_update_signatur.py`, `tests/test_update_download.py`: Update-Härtung, Signaturen und Downloads.
- `tests/test_server_fernupdate.py`: Server-Fernupdate, inklusive Online- und Datei-Quelle.
- `tests/test_server_betrieb.py`, `tests/test_server_dienst.py`, `tests/test_server_ssl_build.py`: Serverbetrieb, Dienst, TLS und Netzbegrenzung.

Letzter in der GitHub-API sichtbarer Paketlauf: **Run 46593625633 – success**, 01.12.2026, Branch `claude/project-thread-98c6uo`. Ein vorheriger Lauf 46591380701 war fehlgeschlagen. Der erfolgreiche Lauf ist kein Beweis für Internetfreiheit. In dieser Sitzung wurden die Python-Tests nicht lokal ausgeführt.

## 5. Umsetzungsplan – in sicherer Reihenfolge

### Phase A – Produktverhalten auf offline-by-default stellen

1. Desktop-Update: Standardwert `update_beim_start=nein`.
2. Standardquelle auf „Nur Update-Ordner“ setzen; kein automatischer Fallback ins Internet.
3. Online-Update ausschließlich über eine sichtbare, bewusste Aktion mit Bestätigung und Protokolleintrag.
4. Für Auslastungsprogramm dieselbe Prüfung durchführen; dessen Updatepfad getrennt behandeln.
5. Server-Fernupdate: Internetquelle aus dem Serverprozess entfernen. Verwalter können eine signierte `.rlupdate`-Datei oder den internen Update-Ordner auswählen.
6. Serverseitige Updatepakete werden ausschließlich über LAN-Ablage oder Datei angenommen. Der Server selbst darf keine URL auflösen und keine externen Pakete laden.

### Phase B – Server-Netzwerk absichern

1. Installer/Assistent erhält eine klar dokumentierte Firewall-Konfiguration.
2. Eingehend nur definierte private Firmennetze/VPN-Subnetze und PostgreSQL-Port zulassen.
3. „Alle Netze“ im Produktivbetrieb verhindern bzw. nur nach expliziter Sicherheitswarnung in einem Test-/Sondermodus.
4. Keine Portweiterleitung aus dem Internet; IPv4 und IPv6 getrennt prüfen.
5. Ausgehenden Verkehr des Serverdienstes auf Betriebssystem-/Firewall-Ebene sperren oder auf ausdrücklich erforderliche interne Ziele begrenzen. Nicht blind die globale Windows-Firewall-Standardregel umstellen: das kann Domänenanmeldung, DNS, Windows-Updates und andere Systemdienste beeinträchtigen.
6. Firewall-Regeln müssen nach Installation, Update und Reparatur bestehen bleiben und dürfen nicht durch den Assistenten stillschweigend geöffnet werden.

### Phase C – Netzwerk-Audit als automatisierte Qualitätssicherung

1. Statische Suche/AST-Prüfung über alle Python-Dateien und Abhängigkeiten; jede Netzwerk-API muss in einer zentralen Positivliste dokumentiert sein.
2. Test: Start des Servers ohne WAN, Datenbankstart, Anmeldung, Mehrplatzbetrieb, Sicherung und Wiederherstellung.
3. Test: Server-Fernupdate mit interner Datei und internem Update-Ordner bei physisch getrenntem WAN.
4. Test: Server-Fernupdate darf bei gesperrtem Internet keinen DNS-Lookup und keine TCP-Verbindung nach außen versuchen.
5. Test: Desktopstart bei gesperrtem Internet; kein stiller Updateversuch, keine Fehlermeldung, alle Kernfunktionen nutzbar.
6. Test: optionale Lieferanten-/Frachtfunktionen sind im Offline-Modus deaktiviert und zeigen eine verständliche Meldung.
7. Test: Paketmitschnitt mit Prozesszuordnung (Windows Filtering Platform/Windows-Firewall-Logging plus Wireshark oder pktmon). DNS, IPv4, IPv6, TCP und UDP erfassen.
8. Ergebnisdatei mit Zeitstempel, Prozess, Ziel-IP, Zielport, DNS-Name, Richtung und Zweck archivieren.

## 6. Abnahmekriterien

- [ ] Desktop startet und arbeitet ohne Internet; kein stiller DNS-/HTTP-/HTTPS-Aufruf.
- [ ] Server startet und arbeitet ohne Internet; kein ausgehender Internetverkehr des Serverdienstes oder PostgreSQL-Prozesses.
- [ ] Interne Arbeitsplätze können sich weiterhin über TLS/SCRAM anmelden und gemeinsam kalkulieren.
- [ ] Sicherung, Wiederherstellung, Serververwaltung und interne Dateiablage funktionieren offline.
- [ ] Serverupdate funktioniert über signierte lokale Update-Datei bzw. internen Update-Ordner.
- [ ] Kein Serverupdatepfad verwendet `InternetQuelle`.
- [ ] IPv4 und IPv6 sind gegen unerwünschte externe Eingänge abgesichert.
- [ ] Jede externe Lieferanten-/Fracht-/Mail-Funktion ist optional, sichtbar und benutzerinitiiert.
- [ ] Der reale Windows-Paketmitschnitt enthält keine nicht freigegebenen externen Ziele.

## 7. Freigabegrenze

Gemäß `AGENTS.md` sind Änderungen an Server-, Update- und Lizenzfunktionen als riskant eingestuft und müssen zuerst als Plan vorgelegt werden. Dieser Audit-Commit dokumentiert Befunde und Maßnahmen; er ändert bewusst noch keine Produktlogik, Firewall-Regeln oder Updatepfade. Die Codeumsetzung erfolgt erst nach Freigabe des Plans. `main` wurde nicht verändert.

## 8. Referenzquellen

- Microsoft Learn – Windows Firewall: Standardmäßig wird ausgehender Verkehr erlaubt, sofern keine passende Blockregel greift: https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/
- Microsoft Learn – Firewall-Regeln und ausgehende Programmsperren: https://learn.microsoft.com/en-us/windows/security/threat-protection/windows-firewall/best-practices-configuring
- Repository-Regeln: `AGENTS.md`
