"""Einrichtungs-Assistent für den zentralen Server (Server-Setup, Patrick 27.11.2026).

Statt rund zehn Befehlen in der Eingabeaufforderung (IT-Handbuch Kapitel 5) fragt der Assistent die Angaben auf
wenigen Seiten ab und führt die Schritte der Reihe nach aus:

  Voraussetzungen prüfen → Server anlegen (Datenbank, Zertifikate, 1. Administrator, Zugangsdatei) → Firewall-Regel
  → Freigabe der Ablage (SMB + NTFS-Rechte) → Ablage eintragen → zweites Sicherungsziel → Aufgabenplanung
  (Start, Rechner-Dienst, Sicherung mit Nachholen) → erste Sicherung mit Probe → Zustand anzeigen.

Jeder Server-Schritt ruft genau den Befehl aus server_betrieb.main auf, den die IT auch von Hand eingeben würde;
der Assistent ist also nur eine Oberfläche dafür. Ein schon eingerichteter Server bleibt unverändert (einrichten
startet ihn nur), der Assistent darf also erneut laufen, z. B. für ein neues Dienstkonto-Passwort.
Windows-Schritte (Firewall, Freigabe) laufen per PowerShell und nur unter Windows; anderswo werden sie übersprungen.

Assistent 2.0 (Paket C, 29.11.2026): Varianten Standard (Vorgaben, wenige Fragen), Benutzerdefiniert (Netz,
Freigabe, Sicherung wählbar), Erweitert (zusätzlich Port, Dienst, Serversuche) und Update (bestehender Server: Sicherung
vor dem Update, Dienst und Aufgaben erneuern, Funktionstest). Ein misslungener Schritt lässt sich nach dem Beheben
wiederholen (ausfuehren(..., ab=Nr)): die fertigen Schritte davor bleiben. Am Ende prüft ein Funktionstest den Server
so, wie ihn ein Arbeitsplatz sieht (TLS-Anmeldung mit Zertifikat, Schreiben/Lesen, Antwort auf die Serversuche), und
die Zusammenfassung nennt jeden Schritt mit Ergebnis.

Aufruf: Rohrlaser-Angebotskalkulation.exe --server-assistent            (Fenster)
        Rohrlaser-Angebotskalkulation.exe --server-assistent ANTWORTEN.json   (ohne Fenster, für Skripte)
Das Protokoll steht danach in <Server-Ordner>/Einrichtung.txt.
"""
import contextlib
import datetime
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import pg_lokal
from . import server_betrieb as sb
from . import server_finden as sf
from . import server_sicherung as ss

PROTOKOLL = "Einrichtung.txt"
MERKER = "Server-Ordner.txt"       # neben der .exe, liest das Server-Setup (programm/installer/server.iss)
FREIGABE_NAME = "Rohrlaser-Ablage"
GRUPPE_VORGABE = "GG-Rohrlaser-Benutzer"
FIREWALL_REGEL = "Rohrlaser PostgreSQL"
FREI_GB_MIN = 20            # weniger freier Platz auf dem Laufwerk des Server-Ordners: Warnung
KUERZEL = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,7}$")
SUCHE_REGEL = "Rohrlaser Serversuche"
VARIANTEN = {
    "standard": ("Standard", "Empfohlen: Vorgaben für ein Firmennetz, nur Ordner, Firma, Administrator und "
                             "Dienstkonto angeben."),
    "benutzerdefiniert": ("Benutzerdefiniert", "Netz, Freigabe der Ablage, Sicherungszeiten und zweites Ziel "
                                               "selbst festlegen."),
    "erweitert": ("Erweitert", "Zusätzlich Port, Windows-Dienst und Serversuche; für IT mit eigenen Vorgaben."),
    "update": ("Update", "Bestehenden Server nach einem Programm-Update prüfen: Sicherung, Dienst und Aufgaben "
                         "erneuern, Funktionstest."),
    "wiederherstellen": ("Server wiederherstellen", "Neuer Server-Rechner nach einem Ausfall: Datenbank, Ablage und "
                                                     "Zertifikate aus der Sicherung (auf Wunsch bis zu einem "
                                                     "Zeitpunkt), danach wie beim Einrichten."),
}


class AssistentFehler(Exception):
    pass


@dataclass
class Angaben:
    ordner: str = ""                                     # Vorschlag: <Systemlaufwerk>\RohrlaserServer
    firma: str = ""
    admin: str = ""
    admin_name: str = ""
    admin_passwort: str = field(default="", repr=False)
    adressen: list = field(default_factory=list)        # DNS-Name und feste IP des Servers
    port: int = sb.PORT
    firewall: bool = True
    firewall_quelle: str = "LocalSubnet"                 # oder z. B. 192.168.1.0/24
    freigabe: bool = True
    freigabe_name: str = FREIGABE_NAME
    gruppe: str = GRUPPE_VORGABE
    ablage_pfad: str = ""                                # leer: \\<Name>\<Freigabe>
    nas: str = ""                                        # zweites Sicherungsziel, leer = keins
    uhrzeiten: str = ss.UHRZEITEN
    konto: str = ""                                      # leer: angemeldetes Konto
    konto_passwort: str = field(default="", repr=False)
    nur_angemeldet: bool = False                         # Aufgaben ohne Passwort, nur bei Anmeldung (Test/Einzelplatz)
    erste_sicherung: bool = True
    variante: str = "standard"
    dienst: bool = True                                  # Datenbank als Windows-Dienst
    suche: bool = True                                   # Arbeitsplätze finden den Server im Netz (UDP)
    quelle: str = ""                                     # S8 wiederherstellen: Sicherungsordner (NAS, zweites Ziel)
    sicherungs_kennwort: str = field(default="", repr=False)
    zeitpunkt: str = ""                                  # S8: leer = neueste Sicherung, sonst "JJJJ-MM-TT HH:MM"
    zertifikat: bool = True                              # S8: Zertifikate und Zugangsdatei aus der Sicherung

    def ohne_geheimnisse(self):
        d = asdict(self)
        d.pop("admin_passwort")
        d.pop("konto_passwort")
        d.pop("sicherungs_kennwort")
        return d


def rechnername():
    """Name dieses Rechners, wie ihn die Arbeitsplätze im Netz finden. Unter Windows COMPUTERNAME (Echttest
    29.11.2026: socket.gethostname() lieferte „Brundiers“, der Rechner heißt FAM_BRUNDIERS, „Brundiers“ war im
    Netz nicht auflösbar)."""
    if os.name == "nt" and os.environ.get("COMPUTERNAME", "").strip():
        return os.environ["COMPUTERNAME"].strip()
    return socket.gethostname()


def adressen_pruefen(adressen, port, aufloesen=None):
    """(auflösbar, nicht auflösbar): jede Adresse der Zugangsdatei muss sich auflösen lassen, sonst finden die
    Arbeitsplätze den Server darüber nicht."""
    aufloesen = aufloesen or (lambda x: socket.getaddrinfo(x, int(port), type=socket.SOCK_STREAM))
    gut, schlecht = [], []
    for x in adressen or []:
        try:
            aufloesen(x)
            gut.append(x)
        except (OSError, UnicodeError):
            schlecht.append(x)
    return gut, schlecht


def vorschlag():
    """Angaben mit Vorgaben aus diesem Rechner: Rechnername und IP, Laufwerk D: wenn vorhanden, angemeldetes Konto."""
    a = Angaben()
    name = rechnername()
    adressen = [name]
    try:
        ip = socket.gethostbyname(name)
        if ip and not ip.startswith("127."):
            adressen.append(ip)
    except OSError:
        pass
    a.adressen = adressen
    if os.name == "nt":     # Laufwerk der Daten wählt die IT im Assistenten (IT-Handbuch: eigenes Datenlaufwerk)
        a.ordner = os.environ.get("SystemDrive", "C:") + "\\RohrlaserServer"
    else:
        a.ordner = str(Path.home() / "RohrlaserServer")
    a.konto = ss.konto_vorgabe()
    return a


def variante_anwenden(a):
    """Vorgaben der Variante setzen (Standard: alles wie empfohlen; die anderen lassen die Angaben stehen)."""
    if a.variante not in VARIANTEN:
        raise AssistentFehler(f"Unbekannte Variante {a.variante}")
    if a.variante == "standard":
        a.port, a.firewall, a.firewall_quelle, a.freigabe = sb.PORT, True, "LocalSubnet", True
        a.freigabe_name, a.uhrzeiten, a.erste_sicherung = FREIGABE_NAME, ss.UHRZEITEN, True
        a.dienst = a.suche = True
    return a


def ablage_unc(a):
    return a.ablage_pfad.strip() or f"\\\\{(a.adressen or [socket.gethostname()])[0]}\\{a.freigabe_name}"


def pruefen(a):
    """Fehler in den Angaben als Liste von Texten (leer = alles gut)."""
    f = []
    if a.variante == "update":
        if not (Path(a.ordner) / "pg").exists():
            f.append(f"Server-Ordner: unter {a.ordner} ist kein Server eingerichtet (Variante Update braucht einen).")
        if os.name == "nt" and not a.konto_passwort and not a.nur_angemeldet:
            f.append("Windows-Passwort des Dienstkontos fehlt (die Aufgaben werden neu eingetragen).")
        return f
    if a.variante == "wiederherstellen":
        if (Path(a.ordner) / "pg").exists():
            f.append(f"Server-Ordner: unter {a.ordner} liegt schon ein Server; Wiederherstellen braucht einen leeren "
                     "Ordner (am alten Server: „zurueckholen“).")
        from . import server_wiederherstellen as sw_
        f += sw_.pruefen(a.quelle, a.zeitpunkt or None)["fehler"]
        if a.zertifikat and not a.sicherungs_kennwort:
            f.append("Sicherungskennwort fehlt (die Serverschlüssel liegen verschlüsselt in der Sicherung).")
    if not a.ordner.strip() or not (Path(a.ordner).is_absolute() or re.match(r"^[A-Za-z]:\\", a.ordner)):
        f.append("Server-Ordner: bitte einen vollständigen Pfad angeben, z. B. D:\\RohrlaserServer.")
    if not KUERZEL.match(a.admin or ""):
        f.append("Administrator: Kürzel mit 1 bis 8 Buchstaben/Ziffern, beginnt mit einem Buchstaben.")
    if len(a.admin_passwort or "") < 8:
        f.append("Administrator: Passwort mit mindestens 8 Zeichen.")
    if not a.firma.strip() and a.variante != "wiederherstellen":
        f.append("Firmenname fehlt (steht in der Zugangsdatei und im Programm).")
    if not a.adressen:
        f.append("Mindestens eine Adresse des Servers angeben (DNS-Name, feste IP).")
    for x in a.adressen:
        if not re.match(r"^[A-Za-z0-9.\-:_]+$", x):
            f.append(f"Adresse „{x}“: nur Buchstaben, Ziffern, Punkt, Minus, Unterstrich, Doppelpunkt.")
    if not 1 <= int(a.port) <= 65535:
        f.append("Port zwischen 1 und 65535.")
    if a.freigabe and not re.match(r"^[A-Za-z0-9_\-$]{1,80}$", a.freigabe_name or ""):
        f.append("Name der Freigabe: Buchstaben, Ziffern, _ und - (z. B. Rohrlaser-Ablage).")
    if a.nas and not (a.nas.startswith("\\\\") or Path(a.nas).is_absolute()):
        f.append("Zweites Sicherungsziel: vollständiger Pfad, z. B. \\\\NAS\\Backup\\Rohrlaser.")
    if a.nas:
        from . import netzschutz
        try:
            netzschutz.pfad_pruefen(a.nas)
        except netzschutz.NachAussenGesperrt as e:
            f.append(f"Zweites Sicherungsziel: {e}")
    f.extend(quelle_fehler(a.firewall_quelle))
    try:
        ss._uhrzeiten(a.uhrzeiten)
    except ss.SicherungFehler as e:
        f.append(f"Sicherungszeiten: {e}")
    if os.name == "nt" and not a.konto_passwort and not a.nur_angemeldet:
        f.append("Windows-Passwort des Dienstkontos fehlt (die Aufgaben laufen auch ohne Anmeldung).")
    return f


def quelle_fehler(quelle):
    """Fehler in der Firewall-Quelle (Komma-Liste): nur LocalSubnet oder Netze/Adressen im Firmennetz. „Any“, „alle“
    und öffentliche Adressen würden Zugriffe aus dem Internet zulassen (Audit 02.12.2026)."""
    from . import netzschutz
    out = []
    for q in [x.strip() for x in str(quelle or "LocalSubnet").split(",") if x.strip()]:
        if q.lower() in ("localsubnet", "localsubnet4", "localsubnet6"):
            continue
        if q.lower() in ("any", "alle", "all", "*", "internet"):
            out.append(f"Firewall: „{q}“ würde Zugriffe aus dem Internet erlauben. Bitte LocalSubnet oder das "
                       "Firmennetz angeben, z. B. 192.168.1.0/24.")
            continue
        teile = q.split("-")            # Bereich a-b wie bei New-NetFirewallRule
        try:
            netze = [ipaddress.ip_network(x.strip(), strict=False) for x in teile] if len(teile) <= 2 else []
        except ValueError:
            netze = []
        if not netze:
            out.append(f"Firewall: „{q}“ ist keine Adresse und kein Netz (z. B. LocalSubnet, 192.168.1.0/24).")
        elif not all(netzschutz.netz_intern(n) for n in netze):
            out.append(f"Firewall: „{q}“ liegt außerhalb des Firmennetzes. Nur private Netze oder Netze aus "
                       "Netz-intern.txt.")
    return out


def ps_text(s):
    """Text als PowerShell-Zeichenkette in einfachen Anführungszeichen."""
    return "'" + str(s).replace("'", "''") + "'"


def ist_admin():
    if os.name != "nt":
        return True
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:       # noqa: BLE001
        return False


@dataclass
class Schritt:
    titel: str
    art: str                    # "server" (server_betrieb.main), "windows" (PowerShell), "pruefen", "dienst", "test"
    befehl: list
    pflicht: bool = True        # misslingt ein Pflichtschritt, hört der Assistent auf


def schritte(a):
    """Die Schritte für die Angaben a, in der Reihenfolge des IT-Handbuchs (Kapitel 3 bis 5)."""
    if a.variante == "update":
        return update_schritte(a)
    if a.variante == "wiederherstellen":
        return wiederherstellen_schritte(a)
    o = ["--ordner", a.ordner, "--port", str(a.port)]
    ablage = a.ordner.rstrip("\\/") + ("\\" if "\\" in a.ordner else "/") + sb.ABLAGE_ORDNER
    s = [Schritt("Voraussetzungen prüfen", "pruefen", [])]
    s.append(Schritt("Server anlegen (Datenbank, Zertifikate, Administrator, Zugangsdatei)", "server",
                     ["einrichten", *o, "--admin", a.admin, "--name", a.firma, "--adresse", *a.adressen]))
    s.append(Schritt("Programmdaten anlegen (wie beim ersten Start als Administrator)", "daten", []))
    # Paket A 29.11.: die Datenbank nimmt Anmeldungen nur aus denselben Netzen an wie die Firewall-Regel
    netze = [n.strip() for n in str(a.firewall_quelle or "LocalSubnet").split(",") if n.strip()]
    s.append(Schritt("Anmeldung nur aus dem Firmennetz: " + ", ".join(netze), "server",
                     ["netz", *o, "--netz", *netze]))
    if a.dienst:
        s.append(Schritt("Datenbank als Windows-Dienst (Neustart nach Absturz)", "dienst", ["dienst", *o],
                         pflicht=False))
    if a.firewall:
        s.append(firewall_schritt(a))
    if a.freigabe:
        konto = a.konto or ss.konto_vorgabe()
        s.append(Schritt(f"Freigabe {a.freigabe_name} für {a.gruppe or 'die Mitarbeiter'}", "windows",
                         [freigabe_befehl(ablage, a.freigabe_name, konto, a.gruppe)]))
        s.append(Schritt("Ablage für die Arbeitsplätze eintragen", "server", ["ablage", *o, "--pfad", ablage_unc(a)]))
    elif a.ablage_pfad:
        s.append(Schritt("Ablage für die Arbeitsplätze eintragen", "server", ["ablage", *o, "--pfad", a.ablage_pfad]))
    if a.nas:
        s.append(Schritt("Zweites Sicherungsziel eintragen", "server", ["sicherungsziel", *o, "--pfad", a.nas]))
    s.append(Schritt("Aufgabenplanung: Start, Rechner-Dienst, Sicherung"
                     + (" (nur bei Anmeldung)" if a.nur_angemeldet else ""), "server", aufgaben_befehl(a)))
    s.append(rechte_schritt(a))
    if a.erste_sicherung:
        s.append(Schritt("Erste Sicherung mit Rücksicherungsprobe", "server", ["sichern", *o, "--anlass",
                                                                               "Einrichtung"]))
    s.append(Schritt("Funktionstest wie ein Arbeitsplatz (TLS-Anmeldung, Schreiben/Lesen, Serversuche)", "test", []))
    s.append(Schritt("Zustand prüfen (Server-Dienst mit Lebenszeichen)", "zustand", ["status", *o]))
    return s


def aufgaben_befehl(a):
    """Befehl für den Schritt Aufgabenplanung (Konto, Uhrzeiten, ggf. nur bei Anmeldung)."""
    auf = ["aufgaben", "--ordner", a.ordner, "--port", str(a.port), "--uhrzeit", a.uhrzeiten]
    if a.konto:
        auf += ["--konto", a.konto]
    if a.nur_angemeldet:
        auf.append("--nur-angemeldet")
    return auf


def braucht_konto_passwort(a, nr):
    """True, wenn Schritt nr (ab 1) die Aufgaben mit Windows-Passwort einträgt: vor „Wiederholen“ fragt der
    Assistent dann Konto und Passwort neu ab (Echttest 29.11.2026: der alte, abgelehnte Wert wurde sonst wieder
    benutzt und der Schritt brach sofort mit demselben Fehler ab)."""
    liste = schritte(a)
    return 1 <= nr <= len(liste) and (liste[nr - 1].befehl or [""])[0] == "aufgaben"


# Sicherheitsbefund S-01 (Laptop-Test 29.11.2026): Schlüssel der Zertifizierungsstelle, Serverschlüssel und
# Zugangsdaten im Server-Ordner waren für alle Windows-Benutzer lesbar und änderbar (Rechte von C:\ geerbt).
# Der Server-Ordner bekommt eigene Rechte ohne Vererbung: SYSTEM, Administratoren, der Datenbank-Dienst
# (NetworkService) und das Konto der Aufgaben. Die Ablage behält ihr eigenes Recht für die Mitarbeiter-Gruppe.
SID_SYSTEM, SID_ADMINS, SID_DIENST = "S-1-5-18", "S-1-5-32-544", "S-1-5-20"
SID_OFFEN = {"S-1-1-0": "Jeder", "S-1-5-11": "Authentifizierte Benutzer", "S-1-5-32-545": "Benutzer",
             "S-1-5-32-546": "Gäste"}
# Seit 01.12.2026 liegen die Schlüssel unter Zertifikate\\…\\private (zertifikate.py); die alten Orte bleiben in
# der Liste, damit ein noch nicht umgezogener Server-Ordner ebenso geschützt wird.
GEHEIME_DATEIEN = ("Zertifikate/ca/private/ca.key", "Zertifikate/server/private/server.key", "ca.key", "server.key",
                   pg_lokal.ZUGANG, "pg/server.key")


def geheime_dateien(a):
    """Pfade (Text) der Dateien mit Schlüsseln und Zugangsdaten im Server-Ordner, dazu die Zugangsdatei."""
    o = a.ordner.rstrip("\\/")
    t = "\\" if "\\" in o or os.name == "nt" else "/"
    return [o + t + n.replace("/", t) for n in (*GEHEIME_DATEIEN, sb.ZUGANG_DATEI)]


def rechte_befehl(a, konto=None):
    """PowerShell: Rechte des Server-Ordners ohne Vererbung (S-01), die geheimen Dateien zusätzlich nur lesbar für
    Dienst und Aufgaben-Konto; danach die Prüfung (rechte_pruefen_befehl)."""
    konto = konto or a.konto or ss.konto_vorgabe()
    befehl = (f"$p = {ps_text(a.ordner.rstrip(chr(92) + '/'))}; $k = {ps_text(konto)}; "
              f"icacls $p /inheritance:r /grant:r '*{SID_SYSTEM}:(OI)(CI)F' '*{SID_ADMINS}:(OI)(CI)F' "
              f"'*{SID_DIENST}:(OI)(CI)M' ($k + ':(OI)(CI)F') /q | Out-Null; "
              "if ($LASTEXITCODE -ne 0) { throw 'icacls Server-Ordner fehlgeschlagen' }; ")
    for f in geheime_dateien(a):
        befehl += (f"$f = {ps_text(f)}; if (Test-Path -LiteralPath $f) {{ icacls $f /inheritance:r /grant:r "
                   f"'*{SID_SYSTEM}:F' '*{SID_ADMINS}:F' '*{SID_DIENST}:R' ($k + ':F') /q | Out-Null; "
                   "if ($LASTEXITCODE -ne 0) { throw ('icacls fehlgeschlagen: ' + $f) } }; ")
    return befehl + rechte_pruefen_befehl(a)


def rechte_pruefen_befehl(a):
    """PowerShell: Fehler (throw), wenn Server-Ordner oder eine geheime Datei für Jeder/Benutzer/Authentifizierte
    Benutzer/Gäste lesbar ist oder ihre Rechte noch erbt; sonst Ausgabe 'Rechte gut: n Dateien'."""
    sids = ", ".join(ps_text(x) for x in SID_OFFEN)
    ziele = ", ".join(ps_text(x) for x in [a.ordner.rstrip("\\/"), *geheime_dateien(a)])
    return (f"$offen = @({sids}); $n = 0; $fehler = @(); foreach ($f in @({ziele})) {{ "
            "if (-not (Test-Path -LiteralPath $f)) { continue }; $n++; $acl = Get-Acl -LiteralPath $f; "
            "if (-not $acl.AreAccessRulesProtected) { $fehler += ($f + ': erbt Rechte') }; "
            "foreach ($r in $acl.Access) { try { $sid = $r.IdentityReference.Translate("
            "[System.Security.Principal.SecurityIdentifier]).Value } catch { $sid = '' }; "
            "if ($offen -contains $sid) { $fehler += ($f + ': ' + $r.IdentityReference.Value) } } }; "
            "if ($fehler.Count -gt 0) { throw ('Für alle lesbar: ' + ($fehler -join '; ')) }; "
            "'Rechte gut: ' + $n + ' Ordner/Dateien nur für SYSTEM, Administratoren, Dienst und Aufgaben-Konto'")


def rechte_schritt(a):
    return Schritt("Server-Ordner absichern (Schlüssel und Zugangsdaten nur für Dienst und Administratoren)",
                   "windows", [rechte_befehl(a)], pflicht=False)


GRUPPE_ERSATZ_SID = "S-1-5-11"      # Authentifizierte Benutzer (jede Windows-Sprache)


def freigabe_befehl(ablage, name, konto, gruppe):
    """PowerShell für Ordner, SMB-Freigabe und NTFS-Rechte. Gibt es die Gruppe nicht (Rechner ohne Domäne, z. B. ein
    Laptop; Echttest 29.11.2026), bekommen „Authentifizierte Benutzer“ Ändern-Rechte und das Protokoll sagt es,
    statt dass New-SmbShare mit „Zuordnungen von Kontennamen …“ abbricht."""
    befehl = f"$p = {ps_text(ablage)}; New-Item -ItemType Directory -Force -Path $p | Out-Null; "
    if gruppe:
        befehl += (f"$g = {ps_text(gruppe)}; try {{ (New-Object System.Security.Principal.NTAccount($g))."
                   "Translate([System.Security.Principal.SecurityIdentifier]) | Out-Null } catch { "
                   f"$g = (New-Object System.Security.Principal.SecurityIdentifier({ps_text(GRUPPE_ERSATZ_SID)}))."
                   "Translate([System.Security.Principal.NTAccount]).Value; "
                   f"Write-Output ('Gruppe ' + {ps_text(gruppe)} + ' gibt es nicht, Freigabe für ' + $g + "
                   "' (später in der Freigabe auf die eigene Gruppe umstellen)') }; ")
    befehl += (f"if (-not (Get-SmbShare -Name {ps_text(name)} -ErrorAction SilentlyContinue)) {{ "
               f"New-SmbShare -Name {ps_text(name)} -Path $p -FullAccess {ps_text(konto)}"
               + (" -ChangeAccess $g" if gruppe else "") + " -CachingMode None | Out-Null }; ")
    if gruppe:
        befehl += "icacls $p /grant ($g + ':(OI)(CI)M') | Out-Null; if ($LASTEXITCODE -ne 0) { throw 'icacls Gruppe' }; "
    befehl += (f"icacls $p /grant {ps_text(konto + ':(OI)(CI)F')} | Out-Null; "
               "if ($LASTEXITCODE -ne 0) { throw 'icacls fehlgeschlagen' }")
    return befehl


def firewall_schritt(a):
    regeln = [(FIREWALL_REGEL, "TCP", int(a.port))] + ([(SUCHE_REGEL, "UDP", sf.SUCH_PORT)] if a.suche else [])
    befehl = "; ".join(
        f"Get-NetFirewallRule -DisplayName {ps_text(name)} -ErrorAction SilentlyContinue | Remove-NetFirewallRule; "
        f"New-NetFirewallRule -DisplayName {ps_text(name)} -Direction Inbound -Protocol {proto} -LocalPort {port} "
        f"-RemoteAddress {ps_text(a.firewall_quelle)} -Action Allow -Profile Domain,Private | Out-Null"
        for name, proto, port in regeln)
    text = ", ".join(f"{proto} {port}" for _, proto, port in regeln)
    return Schritt(f"Firewall: {text} eingehend aus {a.firewall_quelle}", "windows", [befehl], pflicht=False)


def update_schritte(a):
    """Variante Update: bestehender Server nach einem Programm-Update (die Datenbank selbst hebt der Verwalter im
    Programm, mit Pflichtsicherung)."""
    o = ["--ordner", a.ordner, "--port", str(a.port)]
    s = [Schritt("Voraussetzungen prüfen (Server vorhanden)", "pruefen", []),
         Schritt("Sicherung vor dem Update mit Rücksicherungsprobe", "server", ["sichern", *o, "--anlass", "Update"]),
         Schritt("Server starten", "server", ["starten", *o])]
    if a.dienst:
        s.append(Schritt("Windows-Dienst erneuern", "dienst", ["dienst", *o], pflicht=False))
    if a.firewall:
        s.append(firewall_schritt(a))
    s.append(Schritt("Aufgabenplanung erneuern" + (" (nur bei Anmeldung)" if a.nur_angemeldet else ""), "server",
                     aufgaben_befehl(a)))
    s.append(rechte_schritt(a))       # S-01: bestehende Server bekommen die Rechte beim Update
    s.append(Schritt("Funktionstest (Schreiben/Lesen, Serversuche)", "test", []))
    s.append(Schritt("Zustand prüfen (Server-Dienst mit Lebenszeichen)", "zustand", ["status", *o]))
    return s


def wiederherstellen_schritte(a):
    """Variante Server wiederherstellen (S8): leerer Server, Sicherung einspielen, danach wie beim Einrichten (ohne
    Programmdaten anlegen: die kommen aus der Sicherung)."""
    o = ["--ordner", a.ordner, "--port", str(a.port)]
    ablage = a.ordner.rstrip("\\/") + ("\\" if "\\" in a.ordner else "/") + sb.ABLAGE_ORDNER
    s = [Schritt("Voraussetzungen und Sicherung prüfen", "pruefen", []),
         Schritt("Leeren Server anlegen", "server", ["einrichten", *o, "--admin", a.admin, "--name",
                                                     a.firma or "Rohrlaser", "--adresse", *a.adressen]),
         Schritt("Datenbank, Ablage" + (" und Zertifikate" if a.zertifikat else "") + " aus der Sicherung"
                 + (f" (Stand {a.zeitpunkt})" if a.zeitpunkt else " (neueste)"), "zurueck", [])]
    netze = [n.strip() for n in str(a.firewall_quelle or "LocalSubnet").split(",") if n.strip()]
    s.append(Schritt("Anmeldung nur aus dem Firmennetz: " + ", ".join(netze), "server", ["netz", *o, "--netz", *netze]))
    if a.dienst:
        s.append(Schritt("Datenbank als Windows-Dienst (Neustart nach Absturz)", "dienst", ["dienst", *o],
                         pflicht=False))
    if a.firewall:
        s.append(firewall_schritt(a))
    if a.freigabe:
        konto = a.konto or ss.konto_vorgabe()
        s.append(Schritt(f"Freigabe {a.freigabe_name} für {a.gruppe or 'die Mitarbeiter'}", "windows",
                         [freigabe_befehl(ablage, a.freigabe_name, konto, a.gruppe)]))
        s.append(Schritt("Ablage für die Arbeitsplätze eintragen", "server", ["ablage", *o, "--pfad", ablage_unc(a)]))
    elif a.ablage_pfad:
        s.append(Schritt("Ablage für die Arbeitsplätze eintragen", "server", ["ablage", *o, "--pfad", a.ablage_pfad]))
    if a.nas:
        s.append(Schritt("Zweites Sicherungsziel eintragen", "server", ["sicherungsziel", *o, "--pfad", a.nas]))
    s.append(Schritt("Aufgabenplanung: Start, Rechner-Dienst, Sicherung"
                     + (" (nur bei Anmeldung)" if a.nur_angemeldet else ""), "server", aufgaben_befehl(a)))
    s.append(rechte_schritt(a))
    s.append(Schritt("Sicherung des wiederhergestellten Stands mit Probe", "server",
                     ["sichern", *o, "--anlass", "Wiederherstellung"]))
    s.append(Schritt("Funktionstest wie ein Arbeitsplatz (TLS-Anmeldung, Schreiben/Lesen, Serversuche)", "test", []))
    s.append(Schritt("Zustand prüfen (Server-Dienst mit Lebenszeichen)", "zustand", ["status", *o]))
    return s


RECHNER_AUFGABE = "Rohrlaser-Server Dienst"      # server_auftraege.AUFGABE (bis 0.9.612: „… Rechner“)
LEBENSZEICHEN_WARTEN_S = 120


@contextlib.contextmanager
def admin_verbindung(a):
    """Verbindung wie ein Arbeitsplatz, angemeldet als Administrator a.admin (TLS mit Zertifikat): (merk_pfad, v)."""
    import tempfile
    s = sb.ZentralerServer(a.ordner, port=a.port)
    alt = dict(sb._anmeldung)
    with tempfile.TemporaryDirectory() as tmp:
        merk_pfad = Path(tmp) / "rohrlaser.db"
        (Path(tmp) / sb.CA_DATEI).write_text(s.ca_pem(), encoding="ascii")
        merk = dict(art=sb.ART, host="127.0.0.1", port=int(a.port), datenbank=sb.DATENBANK, name=a.firma)
        sb.anmelden(a.admin, a.admin_passwort)
        v = None
        try:
            v = sb.oeffnen(merk_pfad, merk)
            yield merk_pfad, v
        finally:
            sb._anmeldung.clear()
            sb._anmeldung.update(alt)
            if v is not None:
                with contextlib.suppress(Exception):
                    v.schliessen()


def programmdaten_anlegen(a, melden=print):
    """Tabellen und Grunddaten des Programms auf dem neuen Server anlegen, genau wie beim ersten Start des Programms
    durch einen Administrator (Datenpflege; dabei entstehen auch die Server-Tabellen server_auftraege,
    server_anwesenheit …). Echttest 29.11.2026: vorher fehlten sie bis zur ersten Anmeldung im Programm, und der
    Server-Dienst lief in einer Fehlerschleife. Schon vorhandene Programmdaten bleiben unverändert."""
    from .datenbank import Datenbank
    s = sb.ZentralerServer(a.ordner, port=a.port)
    with s.programm_verbinden(sb.DATENBANK) as con:     # Daten nie als Superuser lesen (Systemaudit SA-02)
        da = sb.info_lesen(con).get("programm")
    if da:
        melden(f"  Programmdaten schon vorhanden (Version {da}), unverändert")
        return False
    if not (a.admin and a.admin_passwort):
        raise AssistentFehler("Für die Programmdaten braucht der Assistent Kürzel und Passwort des Administrators.")
    with admin_verbindung(a) as (merk_pfad, v):
        Datenbank(merk_pfad, verbindung=v).schliessen()
    with s.programm_verbinden(sb.DATENBANK) as con:
        neu = sb.info_lesen(con).get("programm")
        fehlt = sb.tabellen_fehlen(con)
    if not neu or fehlt:
        raise AssistentFehler("Programmdaten unvollständig" + (f" (fehlt: {', '.join(fehlt)})" if fehlt else ""))
    melden(f"  Programmdaten angelegt (Version {neu}), Server-Tabellen vorhanden")
    return True


def lebenszeichen(a):
    """Alter des neuesten Lebenszeichens des Server-Dienstes in Sekunden, None = keins."""
    from . import server_dienst
    with sb.ZentralerServer(a.ordner, port=a.port).programm_verbinden(sb.DATENBANK) as con:
        d = server_dienst.zustand(con).get("dienst")
    return None if d is None else float(d.get("alter_s") or 0)


def lebenszeichen_pruefen(a, windows, melden=print, warten_s=None, pause_s=5):
    """Der Server-Dienst (Aufgabe „Rohrlaser-Server Dienst“) muss ein frisches Lebenszeichen geben; die Aufgabe
    startet sonst erst beim nächsten Hochfahren. Fehlt es, startet der Assistent die Aufgabe und wartet; kommt
    keins, ist das ein Fehler (Echttest 29.11.2026: „Zustand prüfen“ war trotz fehlendem Lebenszeichen gut)."""
    import time

    from . import server_dienst
    warten_s = LEBENSZEICHEN_WARTEN_S if warten_s is None else warten_s
    frisch = 3 * server_dienst.LEBENSZEICHEN_S
    alter = lebenszeichen(a)
    if alter is None or alter >= frisch:
        melden(f"  Server-Dienst ohne frisches Lebenszeichen: Aufgabe {RECHNER_AUFGABE} wird gestartet")
        windows(f"Start-ScheduledTask -TaskName {ps_text(RECHNER_AUFGABE)}")
        ende = time.monotonic() + warten_s
        while time.monotonic() < ende:
            time.sleep(pause_s)
            alter = lebenszeichen(a)
            if alter is not None and alter < frisch:
                break
    if alter is None or alter >= frisch:
        raise AssistentFehler(f"Server-Dienst: kein Lebenszeichen nach {warten_s} s. Aufgabe {RECHNER_AUFGABE} in "
                              "der Aufgabenplanung prüfen (Ergebnis der letzten Ausführung, Konto) und Protokoll "
                              "fehler.log im Programmordner ansehen.")
    melden(f"  Server-Dienst läuft (Lebenszeichen vor {alter:.0f} s)")


def funktionstest(a, melden=print, windows=None):
    """Den Server so prüfen, wie ihn ein Arbeitsplatz sieht. Ergebnis: Liste Texte (Warnungen); AssistentFehler, wenn
    Schreiben/Lesen nicht geht."""
    import time
    warn = []
    s = sb.ZentralerServer(a.ordner, port=a.port)
    from . import zertifikate as Z
    ca = Z.pfade(s.daten)["ca"] if Z.pfade(s.daten)["ca"].is_file() else s.daten / "ca.crt"
    if a.admin and a.admin_passwort:
        import psycopg
        t0 = time.monotonic()
        try:
            with psycopg.connect(host="127.0.0.1", port=int(a.port), dbname=sb.DATENBANK, user=sb.login_name(a.admin),
                                 password=a.admin_passwort, sslmode="verify-full", sslrootcert=str(ca),
                                 connect_timeout=10) as c:
                tls = c.execute("SELECT ssl, version FROM pg_stat_ssl WHERE pid = pg_backend_pid()").fetchone()
                if not tls or not tls[0]:
                    raise AssistentFehler("Die Verbindung ist nicht verschlüsselt.")
                melden(f"  Anmeldung {a.admin} mit Zertifikatsprüfung: gut ({tls[1]}, "
                       f"{(time.monotonic() - t0) * 1000:.0f} ms)")
        except psycopg.Error as e:
            raise AssistentFehler(f"Anmeldung wie ein Arbeitsplatz misslungen: {e}") from e
    else:
        melden("  Anmeldung mit Passwort übersprungen (kein Administrator-Passwort angegeben)")
    gut_, schlecht = adressen_pruefen(a.adressen, a.port)
    if schlecht and not gut_:
        raise AssistentFehler(f"Keine Adresse des Servers ist auflösbar ({', '.join(schlecht)}): in der Zugangsdatei "
                              "den Rechnernamen oder die feste IP eintragen und den Assistenten wiederholen.")
    for x in schlecht:
        warn.append(f"Adresse {x} ist im Netz nicht auflösbar: aus der Zugangsdatei entfernen (Assistent erneut "
                    "mit korrigierten Adressen) oder im DNS eintragen.")
        melden("  Warnung: " + warn[-1])
    if gut_:
        melden(f"  Adressen auflösbar: {', '.join(gut_)}")
    try:
        with s.programm_verbinden(sb.DATENBANK) as c:       # als Programmkonto, nie Superuser (SA-02)
            c.execute("CREATE TEMP TABLE rl_funktionstest (n INTEGER, t TEXT)")
            c.execute("INSERT INTO rl_funktionstest VALUES (1, 'Prüfung äöüß Ø')")
            r = c.execute("SELECT t FROM rl_funktionstest WHERE n = 1").fetchone()
            c.execute("DROP TABLE rl_funktionstest")
            if not r or r[0] != "Prüfung äöüß Ø":
                raise AssistentFehler("Gelesener Wert weicht vom geschriebenen ab (Zeichensatz?).")
            info = sb.info_lesen(c)
        melden(f"  Schreiben und Lesen: gut (Programmversion {info.get('programm') or '?'}, Schema "
               f"{info.get('schema') or '?'})")
    except AssistentFehler:
        raise
    except Exception as e:      # noqa: BLE001
        raise AssistentFehler(f"Schreiben/Lesen misslungen: {e}") from e
    if a.suche:
        antwort = sf.fragen("127.0.0.1", 1.0)
        antworter = None
        if antwort is None:                     # Rechner-Dienst läuft noch nicht: Antwort kurz selbst geben
            antworter = sb.suche_starten(s, ausgabe=lambda t: melden("  " + t))
            antwort = sf.fragen("127.0.0.1", 1.5) if antworter else None
            if antworter:
                antworter.stoppen()
        if antwort and antwort["fingerabdruck"] == sb.fingerabdruck(s.ca_pem()):
            melden(f"  Serversuche: antwortet als „{antwort['name']}“ (UDP {sf.SUCH_PORT})")
        else:
            warn.append(f"Serversuche: keine Antwort auf UDP {sf.SUCH_PORT}; Arbeitsplätze verbinden sich dann über "
                        "Adresse oder Zugangsdatei.")
            melden("  Warnung: " + warn[-1])
    if windows is not None:     # S-01: Schlüssel und Zugangsdaten nicht für alle Benutzer lesbar
        try:
            melden("  " + (windows(rechte_pruefen_befehl(a)) or "Rechte geprüft"))
        except AssistentFehler as e:
            warn.append(f"Server-Ordner nicht abgesichert ({e}); Assistent mit Variante Update wiederholen.")
            melden("  Warnung: " + warn[-1])
    return warn


def konto_hinweise(konto, powershell):
    """Hinweise zum Dienstkonto der Aufgaben (Echttest 29.11.2026, Windows 11 Home mit Microsoft-Konto): bei einem
    Microsoft-Konto gilt dessen Passwort, nicht die PIN; ist „nur Windows Hello“ eingeschaltet
    (DevicePasswordLessBuildVersion = 2), lehnt Windows das Passwort für die Aufgabenplanung ab."""
    hinweise = []
    name = str(konto).split("\\")[-1]
    quelle = powershell(f"(Get-LocalUser -Name {ps_text(name)} -ErrorAction SilentlyContinue).PrincipalSource")
    if "microsoft" in str(quelle).lower():
        hinweise.append(f"{konto} ist ein Microsoft-Konto: als Windows-Passwort das Passwort des Microsoft-Kontos "
                        "eingeben, nicht die PIN. Wird es abgelehnt, als Konto MicrosoftAccount\\<E-Mail-Adresse> "
                        "versuchen oder „Aufgaben nur bei Anmeldung“ wählen (Test- oder Einzelplatz).")
    wert = powershell("(Get-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\"
                      "PasswordLess\\Device' -ErrorAction SilentlyContinue).DevicePasswordLessBuildVersion")
    if str(wert).strip() == "2":
        hinweise.append("„Für mehr Sicherheit nur die Windows Hello-Anmeldung zulassen“ ist eingeschaltet: dann "
                        "lehnt Windows das Passwort für die Aufgabenplanung ab. Unter Einstellungen → Konten → "
                        "Anmeldeoptionen ausschalten und sich einmal mit dem Passwort anmelden.")
    return hinweise


def voraussetzungen(a):
    """(Fehler, Warnungen) vor dem Einrichten."""
    fehler, warn = list(pruefen(a)), []
    if not ist_admin():
        fehler.append("Bitte als Administrator ausführen (Rechtsklick → Als Administrator ausführen).")
    try:
        basis = Path(a.ordner)
        while not basis.exists() and basis.parent != basis:
            basis = basis.parent
        frei = shutil.disk_usage(basis).free / 1e9
        if frei < FREI_GB_MIN:
            warn.append(f"Nur {frei:.0f} GB frei auf dem Laufwerk des Server-Ordners (empfohlen ab 250 GB).")
    except OSError as e:
        fehler.append(f"Laufwerk des Server-Ordners nicht erreichbar: {e}")
    if os.name == "nt" and a.firewall:      # Laptop zu Hause/unterwegs: Netz „Öffentlich“, die Regel gilt dort nicht
        with contextlib.suppress(Exception):
            oeffentlich = _powershell("(Get-NetConnectionProfile | Where-Object NetworkCategory -eq 'Public' | "
                                      "ForEach-Object Name) -join ', '")
            if oeffentlich:
                warn.append(f"Netzwerk {oeffentlich} ist als „Öffentlich“ eingestuft: dort lässt die Firewall die "
                            "Arbeitsplätze nicht herein. Für das Firmennetz unter Einstellungen → Netzwerk auf "
                            "„Privat“ stellen (in einer Domäne geschieht das von selbst).")
    if os.name == "nt" and not a.nur_angemeldet:
        with contextlib.suppress(Exception):
            warn += konto_hinweise(a.konto or ss.konto_vorgabe(), _powershell)
    if not (Path(a.ordner) / "pg").exists():
        with socket.socket() as s:
            try:
                s.bind(("0.0.0.0", int(a.port)))
            except OSError:
                fehler.append(f"Port {a.port} ist schon belegt (läuft hier ein anderes PostgreSQL?).")
    return fehler, warn


def _powershell(befehl):
    # Ausgabe als UTF-8 (sonst kommen Umlaute in der OEM-Codepage und stehen verstümmelt im Protokoll)
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $ErrorActionPreference = 'Stop'; "
                        + befehl], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise AssistentFehler((r.stderr or r.stdout).strip()[:500] or f"Rückgabewert {r.returncode}")
    return r.stdout.strip()


def ausfuehren(a, melden=print, fortschritt=None, windows=None, ab=1):
    """Alle Schritte ausführen. melden(text): Zeilen fürs Protokoll; fortschritt(nr, anzahl, titel, zustand) mit
    zustand "läuft", "gut", "Warnung", "übersprungen", "Fehler", "erledigt". windows(befehl): PowerShell (Vorgabe:
    echt unter Windows, sonst übersprungen). ab: erst ab diesem Schritt (Wiederholen nach einem Fehler; die
    Schritte davor gelten als erledigt). Ergebnis: dict(gut, zugang, fingerabdruck, ablage, warnungen, protokoll,
    schritte=[dict(nr, titel, zustand, meldung)], fehler_nr)."""
    liste = schritte(a)
    zeilen, warnungen = [], []
    stand_ = [dict(nr=i, titel=x.titel, zustand="offen", meldung="") for i, x in enumerate(liste, 1)]

    def m(t):
        zeilen.append(t)
        melden(t)

    def stand(nr, titel, zustand, meldung=""):
        stand_[nr - 1].update(zustand=zustand, meldung=str(meldung)[:300])
        if fortschritt:
            fortschritt(nr, len(liste), titel, zustand)

    if windows is None and os.name == "nt":
        windows = _powershell
    m(f"Einrichtung des Rohrlaser-Servers ({VARIANTEN.get(a.variante, ('?',))[0]}), "
      f"{datetime.datetime.now():%d.%m.%Y %H:%M}" + (f", Wiederholung ab Schritt {ab}" if ab > 1 else ""))
    m("Angaben: " + json.dumps(a.ohne_geheimnisse(), ensure_ascii=False))

    def eingabe(frage):
        return a.konto_passwort if frage.startswith("Windows-Passwort") else a.admin_passwort
    gut, fehler_nr = True, None
    for nr, sch in enumerate(liste, 1):
        if nr < ab:
            stand(nr, sch.titel, "erledigt")
            continue
        stand(nr, sch.titel, "läuft")
        m(f"\n[{nr}/{len(liste)}] {sch.titel}")
        try:
            if sch.art == "pruefen":
                fehler, warn = voraussetzungen(a)
                for w in warn:
                    m("  Warnung: " + w)
                warnungen += warn
                if fehler:
                    raise AssistentFehler("\n".join(fehler))
            elif sch.art == "daten":
                programmdaten_anlegen(a, m)
            elif sch.art == "zurueck":
                from . import server_wiederherstellen as sw_
                m("  " + sw_.text(sw_.pruefen(a.quelle, a.zeitpunkt or None)).replace("\n", "\n  "))
                erg_z = sw_.zurueckholen(sb.ZentralerServer(a.ordner, port=a.port), a.quelle,
                                         kennwort=a.sicherungs_kennwort or None, zeitpunkt=a.zeitpunkt or None,
                                         zertifikat=a.zertifikat, melden=lambda t: m("  " + str(t)))
                if a.zertifikat and not erg_z["zertifikat"]:
                    warnungen.append("Zertifikate nicht aus der Sicherung: neue Zugangsdatei an alle Arbeitsplätze.")
            elif sch.art == "zustand":
                code = sb.main(sch.befehl, eingabe=eingabe, ausgabe=lambda t: m("  " + str(t)))
                if code:
                    raise AssistentFehler(f"Befehl {sch.befehl[0]} meldet Rückgabewert {code}")
                if windows is None or os.name != "nt":
                    m("  Lebenszeichen des Server-Dienstes nur unter Windows geprüft")
                else:
                    lebenszeichen_pruefen(a, windows, m)
            elif sch.art == "test":
                w = funktionstest(a, m, windows)
                warnungen += w
                if w:
                    stand(nr, sch.titel, "Warnung", "; ".join(w))
                    continue
            elif sch.art in ("windows", "dienst"):
                if windows is None:
                    m("  übersprungen (nur unter Windows)")
                    stand(nr, sch.titel, "übersprungen")
                    continue
                if sch.art == "dienst":
                    code = sb.main(sch.befehl, ausgabe=lambda t: m("  " + str(t)))
                    if code:
                        raise AssistentFehler(f"Befehl {sch.befehl[0]} meldet Rückgabewert {code}")
                else:
                    aus = windows(sch.befehl[0])
                    if aus:
                        m("  " + aus)
            else:
                code = sb.main(sch.befehl, eingabe=eingabe, ausgabe=lambda t: m("  " + str(t)))
                if code:
                    raise AssistentFehler(f"Befehl {sch.befehl[0]} meldet Rückgabewert {code}")
            stand(nr, sch.titel, "gut")
        except Exception as e:      # noqa: BLE001 - jeder Fehler gehört ins Protokoll
            m(f"  FEHLER: {e}")
            if sch.pflicht:
                stand(nr, sch.titel, "Fehler", e)
                gut, fehler_nr = False, nr
                break
            warnungen.append(f"{sch.titel}: {e}")
            stand(nr, sch.titel, "Warnung", e)
    erg = dict(gut=gut, warnungen=warnungen, zugang=None, fingerabdruck=None, ablage=ablage_unc(a),
               schritte=stand_, fehler_nr=fehler_nr, variante=a.variante)
    s = sb.ZentralerServer(a.ordner, port=a.port)
    if gut or (Path(a.ordner) / "pg").exists():
        merken(a)       # auch nach Abbruch: das Server-Setup soll den Server vor einem Update anhalten können
    if gut:
        erg["zugang"] = str(s.daten / sb.ZUGANG_DATEI)
        erg["fingerabdruck"] = sb.fingerabdruck(s.ca_pem())
        from . import zertifikate as Z
        erg["server_code"] = Z.server_code(erg["fingerabdruck"])
        m(f"\nFERTIG. Zugangsdatei für die Arbeitsplätze: {erg['zugang']}\n"
          f"Fingerabdruck des Zertifikats (in der IT-Dokumentation notieren): {erg['fingerabdruck']}\n"
          f"Server-Code (geben die Arbeitsplätze beim Verbinden ein): {erg['server_code']}")
    else:
        m(f"\nABGEBROCHEN bei Schritt {fehler_nr}. Fehler beheben und „Wiederholen“ wählen; die fertigen Schritte "
          "davor bleiben erhalten.")
    m("\nZusammenfassung:\n" + zusammenfassung(erg))
    try:
        Path(a.ordner).mkdir(parents=True, exist_ok=True)
        p = Path(a.ordner) / PROTOKOLL
        with open(p, "a", encoding="utf-8") as f:
            f.write("\n".join(zeilen) + "\n\n")
        erg["protokoll"] = str(p)
    except OSError:
        erg["protokoll"] = None
    return erg


def zusammenfassung(erg):
    """Je Schritt eine Zeile: Nummer, Ergebnis, Titel (und Meldung bei Warnung/Fehler)."""
    return "\n".join(f"  {x['nr']:>2}. {x['zustand']:<12} {x['titel']}" + (f": {x['meldung']}" if x["meldung"] and
                                                                          x["zustand"] in ("Warnung", "Fehler") else "")
                     for x in erg.get("schritte") or [])


def merken(a, programmordner=None):
    """Server-Ordner und Port neben die .exe schreiben (Server-Ordner.txt): das Server-Setup stoppt damit vor einem
    Update den Server, damit postgres.exe nicht gesperrt ist. Nur in der fertigen .exe oder mit programmordner."""
    import sys
    if programmordner is None:
        if not getattr(sys, "frozen", False):
            return None
        programmordner = Path(sys.executable).parent
    p = Path(programmordner) / MERKER
    try:
        p.write_text(f"{a.ordner}\n{int(a.port)}\n", encoding="utf-8")
    except OSError:
        return None
    return p


def aus_datei(pfad):
    """Angaben aus einer Antwortdatei (JSON mit den Feldern von Angaben; Passwörter dürfen fehlen)."""
    d = json.loads(Path(pfad).read_text(encoding="utf-8"))
    a = vorschlag()
    for k, v in d.items():
        if not hasattr(a, k):
            raise AssistentFehler(f"Unbekannte Angabe „{k}“ in {pfad}")
        setattr(a, k, v)
    return a


def konsole(argv):
    """Ohne Fenster: --server-assistent ANTWORTEN.json; fehlende Passwörter werden abgefragt."""
    import getpass
    a = aus_datei(argv[0])
    if not a.admin_passwort:
        a.admin_passwort = getpass.getpass(f"Passwort für {a.admin} (mindestens 8 Zeichen): ")
    if os.name == "nt" and not a.konto_passwort:
        a.konto_passwort = getpass.getpass(f"Windows-Passwort von {a.konto or ss.konto_vorgabe()}: ")
    erg = ausfuehren(a, fortschritt=None)
    return 0 if erg["gut"] else 2


def main(argv):
    """Einstieg aus start.py (--server-assistent [ANTWORTEN.json])."""
    if argv:
        return _konsole_windows(argv)
    import sys
    if sys.stdout is None:      # Fensterprogramm ohne Konsole
        sys.stdout = sys.stderr = open(os.devnull, "w")
    from .server_assistent_fenster import starten
    return starten()


def _konsole_windows(argv):
    import sys
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        if not k.AttachConsole(-1):
            k.AllocConsole()
        sys.stdout = sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        sys.stdin = open("CONIN$", encoding="utf-8", errors="replace")
    if argv[0] in ("-h", "--help", "--hilfe"):
        print(__doc__)
        return 0
    try:
        return konsole(argv)
    except (AssistentFehler, OSError, ValueError) as e:
        print(f"Fehler: {e}")
        return 2
