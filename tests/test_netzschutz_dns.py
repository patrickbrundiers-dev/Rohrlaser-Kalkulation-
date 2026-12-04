"""Systemaudit A-2026-008, Paket A2–A4 (03.12.2026): Netzschutz ohne Lücken. Ohne Datenbank, ohne echte Verbindung
nach außen (die echte connect-Funktion und die Namensauflösung werden durch Spione ersetzt).

- SYS-002: die echte connect/connect_ex/sendto-Funktion bekommt die geprüfte IP, nie den Namen (kein zweites
  Auflösen, DNS-Rebinding);
- SYS-005: ziel_pruefen (libpq) gibt die geprüfte Adresse als hostaddr zurück und weist nicht auflösbare Namen ab;
  db_verbindung gibt hostaddr an libpq weiter;
- SYS-003: UNC mit WebDAV-Zusatz (\\\\host@SSL\\…, @Port, [IPv6], ipv6-literal.net) wird wie der Rechner selbst geprüft;
- SYS-004: jede Einstellung mit einem Netzwerkpfad nach außen wird beim Speichern abgewiesen und ein alter Eintrag
  beim Lesen nicht benutzt (Kalkulation und Auslastung);
- SYS-006: sendmsg wird geprüft; 6to4 zählt die eingebettete IPv4-Adresse, Teredo ist nie intern;
- SYS-007: jeder Programmstart (start.py, STEP-Import, Auslastung, Entwicklerstart) aktiviert den Netzschutz vor
  allem anderen.

Aufruf: python tests/test_netzschutz_dns.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).parent
PROG = HIER.parent / "programm"
sys.path.insert(0, str(PROG))

from rohrlaser import netzschutz as ns  # noqa: E402


def ok(t):
    print("OK  ", t)


def gesperrt(f, *a, **k):
    try:
        f(*a, **k)
    except ns.NachAussenGesperrt:
        return True
    return False


os.environ.pop(ns.UMGEBUNG, None)
ns.deaktivieren()
ns.aktivieren(extra=[])
echt = dict(ns._orig)


def dns(tabelle):
    """Spion-Namensauflösung: Name -> Liste von IPs; unbekannt -> gaierror."""
    def aufloesen(host, port, *_a, **_k):
        if host not in tabelle:
            raise socket.gaierror(f"unbekannt {host}")
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))
                for ip in tabelle[host]]
    return aufloesen


try:
    # ------------------------------------------------------------ SYS-002: connect bekommt die geprüfte IP
    aufrufe = []
    ns._orig["getaddrinfo"] = dns({"server.firma.test": ["10.1.2.3"], "doppel.test": ["fd00::5", "10.9.9.9"],
                                   "boese.test": ["10.0.0.1", "8.8.8.8"]})
    ns._orig["connect"] = lambda self, adresse: aufrufe.append(("connect", adresse))
    ns._orig["connect_ex"] = lambda self, adresse: aufrufe.append(("connect_ex", adresse)) or 0
    ns._orig["sendto"] = lambda self, daten, *rest: aufrufe.append(("sendto", rest[-1])) or len(daten)
    s = socket.socket()
    try:
        s.connect(("server.firma.test", 443))
        s.connect_ex(("doppel.test", 80))
        assert gesperrt(s.connect, ("boese.test", 443))
    finally:
        s.close()
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        u.sendto(b"x", ("server.firma.test", 53))
        assert gesperrt(u.sendto, b"x", ("8.8.8.8", 53))
    finally:
        u.close()
    assert aufrufe == [("connect", ("10.1.2.3", 443)), ("connect_ex", ("10.9.9.9", 80)),
                       ("sendto", ("10.1.2.3", 53))], aufrufe
    ok("connect/connect_ex/sendto verbinden mit der geprüften IP, nicht mit dem Namen (SYS-002)")

    # ------------------------------------------------------------ SYS-006: sendmsg
    if "sendmsg" in ns._orig:
        ns._orig["sendmsg"] = lambda self, puffer, *rest: aufrufe.append(("sendmsg", rest[2])) or 1
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            assert gesperrt(u.sendmsg, [b"x"], [], 0, ("8.8.8.8", 53))
            u.sendmsg([b"x"], [], 0, ("server.firma.test", 53))
        finally:
            u.close()
        assert aufrufe[-1] == ("sendmsg", ("10.1.2.3", 53)), aufrufe
        ok("sendmsg mit Adresse wird geprüft (SYS-006)")
    for ip, soll in {"2002:808:808::1": False, "2002:a01:203::1": True, "2001:0:4136:e378:8000:63bf:3fff:fdd2": False,
                     "64:ff9b::808:808": False, "::ffff:8.8.8.8": False, "100.64.0.1": True, "fe80::1%eth0": True,
                     "fd00::1": True, "239.255.255.250": True}.items():
        assert ns.intern(ip) is soll, (ip, soll)
    ok("6to4 nach eingebetteter IPv4, Teredo nie intern (SYS-006)")

    # ------------------------------------------------------------ SYS-005: libpq-Ziel
    assert ns.ziel_pruefen("server.firma.test", 5432) == "10.1.2.3"
    assert ns.ziel_pruefen("doppel.test,/tmp/sock", 5432) == "10.9.9.9,"
    assert ns.ziel_pruefen("/var/run/postgresql", 5432) is None
    assert ns.ziel_pruefen("10.4.4.4", 5432) == "10.4.4.4"
    assert gesperrt(ns.ziel_pruefen, "boese.test", 5432)
    try:
        ns.ziel_pruefen("gibtsnicht.test", 5432)
        raise AssertionError("nicht auflösbarer Name durchgelassen")
    except ns.ZielUnbekannt:
        pass
    ok("ziel_pruefen: geprüfte Adresse als hostaddr, nicht auflösbar abgewiesen (SYS-005)")

    from rohrlaser import db_verbindung as dv

    class Spion:
        OperationalError = Exception
        werte = None

        @classmethod
        def connect(cls, **werte):
            cls.werte = werte
            raise cls.OperationalError("Spion")

    for host, soll in (("server.firma.test", "10.1.2.3"), ("gibtsnicht.test", None)):
        v = dv.PostgresVerbindung.__new__(dv.PostgresVerbindung)
        v.zugang, v._passwort, v._zeitlimit_ms, v._psycopg = dict(host=host, benutzer="x"), "p", 1000, Spion
        Spion.werte = None
        try:
            v._verbinden_einmal()
        except dv.VerbindungWeg:
            pass
        if soll:
            assert Spion.werte and Spion.werte["hostaddr"] == soll and Spion.werte["host"] == host, Spion.werte
        else:
            assert Spion.werte is None, "Verbindungsversuch trotz unbekanntem Namen"
    ok("db_verbindung gibt libpq die geprüfte Adresse (hostaddr), Name bleibt für das Zertifikat")

    # ------------------------------------------------------------ SYS-003: UNC mit WebDAV-Zusatz
    for pfad in (r"\\8.8.8.8@SSL\freigabe", r"\\8.8.8.8@SSL@443\freigabe", r"\\8.8.8.8@80\freigabe",
                 r"\\8.8.8.8\freigabe", r"\\?\UNC\8.8.8.8@SSL\f", "//8.8.8.8@SSL/f", r"\\[2002:808:808::1]\f",
                 r"\\2002-808-808--1.ipv6-literal.net\f", r"\\boese.test@SSL\f"):
        assert gesperrt(ns.pfad_pruefen, pfad), pfad
        assert not ns.pfad_intern(pfad), pfad
    for pfad in (r"\\10.1.2.3@SSL\f", r"\\server.firma.test\f", r"C:\Daten", "", r"\\fe80--1s3.ipv6-literal.net\f"):
        ns.pfad_pruefen(pfad)
    ns.pfad_pruefen(r"\\gibtsnicht.test\f")            # gerade nicht auflösbar (Server-Assistent): geht durch
    assert gesperrt(ns.pfad_pruefen, r"\\gibtsnicht.test\f", unbekannt_ok=False)
    assert ns.pfad_intern(r"\\gibtsnicht.test\f")
    ok("UNC: WebDAV-Zusatz, [IPv6] und ipv6-literal werden als Rechner geprüft (SYS-003)")

    # ------------------------------------------------------------ SYS-004: Einstellungen (Kalkulation, Auslastung)
    ns._PFAD_MERKER.clear()
    ns.wert_pruefen({"a": [r"\\server.firma.test\x", "text"], "b": 3})
    assert gesperrt(ns.wert_pruefen, r"\\8.8.8.8\updates")
    assert gesperrt(ns.wert_pruefen, {"liste": ["C:\\a", r"\\8.8.8.8@SSL\m"]})
    assert ns.wert_intern("C:\\a") and not ns.wert_intern([r"\\8.8.8.8\x"])
    from rohrlaser import datenbank
    assert datenbank._netz_gefiltert(r"\\8.8.8.8\updates", "") == ""
    assert datenbank._netz_gefiltert(r"\\server.firma.test\u", "") == r"\\server.firma.test\u"
    quelle = (PROG / "rohrlaser" / "datenbank.py").read_text(encoding="utf-8")
    assert "netzschutz.wert_pruefen(wert)" in quelle.split("def _einstellung_schreiben", 1)[1][:400]
    from rl_auslastung import daten as ad
    with tempfile.TemporaryDirectory() as t:
        db = ad.Daten(Path(t) / "a.db", wer="test")
        if True:
            db.einstellung_setzen("uebergabe_ordner", r"\\server.firma.test\csv")
            assert db.einstellung("uebergabe_ordner") == r"\\server.firma.test\csv"
            assert gesperrt(db.einstellung_setzen, "uebergabe_ordner", r"\\8.8.8.8\csv")
            db.con.execute("UPDATE einstellungen SET wert = ? WHERE schluessel = 'uebergabe_ordner'",
                           (r"\\8.8.8.8\csv",))
            ns._PFAD_MERKER.clear()
            assert db.einstellung("uebergabe_ordner") in (None, "")
            db.schliessen()
            ok("Auslastung: Netzwerkpfad nach außen nicht speicherbar, alter Eintrag nicht benutzt (SYS-004)")
    ok("Einstellungen: Netzwerkpfad nach außen nicht speicherbar, alter Eintrag liefert die Vorgabe (SYS-004)")

    # ------------------------------------------------------------ Freigabe nie gemerkt (Codex-Befund #805)
    ns._PFAD_MERKER.clear()
    ns._orig["getaddrinfo"] = dns({"wechsel.test": ["10.4.4.4"]})
    assert ns.pfad_intern(r"\\wechsel.test\f") and "wechsel.test" not in ns._PFAD_MERKER
    ns._orig["getaddrinfo"] = dns({"wechsel.test": ["8.8.4.4"]})
    assert not ns.pfad_intern(r"\\wechsel.test\f"), "Freigabe darf nicht über einen DNS-Wechsel hinaus gelten"
    assert not ns.wert_intern([r"\\wechsel.test\f"])
    ok("UNC: Freigabe wird nicht gemerkt, DNS-Wechsel nach außen sofort abgewiesen")
finally:
    ns._orig.update(echt)
    ns.deaktivieren()

# ------------------------------------------------------------ SYS-007: Netzschutz in jedem Programmstart
for datei, vor in ((PROG / "start.py", None), (PROG / "step_messung" / "step_start.py", "freeze_support()"),
                   (PROG / "rl_auslastung" / "__main__.py", None), (PROG / "rohrlaser" / "__main__.py", "sys.exit(main())")):
    text = datei.read_text(encoding="utf-8")
    if datei.name == "step_start.py":       # Aufruf über das übersetzte Modul step_netz (Startdatei bleibt winzig)
        assert "netzschutz.aktivieren()" in (datei.parent / "step_netz.py").read_text(encoding="utf-8")
        text = text.replace("step_netz.aktivieren()", "netzschutz.aktivieren()")
    assert "netzschutz.aktivieren()" in text, datei
    if vor:
        assert text.index("netzschutz.aktivieren()") < text.rindex(vor) or "_netzschutz()" in text, datei
        if "_netzschutz()" in text:
            haupt = text.split('if __name__ == "__main__":', 1)[1]
            assert haupt.index("_netzschutz()") < haupt.index(vor), datei
spec = (PROG / "step_messung" / "step_messung.spec").read_text(encoding="utf-8")
assert "rohrlaser.netzschutz" in spec
ok("Netzschutz in Kalkulation, STEP-Import (vor freeze_support), Auslastung und Entwicklerstart (SYS-007)")
print("ALLE OK")
