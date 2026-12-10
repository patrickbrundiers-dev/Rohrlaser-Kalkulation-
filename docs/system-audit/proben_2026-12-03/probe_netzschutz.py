"""Audit-Probe A-2026-008 (03.12.2026): Netzschutz, DNS-Umgehung und UNC-Prüfung. Nur lesend, keine Produktänderung,
kein echter Verbindungsaufbau nach außen (die eigentliche Verbindung wird durch einen Spion ersetzt).

Aufruf: python docs/system-audit/proben_2026-12-03/probe_netzschutz.py  (aus dem Repository-Ordner)
Exitcode 0 = alle Proben gelaufen; die Ausgabe nennt je Probe BEFUND oder OK.
"""
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "programm"))
from rohrlaser import netzschutz as N  # noqa: E402

ergebnis = []


def melden(name, befund, text):
    ergebnis.append((name, befund))
    print(f"{'BEFUND' if befund else 'OK    '} {name}: {text}")


N.aktivieren(extra=[])
echt_gai = N._orig["getaddrinfo"]
echt_connect = N._orig["connect"]

# P1: DNS-Umgehung (TOCTOU). Erste Auflösung (Prüfung) liefert eine interne Adresse; geprüft wird, womit die echte
# connect-Funktion danach aufgerufen wird. Bekommt sie den Namen statt der geprüften IP, löst das Betriebssystem ein
# zweites Mal auf (DNS-Rebinding möglich).
aufrufe = []
N._orig["getaddrinfo"] = lambda host, port, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", port))]
N._orig["connect"] = lambda self, adresse: aufrufe.append(adresse)
s = socket.socket()
try:
    s.connect(("rebind.beispiel.test", 443))
finally:
    s.close()
melden("P1 DNS zweimal aufgelöst", bool(aufrufe) and aufrufe[0][0] == "rebind.beispiel.test",
       f"geprüft wurde 10.1.2.3, die echte connect-Funktion bekam {aufrufe[0]!r}")
N._orig["getaddrinfo"], N._orig["connect"] = echt_gai, echt_connect

# P2: ziel_pruefen (libpq) mit nicht auflösbarem Namen: wird durchgelassen
gai_fehler = 0


def kein_dns(*_a, **_k):
    raise socket.gaierror("kein DNS")


N._orig["getaddrinfo"] = kein_dns
# Stand C-2026-008 (09.12.2026): seit SYS-005 lehnt ziel_pruefen nicht auflösbare Namen ab (ZielUnbekannt) und gibt
# libpq die geprüfte Adresse mit – das ist das erwartete Verhalten, kein Abbruch der Probe mehr
try:
    N.ziel_pruefen("server.firma.example", 5432)
    melden("P2 ziel_pruefen ohne DNS", True, "Name ohne Auflösung wird für libpq freigegeben (libpq löst selbst auf)")
except N.ZielUnbekannt:
    melden("P2 ziel_pruefen ohne DNS", False, "abgelehnt (Name nicht auflösbar)")
except N.NachAussenGesperrt:
    melden("P2 ziel_pruefen ohne DNS", False, "gesperrt")
N._orig["getaddrinfo"] = echt_gai

# P3: UNC mit WebDAV-Zusatz (\\host@SSL\freigabe): Windows baut dafür HTTPS auf (WebClient-Dienst)
for pfad in (r"\\8.8.8.8@SSL\freigabe", r"\\8.8.8.8@SSL@443\freigabe", r"\\8.8.8.8@80\freigabe",
             r"\\8.8.8.8\freigabe"):
    try:
        N.pfad_pruefen(pfad)
        melden(f"P3 pfad_pruefen {pfad}", "@" in pfad, "durchgelassen")
    except N.NachAussenGesperrt:
        melden(f"P3 pfad_pruefen {pfad}", "@" not in pfad and False, "gesperrt")

# P4: Adressformen
faelle = {"::ffff:8.8.8.8": False, "64:ff9b::808:808": False, "2002:808:808::1": False, "100.64.0.1": True,
          "fe80::1%eth0": True, "0.0.0.0": True, "224.0.0.251": True, "239.255.255.250": True}
for ip, soll in faelle.items():
    ist = N.intern(ip)
    melden(f"P4 intern({ip})", ist != soll, f"intern={ist}, erwartet {soll}")

# P5: sendmsg ist nicht abgesichert (UDP an öffentliche Adresse ohne connect)
melden("P5 sendmsg ungeprüft", socket.socket.sendmsg is not N._sendto and not getattr(socket.socket.sendmsg,
       "__module__", "").endswith("netzschutz"), "socket.sendmsg wird vom Netzschutz nicht ersetzt")

N.deaktivieren()
print(f"\n{sum(b for _n, b in ergebnis)} Befund(e) in {len(ergebnis)} Proben")
