"""Server im Netz finden (Serverversion professionell ausbauen, Paket C, Patrick 29.11.2026).

Der Rechner-Dienst am Server (--server rechnen) beantwortet eine kurze UDP-Anfrage auf Port SUCH_PORT mit dem, was
sonst in der Zugangsdatei steht: Name, Adressen, Port, Zertifikat der eigenen Zertifizierungsstelle (öffentlich),
Fingerabdruck, Programmversion und Schema. Kein Passwort, keine Benutzer, keine Daten.

Der Arbeitsplatz-Assistent fragt per Broadcast im eigenen Netz (oder gezielt eine eingegebene Adresse) und zeigt die
Antworten. Vertrauen entsteht wie bei der Zugangsdatei erst durch den Vergleich des Fingerabdrucks mit der Anzeige am
Server: verbunden wird danach ausschließlich mit TLS gegen genau dieses Zertifikat (sslmode verify-full). Eine gefälschte
Antwort bringt also höchstens einen falschen Fingerabdruck auf den Bildschirm, nie eine unverschlüsselte Verbindung.

Keine Fremdbibliothek, nur socket. Die Firewall-Regel dafür legt der Einrichtungs-Assistent an (UDP SUCH_PORT, nur
aus dem Firmennetz).
"""
import contextlib
import json
import os
import secrets
import socket
import threading
import time

from . import netzschutz

SUCH_PORT = int(os.environ.get("ROHRLASER_SUCH_PORT") or 45434)     # Tests: eigener Port
FRAGE = b"RLSUCHE1 "
ANTWORT_ART = "rohrlaser-server-antwort"
MAX_ANTWORTEN_S = 20            # Antworten je Sekunde höchstens (gegen Missbrauch als Verstärker)
MAX_PAKET = 60_000


def _frage(nonce):
    return FRAGE + nonce.encode("ascii")


def antwort_inhalt(zugang, version="", schema=""):
    """Antwort aus dem Inhalt der Zugangsdatei (server_betrieb.ZentralerServer.zugang_schreiben)."""
    return dict(art=ANTWORT_ART, name=zugang.get("name") or "Rohrlaser-Server", adressen=list(zugang["adressen"]),
                port=int(zugang.get("port") or 5432), datenbank=zugang.get("datenbank") or "rohrlaser",
                ca=zugang["ca"], installation=zugang.get("installation") or "", ablage=zugang.get("ablage") or "",
                version=str(version or ""), schema=str(schema or ""), rechner=socket.gethostname())


class Antworter:
    """Beantwortet Suchanfragen im Hintergrund (Thread). inhalt() liefert das aktuelle Antwort-dict (oder None, dann
    keine Antwort). Start/Stopp mehrfach aufrufbar."""

    def __init__(self, inhalt, port=SUCH_PORT, adresse="0.0.0.0", ausgabe=None):
        self.inhalt, self.port, self.adresse, self.ausgabe = inhalt, port, adresse, ausgabe
        self._sock = None
        self._faden = None
        self._halt = threading.Event()
        self.beantwortet = 0
        self._fenster = [time.monotonic(), 0]

    def starten(self):
        if self._faden is not None:
            return True
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        with contextlib.suppress(OSError, AttributeError):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((self.adresse, self.port))
        except OSError as e:
            s.close()
            if self.ausgabe:
                self.ausgabe(f"Serversuche: Port UDP {self.port} nicht verfügbar ({e}); Arbeitsplätze finden den "
                             "Server dann nur über Adresse oder Zugangsdatei.")
            return False
        s.settimeout(0.5)
        self._sock = s
        self._halt.clear()
        self._faden = threading.Thread(target=self._lauf, name="rl-serversuche", daemon=True)
        self._faden.start()
        return True

    def stoppen(self):
        self._halt.set()
        if self._faden is not None:
            self._faden.join(2)
        self._faden = None
        if self._sock is not None:
            with contextlib.suppress(OSError):
                self._sock.close()
        self._sock = None

    def _darf(self):
        jetzt = time.monotonic()
        if jetzt - self._fenster[0] >= 1.0:
            self._fenster = [jetzt, 0]
        self._fenster[1] += 1
        return self._fenster[1] <= MAX_ANTWORTEN_S

    def _lauf(self):
        while not self._halt.is_set():
            try:
                daten, absender = self._sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            if not daten.startswith(FRAGE) or len(daten) > 200 or not self._darf():
                continue
            if not netzschutz.intern(absender[0]):     # nie nach außen antworten (Audit 02.12.2026)
                continue
            nonce = daten[len(FRAGE):].decode("ascii", "replace").strip()[:64]
            try:
                inhalt = self.inhalt()
            except Exception:       # noqa: BLE001 – Suche darf den Dienst nie stören
                inhalt = None
            if not inhalt:
                continue
            paket = json.dumps(dict(inhalt, nonce=nonce), ensure_ascii=False).encode("utf-8")
            if len(paket) > MAX_PAKET:
                continue
            with contextlib.suppress(OSError):
                self._sock.sendto(paket, absender)
                self.beantwortet += 1


def _broadcast_ziele():
    """Broadcast-Adressen: allgemein und je eigener IPv4-Adresse das /24-Netz (ohne Fremdbibliothek genügt das für
    übliche Firmennetze; andere Netze per Adresse)."""
    ziele = ["255.255.255.255"]
    with contextlib.suppress(OSError):
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                ziele.append(ip.rsplit(".", 1)[0] + ".255")
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.254.254.254", 1))
        ip = s.getsockname()[0]
        if not ip.startswith("127."):
            ziele.append(ip.rsplit(".", 1)[0] + ".255")
    return list(dict.fromkeys(ziele))


def suchen(warten_s=1.5, ziele=None, port=SUCH_PORT):
    """Server im Netz suchen. ziele: Adressen (Vorgabe: Broadcast). Ergebnis: Liste von dicts wie
    server_betrieb.zugangsdatei_lesen (mit nachgerechnetem fingerabdruck) plus version, schema, rechner, antwort_von;
    je Server (Fingerabdruck) nur einmal."""
    from . import server_betrieb as sb
    nonce = secrets.token_hex(8)
    gefunden = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        with contextlib.suppress(OSError):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(0.2)
        for ziel in (ziele or _broadcast_ziele()):
            with contextlib.suppress(OSError):
                s.sendto(_frage(nonce), (str(ziel), int(port)))
        ende = time.monotonic() + warten_s
        while time.monotonic() < ende:
            try:
                daten, absender = s.recvfrom(MAX_PAKET + 1000)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                d = json.loads(daten.decode("utf-8"))
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("art") != ANTWORT_ART or d.get("nonce") != nonce or not d.get("ca"):
                continue
            try:
                finger = sb.fingerabdruck(d["ca"])
            except Exception:       # noqa: BLE001 – kaputtes Zertifikat: Antwort verwerfen
                continue
            adressen = [str(x) for x in (d.get("adressen") or []) if isinstance(x, str)]
            if absender[0] not in adressen:
                adressen.append(absender[0])        # so ist er sicher erreichbar
            z = dict(art="rohrlaser-server", name=str(d.get("name") or "Rohrlaser-Server")[:80], adressen=adressen,
                     port=int(d.get("port") or sb.PORT), datenbank=str(d.get("datenbank") or sb.DATENBANK),
                     ca=d["ca"], fingerabdruck=finger, installation=str(d.get("installation") or ""),
                     ablage=str(d.get("ablage") or ""), version=str(d.get("version") or ""),
                     schema=str(d.get("schema") or ""), rechner=str(d.get("rechner") or ""), antwort_von=absender[0])
            gefunden.setdefault(finger, z)
    return list(gefunden.values())


def fragen(adresse, warten_s=1.5, port=SUCH_PORT):
    """Gezielt einen Rechner fragen (Adresse oder Name). Ergebnis: dict oder None."""
    try:
        ip = socket.gethostbyname(str(adresse).strip())
    except OSError:
        return None
    for z in suchen(warten_s, ziele=[ip], port=port):
        gefragt = str(adresse).strip()           # die gefragte Adresse zuerst: über sie kam die Antwort
        z["adressen"] = [gefragt] + [x for x in z["adressen"] if x != gefragt]
        return z
    return None


def erreichbar(adresse, port, warten_s=3.0):
    """TCP-Verbindung zum Datenbank-Port möglich? (Text oder '' wenn gut) – für die Diagnose im Assistenten."""
    try:
        with socket.create_connection((str(adresse), int(port)), timeout=warten_s):
            return ""
    except socket.timeout:
        return (f"{adresse}:{port} antwortet nicht (Server aus, Firewall am Server oder Netz dazwischen, "
                "VPN?).")
    except OSError as e:
        return f"{adresse}:{port} nicht erreichbar: {e}"


def version_vergleich(server_version, eigene=None):
    """Text, wenn die Programmversion nicht zum Server passt, sonst ''."""
    from . import VERSION
    eigene = eigene or VERSION

    def zahl(v):
        try:
            return tuple(int(x) for x in str(v).split("."))
        except ValueError:
            return ()
    sv, ev = zahl(server_version), zahl(eigene)
    if not sv or sv == ev:
        return ""
    if ev < sv:
        return (f"Dieser Arbeitsplatz hat Version {eigene}, der Server {server_version}: bitte zuerst das Programm "
                "aktualisieren (Hilfe → Update-Center), sonst nur Ansehen.")
    return (f"Dieser Arbeitsplatz hat Version {eigene}, der Server {server_version}: der Verwalter stellt den Server "
            "nach der Anmeldung auf die neue Version um.")


def aus_umgebung():
    """ROHRLASER_KEINE_SUCHE=1 schaltet die Antwort am Server ab (Tests, abgeschottete Netze)."""
    return os.environ.get("ROHRLASER_KEINE_SUCHE", "") not in ("1", "ja", "true")
