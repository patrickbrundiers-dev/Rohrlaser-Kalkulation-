"""Probe beim Bau des Windows-Pakets (29.11.2026): Kann das mitgelieferte PostgreSQL den zentralen Server tragen?

Echttest auf Patricks Laptop: PostgreSQL 16.2 aus dem Wheel pgserver war ohne OpenSSL gebaut, der Server brach mit
„SSL is not supported by this build“ ab. Diese Probe macht genau das, was der Einrichtungs-Assistent macht: Server in
einem Probe-Ordner anlegen (ssl = on), Administrator anlegen, dann wie ein Arbeitsplatz mit TLS und Prüfung des
Zertifikats (sslmode verify-ca) anmelden, schreiben und lesen, stoppen.

    python werkzeuge/pg_ssl_probe.py PG_BIN_ORDNER [PROBE_ORDNER]

Rückgabewert 0 = gut. Der Probe-Ordner wird danach gelöscht.
"""
import shutil
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))

from rohrlaser import server_betrieb as sb  # noqa: E402


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def probe(bin_ordner, ordner):
    bin_ordner, ordner = Path(bin_ordner), Path(ordner)
    gebaut = sb.ssl_im_build(bin_ordner)
    print(f"pg_config: OpenSSL {'ja' if gebaut else 'unbekannt' if gebaut is None else 'NEIN'}")
    if gebaut is False:
        raise SystemExit("PostgreSQL ohne OpenSSL gebaut: " + sb.OHNE_SSL)
    s = sb.ZentralerServer(ordner, bin_ordner=bin_ordner, port=freier_port(), namen=("rohrlaser-probe",))
    try:
        s.einrichten("Probe", "PB", "Probe-PW-123")
        import psycopg
        with psycopg.connect(host="127.0.0.1", port=s.port, dbname=sb.DATENBANK, user=sb.login_name("PB"),
                             password="Probe-PW-123", sslmode="verify-full",
                             sslrootcert=str(s.daten / "Zertifikate" / "ca" / "ca.crt"),
                             connect_timeout=20) as c:
            tls = c.execute("SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()").fetchone()
            assert tls and tls[0], "Verbindung nicht verschlüsselt"
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            c.execute("CREATE TEMP TABLE probe (t TEXT)")
            c.execute("INSERT INTO probe VALUES ('äöüß Ø')")
            assert c.execute("SELECT t FROM probe").fetchone()[0] == "äöüß Ø"
            print(f"TLS-Anmeldung mit Zertifikatsprüfung: gut ({tls[1]}, {tls[2]})")
            print(c.execute("SELECT version()").fetchone()[0])
    finally:
        try:
            s.stoppen("immediate")
        finally:
            shutil.rmtree(ordner, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    probe(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "pg_ssl_probe")
    print("PostgreSQL trägt den zentralen Server (ssl = on).")
