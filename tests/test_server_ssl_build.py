"""Zentraler Server braucht ein PostgreSQL mit OpenSSL (Echttest 29.11.2026: PostgreSQL 16.2 aus dem Wheel pgserver
war ohne OpenSSL gebaut, das Server-Setup brach mit „SSL is not supported by this build“ ab).

- ssl_im_build liest pg_config --configure: mit --with-openssl/--with-ssl=openssl True, ohne False, ohne pg_config None;
- ZentralerServer.starten mit einem PostgreSQL ohne OpenSSL: klare Meldung, Server-Ordner bleibt unangetastet;
- mit den PostgreSQL-Programmen dieses Rechners (wenn vorhanden): True;
- erster Start bricht ab (wie mit 0.9.567 auf dem Laptop): ein neuer Lauf des Assistenten macht im selben
  Server-Ordner weiter und holt Programmkonto und Datenbank nach, mit und ohne Merker (Ordner von 0.9.567).

Aufruf: python tests/test_server_ssl_build.py
"""
import os
import stat
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import pg_lokal, server_betrieb as sb  # noqa: E402


def ok(text):
    print("OK     " + text)


if os.name == "nt":
    print("übersprungen: Probe-pg_config als Shell-Skript")
    sys.exit(0)


def falsches_bin(ordner, configure):
    ordner.mkdir(parents=True)
    pc = ordner / "pg_config"
    pc.write_text(f"#!/bin/sh\necho \"{configure}\"\n", encoding="utf-8")
    pc.chmod(pc.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return ordner


tmp = Path(tempfile.mkdtemp())
ohne = falsches_bin(tmp / "ohne", "'--prefix=/pginstall' '--without-readline' '--without-icu'")
mit = falsches_bin(tmp / "mit", "'--prefix=/x' '--with-openssl' '--with-icu'")
mit_neu = falsches_bin(tmp / "mit_neu", "'--prefix=/x' '--with-ssl=openssl'")
leer = tmp / "leer"
leer.mkdir()
assert sb.ssl_im_build(ohne) is False
assert sb.ssl_im_build(mit) is True and sb.ssl_im_build(mit_neu) is True
assert sb.ssl_im_build(leer) is None
ok("pg_config --configure: mit OpenSSL ja, pgserver-Bau ohne OpenSSL nein, ohne pg_config unbekannt")

s = sb.ZentralerServer(tmp / "Server", bin_ordner=ohne, port=54999)
try:
    s.starten()
    raise AssertionError("Start ohne OpenSSL")
except sb.ServerFehler as e:
    assert e.args[0] == sb.OHNE_SSL and "0.9.568" in str(e), e
assert not (tmp / "Server" / "pg").exists(), "Server-Ordner unangetastet"
ok("Server ohne OpenSSL: klare Meldung vor initdb, Server-Ordner unangetastet")

try:
    echt = pg_lokal.programme()
except pg_lokal.PgFehlt:
    echt = None
if echt is not None:
    assert sb.ssl_im_build(echt) in (True, None), echt
    ok(f"PostgreSQL dieses Rechners ({echt}): mit OpenSSL")

if echt is None or (hasattr(os, "getuid") and os.getuid() == 0):
    print("übersprungen: Wiederaufnahme (braucht PostgreSQL, nicht als root)")
    print("alle Prüfungen bestanden")
    sys.exit(0)
import socket  # noqa: E402


def freier_port():
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        return so.getsockname()[1]


echt_starten = pg_lokal.LokalerServer._starten
for ohne_merker in (False, True):
    ordner = tmp / f"Abbruch{int(ohne_merker)}"
    s = sb.ZentralerServer(ordner, port=freier_port())
    pg_lokal.LokalerServer._starten = lambda self, w: (_ for _ in ()).throw(
        RuntimeError("Eingebettete Datenbank startet nicht: FATAL: SSL is not supported by this build"))
    try:
        s.einrichten("Testfirma", "PB", "Geheim-PB-123")
        raise AssertionError("erster Start sollte abbrechen")
    except sb.ServerFehler as e:
        assert e.args[0] == sb.OHNE_SSL, e
    finally:
        pg_lokal.LokalerServer._starten = echt_starten
    assert (ordner / "pg" / "PG_VERSION").exists() and (ordner / pg_lokal.ANLEGEN_OFFEN).exists()
    if ohne_merker:
        (ordner / pg_lokal.ANLEGEN_OFFEN).unlink()
    s2 = sb.ZentralerServer(ordner, port=s.port)
    try:
        datei = s2.einrichten("Testfirma", "PB", "Geheim-PB-123")
        assert datei.exists() and not (ordner / pg_lokal.ANLEGEN_OFFEN).exists()
        with s2.verwalter_verbinden(sb.DATENBANK) as con:
            assert [b["kuerzel"] for b in sb.benutzer_liste(con)] == ["PB"]
            assert sb.info_lesen(con).get("name") == "Testfirma"
        assert s2.anlegen_abschliessen() is False, "zweiter Aufruf ändert nichts"
    finally:
        s2.stoppen("immediate")
    ok("Abbruch beim ersten Start: nächster Lauf macht im selben Ordner weiter "
       + ("(Ordner von 0.9.567 ohne Merker)" if ohne_merker else "(mit Merker)"))
print("alle Prüfungen bestanden")
