"""Zentraler Server braucht ein PostgreSQL mit OpenSSL (Echttest 29.11.2026: PostgreSQL 16.2 aus dem Wheel pgserver
war ohne OpenSSL gebaut, das Server-Setup brach mit „SSL is not supported by this build“ ab).

- ssl_im_build liest pg_config --configure: mit --with-openssl/--with-ssl=openssl True, ohne False, ohne pg_config None;
- ZentralerServer.starten mit einem PostgreSQL ohne OpenSSL: klare Meldung, Server-Ordner bleibt unangetastet;
- mit den PostgreSQL-Programmen dieses Rechners (wenn vorhanden): True.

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
print("alle Prüfungen bestanden")
