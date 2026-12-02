"""Netzschutz: das Programm baut keine Verbindung nach außen auf (Patrick 01.12.2026: „Programm darf nicht mit dem
Internet kommunizieren und keine sonstigen Verbindungen nach außen“).

Zusätzlich zum Entfernen aller Internet-Codepfade (Update, Fracht-Tarife, Shop-Abfragen) setzt aktivieren() beim
Start jedes Programmprozesses (Kalkulation, Server-Befehle und Rechner-Dienst, Auslastung) eine Sperre in die
Python-Sockets: connect, connect_ex und sendto sind nur noch zu internen Zielen erlaubt –

- Loopback (127.0.0.0/8, ::1), private Netze (10/8, 172.16/12, 192.168/16, fc00::/7), Link-Local (169.254/16,
  fe80::/10), Carrier-Grade-NAT/VPN (100.64/10), Multicast und Broadcast (Serversuche im LAN),
- und Netze, die die IT zusätzlich als intern einträgt (Firmennetz mit öffentlichen Adressen): Umgebungsvariable
  RL_NETZ_INTERN oder Datei „Netz-intern.txt“ im Programmordner, je Zeile bzw. durch Komma getrennt ein Netz in
  CIDR-Schreibweise (z. B. 193.24.0.0/16).

Jeder andere Versuch wird mit NachAussenGesperrt (PermissionError) abgewiesen und mitgeschrieben (versuche(),
Logger „rohrlaser.netzschutz“). Ein Rechnername wird vor dem Verbinden aufgelöst; zeigt er auf eine öffentliche
Adresse, gilt dasselbe. PostgreSQL (libpq), Outlook (COM) und andere Programme laufen nicht über Python-Sockets und
sind davon nicht betroffen; sie verbinden sich nur im Firmennetz bzw. sind eigene Programme des Benutzers.

Ohne Qt, ohne Datenbank.
"""
import ipaddress
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path

DATEI = "Netz-intern.txt"
UMGEBUNG = "RL_NETZ_INTERN"
VERSUCHE_MAX = 200
_EXTRA_FEST = (ipaddress.ip_network("100.64.0.0/10"),)

_log = logging.getLogger("rohrlaser.netzschutz")
_sperre = threading.Lock()
_zustand = dict(aktiv=False, extra=[], versuche=[])
_orig = {}


class NachAussenGesperrt(PermissionError):
    """Verbindung zu einem Ziel außerhalb des Firmennetzes abgewiesen."""


def netze_lesen(text):
    """Netze aus Text (Komma, Semikolon oder Zeilen; # = Kommentar). Ungültige Einträge werden übergangen."""
    out = []
    for zeile in str(text or "").replace(";", "\n").replace(",", "\n").splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if not zeile:
            continue
        try:
            out.append(ipaddress.ip_network(zeile, strict=False))
        except ValueError:
            _log.warning("Netzschutz: ungültiges Netz %r übergangen", zeile)
    return out


def intern(ip):
    """Ist ip (Text oder ip_address) ein internes Ziel?"""
    try:
        a = ipaddress.ip_address(str(ip).split("%", 1)[0])
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    if a.is_loopback or a.is_private or a.is_link_local or a.is_multicast or a.is_unspecified:
        return True
    if str(a) == "255.255.255.255":
        return True
    return any(a in n for n in (*_EXTRA_FEST, *_zustand["extra"]) if n.version == a.version)


def netz_intern(netz):
    """Liegt ein ganzes Netz (Text wie 192.168.1.0/24 oder ip_network) im Firmennetz? 0.0.0.0/0, ::/0 und
    öffentliche Netze: nein, außer die IT hat sie in Netz-intern.txt / RL_NETZ_INTERN als intern eingetragen."""
    try:
        n = netz if isinstance(netz, (ipaddress.IPv4Network, ipaddress.IPv6Network)) else \
            ipaddress.ip_network(str(netz).strip(), strict=False)
    except ValueError:
        return False
    if n.prefixlen == 0:
        return False
    if n.is_loopback or n.is_private or n.is_link_local:
        return True
    extra = (*_EXTRA_FEST, *(_zustand["extra"] if _zustand["aktiv"] else extra_netze()))
    return any(n.version == e.version and n.subnet_of(e) for e in extra)


def ziel_pruefen(host, port=None):
    """Ziel einer Verbindung, die nicht über Python-Sockets läuft (PostgreSQL/libpq), vor dem Verbinden prüfen:
    NachAussenGesperrt, wenn host auf eine Adresse außerhalb des Firmennetzes zeigt. Wirkt nur bei aktivem
    Netzschutz. Ein Name, der sich nicht auflösen lässt, wird hier nicht abgewiesen (dann scheitert die Verbindung
    selbst mit ihrer eigenen Meldung). Mehrere Rechner wie bei libpq (a,b) werden einzeln geprüft."""
    if not _zustand["aktiv"]:
        return
    for h in str(host or "").split(","):
        h = h.strip()
        if not h or h.startswith("/") or h.startswith("@"):       # Unix-Socket
            continue
        try:
            pruefen((h, int(port) if port else 0))
        except socket.gaierror:
            continue


def unc_rechner(pfad):
    """Rechnername eines UNC-Pfads (\\\\rechner\\freigabe\\… oder //rechner/…), sonst ''."""
    s = str(pfad or "").strip().replace("/", "\\")
    for vorsatz in ("\\\\?\\UNC\\", "\\\\.\\UNC\\"):     # erweiterte Form \\?\UNC\rechner\freigabe
        if s.upper().startswith(vorsatz.upper()):
            return s[len(vorsatz):].split("\\", 1)[0].strip()
    if not s.startswith("\\\\") or s.startswith("\\\\?\\") or s.startswith("\\\\.\\"):
        return ""
    return s[2:].split("\\", 1)[0].strip()


def pfad_pruefen(pfad):
    """Netzwerkpfad (Ablage, zweites Sicherungsziel) vor dem Eintragen prüfen: ein UNC-Pfad muss auf einen Rechner im
    Firmennetz zeigen (Windows-Dateifreigaben laufen nicht über Python-Sockets). NachAussenGesperrt sonst. Wirkt
    unabhängig davon, ob der Netzschutz im Prozess aktiv ist (Eintragen ist selten, die Regel gilt immer)."""
    rechner = unc_rechner(pfad)
    if not rechner:
        return
    try:
        ips = _ips(rechner, 445)
    except OSError:
        return                                  # nicht auflösbar: das Eintragen selbst meldet „nicht erreichbar“
    for ip in ips:
        if not intern(ip):
            _melden(rechner, ip)
            raise NachAussenGesperrt(f"{pfad} liegt außerhalb des Firmennetzes ({rechner} = {ip}). Ablage und "
                                     "Sicherung nur im eigenen Netz.")


def pfad_intern(pfad):
    """True, wenn pfad kein UNC-Pfad außerhalb des Firmennetzes ist (für gespeicherte Pfade vor jeder Benutzung)."""
    try:
        pfad_pruefen(pfad)
    except NachAussenGesperrt:
        return False
    return True


def _melden(ziel, ip):
    eintrag = dict(zeit=time.strftime("%Y-%m-%d %H:%M:%S"), ziel=str(ziel)[:200], ip=str(ip))
    with _sperre:
        _zustand["versuche"].insert(0, eintrag)
        del _zustand["versuche"][VERSUCHE_MAX:]
    _log.warning("Netzschutz: Verbindung nach außen abgewiesen: %s (%s)", ziel, ip)


def _ips(host, port=None):
    try:
        ipaddress.ip_address(str(host).split("%", 1)[0])
        return [str(host)]
    except ValueError:
        pass
    aufloesen = _orig.get("getaddrinfo", socket.getaddrinfo)
    return sorted({i[4][0] for i in aufloesen(host, port)})


def pruefen(adresse, familie=None):
    """Ziel einer Verbindung prüfen (adresse wie bei socket.connect). NachAussenGesperrt, wenn nicht intern."""
    if familie is not None and familie not in (socket.AF_INET, socket.AF_INET6):
        return                                  # z. B. AF_UNIX
    if not isinstance(adresse, tuple) or not adresse:
        return
    host = adresse[0]
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host in ("", "<broadcast>"):
        return
    for ip in _ips(host, adresse[1] if len(adresse) > 1 else None):
        if not intern(ip):
            _melden(host, ip)
            raise NachAussenGesperrt(f"Verbindung nach außen gesperrt: {host} ({ip}). Das Programm verbindet sich nur "
                                     "mit diesem PC und dem Firmennetz.")


def _connect(self, adresse):
    pruefen(adresse, self.family)
    return _orig["connect"](self, adresse)


def _connect_ex(self, adresse):
    pruefen(adresse, self.family)
    return _orig["connect_ex"](self, adresse)


def _sendto(self, daten, *rest):
    if rest:
        pruefen(rest[-1], self.family)
    return _orig["sendto"](self, daten, *rest)


def extra_netze(programmordner=None):
    """Zusätzliche interne Netze aus RL_NETZ_INTERN und Netz-intern.txt im Programmordner."""
    text = os.environ.get(UMGEBUNG, "")
    ordner = Path(programmordner) if programmordner else (
        Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None)
    if ordner is not None:
        try:
            text += "\n" + (ordner / DATEI).read_text(encoding="utf-8")
        except OSError:
            pass
    return netze_lesen(text)


def aktivieren(extra=None, programmordner=None):
    """Sperre setzen (mehrfach aufrufbar). extra: zusätzliche interne Netze (sonst extra_netze()). Ergebnis: True."""
    with _sperre:
        if extra is None:
            _zustand["extra"] = extra_netze(programmordner)
        else:
            _zustand["extra"] = netze_lesen("\n".join(str(x) for x in extra))
        if _zustand["aktiv"]:
            return True
        _orig.update(connect=socket.socket.connect, connect_ex=socket.socket.connect_ex, sendto=socket.socket.sendto,
                     getaddrinfo=socket.getaddrinfo)
        socket.socket.connect = _connect
        socket.socket.connect_ex = _connect_ex
        socket.socket.sendto = _sendto
        _zustand["aktiv"] = True
    return True


def deaktivieren():
    """Nur für Tests: Sperre aufheben."""
    with _sperre:
        if not _zustand["aktiv"]:
            return
        socket.socket.connect = _orig["connect"]
        socket.socket.connect_ex = _orig["connect_ex"]
        socket.socket.sendto = _orig["sendto"]
        _zustand["aktiv"] = False


def aktiv():
    return _zustand["aktiv"]


def versuche():
    """Abgewiesene Verbindungsversuche dieses Prozesses (neueste zuerst)."""
    with _sperre:
        return list(_zustand["versuche"])
