"""Audit „Server: keine Kommunikation nach außen, keine eigenständigen Aktionen“ (Patrick 02.12.2026). Ohne Datenbank.

- netzschutz.netz_intern: private Netze ja, 0.0.0.0/0 und öffentliche Netze nein, Netz-intern.txt zählt;
- netzschutz.ziel_pruefen (für PostgreSQL/libpq, das nicht über Python-Sockets läuft): öffentliche Adresse wird bei
  aktivem Netzschutz abgewiesen, interne und Unix-Sockets nicht; db_verbindung und server_betrieb._probe prüfen
  vor dem Verbinden (kein Verbindungsversuch nach außen);
- UNC-Pfade (Ablage, zweites Sicherungsziel) nur im Firmennetz;
- pg_hba: „alle“ und öffentliche Netze werden nie freigegeben, auch nicht aus einer alten server_netz.json;
- Firewall-Quelle im Server-Assistenten: Any/alle/öffentlich abgewiesen, LocalSubnet und Firmennetz gut;
- Serversuche antwortet nie an öffentliche Absender;
- Warnung, wenn „samenet“ freigegeben ist und der Server eine öffentliche Adresse hat;
- Quelltext-Scan der Server-Module: keine HTTP-Bibliotheken, keine Download-Befehle.

Aufruf: python tests/test_server_netz_aussen.py
"""
import json
import os
import re
import socket
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import netzschutz as ns  # noqa: E402
from rohrlaser import server_assistent as sa  # noqa: E402
from rohrlaser import server_dienst as sd  # noqa: E402


def ok(t):
    print("OK  ", t)


def gesperrt(f, *a):
    try:
        f(*a)
    except ns.NachAussenGesperrt:
        return True
    return False


os.environ.pop(ns.UMGEBUNG, None)
ns.deaktivieren()

# ------------------------------------------------------------------ Netze
for n in ("10.0.0.0/8", "192.168.1.0/24", "172.16.5.0/24", "100.64.0.0/16", "fd00::/8", "127.0.0.1/32"):
    assert ns.netz_intern(n), n
for n in ("0.0.0.0/0", "::/0", "8.8.8.0/24", "193.24.0.0/16", "quatsch", "0.0.0.0/1"):
    assert not ns.netz_intern(n), n
os.environ[ns.UMGEBUNG] = "193.24.0.0/16"
assert ns.netz_intern("193.24.7.0/24") and not ns.netz_intern("193.25.0.0/16")
os.environ.pop(ns.UMGEBUNG)
ok("netz_intern: private Netze ja, alle/öffentlich nein, Netz-intern zählt")

# ------------------------------------------------------------------ libpq-Ziel
ns.ziel_pruefen("8.8.8.8", 5432)                    # Netzschutz aus: nichts
ns.aktivieren(extra=[])
try:
    assert gesperrt(ns.ziel_pruefen, "8.8.8.8", 5432)
    assert gesperrt(ns.ziel_pruefen, "192.168.1.5,8.8.4.4", 5432), "jeder Rechner einer Liste"
    for h in ("127.0.0.1", "192.168.10.20", "10.1.2.3", "/var/run/postgresql", "", "localhost"):
        ns.ziel_pruefen(h, 5432)
    try:                                            # nicht auflösbar: abgewiesen, libpq löst nie selbst auf (SYS-005)
        ns.ziel_pruefen("gibt-es-nicht.invalid", 5432)
        raise AssertionError("nicht auflösbarer Name durchgelassen")
    except ns.ZielUnbekannt:
        pass
    assert any(v["ip"] == "8.8.8.8" for v in ns.versuche())

    from rohrlaser import db_verbindung as dv

    class _Psy:                                     # darf nie aufgerufen werden
        class OperationalError(Exception):
            pass

        aufrufe = 0

        @classmethod
        def connect(cls, **_):
            cls.aufrufe += 1
            raise AssertionError("connect nach außen versucht")

    v = dv.PostgresVerbindung.__new__(dv.PostgresVerbindung)
    v.zugang = dict(host="8.8.8.8", port=5432, datenbank="rohrlaser", benutzer="x")
    v._passwort, v._psycopg, v._zeitlimit_ms = "pw", _Psy, 1000
    try:
        v._verbinden_einmal()
        raise AssertionError("öffentlicher Datenbank-Rechner angenommen")
    except dv.VerbindungWeg as e:
        assert "Firmennetz" in str(e) and _Psy.aufrufe == 0

    from rohrlaser import server_betrieb as sb
    try:
        sb._probe(dict(host="8.8.8.8", port=5432, datenbank="rohrlaser", benutzer="rl_x", sslmode="verify-full",
                       sslrootcert=""), "pw")
        raise AssertionError("Anmeldeprobe nach außen")
    except sb.ServerFehler as e:
        assert "Firmennetz" in str(e)
finally:
    ns.deaktivieren()
ok("PostgreSQL-Verbindung (libpq) nur im Firmennetz, geprüft vor dem Verbinden")

# ------------------------------------------------------------------ UNC
assert ns.unc_rechner(r"\\srv01\Ablage\x") == "srv01" and ns.unc_rechner("//nas/a") == "nas"
assert ns.unc_rechner(r"D:\Ablage") == "" and ns.unc_rechner(r"\\?\C:\x") == ""
assert gesperrt(ns.pfad_pruefen, r"\\8.8.8.8\Freigabe")
for p in (r"\\192.168.1.10\Ablage", r"\\127.0.0.1\x", r"D:\Sicherung", ""):
    ns.pfad_pruefen(p)
assert gesperrt(ns.pfad_pruefen, r"\\gibt-es-nicht.invalid\x")    # Eintragen: unbekannter Rechner nein (SYS-003)
assert ns.pfad_intern(r"\\gibt-es-nicht.invalid\x")               # Benutzen: Windows findet ihn auch nicht
assert ns.unc_rechner(r"\\?\UNC\8.8.8.8\Freigabe") == "8.8.8.8" and ns.unc_rechner(r"\\?\unc\nas\x") == "nas"
assert gesperrt(ns.pfad_pruefen, r"\\?\UNC\8.8.8.8\Freigabe")
assert not ns.pfad_intern(r"\\8.8.8.8\x") and ns.pfad_intern(r"\\192.168.1.2\x") and ns.pfad_intern(r"D:\x")
from rohrlaser import server_sicherung as ss  # noqa: E402

try:                                                # alter Eintrag: vor jeder Kopie erneut geprüft
    ss.zweitkopie(Path(tempfile.gettempdir()) / "gibt-es-nicht.pgdump", r"\\8.8.8.8\Backup", None)
    raise AssertionError("Kopie an öffentliches Ziel")
except ss.SicherungFehler as e:
    assert "Firmennetz" in str(e)


class _Srv:
    def ablage_ordner(self):
        return Path("lokal-ablage")


assert ss.ablage_lokal(_Srv(), dict(ablage=r"\\8.8.8.8\Ablage")) == Path("lokal-ablage")
a = sa.Angaben(nas=r"\\8.8.8.8\Backup")
assert any("Sicherungsziel" in f and "Firmennetz" in f for f in sa.pruefen(a))
ok("Ablage und zweites Sicherungsziel nur im Firmennetz (auch \\\\?\\UNC und alte Einträge)")

# ------------------------------------------------------------------ pg_hba
ab = sd.hba_abschnitt(["samenet", "alle", "8.8.8.0/24", "192.168.5.0/24"], [])
assert "0.0.0.0/0" not in ab and "::/0" not in ab and "8.8.8.0/24 scram" not in ab
assert "hostssl all all samenet scram-sha-256" in ab and "hostssl all all 192.168.5.0/24 scram-sha-256" in ab
assert ab.count("# nicht freigegeben") == 2
tmp = Path(tempfile.mkdtemp(prefix="rl_netz_"))
(tmp / "pg").mkdir()
(tmp / "pg" / "pg_hba.conf").write_text("local all all scram-sha-256\n", encoding="utf-8")
(tmp / sd.NETZ_DATEI).write_text(json.dumps(dict(netze=["0.0.0.0/0", "::/0", "samenet"])), encoding="utf-8")


class _S:
    daten, pg = tmp, tmp / "pg"


assert sd.hba_schreiben(_S())
hba = (tmp / "pg" / "pg_hba.conf").read_text(encoding="utf-8")
assert "scram-sha-256" in hba and not re.search(r"^hostssl all all (0\.0\.0\.0/0|::/0) ", hba, re.M)
for falsch in (["alle"], ["0.0.0.0/0"], ["8.8.8.0/24"]):
    try:
        sd.netze_setzen(_S(), falsch)
        raise AssertionError(f"{falsch} gespeichert")
    except ValueError:
        pass
ok("pg_hba: „alle“ und öffentliche Netze nie freigegeben (auch nicht aus alter Einstellung)")

# ------------------------------------------------------------------ Firewall-Quelle
assert sa.quelle_fehler("LocalSubnet") == [] and sa.quelle_fehler("192.168.1.0/24, 10.0.0.0/8") == []
assert sa.quelle_fehler("192.168.1.10-192.168.1.20") == []
for q in ("Any", "alle", "8.8.8.0/24", "192.168.1.0/24,1.2.3.4", "quatsch", "0.0.0.0/0"):
    assert sa.quelle_fehler(q), q
ok("Firewall-Quelle nur LocalSubnet oder Firmennetz")

# ------------------------------------------------------------------ Serversuche
from rohrlaser import server_finden as sf  # noqa: E402

gesendet = []


class _Sock:
    def __init__(self, pakete):
        self.pakete = list(pakete)

    def recvfrom(self, _n):
        if not self.pakete:
            a_._halt.set()
            raise socket.timeout
        return self.pakete.pop(0)

    def sendto(self, daten, ziel):
        gesendet.append(ziel)


a_ = sf.Antworter(lambda: dict(name="x"), port=0, ausgabe=None)
a_._sock = _Sock([(sf.FRAGE + b"n1", ("8.8.8.8", 4000)), (sf.FRAGE + b"n2", ("192.168.1.9", 4000))])
a_._lauf()
assert gesendet == [("192.168.1.9", 4000)], gesendet
ok("Serversuche antwortet nur im Firmennetz")

# ------------------------------------------------------------------ Warnung öffentliche Adresse
assert sd.netz_warnung(dict(oeffentlich=["85.1.2.3"], netze=["samenet"]))
assert not sd.netz_warnung(dict(oeffentlich=["85.1.2.3"], netze=["192.168.1.0/24"]))
assert not sd.netz_warnung(dict(oeffentlich=[], netze=["samenet"])) and not sd.netz_warnung(None)
assert isinstance(sd.oeffentliche_adressen(), list)
from rohrlaser import server_verwaltung as sv  # noqa: E402

w = sv.warnungen(dict(zustand=dict(dienst=dict(alter_s=1, oeffentlich=["85.1.2.3"], netze=["samenet"]))))
assert any("öffentliche Adresse" in x for x in w)
ok("Warnung: samenet bei öffentlicher Server-Adresse")

# ------------------------------------------------------------------ Quelltext-Scan Server
SERVER = sorted((HIER.parent / "programm" / "rohrlaser").glob("server_*.py")) + [
    HIER.parent / "programm" / "rohrlaser" / n for n in ("zertifikate.py", "zugang_server.py", "pg_lokal.py",
                                                         "verbindung_waechter.py", "dokumente_sicherung.py")]
VERBOTEN = re.compile(r"\b(urllib\.request|urlopen|http\.client|requests\.|httpx|aiohttp|smtplib|ftplib|"
                      r"QNetworkAccessManager|webbrowser)\b|Invoke-WebRequest|Invoke-RestMethod|DownloadFile|"
                      r"bitsadmin|Start-BitsTransfer|certutil\s+-urlcache|\bcurl\b|\bwget\b|(?<!xmlns=\")https?://(?!localhost|127\.)")
funde = []
for p in SERVER:
    for i, z in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        code = z.split("#", 1)[0]
        if VERBOTEN.search(code):
            funde.append(f"{p.name}:{i}: {z.strip()[:100]}")
assert not funde, "Netzcode nach außen in Server-Modulen:\n" + "\n".join(funde)
ok(f"Quelltext-Scan: {len(SERVER)} Server-Module ohne HTTP/Download")

print("\nAlle Prüfungen bestanden.", time.strftime("%H:%M:%S"))
