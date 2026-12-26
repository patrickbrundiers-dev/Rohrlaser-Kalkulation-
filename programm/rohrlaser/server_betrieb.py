"""Betriebsart Server: eine zentrale PostgreSQL-Datenbank für alle Arbeitsplätze (Serverversion, Patrick 26.11.2026,
Paket S1). Ohne Qt.

Die lokale Betriebsart (PostgreSQL je PC, Abgleich über den gemeinsamen Ordner) bleibt unverändert. Im Serverbetrieb
arbeiten alle Arbeitsplätze mit derselben Datenbank auf einem Server-Rechner im Firmennetz; Oberfläche, Kalkulation
und Importe sind derselbe Code. Unterschiede gibt es nur hier, in datenspeicher (Merkdatei), bei den Nummern und bei
den Einstellungen je Arbeitsplatz und je Benutzer.

Server-Rechner (ZentralerServer): PostgreSQL aus dem Programmpaket, erreichbar im Netz nur verschlüsselt (TLS mit
eigenem Zertifikat, das eine eigene Zertifizierungsstelle unterschreibt) und nur mit Passwort (scram-sha-256).
Rollen in der Datenbank:
- rohrlaser_app: Eigentümer aller Tabellen (wie am Einzelplatz), ohne Superuser-Rechte.
- rohrlaser_lesen: darf nur lesen (Werkstatt, abweichende Programmversion).
- rohrlaser_verwalter: Markierung für Administratoren (Programmversion des Servers heben, Benutzer anlegen).
- je Mitarbeiter ein eigener Login rl_<kürzel> (NOINHERIT): er darf sich anmelden und arbeitet danach als
  rohrlaser_app oder rohrlaser_lesen (role beim Verbindungsaufbau). So prüft der Server Anmeldung und Leserecht
  selbst, und sein Protokoll nennt den Mitarbeiter.

Arbeitsplatz: Zugangsdatei (*.rlserver, schreibt der Server) einlesen; danach steht in der Merkdatei des
Datenspeichers art=server mit Adresse, Port und dem Zertifikat der Zertifizierungsstelle (server_ca.pem daneben).
Beim Start meldet sich der Mitarbeiter mit Kürzel und Passwort an.

Einheitliche Ergebnisse: in server_info steht die Programmversion des Servers (Pflichtversion). Nur Arbeitsplätze mit
genau dieser Version dürfen schreiben; andere öffnen nur lesend (gleiches Schema) oder gar nicht (anderes Schema).
Eine neuere Version hebt nur ein Administrator an (danach müssen alle aktualisieren). Die Datenpflege beim Öffnen
(Tabellen, Richtwerte, Ergänzungen) läuft einmal je Version, nicht bei jedem Start jedes Arbeitsplatzes.
"""
import contextlib
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import db_verbindung, pg_lokal, server_dienst
from .zahlen import jetzt_text as _jetzt

ART = "server"                      # Merkdatei art=server
ENDUNG = ".rlserver"                # Zugangsdatei für die Arbeitsplätze
ZUGANG_DATEI = "Arbeitsplatz-Zugang" + ENDUNG
CA_DATEI = "server_ca.pem"          # am Arbeitsplatz neben der Merkdatei
PORT = 5432
DATENBANK = pg_lokal.DATENBANK
ROLLE_APP = pg_lokal.BENUTZER       # rohrlaser_app
ROLLE_LESEN = "rohrlaser_lesen"
ROLLE_VERWALTER = "rohrlaser_verwalter"
LOGIN_PRAEFIX = "rl_"
INFO = "server_info"                # schluessel, wert: programm (Pflichtversion), schema, pflege, name, eingerichtet
NUMMERN = "server_nummern"          # vergebene Nummern je Bereich (Angebote, AB-Nummern), nie zweimal
NUMMER_SPERRE = 73101               # pg_advisory_xact_lock beim Vergeben einer Nummer
ANWENDUNG = "Rohrlaser-Kalkulation (Server)"
MAX_VERBINDUNGEN = 150              # 25 Plätze × (Programm, Hintergrund, Sicherung) mit Reserve
# Grenzen je Mitarbeiter-Login (Plan Serverbetrieb robuster, S3, 25.12.2026): eine hängende Sperre oder ein Platz mit
# Verbindungsleck hält nicht alle anderen auf. Gelten nur für Logins rl_…, nie für Verwalter/Dienst/Sicherung.
# statement_timeout setzt das Programm selbst beim Verbinden (30 s, hat Vorrang); die 60 s am Login gelten für
# Verbindungen am Programm vorbei (psql, Excel-ODBC). Ein Platz braucht je Login bis zu 5 Verbindungen (Programm,
# Live-Zuhörer, Puls, Spiegel, Hintergrund); ein Kürzel an zwei Plätzen gleichzeitig kommt auf 10.
GRENZE_SPERRE = "5s"
GRENZE_ABFRAGE = "60s"
GRENZE_VERBINDUNGEN = 12
ZERT_JAHRE = 10

# Zustände beim Öffnen (Sitzung.zustand)
OK, NEU, HEBEN, VERALTET, VORAUS = "ok", "neu", "heben", "veraltet", "voraus"
RECHT_BEARBEITEN, RECHT_LESEN, RECHT_VERWALTER = "bearbeiten", "lesen", "verwalter"
RECHTE = (RECHT_BEARBEITEN, RECHT_LESEN, RECHT_VERWALTER)


class ServerFehler(RuntimeError):
    """Serverbetrieb nicht möglich; der Text steht für den Benutzer."""


OHNE_SSL = ("Die mitgelieferte PostgreSQL-Version kann keine Verschlüsselung (gebaut ohne OpenSSL). Der zentrale "
            "Server braucht sie für die Verbindungen der Arbeitsplätze. Bitte das Server-Setup ab Version 0.9.568 "
            "verwenden; der Server-Ordner bleibt unverändert und der Assistent macht danach dort weiter.")


def ssl_im_build(bin_ordner):
    """True/False: kann dieses PostgreSQL TLS (pg_config --configure)? None, wenn es sich nicht feststellen lässt."""
    from . import pg_lokal
    pc = Path(bin_ordner) / pg_lokal._exe("pg_config")
    if not pc.exists():
        return None
    try:
        r = pg_lokal._lauf([str(pc), "--configure"], timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    text = (r.stdout or b"").decode("utf-8", "replace") if isinstance(r.stdout, bytes) else str(r.stdout or "")
    return "--with-openssl" in text or "--with-ssl=openssl" in text


def ssl_pruefen(bin_ordner):
    """Vor jedem Start des zentralen Servers (29.11.2026, Echttest: PostgreSQL 16.2 aus pgserver ohne OpenSSL brach
    mit „SSL is not supported by this build“ ab): klare Meldung statt Abbruch im Server-Log."""
    if ssl_im_build(bin_ordner) is False:
        raise ServerFehler(OHNE_SSL)


class AnmeldungFehlt(ServerFehler):
    """Serverbetrieb eingerichtet, aber (noch) niemand angemeldet."""


class AnmeldeFehler(ServerFehler):
    """Kürzel oder Passwort stimmt nicht (oder Benutzer gesperrt)."""


class ZertifikatFehler(ServerFehler):
    """Der Server weist sich nicht mit dem erwarteten Zertifikat aus. art: abgelaufen, name, kette, datei, sonst."""
    art = "sonst"


# ------------------------------------------------------------------------------------------------ Hilfen
def version_tupel(text):
    """'0.9.516' -> (0, 9, 516); unlesbar -> ()."""
    teile = re.findall(r"\d+", str(text or ""))
    return tuple(int(t) for t in teile[:4])


def login_name(kuerzel):
    """Datenbank-Login eines Mitarbeiters: rl_ + Kürzel in Kleinbuchstaben (nur a-z, 0-9, _)."""
    k = re.sub(r"[^a-z0-9_]", "", str(kuerzel or "").strip().lower()
               .replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))
    if not k:
        raise ServerFehler("Bitte ein Kürzel eingeben (Buchstaben und Ziffern).")
    return LOGIN_PRAEFIX + k[:40]


def kuerzel_aus_login(login):
    return str(login or "")[len(LOGIN_PRAEFIX):].upper() if str(login or "").startswith(LOGIN_PRAEFIX) else ""


def platz():
    """Kennung dieses Arbeitsplatzes (Rechnername; ROHRLASER_ARBEITSPLATZ für Tests)."""
    return (os.environ.get("ROHRLASER_ARBEITSPLATZ") or socket.gethostname() or "PC").strip().upper()[:60]


def fingerabdruck(pem):
    """SHA-256 des Zertifikats (DER) in Vierergruppen, zum Vergleichen am Telefon."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    der = x509.load_pem_x509_certificate(pem.encode() if isinstance(pem, str) else pem).public_bytes(
        serialization.Encoding.DER)
    h = hashlib.sha256(der).hexdigest().upper()
    return " ".join(h[i:i + 4] for i in range(0, 32, 4))


# ------------------------------------------------------------------------------------------------ Zertifikate
def zertifikate_erzeugen(ordner, namen=()):
    """Eigene Zertifizierungsstelle und Serverzertifikat für die Rechnernamen und Adressen namen (dazu immer der
    eigene Rechnername, localhost, 127.0.0.1) unter <ordner>/Zertifikate (zertifikate.py). Der Schlüssel der
    Zertifizierungsstelle verlässt den Server-Ordner nie; die Arbeitsplätze bekommen nur ca.crt. Gibt es schon
    Zertifikate, wird nichts ersetzt (ZertifikatsFehler). Ergebnis: dict(ca=Pfad, namen, fingerabdruck)."""
    from . import zertifikate as Z
    return Z.erzeugen(ordner, namen)


# ------------------------------------------------------------------------------------------------ Server-Rechner
class ZentralerServer(pg_lokal.LokalerServer):
    """PostgreSQL auf dem Server-Rechner: Datenordner <ordner>/pg, fester Port, im Netz nur mit TLS und Passwort.
    Der Verwalter (Superuser) bleibt wie am Einzelplatz nur für Einrichtung und Wartung; sein Passwort steht in
    pg_zugang.json im Server-Ordner (unter Windows verschlüsselt)."""

    def __init__(self, ordner, bin_ordner=None, port=PORT, namen=()):
        super().__init__(ordner, bin_ordner)
        self.port = int(port)
        self.namen = tuple(namen)

    def _konfiguration(self):
        return ("\n# Rohrlaser-Kalkulation zentraler Server (Serverversion S1)\nlisten_addresses = '*'\n"
                f"port = {self.port}\nunix_socket_directories = ''\nmax_connections = {MAX_VERBINDUNGEN}\n"
                "shared_buffers = 512MB\nwork_mem = 16MB\nmaintenance_work_mem = 128MB\n"
                "fsync = on\nsynchronous_commit = on\nfull_page_writes = on\n"
                "ssl = on\nssl_cert_file = 'server.crt'\nssl_key_file = 'server.key'\n"
                "ssl_min_protocol_version = 'TLSv1.2'\npassword_encryption = 'scram-sha-256'\n"
                "idle_in_transaction_session_timeout = '10min'\ntcp_keepalives_idle = 60\n"
                + "".join(f"{k} = {v}\n" for k, v in pg_lokal.PROTOKOLL.items())
                + server_dienst.konfiguration(bibliotheken_=server_dienst.bibliotheken(self))
                + self._wal_konfiguration())

    def _wal_konfiguration(self):
        from . import server_wal        # S1: WAL-Archiv von Anfang an
        return server_wal.konfiguration(self)

    def anlegen(self):
        from . import server_wal
        server_wal.ordner(self).mkdir(parents=True, exist_ok=True)     # Annahmestelle für archive_command
        return super().anlegen()

    def starten(self, warten_s=30):
        # Performance-Audit P-07: ohne Adminrechte ist der Datenordner nicht lesbar (Rechte nach S-01). Dann nie
        # „anlegen“ oder pg_ctl versuchen: läuft der Server, ist nichts zu tun, sonst eine klare Meldung.
        if self.pg.exists() and not os.access(self.pg, os.R_OK | os.X_OK):
            if self.laeuft():
                return
            raise ServerFehler(f"Der Server-Ordner {self.pg} ist für dieses Windows-Konto nicht lesbar und der Server "
                               f"läuft nicht: den Dienst {server_dienst.DIENST_NAME} starten oder den Befehl als "
                               "Administrator ausführen.")
        ssl_pruefen(self.bin)
        super().starten(warten_s)

    def laeuft(self):
        """Läuft der Server? Systemaudit 29.11.2026 (B5-01): pg_ctl status liest <Server-Ordner>/pg; läuft PostgreSQL
        als Windows-Dienst und ist der Ordner für den Aufrufer nicht lesbar (Rechte nur Dienst/Administratoren),
        meldete es „läuft nicht“: status endete mit 1, sichern/lasttest/uebernehmen versuchten zu starten und
        scheiterten (Exit 2). Mit Dienst zählt der Dienststatus, sonst wie bisher pg_ctl; im Zweifel antwortet der
        Port am Rechner selbst."""
        if server_dienst.dienst_da():
            return server_dienst.dienst_laeuft() or _port_antwortet(self.port)
        try:
            if super().laeuft():
                return True
        except OSError:
            pass
        # Ordner nicht lesbar (Aufgaben-Konto, Rechte nach S-01): dann zählt, ob der Port antwortet
        return self.pg.exists() and not os.access(self.pg, os.R_OK | os.X_OK) and _port_antwortet(self.port)

    def _nach_initdb(self):
        from . import zertifikate as Z
        # Vorhandene Zertifikate (Reparatur, Neuinstallation über einen bestehenden Server-Ordner, zurückgeholte
        # Sicherung) bleiben: nie ein stiller Wechsel der Serveridentität (Auftrag 01.12.2026)
        if Z.pfade(self.daten)["ca"].is_file() or (self.daten / "ca.crt").is_file():
            Z.umziehen(self.daten)
            b = Z.pruefen(self.daten)
            info = dict(ca=Z.pfade(self.daten)["ca"], namen=(b.get("server") or {}).get("namen") or [],
                        fingerabdruck=(b.get("ca") or {}).get("fingerabdruck"))
        else:
            info = zertifikate_erzeugen(self.daten, self.namen)
        Z.in_pg_kopieren(self.daten, self.pg)              # PostgreSQL liest sie aus dem Datenordner
        # Zugang aus dem Netz nur verschlüsselt, mit Passwort und nur aus den freigegebenen Netzen (Paket A 29.11.);
        # ohne TLS passt keine Zeile (abgewiesen). Am Server-Rechner selbst gelten die Zeilen von initdb.
        server_dienst.hba_schreiben(self)
        self.zertifikat = info

    def _starten(self, warten_s):
        """Start: pg_hba.conf auf Stand (Netze, Verwalter nur lokal), dann über den Windows-Dienst, wenn er
        eingetragen ist, sonst wie am Einzelplatz mit pg_ctl."""
        server_dienst.hba_schreiben(self)
        self.zertifikate_vorbereiten()
        if server_dienst.dienst_da():
            server_dienst.dienst_starten(self, max(int(warten_s), 60))
            return
        try:
            super()._starten(warten_s)
        except RuntimeError as e:
            if "SSL is not supported" in str(e):
                raise ServerFehler(OHNE_SSL) from None
            raise

    def stoppen(self, art="fast"):
        if server_dienst.dienst_da():
            server_dienst.dienst_stoppen(self)
            return
        super().stoppen(art)

    def _port_waehlen(self):
        with socket.socket() as s:
            if os.name != "nt":     # Neustart: alte Verbindungen in TIME_WAIT sind kein „belegt“ (ein laufender
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)    # Server meldet weiter belegt)
            try:
                s.bind(("0.0.0.0", self.port))
            except OSError:
                raise ServerFehler(f"Port {self.port} ist auf diesem Rechner schon belegt (läuft dort ein anderes "
                                   "PostgreSQL?). Bitte einen anderen Port wählen.") from None
        return self.port

    def ca_pem(self):
        from . import zertifikate as Z
        return Z.ca_pem(self.daten)

    def zertifikate_vorbereiten(self, ausgabe=None):
        """Vor jedem Start (Auftrag 01.12.2026): alte Dateien nach Zertifikate\\ umziehen, eigene Namen und Adressen
        ergänzen (gleicher Schlüssel, gleiche CA), Kopie für PostgreSQL aktualisieren, Ablauf prüfen. Bricht den
        Start nie ab (abgelaufen oder fehlerhaft: die Arbeitsplätze bekommen eine klare Meldung). Ergebnis: Befund."""
        from . import zertifikate as Z
        try:
            return Z.vorbereiten(self.daten, self.pg if self.pg.is_dir() else None, self.namen, ausgabe)
        except Exception as e:      # noqa: BLE001 – Start nie an der Prüfung scheitern lassen
            if ausgabe:
                ausgabe(f"Zertifikate nicht geprüft: {type(e).__name__}: {e}")
            return None

    def sicherungskennwort_setzen(self, kennwort):
        """Kennwort für die verschlüsselten Serverschlüssel in der Sicherung; liegt in der Zugangsdatei des
        Server-Ordners (unter Windows mit DPAPI verschlüsselt, wie die Datenbank-Passwörter)."""
        from . import zertifikate as Z
        if len(str(kennwort or "")) < Z.KENNWORT_MIN:
            raise ServerFehler(f"Das Sicherungskennwort braucht mindestens {Z.KENNWORT_MIN} Zeichen.")
        d = self._zugang_lesen() or {}
        d["sicherung_kennwort"] = str(kennwort)
        self._zugang_schreiben(d)

    def sicherungskennwort(self):
        return (self._zugang_lesen() or {}).get("sicherung_kennwort") or None

    def zertifikate_neu_laden(self):
        """Neues Serverzertifikat in PostgreSQL übernehmen (Kopie in den Datenordner, Konfiguration neu laden);
        bestehende Verbindungen bleiben, neue nutzen das neue Zertifikat."""
        from . import zertifikate as Z
        if Z.in_pg_kopieren(self.daten, self.pg) and self.laeuft():
            with self.verwalter_verbinden() as con:
                con.execute("SELECT pg_reload_conf()")

    def verwalter_verbinden(self, datenbank="postgres"):
        """Superuser – nur für Rollen, Rechte, Serverfunktionen und Datenbanken (Katalog), nie für Programmdaten:
        Tabellen, Trigger und Sichten in der Datenbank rohrlaser gehören rohrlaser_app, und damit jeder Mitarbeiter
        mit Bearbeiten-Recht. Liest oder schreibt eine Superuser-Sitzung dort (auch nach SET ROLE, ein Trigger kann
        RESET ROLE ausführen), liefe fremder Code mit Superuser-Rechten (Systemaudit 29.11.2026, SA-02). Für
        Programmdaten: programm_verbinden()."""
        return self._verbinden(*self._verwalter(), datenbank)

    def programm_verbinden(self, datenbank=DATENBANK):
        """Programmkonto rohrlaser_app (kein Superuser, Eigentümer der Programmdaten) am Server-Rechner selbst: für
        Serverinfo, Servertabellen, Rechenaufträge und Lebenszeichen (Systemaudit 29.11.2026, SA-02)."""
        return self._verbinden(ROLLE_APP, self.passwort(), datenbank)

    def _verwalter(self):
        d = self._zugang_lesen() or {}
        return d.get("admin_benutzer", pg_lokal.VERWALTER), d.get("admin_passwort")

    def einrichten(self, name, admin_kuerzel, admin_passwort, ablage_=None):
        """Neuen Server anlegen und starten, Rollen und Servertabellen einrichten, ersten Administrator anlegen.
        Ein schon eingerichteter Server bleibt unverändert (nur gestartet). Der Ordner <Server-Ordner>/Ablage für
        die gemeinsamen Dateien wird angelegt (S3); ablage_: Pfad, unter dem die Arbeitsplätze ihn erreichen
        (Freigabe, z. B. \\\\SERVER\\Rohrlaser-Ablage). Ergebnis: Pfad der Zugangsdatei."""
        neu = not self.angelegt
        self.starten()
        # Server-Ordner aus einem abgebrochenen ersten Start von 0.9.567 (ohne Merker): Datenbank nachholen
        if self.anlegen_abschliessen():
            neu = True
        self.ablage_ordner().mkdir(parents=True, exist_ok=True)
        with self.verwalter_verbinden(DATENBANK) as con:
            rollen_einrichten(con)
        with self.programm_verbinden() as con:       # Programmdaten nie als Superuser (SA-02)
            info_einrichten(con)
            if neu or not info_lesen(con).get("name"):
                info_setzen(con, name=str(name or "Rohrlaser-Server"), eingerichtet=_jetzt(), port=str(self.port))
            if ablage_:
                ablage_setzen(con, ablage_)
        if admin_kuerzel:
            with self.verwalter_verbinden(DATENBANK) as con:
                benutzer_anlegen(con, admin_kuerzel, admin_passwort, RECHT_VERWALTER, name=admin_kuerzel)
        return self.zugang_schreiben()

    def ablage_ordner(self):
        """Ordner der gemeinsamen Dateien auf dem Server-Rechner selbst (für die Freigabe im Netz)."""
        return self.daten / ABLAGE_ORDNER

    def zugang_schreiben(self, adressen=None, ziel=None):
        """Zugangsdatei für die Arbeitsplätze (Adressen, Port, Zertifikat der Zertifizierungsstelle; kein Passwort)."""
        from . import zugang_server
        with self.programm_verbinden() as con:
            info = info_lesen(con)
            name = info.get("name") or "Rohrlaser-Server"
            kennung = zugang_server.server_kennung(con)
        adressen = list(adressen or self.namen or [socket.gethostname()])
        # installation und ablage: braucht der Entwickler-Ausweis vor der Anmeldung (zugang_server)
        inhalt = dict(format=1, art="rohrlaser-server", name=name, adressen=adressen, port=self.port,
                      datenbank=DATENBANK, ca=self.ca_pem(), fingerabdruck=fingerabdruck(self.ca_pem()),
                      erstellt=_jetzt(), installation=kennung, ablage=str(info.get("ablage") or ""))
        ziel = Path(ziel) if ziel else self.daten / ZUGANG_DATEI
        tmp = ziel.with_suffix(".neu")
        tmp.write_text(json.dumps(inhalt, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, ziel)
        return ziel


def _port_antwortet(port, adresse="127.0.0.1", timeout_s=2.0):
    """Nimmt am Rechner selbst etwas Verbindungen auf dem Port an?"""
    try:
        with socket.create_connection((adresse, int(port)), timeout=timeout_s):
            return True
    except OSError:
        return False


def grenzen_sql(login):
    """SQL-Befehle für die Grenzen eines Mitarbeiter-Logins (S3)."""
    from psycopg import sql
    i = sql.Identifier(login)
    return [sql.SQL("ALTER ROLE {} CONNECTION LIMIT " + str(int(GRENZE_VERBINDUNGEN))).format(i),
            sql.SQL("ALTER ROLE {} SET lock_timeout = {}").format(i, sql.Literal(GRENZE_SPERRE)),
            sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(i, sql.Literal(GRENZE_ABFRAGE))]


def grenzen_setzen(con, login=None):
    """Grenzen für einen Login oder (login=None) für alle Mitarbeiter-Logins rl_… setzen (als Verwalter).
    Ergebnis: Anzahl Logins. Wirkt ab der nächsten Anmeldung des Logins."""
    if login is None:
        logins = [r[0] for r in con.execute("SELECT rolname FROM pg_roles WHERE left(rolname, %s) = %s",
                                            (len(LOGIN_PRAEFIX), LOGIN_PRAEFIX)).fetchall()]
    else:
        logins = [login]
    for name in logins:
        for befehl in grenzen_sql(name):
            con.execute(befehl)
    return len(logins)


def grenzen_lesen(con, login):
    """Gesetzte Grenzen eines Logins: dict(verbindungen, lock_timeout, statement_timeout) (None = keine)."""
    r = con.execute("SELECT rolconnlimit, rolconfig FROM pg_roles WHERE rolname = %s", (login,)).fetchone()
    if r is None:
        return {}
    conf = dict(x.split("=", 1) for x in (r[1] or []))
    return dict(verbindungen=None if r[0] < 0 else int(r[0]), lock_timeout=conf.get("lock_timeout"),
                statement_timeout=conf.get("statement_timeout"))


def rollen_einrichten(con):
    """Gruppenrollen und Leserechte (als Verwalter, Datenbank rohrlaser). Mehrfach aufrufbar."""
    for rolle in (ROLLE_LESEN, ROLLE_VERWALTER):
        if not con.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (rolle,)).fetchone():
            con.execute(f'CREATE ROLE "{rolle}" NOLOGIN')
    con.execute(f'GRANT CONNECT ON DATABASE "{DATENBANK}" TO "{ROLLE_LESEN}"')
    con.execute(f'GRANT USAGE ON SCHEMA public TO "{ROLLE_LESEN}"')
    con.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA public TO "{ROLLE_LESEN}"')
    con.execute(f'GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO "{ROLLE_LESEN}"')
    con.execute(f'ALTER DEFAULT PRIVILEGES FOR ROLE "{ROLLE_APP}" IN SCHEMA public GRANT SELECT ON TABLES '
                f'TO "{ROLLE_LESEN}"')
    con.execute(f'ALTER DEFAULT PRIVILEGES FOR ROLE "{ROLLE_APP}" IN SCHEMA public GRANT SELECT ON SEQUENCES '
                f'TO "{ROLLE_LESEN}"')
    from . import server_mehrplatz          # Benutzer pflegen nur über die Serverfunktion (S2)
    server_mehrplatz.verwalter_einrichten(con)
    from . import server_rechte             # Rechtegruppen je Einzelrecht (Zugangssystem Paket E)
    server_rechte.verwalter_einrichten(con)
    server_dienst.verwalter_einrichten(con)  # Lebenszeichen, Anmeldeschutz, Sitzungen (Paket A 29.11.)
    grenzen_setzen(con)                     # S3 25.12.2026: Grenzen für alle Mitarbeiter-Logins (auch alte)


def info_einrichten(con):
    """Servertabellen (als rohrlaser_app). psycopg-Verbindung oder Verbindung dieser Schicht."""
    con.execute(f"CREATE TABLE IF NOT EXISTS {INFO} (schluessel TEXT PRIMARY KEY, wert TEXT)")
    con.execute(f"CREATE TABLE IF NOT EXISTS {NUMMERN} (bereich TEXT NOT NULL, zaehler INTEGER NOT NULL, "
                "nummer TEXT, wer TEXT, platz TEXT, zeit TEXT, PRIMARY KEY (bereich, zaehler))")


def info_lesen(con):
    try:
        return {k: w for k, w in con.execute(f"SELECT schluessel, wert FROM {INFO}").fetchall()}
    except Exception:       # noqa: BLE001 - Tabelle fehlt (Server noch nicht eingerichtet)
        return {}


def info_setzen(con, **werte):
    platzhalter = "%s" if _ist_psycopg(con) else "?"
    for k, w in werte.items():
        con.execute(f"INSERT INTO {INFO} (schluessel, wert) VALUES ({platzhalter}, {platzhalter}) "
                    "ON CONFLICT (schluessel) DO UPDATE SET wert = excluded.wert", (k, None if w is None else str(w)))


# ------------------------------------------------------------------------------------------------ Ablage (S3)
ABLAGE_ORDNER = "Ablage"        # im Server-Ordner; im Netz freigegeben, Pfad steht in der Serverinfo „ablage“
_ABLAGE_MERK = 60.0             # [s] so lange gilt der gelesene Pfad (ändert sich selten, wird oft gefragt)


def ablage(db):
    """Pfad der Ablage am Server, wie der Verwalter ihn eingetragen hat (Text, leer = keine), höchstens 60 s alt."""
    import time
    s = getattr(db, "server", None)
    if s is None:
        return ""
    merk = getattr(s, "_ablage", None)
    if merk is not None and time.monotonic() - merk[1] < _ABLAGE_MERK:
        return merk[0]
    try:
        o = str(info_lesen(db.con).get("ablage") or "").strip()
    except Exception:       # noqa: BLE001 - Verbindung weg: zuletzt gelesener Pfad gilt weiter
        return merk[0] if merk else ""
    from . import netzschutz
    if o and not netzschutz.pfad_intern(o):     # alter Eintrag außerhalb des Firmennetzes: nie benutzen
        o = ""
    s._ablage = (o, time.monotonic())
    return o


def ablage_setzen(con, pfad, db=None):
    """Pfad der Ablage am Server eintragen (Verwalter; Befehl „ablage“ oder Fenster Server). db: Sitzung, deren
    Merker sofort den neuen Pfad sieht. Ein UNC-Pfad außerhalb des Firmennetzes wird abgewiesen (Audit 02.12.2026)."""
    from . import netzschutz
    try:
        netzschutz.pfad_pruefen(pfad)
    except netzschutz.NachAussenGesperrt as e:
        raise ServerFehler(str(e)) from e
    info_setzen(con, ablage=str(pfad or "").strip())
    if db is not None and getattr(db, "server", None) is not None:
        db.server._ablage = None


def _ist_psycopg(con):
    return type(con).__module__.startswith("psycopg")


# ------------------------------------------------------------------------------------------------ Benutzer
def _pw_literal(passwort):
    from psycopg import sql
    return sql.Literal(str(passwort))


def benutzer_anlegen(con, kuerzel, passwort, recht=RECHT_BEARBEITEN, name=""):
    """Login rl_<kürzel> anlegen oder ändern (Verwalter oder angemeldeter Administrator mit CREATEROLE).
    recht: bearbeiten (arbeitet als rohrlaser_app), lesen (nur lesen), verwalter (bearbeiten + Version heben +
    Benutzer verwalten). Passwort mindestens 8 Zeichen."""
    from psycopg import sql
    if recht not in RECHTE:
        raise ServerFehler(f"Unbekanntes Recht: {recht}")
    if not passwort or len(str(passwort)) < 8:
        raise ServerFehler("Das Passwort braucht mindestens 8 Zeichen.")
    login = login_name(kuerzel)
    da = con.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (login,)).fetchone()
    zusatz = " CREATEROLE" if recht == RECHT_VERWALTER else " NOCREATEROLE"
    befehl = sql.SQL(("ALTER" if da else "CREATE") + " ROLE {} LOGIN NOINHERIT" + zusatz + " PASSWORD {}").format(
        sql.Identifier(login), _pw_literal(passwort))
    con.execute(befehl)
    grenzen_setzen(con, login)
    rechte_setzen(con, kuerzel, recht)
    if not da and recht != RECHT_LESEN:     # neuer Login: alle Rechtegruppen, das Programm grenzt sie danach ein
        from . import server_rechte
        server_rechte.alle_vergeben(con, login)
    if name:
        con.execute(sql.SQL("COMMENT ON ROLE {} IS {}").format(sql.Identifier(login), sql.Literal(str(name))))
    return login


def rechte_setzen(con, kuerzel, recht):
    from psycopg import sql
    login = login_name(kuerzel)
    soll = {RECHT_BEARBEITEN: {ROLLE_APP}, RECHT_LESEN: {ROLLE_LESEN},
            RECHT_VERWALTER: {ROLLE_APP, ROLLE_VERWALTER}}[recht]
    for rolle in (ROLLE_APP, ROLLE_LESEN, ROLLE_VERWALTER):
        mitglied = con.execute("SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid JOIN pg_roles u "
                               "ON u.oid = m.member WHERE r.rolname = %s AND u.rolname = %s",
                               (rolle, login)).fetchone() is not None
        if rolle in soll and not mitglied:
            mit_admin = sql.SQL(" WITH ADMIN OPTION") if recht == RECHT_VERWALTER else sql.SQL("")
            con.execute(sql.SQL("GRANT {} TO {}").format(sql.Identifier(rolle), sql.Identifier(login)) + mit_admin)
        elif rolle not in soll and mitglied:
            con.execute(sql.SQL("REVOKE {} FROM {}").format(sql.Identifier(rolle), sql.Identifier(login)))
    if recht == RECHT_VERWALTER:        # darf auch Leser anlegen
        con.execute(sql.SQL("GRANT {} TO {} WITH ADMIN OPTION").format(sql.Identifier(ROLLE_LESEN),
                                                                     sql.Identifier(login)))
    con.execute(sql.SQL("ALTER ROLE {} " + ("CREATEROLE" if recht == RECHT_VERWALTER else "NOCREATEROLE"))
                .format(sql.Identifier(login)))


def passwort_setzen(con, kuerzel, passwort):
    from psycopg import sql
    if not passwort or len(str(passwort)) < 8:
        raise ServerFehler("Das Passwort braucht mindestens 8 Zeichen.")
    con.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(login_name(kuerzel)),
                                                            _pw_literal(passwort)))


def benutzer_sperren(con, kuerzel, gesperrt=True):
    from psycopg import sql
    con.execute(sql.SQL("ALTER ROLE {} " + ("NOLOGIN" if gesperrt else "LOGIN")).format(
        sql.Identifier(login_name(kuerzel))))


def benutzer_liste(con):
    """[{kuerzel, login, recht, gesperrt, name}] aller Mitarbeiter-Logins."""
    zeilen = con.execute(
        "SELECT r.rolname, r.rolcanlogin, shobj_description(r.oid, 'pg_authid'), "
        f"pg_has_role(r.oid, '{ROLLE_VERWALTER}', 'MEMBER'), pg_has_role(r.oid, '{ROLLE_APP}', 'MEMBER'), "
        f"pg_has_role(r.oid, '{ROLLE_LESEN}', 'MEMBER') FROM pg_roles r WHERE r.rolname LIKE 'rl\\_%' "
        "ORDER BY r.rolname").fetchall()
    out = []
    for login, darf, name, verw, app, lesen in zeilen:
        recht = RECHT_VERWALTER if verw and app else RECHT_BEARBEITEN if app else RECHT_LESEN if lesen else ""
        out.append(dict(kuerzel=kuerzel_aus_login(login), login=login, recht=recht, gesperrt=not darf,
                        name=name or ""))
    return out


# ------------------------------------------------------------------------------------------------ Zugangsdatei
def zugangsdatei_lesen(pfad):
    """Inhalt der Zugangsdatei *.rlserver (geprüft) oder ServerFehler."""
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ServerFehler(f"Die Zugangsdatei {pfad} lässt sich nicht lesen: {e}") from e
    if d.get("art") != "rohrlaser-server" or not d.get("ca") or not d.get("adressen"):
        raise ServerFehler(f"{pfad} ist keine Zugangsdatei des Rohrlaser-Servers.")
    d["fingerabdruck"] = fingerabdruck(d["ca"])         # nachgerechnet, nicht aus der Datei übernommen
    return d


# ------------------------------------------------------------------------------------------------ Arbeitsplatz
def merk_werte(zugang, adresse=None, kuerzel="", vorher=None):
    """Werte der Merkdatei für art=server aus einer gelesenen Zugangsdatei."""
    return dict(art=ART, name=zugang.get("name", ""), host=adresse or zugang["adressen"][0],
                adressen=json.dumps(zugang["adressen"]), port=str(zugang.get("port", PORT)),
                datenbank=zugang.get("datenbank", DATENBANK), ca=CA_DATEI, fingerabdruck=zugang["fingerabdruck"],
                kuerzel=kuerzel or "", seit=_jetzt(), vorher=json.dumps(vorher or {}, ensure_ascii=False),
                installation=str(zugang.get("installation") or ""), ablage=str(zugang.get("ablage") or ""))


def ca_pfad(merk_pfad, merk):
    return Path(merk_pfad).resolve().parent / (merk.get("ca") or CA_DATEI)


def verbinden_einrichten(merk_pfad, zugang, adresse=None, kuerzel="", platz_name=""):
    """Arbeitsplatz auf den Server umstellen: Zertifikat ablegen, Merkdatei mit art=server schreiben. Die bisherige
    Merkdatei (lokales PostgreSQL) bleibt als 'vorher' darin, ihre Daten bleiben unverändert im Ordner Daten/pg
    (zurück_lokal stellt sie wieder her). Die alte Merkdatei kommt zusätzlich als Kopie *.lokal daneben."""
    from . import datenspeicher
    merk_pfad = Path(merk_pfad)
    vorher = datenspeicher.merkdatei_lesen(merk_pfad) or {}
    if vorher.get("art") == ART:
        vorher = json.loads(vorher.get("vorher") or "{}")
    (merk_pfad.resolve().parent / CA_DATEI).write_text(zugang["ca"], encoding="ascii")
    if merk_pfad.exists() and (datenspeicher.merkdatei_lesen(merk_pfad) or {}).get("art") != ART:
        kopie = merk_pfad.with_name(merk_pfad.name + ".lokal")
        kopie.write_bytes(merk_pfad.read_bytes())
    werte = merk_werte(zugang, adresse, kuerzel, vorher)
    if platz_name:
        werte["platz_name"] = " ".join(str(platz_name).split())[:60]
    tmp = datenspeicher._merkdatei_schreiben(merk_pfad, werte)
    os.replace(tmp, merk_pfad)


def zurueck_lokal(merk_pfad):
    """Arbeitsplatz wieder lokal betreiben (die lokalen Daten sind unverändert). False, wenn es keine gab."""
    from . import datenspeicher
    merk_pfad = Path(merk_pfad)
    m = datenspeicher.merkdatei_lesen(merk_pfad) or {}
    if m.get("art") != ART:
        return False
    vorher = json.loads(m.get("vorher") or "{}")
    if not vorher:
        return False
    tmp = datenspeicher._merkdatei_schreiben(merk_pfad, vorher)
    os.replace(tmp, merk_pfad)
    abmelden()
    return True


_anmeldung = {}


def anmelden(kuerzel, passwort):
    """Anmeldedaten für den nächsten Verbindungsaufbau merken (nur im Speicher)."""
    _anmeldung.clear()
    _anmeldung.update(kuerzel=str(kuerzel or "").strip().upper(), passwort=str(passwort or ""))


def abmelden():
    _anmeldung.clear()


def angemeldet():
    return _anmeldung.get("kuerzel") or ""


class Sitzung:
    """Ergebnis der Anmeldung am Server (hängt an der Verbindung als v.server und an Datenbank.server)."""

    def __init__(self, **w):
        self.kuerzel = w.get("kuerzel", "")
        self.login = w.get("login", "")
        self.rolle = w.get("rolle", ROLLE_LESEN)
        self.verwalter = bool(w.get("verwalter"))
        self.zustand = w.get("zustand", OK)
        self.meldung = w.get("meldung", "")
        self.name = w.get("name", "")
        self.host = w.get("host", "")
        self.port = w.get("port", PORT)
        self.pflicht = w.get("pflicht", "")
        self.platz = w.get("platz") or platz()
        self.platz_name = w.get("platz_name", "")       # Anzeigename aus dem Arbeitsplatz-Assistenten (Paket C)

    @property
    def nur_lesen(self):
        return self.rolle == ROLLE_LESEN or self.zustand in (VERALTET, VORAUS)

    @property
    def pflegen(self):
        """Darf und soll diese Sitzung die Datenpflege (Tabellen, Ergänzungen) ausführen?"""
        return self.zustand in (NEU, HEBEN)

    def text(self):
        recht = "Verwalter" if self.verwalter else "nur lesen" if self.nur_lesen else "bearbeiten"
        return (f"Server {self.name or self.host} ({self.host}:{self.port}), angemeldet als {self.kuerzel} "
                f"({recht}), Arbeitsplatz {self.platz}, Serverversion {self.pflicht or '–'}")


def zustand_bestimmen(pflicht, schema_server, programm, schema_programm, verwalter):
    """(Zustand, Meldung) aus Pflichtversion/Schema des Servers und eigener Version/Schema. ServerFehler, wenn
    dieser Arbeitsplatz gar nicht öffnen darf."""
    if not pflicht:
        if verwalter:
            return NEU, "Der Server ist neu: die Datenbank wird jetzt eingerichtet."
        raise ServerFehler("Der Server ist noch nicht eingerichtet. Zuerst muss sich ein Administrator mit dem "
                           "Programm anmelden.")
    p, ich = version_tupel(pflicht), version_tupel(programm)
    if p == ich:
        return OK, ""
    s_server = int(schema_server or 0)
    if ich > p and verwalter:
        return HEBEN, (f"Der Server läuft mit Version {pflicht}, dieses Programm ist {programm}. Der Server wird "
                       f"auf {programm} gehoben; danach müssen alle Arbeitsplätze aktualisieren.")
    if s_server != int(schema_programm):
        if ich < p:
            raise ServerFehler(f"Der Server verlangt Version {pflicht}, dieses Programm ist {programm}. Bitte das "
                               "Programm aktualisieren (Hilfe → Update-Center oder Update-Datei vom Administrator).")
        raise ServerFehler(f"Dieses Programm ({programm}) ist neuer als der Server ({pflicht}). Erst muss ein "
                           "Administrator mit dieser Version den Server umstellen.")
    if ich < p:
        return VERALTET, (f"Der Server verlangt Version {pflicht}, dieses Programm ist {programm}: nur Ansehen, "
                          "Ändern ist gesperrt, bis das Programm aktualisiert ist.")
    return VORAUS, (f"Dieses Programm ({programm}) ist neuer als der Server ({pflicht}): nur Ansehen, bis ein "
                    "Administrator den Server umgestellt hat.")


def _probe(z, passwort):
    """Anmeldung prüfen: Rechte und Serverangaben lesen (eigene kurze Verbindung, ohne Rolle)."""
    import psycopg
    werte = dict(host=z["host"], port=int(z["port"]), dbname=z["datenbank"], user=z["benutzer"], password=passwort,
                 sslmode=z["sslmode"], sslrootcert=z["sslrootcert"], application_name=ANWENDUNG,
                 connect_timeout=int(z.get("verbinden_s", 8)), **db_verbindung.NETZ_ZEITLIMITS)
    from . import netzschutz            # libpq läuft nicht über Python-Sockets: Ziel vorher prüfen (Audit 02.12.2026)
    try:         # geprüfte Adresse mitgeben: libpq löst den Namen nicht ein zweites Mal auf (Audit SYS-005)
        hostaddr = netzschutz.ziel_pruefen(werte["host"], werte["port"])
    except (netzschutz.NachAussenGesperrt, netzschutz.ZielUnbekannt) as e:
        raise ServerFehler(str(e)) from e
    if hostaddr:
        werte["hostaddr"] = hostaddr
    try:
        con = psycopg.connect(autocommit=True, **werte)
    except psycopg.OperationalError as e:
        text = str(e)
        if "password authentication failed" in text or "Passwort-Authentifizierung" in text:
            raise AnmeldeFehler("Kürzel oder Passwort stimmt nicht.") from e
        if "not permitted to log in" in text or "darf sich nicht anmelden" in text:
            raise AnmeldeFehler("Dieser Benutzer ist am Server gesperrt.") from e
        if "rejects connection" in text or "weist Verbindung" in text:
            raise AnmeldeFehler("Der Server lässt diese Anmeldung gerade nicht zu: nach zu vielen Fehlversuchen ist "
                                "das Kürzel oder dieser Arbeitsplatz kurz gesperrt (1 bis 60 Minuten), oder der "
                                "Zugang ist nur am Server-Rechner erlaubt. Bitte später erneut versuchen oder den "
                                "Administrator fragen.") from e
        if "no pg_hba.conf entry" in text or "kein pg_hba.conf-Eintrag" in text:
            raise AnmeldeFehler("Dieser Arbeitsplatz liegt nicht im freigegebenen Netz des Servers. Der Administrator "
                                "kann das Netz freigeben (Server-Befehl „netz“).") from e
        if "certificate" in text.lower() or "zertifikat" in text.lower() or "SSL" in text \
                or "host name" in text.lower():
            from . import zertifikate as Z
            ursache = None
            if "verify failed" in text.lower():     # libpq nennt den Grund oft nicht: Zertifikat selbst ansehen
                with contextlib.suppress(Exception):
                    ursache = Z.ursache_ermitteln(z["host"], z["port"], z.get("sslrootcert") or "")
            art, klar = Z.verbindungsfehler_text(text, z["host"], ursache)
            f = ZertifikatFehler(klar + " (" + text.splitlines()[0] + ")")
            f.art = art
            raise f from e
        raise db_verbindung.VerbindungWeg(f"Keine Verbindung zum Server {z['host']}:{z['port']} – läuft der "
                                          f"Server-Rechner, ist das Netzwerk da? ({text.splitlines()[0]})") from e
    try:
        app, lesen, verw = con.execute(
            "SELECT pg_has_role(session_user, %s, 'MEMBER'), pg_has_role(session_user, %s, 'MEMBER'), "
            "pg_has_role(session_user, %s, 'MEMBER')", (ROLLE_APP, ROLLE_LESEN, ROLLE_VERWALTER)).fetchone()
        info = {}
        if app or lesen:
            con.execute(f'SET ROLE "{ROLLE_APP if app else ROLLE_LESEN}"')
            with contextlib.suppress(Exception):
                info = dict(con.execute(f"SELECT schluessel, wert FROM {INFO}").fetchall())
            with contextlib.suppress(Exception):
                info["_schema"] = str(db_verbindung.schema_version(_PsycopgHuelle(con)))
        return bool(app), bool(lesen), bool(verw), info
    finally:
        con.close()


class _PsycopgHuelle:
    """Minimale Hülle, damit db_verbindung.schema_version eine rohe psycopg-Verbindung lesen kann."""
    art = "postgres"

    def __init__(self, con):
        self.con = con

    def execute(self, sql, werte=()):
        return self.con.execute(db_verbindung.nach_postgres(sql), werte or None)


def zugang(merk_pfad, merk, kuerzel):
    return dict(art="postgres", host=merk["host"], port=int(merk.get("port") or PORT),
                datenbank=merk.get("datenbank") or DATENBANK, benutzer=login_name(kuerzel), sslmode="verify-full",
                sslrootcert=str(ca_pfad(merk_pfad, merk)), anwendung=ANWENDUNG)


def oeffnen(merk_pfad, merk=None, programm=None, schema=None):
    """Verbindung zum zentralen Server für den angemeldeten Mitarbeiter. Ergebnis: PostgresVerbindung mit
    v.server (Sitzung). AnmeldungFehlt/AnmeldeFehler/ZertifikatFehler/ServerFehler/VerbindungWeg."""
    from . import VERSION, datenspeicher
    merk = merk or datenspeicher.merkdatei_lesen(merk_pfad) or {}
    if merk.get("art") != ART:
        raise ServerFehler("Dieser Arbeitsplatz ist nicht auf den Server eingestellt.")
    k = _anmeldung.get("kuerzel")
    if not k:
        raise AnmeldungFehlt("Bitte am Server anmelden.")
    if not ca_pfad(merk_pfad, merk).is_file():
        raise ZertifikatFehler("Das Zertifikat des Servers fehlt auf diesem Arbeitsplatz. Bitte die Zugangsdatei "
                               "neu einlesen.")
    z = zugang(merk_pfad, merk, k)
    pw = _anmeldung.get("passwort")
    app, lesen, verw, info = _probe(z, pw)
    if not (app or lesen):
        raise AnmeldeFehler(f"Der Benutzer {k} hat am Server keine Rechte (weder bearbeiten noch lesen).")
    if programm is None:
        programm = VERSION
    if schema is None:
        from .datenbank import SCHEMA_VERSION as schema
    zustand, meldung = zustand_bestimmen(info.get("programm"), info.get("_schema") or info.get("schema"), programm,
                                         schema, verw and app)
    if zustand == HEBEN and heben_fragen is not None and not heben_fragen(meldung):
        if int(info.get("_schema") or info.get("schema") or 0) != int(schema):
            raise ServerFehler(f"Ohne Umstellung des Servers kann diese Version ({programm}) die Daten nicht öffnen "
                               "(anderer Aufbau der Datenbank).")
        zustand, meldung = VORAUS, (f"Der Server bleibt auf Version {info.get('programm')}; dieses Programm "
                                    f"({programm}) öffnet nur zum Ansehen.")
    s = Sitzung(kuerzel=k, login=z["benutzer"], rolle=ROLLE_APP if app else ROLLE_LESEN, verwalter=verw and app,
                zustand=zustand, meldung=meldung, name=info.get("name") or merk.get("name", ""), host=z["host"],
                port=z["port"], pflicht=info.get("programm", ""), platz_name=merk.get("platz_name", ""))
    z["rolle"] = s.rolle
    v = db_verbindung.PostgresVerbindung(z, passwort=pw, nur_lesen=s.nur_lesen)
    v.server = s
    return v


def anmeldung_pruefen(merk_pfad, kuerzel, passwort, merk=None, zugang_=None):
    """Kürzel und Passwort am Server prüfen (kurze eigene Verbindung). Ergebnis: dict(recht, name, programm) oder
    AnmeldeFehler/ZertifikatFehler/VerbindungWeg. zugang_: gelesene Zugangsdatei (beim Einrichten, vor der
    Merkdatei) mit Adresse merk['host']."""
    from . import datenspeicher
    merk = merk or datenspeicher.merkdatei_lesen(merk_pfad) or {}
    z = zugang(merk_pfad, merk, kuerzel)
    tmp = None
    if zugang_ is not None:             # Zertifikat aus der Zugangsdatei (noch nicht abgelegt)
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False, encoding="ascii") as f:
            f.write(zugang_["ca"])
            tmp = f.name
        z["sslrootcert"] = tmp
    try:
        app, lesen, verw, info = _probe(z, passwort)
    finally:
        if tmp:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
    if not (app or lesen):
        raise AnmeldeFehler(f"Der Benutzer {kuerzel} hat am Server keine Rechte.")
    recht = RECHT_VERWALTER if verw and app else RECHT_BEARBEITEN if app else RECHT_LESEN
    return dict(recht=recht, name=info.get("name", ""), programm=info.get("programm", ""),
                ablage=str(info.get("ablage") or ""), installation=str(info.get("installation") or ""))


heben_fragen = None     # Oberfläche: Funktion(meldung) -> True/False, bevor ein Verwalter den Server anhebt


def pflege_fertig(con, programm, schema):
    """Nach erfolgreicher Datenpflege (Administrator): Server auf diese Version setzen."""
    info_einrichten(con)
    from . import server_mehrplatz
    server_mehrplatz.einrichten(con)        # Anwesenheit, Reservierungen, Live-Meldungen, Protokoll (S2)
    from . import server_auftraege
    server_auftraege.einrichten(con)        # Aufträge an den Server-Dienst (nur Infrastruktur, 02.12.2026)
    from . import server_zusammenarbeit
    server_zusammenarbeit.einrichten(con)   # Übergaben, Anfragen, Notizen (S4b)
    server_dienst.einrichten(con)           # Lebenszeichen, Anmeldeschutz, Abmeldungen (Paket A 29.11.)
    from . import anfragen_db
    anfragen_db.server_einrichten(con)      # Anfrage-Akten in der Datenbank (0.9.615)
    info_setzen(con, programm=programm, schema=schema, pflege=programm, gehoben=_jetzt(),
                gehoben_von=angemeldet())
    from . import server_rechte
    server_rechte.system_schutz_einrichten(con)     # Systemtabellen, Protokolle (Systemaudit 03.12.2026, SYS-001)


# ------------------------------------------------------------------------------------------------ Einstellungen
# Welche Einstellungen gelten im Serverbetrieb für die ganze Firma, welche je Arbeitsplatz, welche je Benutzer?
# Grundsatz wie beim Abgleich über den gemeinsamen Ordner: was dort geteilt wurde (teilen.EINSTELLUNGEN_GETEILT),
# Admin-Vorgaben und Merker der Datenpflege gelten für alle; Anzeige-, Ordner- und Gerätewerte je Arbeitsplatz;
# Name, Signatur und Ansicht je Benutzer (ein Mitarbeiter nimmt sie an jeden Platz mit).
PLATZ_PRAEFIX = "@platz:"
BENUTZER_PRAEFIX = "@benutzer:"
BENUTZER_SCHLUESSEL = {"benutzer_name", "benutzer_email", "benutzer_telefon", "anfrage_signatur",
                       "anfrage_outlook_signatur", "material_favoriten", "ansicht_thema", "ansicht_schrift",
                       "ansicht_dichte", "ansicht_hilfe", "eingabe_richtung", "auftrag_schritte", "angebote_zeitraum"}
FIRMA_EXTRA = {"rp_eigene", "rp_stand", "online_vorgabe", "online_dateien", "versand_absender", "rahmen_aktiv",
               "kunden_letzte_nummer", "rahmen_letzte_nummer", "letzte_ab_nummer", "auftraege_migriert",
               "zeichnungen_entfernt", "stammdaten_herkunft", "hub_ab_weg_zurueck", "programmierung_teil",
               "kategorien", "passwort", "admin_liste", "admin_seiten", "admin_verlauf", "admin_vorgaben_stand"}
FIRMA_ENDUNGEN = ("_stand", "_zurueck", "_merker")


def _firma_namen():
    from . import admin_signatur, teilen
    return set(teilen.EINSTELLUNGEN_GETEILT) | set(admin_signatur.RECHTE) | FIRMA_EXTRA


_FIRMA = None


def bereich(name):
    """'firma', 'platz' oder 'benutzer' für eine Einstellung im Serverbetrieb."""
    global _FIRMA
    if name in BENUTZER_SCHLUESSEL:
        return "benutzer"
    if _FIRMA is None:
        _FIRMA = _firma_namen()
    if name in _FIRMA or name.endswith(FIRMA_ENDUNGEN):
        return "firma"
    return "platz"


def gespeicherter_name(sitzung, name):
    """Name der Zeile in der Tabelle einstellungen für diese Einstellung dieser Sitzung."""
    b = bereich(name)
    if b == "platz":
        return f"{PLATZ_PRAEFIX}{sitzung.platz}:{name}"
    if b == "benutzer":
        return f"{BENUTZER_PRAEFIX}{sitzung.kuerzel}:{name}"
    return name


def sicht(sitzung, texte):
    """Gespeicherte Einstellungen {name: json} so, wie diese Sitzung sie sieht: Firmenwerte, darüber die eigenen
    Arbeitsplatz- und Benutzerwerte; fremde Plätze/Benutzer unsichtbar. Werte je Platz/Benutzer, die nur als
    Firmenwert gespeichert sind (aus der Übernahme der lokalen Daten), gelten nicht: sonst bekäme jeder Platz die
    Ordner und das Kürzel des Administrators."""
    eigen_p = f"{PLATZ_PRAEFIX}{sitzung.platz}:"
    eigen_b = f"{BENUTZER_PRAEFIX}{sitzung.kuerzel}:"
    out, ueber = {}, {}
    for n, w in texte.items():
        if n.startswith("@"):
            if n.startswith(eigen_p):
                ueber[n[len(eigen_p):]] = w
            elif n.startswith(eigen_b):
                ueber[n[len(eigen_b):]] = w
            continue
        if bereich(n) == "firma":
            out[n] = w
    out.update(ueber)
    out["benutzer_kuerzel"] = json.dumps(sitzung.kuerzel)       # wer angemeldet ist, ist der Bearbeiter
    return out


# ------------------------------------------------------------------------------------------------ Nummern
def nummer_vergeben(db, bereich_, hoechster, format_, jahr, vergeben=None, zusatz=""):
    """Nächste Nummer eines Bereichs (Angebote, AB-Nummern) in einer Transaktion, für alle Arbeitsplätze eindeutig
    und nie zweimal (auch nicht nach Löschen). hoechster: höchster schon benutzter Zählerstand in den Daten;
    format_(jahr, n) -> Nummer; vergeben(nr) -> schon in Benutzung?"""
    s = db.server
    with db.con:
        db.con.beginnen()       # die Sperre gilt bis zum Ende der Transaktion (SELECT allein liefe sofort durch)
        db.con.execute(f"SELECT pg_advisory_xact_lock({NUMMER_SPERRE})")
        r = db.con.execute(f"SELECT MAX(zaehler) FROM {NUMMERN} WHERE bereich = ?", (bereich_,)).fetchone()
        n = max(int(r[0] or 0), int(hoechster or 0))
        while True:
            n += 1
            nr = format_(jahr, n)
            if vergeben is None or not vergeben(nr):
                break
        db.con.execute(f"INSERT INTO {NUMMERN} (bereich, zaehler, nummer, wer, platz, zeit) VALUES (?, ?, ?, ?, ?, ?)",
                       (bereich_, n, nr, s.kuerzel if s else "", s.platz if s else platz(), _jetzt() + zusatz))
    return nr


# ------------------------------------------------------------------------------------------------ Befehle
def _server_code(s):
    from . import zertifikate as Z
    return Z.server_code(fingerabdruck(s.ca_pem()))


def _zertifikate_befehl(s, a, ausgabe):
    """Server-Befehl „zertifikate“: ohne Zusatz Status; --adresse ergänzt Namen (gleicher Schlüssel), --erneuern
    stellt ein neues Serverzertifikat aus (gleiche CA), --importieren spielt eine Firmen-PKI ein."""
    from . import zertifikate as Z
    with contextlib.suppress(OSError):
        Z.umziehen(s.daten)
    geaendert = False
    if a.importieren:
        if not (a.ca and a.zertifikat and a.schluessel):
            raise ServerFehler("Bitte --ca CA.pem --zertifikat SERVER.pem --schluessel SERVER.key angeben.")
        Z.importieren(s.daten, Path(a.ca).read_bytes(), Path(a.zertifikat).read_bytes(),
                      Path(a.schluessel).read_bytes(), ersetzen=a.ersetzen)
        ausgabe("Zertifikate der Firmen-PKI übernommen." + (" Die Zertifizierungsstelle ist neu: neue Zugangsdatei "
                                                            "an alle Arbeitsplätze (Befehl zugang)." if a.ersetzen else ""))
        geaendert = True
    elif a.erneuern:
        Z.erneuern(s.daten, a.adresse)
        ausgabe("Serverzertifikat erneuert (neuer Schlüssel, gleiche Zertifizierungsstelle, 5 Jahre). Die "
                "Arbeitsplätze brauchen nichts Neues.")
        geaendert = True
    elif a.adresse:
        neu = Z.adressen_ergaenzen(s.daten, a.adresse)
        ausgabe(("Ergänzt: " + ", ".join(neu)) if neu else "Alle Adressen stehen schon im Serverzertifikat.")
        geaendert = bool(neu)
    if geaendert:
        try:
            s.zertifikate_neu_laden()
        except Exception as e:      # noqa: BLE001 – Server aus: übernimmt es beim nächsten Start
            ausgabe(f"Der Server übernimmt das neue Zertifikat beim nächsten Start ({type(e).__name__}).")
    ausgabe(Z.bericht(Z.pruefen(s.daten, a.adresse or ())))


HILFE = """Rohrlaser-Server (Serverversion) – Befehle auf dem Server-Rechner:

  einrichten --ordner ORDNER --admin KÜRZEL [--name NAME] [--port 5432] [--adresse NAME_ODER_IP ...]
      neuen Server anlegen (PostgreSQL, Zertifikat, Rollen, erster Administrator) und die Zugangsdatei
      Arbeitsplatz-Zugang.rlserver im Ordner schreiben; das Passwort wird abgefragt
  starten --ordner ORDNER      Server starten (z. B. per Aufgabenplanung beim Hochfahren)
  stoppen --ordner ORDNER      Server sauber beenden
  status --ordner ORDNER       läuft er, Version, Verbindungen, Benutzer
  benutzer --ordner ORDNER --kuerzel KÜRZEL [--recht bearbeiten|lesen|verwalter] [--name NAME] [--sperren]
      Mitarbeiter anlegen oder ändern (Passwort wird abgefragt, außer bei --sperren)
  zugang --ordner ORDNER [--adresse NAME_ODER_IP ...]   Zugangsdatei neu schreiben
  ablage --ordner ORDNER [--pfad \\\\SERVER\\FREIGABE]
      Ablage für die gemeinsamen Dateien (Angebotsordner, Anfrage-Akten, Austausch, Updates): ohne --pfad
      anzeigen, mit --pfad eintragen (so, wie die Arbeitsplätze den Ordner <ORDNER>\\Ablage im Netz erreichen)
  anfragen --ordner ORDNER [--rueckweg]
      Anfrage-Akten in der Datenbank (seit 0.9.615): Stand der einmaligen Übernahme aus den Aktenordnern anzeigen;
      --rueckweg schreibt Kopf und Verlauf aus der Datenbank in die Aktenordner zurück, danach arbeiten alle
      Arbeitsplätze wieder mit den Ordnern
  dienst-laufen --ordner ORDNER [--einmal]
      Server-Dienst starten (per Aufgabenplanung „Rohrlaser-Server Dienst“ beim Hochfahren): Lebenszeichen,
      Anmeldeschutz, Netzfreigabe, Aufträge der Verwalter (Server aktualisieren, lokale Daten übertragen); läuft,
      bis er beendet wird (--einmal: eine Runde). Er rechnet nie: STEP-Messung und Kalkulation nur am Arbeitsplatz
  altlasten --ordner ORDNER [--loeschen]
      Reste des früheren Rechnens am Server (bis 0.9.612) anzeigen: Tabellen server_rechenauftraege/server_rechner,
      Ordner STEP-Cache und _Rechnen in der Ablage; mit --loeschen nach einer Sicherung mit Rücksicherungsprobe
      kontrolliert entfernen (nur wenn kein alter Rechner-Dienst mehr läuft)
  rechnen   gibt es nicht mehr (Rechnen nur am Arbeitsplatz); startet zum Übergang den Server-Dienst wie
      dienst-laufen und meldet das (alte Aufgabe „Rohrlaser-Server Rechner“ im Assistenten neu einrichten)
  uebernehmen --ordner ORDNER --datei EXPORT.zip|SICHERUNG.db [--ersetzen]
      bisherige Daten (Export oder Sicherung des Haupt-PCs nach dem letzten Abgleich) verlustfrei in den Server:
      alles in einer Transaktion, danach jede Tabelle Zeile für Zeile mit der Quelle verglichen; Kopien der
      Angebote der Kollegen werden deren Angebote. Stehen schon Angebote am Server, nur mit --ersetzen
  dazunehmen --ordner ORDNER --datei EXPORT.zip --kuerzel KÜRZEL
      eigene Angebote eines weiteren PCs dazu (neuere Fassung des Bearbeiters ersetzt, neue kommen dazu, geprüft)
  vergleichen --ordner ORDNER --datei EXPORT.zip   Server und Quelle Zeile für Zeile vergleichen (nur lesen)
  lasttest --ordner ORDNER [--plaetze 25] [--runden 10]
      Lastprobe: so viele Arbeitsplätze arbeiten gleichzeitig (Probe-Logins, werden danach entfernt); misst die
      Antwortzeiten und prüft Reservierungen und Verbindungen
  sichern --ordner ORDNER [--behalten 14] [--anlass vor_Update]
      Sicherung mit Rücksicherungsprobe nach ORDNER\\Sicherung (per Aufgabenplanung mittags und abends), mit der
      Ablage und den Server-Einstellungen, danach Kopie aufs zweite Ziel; ältere tägliche Sicherungen über
      --behalten hinaus werden gelöscht (je Woche und Monat bleibt eine); Ergebnis im Windows-Ereignisprotokoll
  sicherungsziel --ordner ORDNER [--pfad \\\\NAS\\FREIGABE]
      zweites Ziel für jede Sicherung (NAS, anderer Rechner): ohne --pfad anzeigen, mit --pfad eintragen,
      --pfad "" entfernt es
  sicherungen --ordner ORDNER    vorhandene Serversicherungen anzeigen
  zurueckholen --ordner ORDNER --datei SICHERUNG.pgdump [--mit-zertifikat] [--ohne-ablage]
      Server auf den Stand einer Sicherung setzen (vorher wird der jetzige Stand gesichert, die Sicherung erst
      eingespielt und geprüft, dann getauscht), die Ablage ebenso; auch zum Umzug auf einen neuen Server-Rechner
      (--mit-zertifikat: Zertifikate und Zugangsdatei aus der Sicherung, die Arbeitsplätze verbinden sich ohne
      neue Zugangsdatei)
  zurueckholen --ordner ORDNER --zeitpunkt "JJJJ-MM-TT HH:MM" [--nur-abbild]
      Datenbank auf den Stand zu einem Zeitpunkt (Basissicherung + WAL-Archiv, Ortszeit des Servers); erst
      nachgespielt und geprüft, dann wie oben getauscht (--nur-abbild: nur das geprüfte Abbild schreiben)
  wal --ordner ORDNER [--basis]
      Zustand des WAL-Archivs und der Basissicherungen; --basis: jetzt eine Basissicherung mit Probe
  dienst --ordner ORDNER [--entfernen] [--konto KONTO]
      Datenbank als Windows-Dienst „Rohrlaser-Datenbank“ eintragen (startet automatisch, nach einem Absturz neu;
      Vorgabe Konto NetworkService) bzw. austragen (Daten bleiben)
  netz --ordner ORDNER [--netz samenet|192.168.1.0/24|alle ...]
      Netze, aus denen sich Arbeitsplätze anmelden dürfen (Vorgabe samenet = Netze dieses Rechners)
  sitzungen --ordner ORDNER    Verbindungen der Mitarbeiter am Server anzeigen
  abmelden --ordner ORDNER --kuerzel KÜRZEL [--grund TEXT]
      Mitarbeiter abmelden: Verbindungen trennen, sein Programm schließt sich beim nächsten Puls
  schutz --ordner ORDNER [--entsperren KÜRZEL_ODER_ADRESSE]
      Sperren des Anmeldeschutzes anzeigen bzw. aufheben (nach 5 Fehlversuchen je Kürzel, 20 je Adresse)
  rollback --ordner ORDNER [--datei SICHERUNG.pgdump] [--ohne-ablage]
      Server auf den Stand vor dem letzten Update zurück (letzte gute Sicherung „vor-update“; der jetzige Stand wird
      vorher noch gesichert); danach die Arbeitsplätze im Update-Center auf die vorige Version zurückstellen
  deinstallieren --ordner ORDNER [--pfad KOPIE_DER_SICHERUNG] [--ohne-sicherung]
      Einrichtung entfernen: erst sichern, dann Dienst, Aufgaben, Firewall-Regeln und Freigabe austragen; die Daten
      bleiben im Server-Ordner. Löschen der Daten nur mit --daten-loeschen --bestaetigung "DATEN LÖSCHEN" und einer
      Kopie der Sicherung außerhalb des Server-Ordners (--pfad)
  update --ordner ORDNER --datei UPDATE.rlupdate
      Server direkt am Server-Rechner aus einer Update-Datei aktualisieren (USB-Stick, lokale Platte): prüft
      Signatur und Inhalt, sichert mit Rücksicherungsprobe, tauscht mit Journal und Rückweg, startet Dienst und
      den Server-Dienst neu. Kein Internet; derselbe Ablauf wie „Server aktualisieren …“ am Arbeitsplatz
  zertifikate --ordner ORDNER [--adresse NAME_ODER_IP ...] [--erneuern]
      Zertifikate des Servers prüfen und anzeigen (gültig bis, Fingerabdruck, Server-Code, Namen, Schlüssel,
      Rechte); --adresse ergänzt Namen oder Adressen im Serverzertifikat (gleicher Schlüssel, die Arbeitsplätze
      merken nichts); --erneuern stellt ein neues Serverzertifikat aus (gleiche Zertifizierungsstelle, 5 Jahre)
  zertifikate --ordner ORDNER --importieren --ca CA.pem --zertifikat SERVER.pem --schluessel SERVER.key [--ersetzen]
      Zertifikat der Firmen-PKI einspielen (geprüft: Schlüssel, Kette, Gültigkeit); eine andere
      Zertifizierungsstelle als bisher nur mit --ersetzen (danach neue Zugangsdatei an alle Arbeitsplätze)
  hauptversion --ordner ORDNER [--neu-bin PFAD [--umstellen] | --zurueck [--alt-bin PFAD]]
      PostgreSQL-Version (laufend, Programme, Datenordner); mit --neu-bin: Wechsel der Hauptversion prüfen
      (Pflichtsicherung, pg_upgrade --check und Kopie in pg-neu, Probe; der Server läuft danach weiter wie vorher);
      --umstellen erst, wenn die Programme des Servers die neue Version haben; --zurueck: Rückweg
  sicherungskennwort --ordner ORDNER
      Kennwort, mit dem die privaten Serverschlüssel in jeder Sicherung verschlüsselt werden (ohne Kennwort
      enthält die Sicherung nur die öffentlichen Zertifikate); wird abgefragt, verschlüsselt im Server-Ordner
  aufgaben --ordner ORDNER [--uhrzeit 22:30] [--konto DOMÄNE\\NAME] [--nur-angemeldet]
      Windows-Aufgabenplanung: Server und Server-Dienst beim Hochfahren starten, zu den Uhrzeiten sichern; verpasste
      Sicherungen werden nachgeholt (unter dem Konto, das den Server eingerichtet hat; sein Windows-Passwort wird
      abgefragt)
  bericht --ordner ORDNER [--pfad ZIELORDNER] [--anonym]
      Serverbericht, nur lesend: Verbindungen je Login, lange Abfragen, Sperren, Tabellen und Indizes, Kennzahlen,
      Dienst, Sicherung, Spiegel-Abrufe je Tag, WAL-Ordner; als ZIP (Vorgabe <Server-Ordner>\\Berichte);
      --anonym ersetzt Kürzel, Adressen und Rechnernamen durch Prüfwerte
"""


def main(argv=None, eingabe=None, ausgabe=print):
    """Befehlszeile (python -m rohrlaser.server_betrieb … oder Rohrlaser-Kalkulation.exe --server …)."""
    import argparse
    import getpass
    p = argparse.ArgumentParser(prog="rohrlaser-server", description=HILFE,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("befehl", choices=("einrichten", "starten", "stoppen", "status", "benutzer", "zugang", "ablage",
                                         "anfragen", "rechnen", "dienst-laufen", "altlasten", "uebernehmen", "dazunehmen", "vergleichen",
                                         "lasttest", "sichern", "sicherungen", "zurueckholen", "wal", "aufgaben",
                                         "sicherungsziel", "dienst", "netz", "sitzungen", "abmelden", "schutz",
                                         "deinstallieren", "rollback", "update", "zertifikate",
                                         "sicherungskennwort", "bericht", "hauptversion"))
    p.add_argument("--ordner", required=True)
    p.add_argument("--admin")
    p.add_argument("--name", default="")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--adresse", nargs="*", default=[])
    p.add_argument("--kuerzel")
    p.add_argument("--recht", choices=RECHTE, default=RECHT_BEARBEITEN)
    p.add_argument("--sperren", action="store_true")
    p.add_argument("--bin")
    p.add_argument("--pfad")
    p.add_argument("--prozesse", type=int, default=0)
    p.add_argument("--einmal", action="store_true")
    p.add_argument("--loeschen", action="store_true")
    p.add_argument("--datei")
    p.add_argument("--ersetzen", action="store_true")
    p.add_argument("--plaetze", type=int, default=25)
    p.add_argument("--runden", type=int, default=10)
    p.add_argument("--behalten", type=int, default=14)
    p.add_argument("--uhrzeit", default="22:30")         # S1: 12:30 entfällt (WAL-Archiv, E1)
    p.add_argument("--zeitpunkt")
    p.add_argument("--basis", action="store_true")
    p.add_argument("--nur-abbild", action="store_true")
    p.add_argument("--mit-zertifikat", action="store_true")
    p.add_argument("--ohne-ablage", action="store_true")
    p.add_argument("--anlass", default="taeglich")
    p.add_argument("--rueckweg", action="store_true")
    p.add_argument("--konto")
    p.add_argument("--nur-angemeldet", action="store_true")
    p.add_argument("--entfernen", action="store_true")
    p.add_argument("--netz", nargs="*")
    p.add_argument("--grund", default="")
    p.add_argument("--entsperren")
    p.add_argument("--ohne-sicherung", action="store_true")
    p.add_argument("--daten-loeschen", action="store_true")
    p.add_argument("--bestaetigung", default="")
    p.add_argument("--erneuern", action="store_true")
    p.add_argument("--importieren", action="store_true")
    p.add_argument("--ca")
    p.add_argument("--zertifikat")
    p.add_argument("--schluessel")
    p.add_argument("--anonym", action="store_true")
    p.add_argument("--neu-bin")                         # S9 hauptversion: Ordner mit den neuen PostgreSQL-Programmen
    p.add_argument("--alt-bin")
    p.add_argument("--umstellen", action="store_true")
    p.add_argument("--zurueck", action="store_true")
    a = p.parse_args(argv)
    lies = eingabe or (lambda frage: getpass.getpass(frage))

    def passwort_fragen(wer):
        eins = lies(f"Passwort für {wer} (mindestens 8 Zeichen): ")
        if eingabe is None and eins != lies("Noch einmal: "):
            raise ServerFehler("Die beiden Passwörter sind verschieden.")
        return eins
    s = ZentralerServer(a.ordner, a.bin, a.port, a.adresse)
    if a.befehl == "einrichten":
        if not a.admin:
            raise ServerFehler("Bitte --admin KÜRZEL angeben (erster Administrator).")
        pw = passwort_fragen(a.admin)
        datei = s.einrichten(a.name, a.admin, pw, a.pfad)
        ausgabe(f"Server eingerichtet in {s.daten}, Port {s.port}.\nZugangsdatei für die Arbeitsplätze: {datei}\n"
                f"Fingerabdruck des Zertifikats: {fingerabdruck(s.ca_pem())}\n"
                f"Server-Code für die Arbeitsplätze: {_server_code(s)}\n"
                f"Ablage für die gemeinsamen Dateien: {s.ablage_ordner()}"
                + ("" if a.pfad else " (im Netz freigeben, dann: ablage --pfad \\\\SERVER\\FREIGABE)"))
    elif a.befehl == "bericht":             # Plan Serverbetrieb robuster, S0 (25.12.2026): nur lesend
        from . import server_bericht as sbe
        if not s.laeuft():
            ausgabe("Server läuft nicht.")
            return 1
        with s.verwalter_verbinden(DATENBANK) as con:
            b = sbe.erheben(con, server=s)
        if a.anonym:
            b = sbe.anonymisieren(b)
        ausgabe(sbe.text(b))
        ausgabe(f"Bericht gespeichert: {sbe.schreiben(b, a.pfad or Path(s.daten) / 'Berichte')}")
    elif a.befehl == "zertifikate":         # Auftrag 01.12.2026: Status, Adressen, Erneuern, Firmen-PKI
        _zertifikate_befehl(s, a, ausgabe)
    elif a.befehl == "hauptversion":            # S9: Weg 16 -> 17 vorbereitet, eingeschaltet erst mit dem Update
        from . import server_pg_version as spv
        if a.zurueck:
            spv.zurueck(s, a.alt_bin, melden=ausgabe)
        elif not a.neu_bin:
            if not s.laeuft():
                s.starten()
            with s.verwalter_verbinden() as con:
                ausgabe(spv.zustand(con, s.bin)["text"] + f"; Datenordner Version {spv.daten_version(s.pg)}")
        else:
            spv.wechseln(s, a.neu_bin, umstellen=a.umstellen, melden=ausgabe)
    elif a.befehl == "sicherungskennwort":
        kw = lies("Sicherungskennwort für die Serverschlüssel (mindestens 10 Zeichen): ")
        if eingabe is None and kw != lies("Noch einmal: "):
            raise ServerFehler("Die beiden Eingaben sind verschieden.")
        s.sicherungskennwort_setzen(kw)
        ausgabe("Sicherungskennwort gespeichert (verschlüsselt im Server-Ordner). Ab der nächsten Sicherung stehen "
                "die privaten Schlüssel nur damit verschlüsselt in der Sicherung. Kennwort sicher notieren: ohne "
                "es lässt sich der Server nicht mit derselben Identität auf einem neuen Rechner zurückholen.")
    elif a.befehl == "starten":
        s.starten()
        with s.verwalter_verbinden(DATENBANK) as con:      # Rollen und Serverfunktionen auf diesen Stand
            rollen_einrichten(con)
            neu = server_dienst.konfiguration_nachziehen(con, s)
            from . import server_wal        # S1: WAL-Archiv bei älteren Servern einschalten
            neu += server_wal.nachziehen(con, s)
        ausgabe(f"Server läuft (Port {s.port}).")
        if neu:
            ausgabe("Neue Einstellungen (" + ", ".join(neu) + ") wirken nach dem nächsten Neustart des Servers.")
    elif a.befehl == "rollback":             # Paket D 29.11.: zurück auf den Stand vor dem letzten Update
        from . import server_update
        server_update.rollback(s, a.datei, melden=ausgabe, mit_ablage=not a.ohne_ablage)
    elif a.befehl == "update":               # 01.12.2026: Update am Server aus einer .rlupdate (USB-Stick, lokal)
        from . import server_fernupdate
        if not a.datei:
            raise ServerFehler("Bitte --datei UPDATE.rlupdate angeben (Update-Datei auf USB-Stick oder Platte).")
        server_fernupdate.datei_pruefen(a.datei)
        if not s.laeuft():
            s.starten()
        ausgabe(server_fernupdate.bericht_text(server_fernupdate.lokal_aktualisieren(s, a.datei, melden=ausgabe)))
    elif a.befehl == "deinstallieren":       # Paket C 29.11.: Daten bleiben, außer ausdrücklich bestätigt
        from . import server_entfernen
        erg = server_entfernen.entfernen(s, ausgabe=ausgabe, sichern=not a.ohne_sicherung, kopie_nach=a.pfad,
                                         daten_loeschen=a.daten_loeschen, bestaetigung=a.bestaetigung)
        ausgabe(f"Fertig: {len(erg['entfernt'])} Teile entfernt, Daten {erg['daten']}"
                + (f", {len(erg['warnungen'])} Warnungen" if erg["warnungen"] else "") + ".")
    elif a.befehl == "dienst":
        if a.entfernen:
            ausgabe("Dienst ausgetragen." if server_dienst.dienst_entfernen(s) else "Kein Dienst eingetragen.")
        else:
            for z in server_dienst.dienst_einrichten(s, a.konto or server_dienst.DIENST_KONTO):
                ausgabe(z)
            ausgabe(f"Datenbank läuft als Windows-Dienst {server_dienst.DIENST_NAME} (Neustart nach Absturz).")
    elif a.befehl == "netz":
        if a.netz:
            server_dienst.netze_setzen(s, a.netz)
            if s.laeuft() and server_dienst.hba_schreiben(s):
                with s.verwalter_verbinden() as con:
                    con.execute("SELECT pg_reload_conf()")
        ausgabe("Freigegebene Netze: " + ", ".join(server_dienst.netze_lesen(s)))
    elif a.befehl in ("sitzungen", "abmelden", "schutz"):
        # Sperren stehen in einer Programmtabelle: Programmkonto, nie Superuser (SA-02)
        with (s.programm_verbinden() if a.befehl == "schutz" else s.verwalter_verbinden(DATENBANK)) as con:
            if a.befehl == "sitzungen":
                for z in server_dienst.sitzungen(con):
                    ausgabe(f"  {z['kuerzel']:<8} {z['adresse']:<16} seit {z['seit']}  {z['zustand']:<8} "
                            f"{z['programm']}")
            elif a.befehl == "abmelden":
                if not a.kuerzel:
                    raise ServerFehler("Bitte --kuerzel angeben.")
                n = server_dienst.abmelden_lassen(con, a.kuerzel, a.grund)
                ausgabe(f"{a.kuerzel.upper()} abgemeldet ({n} Verbindungen getrennt).")
            else:
                if a.entsperren:
                    n = server_dienst.entsperren(con, a.entsperren)
                    ausgabe(f"{n} Sperre(n) aufgehoben.")
                liste = server_dienst.gesperrt(con)
                ausgabe("Keine Sperren." if not liste else "\n".join(f"  {w} ({art}) gesperrt bis {bis}"
                                                                     for art, w, bis in liste))
    elif a.befehl == "stoppen":
        s.stoppen()
        ausgabe("Server beendet.")
    elif a.befehl == "status":
        if not s.laeuft():
            ausgabe("Server läuft nicht.")
            return 1
        with s.programm_verbinden() as p_:
            i = info_lesen(p_)
            dienst_text = ""
            with contextlib.suppress(Exception):
                dienst_text = server_dienst.zustand_text(server_dienst.zustand(p_))
        with s.verwalter_verbinden(DATENBANK) as con:
            n = con.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = %s", (DATENBANK,)).fetchone()[0]
            ausgabe(f"Server {i.get('name', '')} läuft (Port {s.port}), Programmversion {i.get('programm', '–')}, "
                    f"Schema {i.get('schema', '–')}, {n} Verbindungen")
            from . import server_sicherung
            ausgabe(server_sicherung.zustand(i)[0])
            if dienst_text:
                ausgabe(dienst_text)
            ausgabe(f"Windows-Dienst {server_dienst.DIENST_NAME}: "
                    + ("eingetragen" if server_dienst.dienst_da() else "nicht eingetragen (Start über Aufgabenplanung)")
                    + "; freigegebene Netze: " + ", ".join(server_dienst.netze_lesen(s)))
            for b in benutzer_liste(con):
                ausgabe(f"  {b['kuerzel']:<8} {b['recht']:<11} {'gesperrt' if b['gesperrt'] else ''} {b['name']}")
    elif a.befehl == "benutzer":
        if not a.kuerzel:
            raise ServerFehler("Bitte --kuerzel angeben.")
        with s.verwalter_verbinden(DATENBANK) as con:
            if a.sperren:
                benutzer_sperren(con, a.kuerzel, True)
                ausgabe(f"{a.kuerzel} gesperrt.")
            else:
                benutzer_anlegen(con, a.kuerzel, passwort_fragen(a.kuerzel), a.recht, a.name)
                ausgabe(f"{a.kuerzel} angelegt bzw. geändert ({a.recht}).")
    elif a.befehl == "zugang":
        ausgabe(f"Zugangsdatei: {s.zugang_schreiben(a.adresse or None)}")
    elif a.befehl == "ablage":
        s.ablage_ordner().mkdir(parents=True, exist_ok=True)
        with s.programm_verbinden() as con:
            if a.pfad is not None:
                ablage_setzen(con, a.pfad)
            p_ = info_lesen(con).get("ablage") or ""
        ausgabe(f"Ablage am Server: {p_ or '(keine eingetragen)'}\nOrdner auf diesem Rechner: {s.ablage_ordner()}")
    elif a.befehl == "anfragen":
        anfragen_befehl(s, a.rueckweg, ausgabe)
    elif a.befehl in ("dienst-laufen", "rechnen"):
        from . import server_auftraege as sa
        if a.befehl == "rechnen":   # 02.12.2026: Rechnen am Server gibt es nicht mehr; alte Aufgabe startet den Dienst
            ausgabe(f"„--server rechnen“ wird nicht mehr unterstützt. {sa.NICHT_MEHR} Zum Übergang startet jetzt der "
                    f"Server-Dienst (ohne Rechnen). Bitte im Einrichtungs-Assistenten die Aufgabenplanung neu "
                    f"einrichten (Aufgabe „{sa.AUFGABE}“ statt „{sa.ALT_AUFGABE}“).")
        d = dienst(s, ausgabe=ausgabe, aufruf=sa.ALT_BEFEHL if a.befehl == "rechnen" else sa.BEFEHL)
        ausgabe(f"Server-Dienst {d.name} (Version {d.version}) läuft mit der Ablage {d.ablage}.")
        if a.einmal:
            ausgabe(f"{d.einmal()} Auftrag/Aufträge ausgeführt.")
            d.abmelden()
        else:
            d.laufen()
    elif a.befehl == "altlasten":
        from . import server_auftraege as sa
        from . import server_sicherung as ss
        if not s.laeuft():
            s.starten()
        with s.programm_verbinden() as con:
            ablage_ = _ablage_hier(s, info_lesen(con), ausgabe)
            if a.loeschen:
                sa.altlasten_entfernen(con, ablage_, lambda: ss.sichern(s, anlass="vor-aufraeumen", melden=ausgabe),
                                       melden=ausgabe)
            else:
                ausgabe(sa.altlasten_text(sa.altlasten(con, ablage_)))
    elif a.befehl in ("uebernehmen", "dazunehmen", "vergleichen"):
        from . import server_uebernahme as su
        if not a.datei:
            raise ServerFehler("Bitte --datei angeben (Export-Datei .zip oder Sicherung .db).")
        if not s.laeuft():
            s.starten()
        if a.befehl == "uebernehmen":
            su.uebernehmen(s, a.datei, ersetzen=a.ersetzen, melden=ausgabe)
        elif a.befehl == "dazunehmen":
            su.dazunehmen(s, a.datei, a.kuerzel, melden=ausgabe)
        else:
            return 0 if su.vergleich_ausgeben(s, a.datei, ausgabe) else 1
    elif a.befehl == "lasttest":
        from . import server_last
        if not s.laeuft():
            s.starten()
        return 0 if server_last.lauf(s, a.plaetze, a.runden, melden=ausgabe)["bestanden"] else 1
    elif a.befehl in ("sichern", "sicherungen", "zurueckholen", "wal", "aufgaben", "sicherungsziel"):
        from . import server_sicherung as ss
        if a.befehl != "aufgaben" and not s.laeuft():
            s.starten()
        if a.befehl == "sichern":
            anlass = re.sub(r"[^A-Za-z0-9_]", "", a.anlass) or ss.TAEGLICH
            zeilen = []

            def melden(t):
                zeilen.append(t)
                ausgabe(t)
            try:
                ss.sichern(s, anlass=anlass, behalten=a.behalten, melden=melden)
            except Exception as e:      # noqa: BLE001 - jeder Fehler gehört ins Ereignisprotokoll
                ss.ereignis("Rohrlaser-Serversicherung FEHLGESCHLAGEN: " + str(e) + "\n" + "\n".join(zeilen),
                            fehler=True)
                raise
            ss.ereignis("Rohrlaser-Serversicherung gut:\n" + "\n".join(zeilen))
        elif a.befehl == "sicherungsziel":
            if a.pfad is not None:
                ss.ziel2_setzen(s, a.pfad)
            z = ss.ziel2_lesen(s)
            ausgabe(f"Zweites Ziel der Serversicherung: {z or '(keins eingetragen)'}")
            if z and ss.ziel2_hinweis(s, z):
                ausgabe(ss.ziel2_hinweis(s, z))
        elif a.befehl == "sicherungen":
            liste = ss.sicherungen(s)
            for x in liste:
                ausgabe(f"  {x['datei'].name:<52} {x['mb']:>8.1f} MB  {'Probe ok' if x['gut'] else 'PROBE FEHLER'}")
            ausgabe(f"{len(liste)} Sicherungen in {ss.ordner(s)}")
        elif a.befehl == "zurueckholen" and a.zeitpunkt:
            from . import server_wal
            server_wal.auf_zeitpunkt(s, a.zeitpunkt, melden=ausgabe, zurueckholen=not a.nur_abbild,
                                     mit_ablage=False)
        elif a.befehl == "wal":
            from . import server_wal
            if a.basis:
                server_wal.basis_sichern(s, melden=ausgabe)
            with s.verwalter_verbinden() as con:
                ausgabe(server_wal.text(server_wal.zustand(con, s)))
            for m in server_wal.basen(s):
                ausgabe(f"  Basis {m['zeit']}  {m.get('mb', 0):.1f} MB  {'gut' if m.get('gut') else 'FEHLER'}  "
                        f"{m.get('probe', '')}  ({m['ordner']})")
        elif a.befehl == "zurueckholen":
            if not a.datei:
                raise ServerFehler("Bitte --datei SICHERUNG.pgdump angeben (Liste: sicherungen).")
            bericht = ss.zurueckholen(s, a.datei, melden=ausgabe, mit_ablage=not a.ohne_ablage,
                                      mit_zertifikat=a.mit_zertifikat,
                                      kennwort=lambda: lies("Sicherungskennwort der Serverschlüssel: "))
            if bericht["zertifikat"]:
                s.stoppen()
                s.starten()
        else:
            import sys
            programm = sys.executable if getattr(sys, "frozen", False) else "Rohrlaser-Angebotskalkulation.exe"
            konto = a.konto or ss.konto_vorgabe()
            pw = lies(f"Windows-Passwort von {konto} (die Aufgaben laufen auch ohne Anmeldung): ") \
                if os.name == "nt" and not a.nur_angemeldet else None
            for name, zeile in ss.aufgaben(s, programm, a.ordner, a.uhrzeit, konto=konto, passwort=pw,
                                           nur_angemeldet=a.nur_angemeldet):
                ausgabe(f"{name}: {zeile}")
    return 0


SERVER_TABELLEN = ("server_anwesenheit",)


def tabellen_fehlen(con):
    """Server-Tabellen, die noch fehlen (entstehen bei der Datenpflege: Assistent oder erster Administrator-Start)."""
    return [t for t in SERVER_TABELLEN if con.execute("SELECT to_regclass(%s)", (f"public.{t}",)).fetchone()[0] is None]


def tabellen_abwarten(verbinden, ausgabe=print, pause_s=60, runden=None):
    """Server-Dienst vor der Datenpflege (Echttest 29.11.2026): statt einer Fehlerschleife mit „relation
    … does not exist“ einmal melden und warten, bis die Tabellen da sind. runden: für Tests."""
    import time
    gemeldet, n = False, 0
    while True:
        with verbinden() as c:
            fehlt = tabellen_fehlen(c)
        if not fehlt:
            return True
        if not gemeldet:
            ausgabe(f"Server-Tabellen fehlen noch ({', '.join(fehlt)}): Einrichtungs-Assistent zu Ende laufen lassen "
                    "oder das Programm einmal als Administrator starten. Der Server-Dienst wartet.")
            gemeldet = True
        n += 1
        if runden is not None and n >= runden:
            return False
        time.sleep(pause_s)


def _ablage_hier(s, info, ausgabe=print):
    """Ablage auf dem Server-Rechner: wie eingetragen, wenn sie hier erreichbar ist und im Firmennetz liegt, sonst
    <Server-Ordner>/Ablage."""
    eingetragen = str(info.get("ablage") or "").strip()
    from . import netzschutz
    if eingetragen and not netzschutz.pfad_intern(eingetragen):     # nie außerhalb des Firmennetzes
        ausgabe(f"Ablage {eingetragen} liegt außerhalb des Firmennetzes und wird nicht benutzt.")
        eingetragen = ""
    return Path(eingetragen) if eingetragen and Path(eingetragen).is_dir() else s.ablage_ordner()


def dienst(s, ausgabe=print, aufruf=None):
    """Server-Dienst (server_auftraege.Dienst) zum ZentralerServer s: Lebenszeichen, Anmeldeschutz, Netz,
    Entwickler-Anmeldung, Serversuche und die Aufträge der Verwalter. Reine Infrastruktur: lädt kein Messprogramm
    und keine CAD-Bibliothek und rechnet nie (Patrick 02.12.2026)."""
    from . import VERSION, server_auftraege

    def verbinden():                # Programmkonto, nie Superuser (Systemaudit 29.11., SA-02)
        return s.programm_verbinden()
    from . import zugang_server
    tabellen_abwarten(verbinden, ausgabe)
    with verbinden() as c:
        info = info_lesen(c)
        kennung = zugang_server.server_kennung(c)
    ablage_ = _ablage_hier(s, info, ausgabe)
    ablage_.mkdir(parents=True, exist_ok=True)
    gesehen = set()
    if getattr(sys, "frozen", False):           # Messprogramm, das ein Fernupdate über den alten Dienst brachte
        from . import server_fernupdate
        try:
            server_fernupdate.rechenteile_entfernen(Path(sys.executable).parent, ausgabe)
        except OSError as e:
            ausgabe(f"Dienst: Messprogramm nicht entfernt: {e}")

    waechter = server_dienst.Waechter(s, verbinden, lambda: s.verwalter_verbinden(DATENBANK), VERSION, ausgabe)

    def nebenbei():
        try:                        # Lebenszeichen, Anmeldeschutz, Netz (Paket A 29.11.)
            waechter.runde()
        except Exception as e:      # noqa: BLE001 – Entwickler-Anmeldung und Aufträge gehen trotzdem weiter
            ausgabe(f"Dienst: {e}")
        # Anmeldedienst für den Entwickler-Ausweis (Zugangssystem Paket E)
        zugang_server.bearbeiten(ablage_, lambda: s.verwalter_verbinden(DATENBANK), kennung,
                                 info.get("umgebung") or "produktiv", gesehen=gesehen, protokoll=ausgabe)
    d = server_auftraege.Dienst(verbinden, ablage_, VERSION, ausgabe=ausgabe, nebenbei=nebenbei,
                                aufruf=aufruf or server_auftraege.BEFEHL)
    d.server = s                                # Übernahmen „Lokale Daten auf den Server“ (29.11.)
    d.suche = suche_starten(s, ausgabe)         # Arbeitsplatz-Assistent findet den Server im Netz (Paket C 29.11.)
    return d


def suche_starten(s, ausgabe=print, port=None):
    """Antwort auf die Serversuche der Arbeitsplätze (server_finden) starten. Ergebnis: Antworter oder None."""
    from . import VERSION, server_finden
    if not server_finden.aus_umgebung():
        return None
    stand = {}

    def inhalt():
        if not stand or time.monotonic() - stand["zeit"] > 300:     # Name/Adressen/Ablage alle 5 min neu lesen
            pfad = s.daten / ZUGANG_DATEI
            z = zugangsdatei_lesen(pfad) if pfad.exists() else None
            schema = ""
            with contextlib.suppress(Exception), s.programm_verbinden() as c:
                schema = str(info_lesen(c).get("schema") or "")
            stand.update(zeit=time.monotonic(), antwort=server_finden.antwort_inhalt(z, VERSION, schema) if z else None)
        return stand["antwort"]
    a = server_finden.Antworter(inhalt, port=port or server_finden.SUCH_PORT, ausgabe=ausgabe)
    return a if a.starten() else None


def konsole_main(argv):
    """Einstieg aus dem Fensterprogramm (Rohrlaser-Kalkulation.exe --server …): unter Windows an die Konsole der
    Eingabeaufforderung anhängen (sonst gäbe es weder Ausgabe noch Passwortabfrage). Ergebnis: Rückgabewert."""
    import sys
    konsole = None
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        if not k.AttachConsole(-1):
            k.AllocConsole()
        with contextlib.suppress(OSError):
            konsole = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
        with contextlib.suppress(OSError):
            sys.stdin = open("CONIN$", encoding="utf-8", errors="replace")
    elif sys.stdout is not None:
        konsole = sys.stdout
    # Echttest 29.11.2026: in der Eingabeaufforderung kam keine Ausgabe an. Jetzt zeilenweise an die Konsole UND in
    # BEFEHL_PROTOKOLL (Server.cmd zeigt es bei einem Fehler an), damit nie ein Befehl stumm endet.
    datei = None
    with contextlib.suppress(OSError):
        datei = open(befehl_protokoll(), "w", encoding="utf-8", errors="replace", buffering=1)
    sys.stdout = sys.stderr = _Beide(konsole, datei)
    try:
        code = main(argv)
    except SystemExit as e:     # argparse: falscher Befehl oder fehlende Angabe (Text steht schon in der Ausgabe)
        code = e.code if isinstance(e.code, int) else 2
    except (ServerFehler, db_verbindung.DbFehler, OSError, RuntimeError) as e:
        print(f"Fehler: {e}")
        code = 2
    except Exception as e:      # noqa: BLE001 - nie stumm enden
        import traceback
        print(f"Fehler: {type(e).__name__}: {e}")
        traceback.print_exc()
        code = 2
    with contextlib.suppress(Exception):
        sys.stdout.flush()
    return code


def anfragen_befehl(s, rueckweg=False, ausgabe=print):
    """Befehl „anfragen“: Stand der Anfrage-Akten in der Datenbank (anfragen_db) bzw. Rückweg in die Ordner."""
    from . import anfragen_akten, anfragen_db, db_verbindung
    con = db_verbindung.KompatVerbindung(db_verbindung.PostgresVerbindung(
        dict(host="127.0.0.1", port=s.zugang()["port"], datenbank=DATENBANK, benutzer=ROLLE_APP), s.passwort()))
    try:
        anfragen_db.einrichten(con)
        wurzel = s.ablage_ordner() / anfragen_akten.ORDNER
        if rueckweg:
            b = anfragen_db.zurueck_in_ordner(con, wurzel)
            ausgabe(f"Rückweg: {b['akten']} Akten, {b['ereignisse']} Ereignisse in die Ordner {wurzel} geschrieben. "
                    "Die Arbeitsplätze arbeiten nach dem nächsten Start wieder mit den Ordnern.")
            return
        n = con.execute(f"SELECT COUNT(*) FROM {anfragen_db.AKTEN}").fetchone()[0]
        ausgabe(f"Anfrage-Akten: Ablage = {anfragen_db.info(con, 'ablage') or 'Ordner (noch nicht übernommen)'}, "
                f"{n} Akten in der Datenbank, übernommen am {anfragen_db.info(con, 'uebernommen_am') or '–'} "
                f"von {anfragen_db.info(con, 'uebernommen_von') or '–'}\nBericht: "
                f"{anfragen_db.info(con, 'uebernahme_bericht') or '–'}")
    finally:
        con.close()


def befehl_protokoll():
    """Ausgabe des letzten Befehls „--server …“ (für Server.cmd und die Fehlersuche)."""
    import tempfile
    return Path(os.environ.get("RL_BEFEHL_PROTOKOLL") or Path(tempfile.gettempdir()) / "Rohrlaser-Server-Befehl.txt")


class _Beide:
    """Schreibt an zwei Ziele (Konsole, Datei); fehlt eins, nur an das andere."""

    def __init__(self, *ziele):
        self.ziele = [z for z in ziele if z is not None]

    def write(self, text):
        for z in self.ziele:
            with contextlib.suppress(Exception):
                z.write(text)
        return len(text)

    def flush(self):
        for z in self.ziele:
            with contextlib.suppress(Exception):
                z.flush()

    def isatty(self):
        return False


if __name__ == "__main__":
    import sys
    sys.exit(konsole_main(sys.argv[1:]))
