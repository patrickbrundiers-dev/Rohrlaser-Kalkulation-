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
    if a.version == 6 and a.teredo is not None:     # Teredo (2001::/32): Tunnel ins Internet (Audit SYS-006)
        return False
    if a.version == 6 and a.sixtofour is not None:  # 6to4 (2002::/16): zählt die eingebettete IPv4-Adresse
        return intern(a.sixtofour)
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


class ZielUnbekannt(ConnectionError):
    """Rechnername lässt sich nicht auflösen (dann wird auch nicht verbunden)."""


def ziel_pruefen(host, port=None):
    """Ziel einer Verbindung, die nicht über Python-Sockets läuft (PostgreSQL/libpq), vor dem Verbinden prüfen:
    NachAussenGesperrt, wenn host auf eine Adresse außerhalb des Firmennetzes zeigt; ZielUnbekannt, wenn sich ein Name
    nicht auflösen lässt. Wirkt nur bei aktivem Netzschutz (sonst None).

    Ergebnis: die geprüften Adressen als libpq-„hostaddr“ (je Rechner in host eine, durch Komma getrennt, leer für
    Unix-Sockets) oder None. Der Aufrufer gibt sie libpq mit, damit libpq nicht ein zweites Mal auflöst und dabei
    eine andere Adresse bekommt als die geprüfte (Audit SYS-005); host bleibt für die Zertifikatsprüfung."""
    if not _zustand["aktiv"]:
        return None
    adressen = []
    for h in str(host or "").split(","):
        h = h.strip()
        if not h or h.startswith("/") or h.startswith("@"):       # Unix-Socket
            adressen.append("")
            continue
        try:
            ips = pruefen((h, int(port) if port else 0))
        except (socket.gaierror, UnicodeError) as e:
            raise ZielUnbekannt(f"Rechner {h} wurde im Netz nicht gefunden (Name nicht auflösbar).") from e
        adressen.append(_bevorzugt(ips))
    return ",".join(adressen) if any(adressen) else None


def _bevorzugt(ips, version=None):
    """Erste Adresse der gewünschten IP-Version (Vorgabe: IPv4 vor IPv6), sonst die erste."""
    def ver(ip):
        try:
            return ipaddress.ip_address(str(ip).split("%", 1)[0]).version
        except ValueError:
            return 0
    for v in ((version,) if version else (4, 6)):
        for ip in ips:
            if ver(ip) == v:
                return ip
    return ips[0] if ips else ""


def unc_rechner(pfad):
    """Rechnername eines UNC-Pfads (\\\\rechner\\freigabe\\… oder //rechner/…), sonst ''."""
    s = str(pfad or "").strip().replace("/", "\\")
    for vorsatz in ("\\\\?\\UNC\\", "\\\\.\\UNC\\"):     # erweiterte Form \\?\UNC\rechner\freigabe
        if s.upper().startswith(vorsatz.upper()):
            return s[len(vorsatz):].split("\\", 1)[0].strip()
    if not s.startswith("\\\\") or s.startswith("\\\\?\\") or s.startswith("\\\\.\\"):
        return ""
    return s[2:].split("\\", 1)[0].strip()


def unc_host(rechner):
    """Rechnername ohne WebDAV-Zusatz: „server@SSL@443“ -> „server“, „[fe80::1]“ -> „fe80::1“, IPv6 als
    „fe80--1.ipv6-literal.net“ -> „fe80::1“."""
    h = str(rechner or "").split("@", 1)[0].strip()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    if h.lower().endswith(".ipv6-literal.net"):
        h = h[:-len(".ipv6-literal.net")].replace("-", ":").replace("s", "%")
    return h


def pfad_pruefen(pfad, unbekannt_ok=True):
    """Netzwerkpfad (Ablage, Sicherungsziel, gemeinsamer Ordner, Update-Ordner …) vor dem Eintragen prüfen: ein
    UNC-Pfad muss auf einen Rechner im Firmennetz zeigen (Windows-Dateifreigaben und WebDAV laufen nicht über
    Python-Sockets). NachAussenGesperrt sonst. Wirkt unabhängig davon, ob der Netzschutz im Prozess aktiv ist.

    Geprüft wird der Rechnername ohne WebDAV-Zusatz (\\\\server@SSL@443\\… -> server, Audit SYS-003). Ein Name,
    der sich gerade nicht auflösen lässt, geht durch (Server-Assistent: eigener Name ist vor dem DNS-Eintrag oft noch
    unbekannt; Windows löst ihn dann genauso wenig auf, und pfad_intern prüft vor jeder Benutzung erneut);
    unbekannt_ok=False weist ihn ab."""
    rechner = unc_rechner(pfad)
    if not rechner:
        return
    host = unc_host(rechner)
    try:
        ips = _ips(host, 445)
    except (OSError, UnicodeError):
        if unbekannt_ok:
            return
        raise NachAussenGesperrt(f"{pfad}: Rechner {host or rechner} wurde im Netz nicht gefunden. Bitte einen "
                                 "Rechner im Firmennetz angeben.") from None
    for ip in ips:
        if not intern(ip):
            _melden(rechner, ip)
            raise NachAussenGesperrt(f"{pfad} liegt außerhalb des Firmennetzes ({rechner} = {ip}). Ablage und "
                                     "Sicherung nur im eigenen Netz.")


_PFAD_MERKER = {}                      # Rechnername -> (Zeit, intern) für pfad_intern (gespeicherte Pfade)
PFAD_MERKEN_S = 300                    # abgewiesene Rechner
PFAD_UNBEKANNT_S = 30                  # gerade nicht auflösbare Namen (Auflösen kann Sekunden dauern)


def pfad_intern(pfad):
    """True, wenn pfad kein UNC-Pfad außerhalb des Firmennetzes ist (für gespeicherte Pfade vor jeder Benutzung).
    Eine Freigabe wird nie gemerkt: ein Name, der eben intern war, wird bei jeder Benutzung neu aufgelöst (DNS kann
    inzwischen nach außen zeigen, Codex-Befund #805). Gemerkt werden nur Abweisungen (5 Minuten) und gerade nicht
    auflösbare Namen (30 Sekunden), damit nicht jedes Lesen einer Einstellung auf eine Zeitüberschreitung wartet."""
    rechner = unc_rechner(pfad)
    if not rechner:
        return True
    schluessel = rechner.lower()
    jetzt = time.monotonic()
    alt = _PFAD_MERKER.get(schluessel)
    if alt is not None and jetzt - alt[0] < (PFAD_UNBEKANNT_S if alt[1] else PFAD_MERKEN_S):
        return alt[1]
    try:
        ips = _ips(unc_host(rechner), 445)
    except (OSError, UnicodeError):             # gerade nicht auflösbar: durchlassen (wie pfad_pruefen), kurz merken
        _PFAD_MERKER[schluessel] = (jetzt, True)
        return True
    for ip in ips:
        if not intern(ip):
            _melden(rechner, ip)
            _PFAD_MERKER[schluessel] = (jetzt, False)
            return False
    _PFAD_MERKER.pop(schluessel, None)
    return True


def wert_pruefen(wert):
    """Alle UNC-Pfade in einem Einstellungswert (Text, Liste, dict) prüfen, bevor er gespeichert wird (jede Einstellung,
    Audit SYS-004): NachAussenGesperrt bei einem Rechner außerhalb des Firmennetzes. Ein gerade nicht auflösbarer
    Name wird hier durchgelassen (Abgleich, Rechner aus); beim Benutzen prüft pfad_intern erneut."""
    for text in _texte(wert):
        pfad_pruefen(text)


def wert_intern(wert):
    """True, wenn kein UNC-Pfad im Wert außerhalb des Firmennetzes liegt (Benutzen gespeicherter Werte)."""
    return all(pfad_intern(t) for t in _texte(wert))


def _texte(wert, tiefe=0):
    if isinstance(wert, str):
        if unc_rechner(wert):
            yield wert
    elif tiefe < 4 and isinstance(wert, dict):
        for v in wert.values():
            yield from _texte(v, tiefe + 1)
    elif tiefe < 4 and isinstance(wert, (list, tuple)):
        for v in wert:
            yield from _texte(v, tiefe + 1)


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
    """Ziel einer Verbindung prüfen (adresse wie bei socket.connect). NachAussenGesperrt, wenn nicht intern.
    Ergebnis: die geprüften Adressen (leer, wenn nichts zu prüfen war, z. B. AF_UNIX)."""
    if familie is not None and familie not in (socket.AF_INET, socket.AF_INET6):
        return []                               # z. B. AF_UNIX
    if not isinstance(adresse, tuple) or not adresse:
        return []
    host = adresse[0]
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host in ("", "<broadcast>"):
        return []
    ips = _ips(host, adresse[1] if len(adresse) > 1 else None)
    for ip in ips:
        if not intern(ip):
            _melden(host, ip)
            raise NachAussenGesperrt(f"Verbindung nach außen gesperrt: {host} ({ip}). Das Programm verbindet sich nur "
                                     "mit diesem PC und dem Firmennetz.")
    return ips


def _geprueft(adresse, familie):
    """Ziel prüfen und den Rechnernamen durch die geprüfte Adresse ersetzen: die echte Verbindung bekommt die IP, nicht
    den Namen, damit das Betriebssystem nicht ein zweites Mal (womöglich anders) auflöst (Audit SYS-002)."""
    ips = pruefen(adresse, familie)
    if not ips or not isinstance(adresse, tuple):
        return adresse
    host = adresse[0].decode("ascii", "replace") if isinstance(adresse[0], bytes) else adresse[0]
    if ips == [host]:
        return adresse                          # schon eine Adresse
    ip = _bevorzugt(ips, 6 if familie == socket.AF_INET6 else 4 if familie == socket.AF_INET else None)
    return (ip, *adresse[1:])


def _connect(self, adresse):
    return _orig["connect"](self, _geprueft(adresse, self.family))


def _connect_ex(self, adresse):
    return _orig["connect_ex"](self, _geprueft(adresse, self.family))


def _sendto(self, daten, *rest):
    if rest:
        rest = (*rest[:-1], _geprueft(rest[-1], self.family))
    return _orig["sendto"](self, daten, *rest)


def _sendmsg(self, puffer, *rest):
    """socket.sendmsg(puffer[, ancdata[, flags[, adresse]]]): mit Adresse wie sendto prüfen (Audit SYS-006)."""
    if len(rest) >= 3 and rest[2] is not None:
        rest = (*rest[:2], _geprueft(rest[2], self.family), *rest[3:])
    return _orig["sendmsg"](self, puffer, *rest)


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
        if hasattr(socket.socket, "sendmsg"):            # nicht unter Windows
            _orig["sendmsg"] = socket.socket.sendmsg
            socket.socket.sendmsg = _sendmsg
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
        if "sendmsg" in _orig:
            socket.socket.sendmsg = _orig["sendmsg"]
        _zustand["aktiv"] = False


def aktiv():
    return _zustand["aktiv"]


def versuche():
    """Abgewiesene Verbindungsversuche dieses Prozesses (neueste zuerst)."""
    with _sperre:
        return list(_zustand["versuche"])
