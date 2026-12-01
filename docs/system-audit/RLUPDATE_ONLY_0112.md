# Updates nur noch über `.rlupdate` – Bestandsaufnahme und Umsetzungsplan (01.12.2026)

Auftrag Patrick 01.12.2026 („Claude_Auftrag_NexTube_rlupdate_only.md“): Das installierte Produkt (Desktop, Server,
Auslastung) spielt Updates nur noch aus einer lokal bzw. im Firmennetz bereitgestellten, signierten `.rlupdate`
ein. Kein Internet im Updateprozess. Das Release-/Build-System (Repository Rohrlaser-Updates, GitHub Releases,
Signatur im Build) bleibt als Entwicklerwerkzeug bestehen. Ergänzend: statischer Netzwerk-Audit in PR #751
(`docs/system-audit/NETZWERK_OFFLINE_AUDIT_0112.md`, nur Doku).

## 1. Bestandsaufnahme (Stand main 0.9.601, vor der Umstellung)

Spalten: Aufrufer · Zeitpunkt (Start / periodisch / Benutzeraktion) · Prozess (D = Desktop, S = Server-Rechnerdienst,
A = Auslastung, B = Build) · externe Verbindung möglich? · Entscheidung.

| Fundstelle | Aufrufer | Zeitpunkt | Prozess | Extern? | Entscheidung |
|---|---|---|---|---|---|
| `update.ADRESSE` (GitHub `update-dateien/Update.json`) | `update_quellen.InternetQuelle`, `Updater.__init__`, `update_paket.py` | – | D, S, B | ja | aus dem Produkt entfernt; Adresse nur noch im Build (`update_paket.py`) |
| `update._oeffnen` / `holen` (urllib, Proxy, HTTP-Range, Wiederholen) | `online_liste`, `laden`, `datei_herunterladen`, `lizenz_zusatz` | je nach Aufrufer | D, S, A | ja (bei URL) | ersetzt: nur noch Dateipfade (lokal, USB, UNC); jede Adresse mit `://` wird abgelehnt |
| `update.lizenz_zusatz` (Sperrliste + HTTP-Datum von GitHub) | `update_fenster._Suche` | Start (still) und „Suchen“ | D | ja | entfernt; Sperrliste kommt aus der `.rlupdate`/dem Update-Ordner (`Sperrliste.json`), kein Zeitabgleich übers Netz |
| `update_quellen.InternetQuelle` | `quellen()` (Modus automatisch/internet), Update-Center „Aus dem Internet bereitstellen“, `server_fernupdate` | Start, Benutzeraktion, Server-Auftrag | D, S | ja | entfernt |
| `update_quellen.quellen()` Modus `automatisch` (Ordner, sonst Internet) | `Updater.quellen` | Start, „Suchen“ | D | ja (Rückfall) | entfernt; einzige Quelle ist der interne Update-Ordner |
| `update_beim_start` (Vorgabe „ja“) | `Updater.beim_start` | Start, 3 s nach dem Fenster | D | ja | Vorgabe „nein“, einmalige Migration auf „nein“; eingeschaltet nur interner Ordner, nie Internet |
| `RL_UPDATE_QUELLE` (Vorabkanal, auch https) | `fenster.py` → `Updater` | Start | D | ja | nur noch lokaler Pfad/UNC; URL wird abgelehnt (Vorabkanal: Test-`.rlupdate` herunterladen und einspielen) |
| `update_netz` (Proxy, PAC, Firmenzertifikat) | `update._oeffnen`, Update-Center Einstellungen, Diagnose | Start (`netz_anwenden`) | D | – (Konfiguration) | Modul entfernt, Einstellungen `update_proxy`/`update_zertifikat` werden nicht mehr gelesen |
| `update_diagnose._netz` (DNS, TCP 443, TLS, HTTP-Abruf github.com) | Update-Center → Diagnose | Benutzeraktion | D | ja | entfernt; Diagnose prüft nur Programmordner, Update-Ordner, Update-Datei, Datenbank |
| `update_verteilen.DOWNLOAD_DATEI` / `datei_herunterladen` | Update-Center „Update-Datei herunterladen …“ + Browser-Link (#745) | Benutzeraktion | D | ja | entfernt; stattdessen Hinweistext, woher die Datei kommt (außerhalb des Programms) |
| Update-Center „Aus dem Internet bereitstellen“ (Admin) | `UpdateCenter._verteilen` | Benutzeraktion | D | ja | entfernt; Bereitstellen nur aus `.rlupdate` oder Ordner |
| `server_fernupdate.online_stand`, `InternetQuelle()` als Vorgabe in `ausfuehren` (`--quelle online`) | Serververwaltung → „Server aktualisieren …“, Rechner-Dienst | Benutzeraktion → Server-Auftrag | D, **S** | **ja (Server lädt von GitHub)** | entfernt; Server nimmt nur `--quelle datei` an, alte Aufträge `online` werden abgelehnt |
| `server_fernupdate.DOWNLOAD`, `server_dialog.update_datei_holen` (Browser) | Serververwaltung (Entwicklermodus) | Benutzeraktion | D | ja (Browser) | entfernt |
| `rl_auslastung.aktualisierung.ADRESSE`, `online_liste` (GitHub `auslastung-dateien`) | `aktualisierung_fenster.Updater` (Start + Knopf) | Start, Benutzeraktion | A | ja | entfernt; Auslastung liest nur noch `Rohrlaser-Auslastung-Update.rlupdate` (gleicher Container) |
| `RLA_UPDATE_QUELLE` | Auslastung Start | Start | A | ja | nur lokaler Pfad |
| `update_paket.py`, `auslastung_update_paket.py`, `werkzeuge/update_hochladen.ps1`, `paket.yml`, `auslastung.yml` | GitHub Actions | Build | B | ja (Upload) | bleibt (Entwicklerwerkzeug); Build schreibt zusätzlich Produkt/Komponente/Update-ID ins Manifest und baut auch für Auslastung eine `.rlupdate` |
| `werkzeuge/lizenz_werkzeug.py sperrliste_hochladen` | Patrick von Hand | – | Werkzeug | ja | bleibt (Werkzeug, nicht im Produkt) |

### Weitere Verbindungen nach außen (Patrick 01.12.2026 17:07: „Programm darf nicht mit dem Internet kommunizieren und keine sonstigen Verbindungen nach außen“)

| Fundstelle | Zeitpunkt | Prozess | Entscheidung |
|---|---|---|---|
| `fracht_api.py` (UPS/FedEx/DHL-Tarif-API, https) | Knopf „Live-Tarife“ | D | abgeschaltet: kein HTTP-Code mehr, Knopf entfällt; Frachtrechnung mit eigenen Tariftabellen bleibt |
| `onlinepreise_adapter.oci_hintergrund`, `testen`, `_erreichbar` (OCI-Shops, https) | Benutzeraktion, Preisabruf | D | abgeschaltet; Preislisten aus Dateien/Ordner bleiben |
| `onlinepreise_dialog` Shop-Suche / OCI-Punchout im Browser (`webbrowser.open`) | Benutzeraktion | D | entfernt (das Programm öffnet keine Internetseiten mehr) |
| Update-Center Link „Download im Browser“ | Benutzeraktion | D | entfernt |
| `kunden_seite` Karten mit `setOpenExternalLinks(True)` | Klick auf Link | D | nur noch `mailto:` (Outlook) und lokale Dateien, keine Webadressen |
| `ki_modelle.py`, `anfrage_ki_lokal.py` (Ollama) | Benutzeraktion / KI-Funktionen | D | bleibt, nur Loopback/Firmennetz; Netzschutz lehnt öffentliche Adressen ab |
| `server_finden.py` (UDP-Broadcast im LAN), `server_betrieb/assistent` (TCP 5432 im LAN) | Start, Assistent | D, S | bleibt (intern) |
| Outlook über COM/MAPI | Mail-Funktionen | D | bleibt: das Programm spricht nur mit dem lokalen Outlook, nicht selbst mit einem Mailserver |
| `lizenz_dialog.py` (`mailto:`), `zugang_authentifizierung.py` (`urllib.parse.quote`) | – | D | kein Netz |

**Netzschutz (neu, `netzschutz.py`)**: Beim Start von Desktop, Server-Rechnerdienst, Server-Befehlen und Auslastung
wird im Prozess eine Sperre gesetzt: `socket.connect`/`connect_ex`/`sendto`/`create_connection` nur zu Loopback,
privaten Netzen (10/8, 172.16/12, 192.168/16, 100.64/10, fe80::/10, fc00::/7), Link-Local, Broadcast/Multicast und
von der IT eingetragenen zusätzlichen internen Netzen (Datei `Netz-intern.txt` im Programmordner oder
Umgebungsvariable `RL_NETZ_INTERN`, z. B. Firmennetz mit öffentlichen Adressen; bewusst keine Einstellung in der
Datenbank, damit ein Benutzer im Programm keine Internetadressen freischalten kann). Die Diagnose im Update-Center
zeigt, ob der Netzschutz aktiv ist und welche Verbindungen abgewiesen wurden. Jeder andere Versuch wird abgewiesen und protokolliert. Das ist die technische Absicherung zusätzlich zum
Entfernen der Internet-Codepfade, auch gegen Bibliotheken. Prozesse außerhalb des Programms (Outlook, Browser,
PostgreSQL-Server selbst, Windows) betrifft das nicht.

## 2. Neue Architektur (Kurzfassung)

- **Ein Container**: `.rlupdate` = ZIP mit `Update.json` (Manifest), `Update.json.sig` (Ed25519), optional
  `Sperrliste.json`, inhaltsadressierten Paketen. Ein interner Update-Ordner enthält genau diese Dateien ausgepackt
  (Bereitstellen durch den Admin aus einer `.rlupdate`), dieselbe Signatur, dieselben Prüfungen.
- **Manifest** (signiert): `produkt` („rohrlaser“), `komponente` („kalkulation“ = Desktop und Server, „auslastung“),
  `version`, `stand`, `schema`, `paketformat`, `update_id`, `herausgeber`, `datum`, `erstellt`, optional
  `mindestversion`, Dateiliste mit SHA-256 und Größe, Pakete mit Größe und SHA-256.
- **Signatur**: vorhandene Ed25519-Prüfung (`update.signatur_pruefen`, Schlüssel-IDs in `update_schluessel.py`, nur
  öffentlicher Schlüssel im Programm). Prüfung vor jedem Auspacken von Paketen und vor jedem Schreiben. Kalkulation und
  Auslastung haben getrennte Signatur-Kontexte, eine Datei der einen Komponente gilt nie für die andere.
  Altlisten ohne `produkt`/`komponente` gelten nur über ihren Signatur-Kontext (= ihre Komponente); vorhandene
  falsche Angaben werden abgelehnt.
- **Quellen**: nur Dateipfade (lokal, USB, UNC). `update.quelle_pruefen` lehnt jede Adresse mit Schema (`http://`,
  `https://`, `ftp://`, `file://` …) ab. Es gibt im Produkt keinen urllib-Aufruf im Updatepfad mehr.
- **Desktop**: Update-Center „Update aus .rlupdate installieren …“ + Drag-and-drop (gleicher Weg), Prüfdialog mit
  Versionen, Signaturstatus (Schlüssel-ID), Herausgeber, Datum, Komponente, Dateien/MB, Neustart. Journal/Rollback wie
  bisher (`update.einspielen`, `nach_absturz`).
- **Server**: Arbeitsplatz prüft die `.rlupdate`, legt sie per SHA-256 in die Ablage `_Update`, reicht Auftrag ein
  (Login aus der DB-Sitzung per Trigger), Server prüft Ablagepfad, SHA-256, Signatur und Manifest selbst erneut,
  Pflichtsicherung mit Probe, Journal, Rollback, Neustart. Sperre gegen parallele Updates (Sperrdatei +
  laufender Auftrag). Zusätzlich am Server: `--server update --datei X.rlupdate` mit demselben Kern.
- **Migration** (idempotent, Merker `update_offline=1`): `update_beim_start=nein`, `update_quelle=ordner`,
  Proxy/Zertifikat ungenutzt, Verlauf bleibt lesbar, angefangene Internet-Downloads in `_update` werden verworfen.

## 3. Betroffene Dateien

`programm/rohrlaser/update.py`, `update_quellen.py`, `update_fenster.py`, `update_center.py`, `update_verteilen.py`,
`update_diagnose.py`, `update_netz.py` (entfällt), `server_fernupdate.py`, `server_dialog.py`, `server_betrieb.py`
(CLI), `fenster.py` (Lizenz-Sperrliste, RL_UPDATE_QUELLE), `programm/update_paket.py`,
`programm/rl_auslastung/aktualisierung.py`, `aktualisierung_fenster.py`, `__main__.py`, `fenster.py`,
`programm/auslastung_update_paket.py`, `.github/workflows/auslastung.yml`, Anleitung, IT-Handbuch, Tests.

## 4. Risiken

1. **Installierte Plätze bis 0.9.601 suchen weiter im Internet**, bis sie diese Version haben. Die Umstellung wirkt
   ab der ersten Version mit diesem Stand; die kommt selbst als `.rlupdate` (oder ein letztes Mal online).
2. **Vorabkanal**: `RL_UPDATE_QUELLE=https://…/update-test/…` geht nicht mehr. Staging-PC: Test-`.rlupdate` aus dem
   Release `update-test` im Browser laden und einspielen.
3. **Server älter als diese Version** nimmt vom neuen Arbeitsplatz nur Datei-Aufträge an (bisher Entwicklermodus).
   Der neue Arbeitsplatz schickt immer `--quelle datei`; das kann der Server seit 0.9.576.
4. **Lizenz**: kein Zeitabgleich über das HTTP-Datum mehr; Uhr-Prüfung bleibt lokal (spätestes gesehenes Datum).
5. **Nicht in der Cloud testbar**: Windows-Dienst, Neustart.cmd, gesperrte Dateien unter Windows, Installer
   (Inno Setup), echter Paketmitschnitt unter Windows. Im Container: Laufzeittest mit abgefangenen DNS-/Socket-Aufrufen
   und echter PostgreSQL-Instanz.

## 5. Rückweg

PR zurücknehmen (Revert). Danach sucht das Programm wieder wie bisher; Einstellungen `update_beim_start` und
`update_quelle` lassen sich im Update-Center wieder setzen.
