"""Server deinstallieren (Serverversion professionell ausbauen, Paket C, Patrick 29.11.2026).

Grundsatz: Daten werden nie ohne ausdrückliche Bestätigung und nie ohne vorherige geprüfte Sicherung gelöscht.

Ablauf (Befehl „--server deinstallieren“, auch aus der Deinstallation des Server-Setups):
  1. Sicherung mit Rücksicherungsprobe (Anlass Deinstallation); mit --pfad zusätzlich eine Kopie dorthin, per SHA-256
     geprüft.
  2. Server stoppen.
  3. Windows-Dienst austragen, geplante Aufgaben (Start, Rechner, Sicherung) löschen, Firewall-Regeln und die
     Freigabe der Ablage entfernen. Der Ordner der Ablage bleibt.
  4. Daten: bleiben vollständig im Server-Ordner (Datenbank, Ablage, Sicherungen, Zertifikate, Zugangsdatei). Ein
     neuer Einrichtungs-Assistent auf denselben Ordner macht dort weiter.
     Nur mit --daten-loeschen UND --bestaetigung "DATEN LÖSCHEN" UND einer geprüften Kopie der Sicherung außerhalb des
     Server-Ordners (--pfad) werden Datenbank und Ablage gelöscht. Die Sicherungen im Server-Ordner bleiben auch dann.
"""
import contextlib
import os
import shutil
from pathlib import Path

from . import server_assistent as sa
from . import server_betrieb as sb
from . import server_dienst as sd
from . import server_finden as sf
from . import server_sicherung as ss

BESTAETIGUNG = "DATEN LÖSCHEN"
AUFGABEN = ("Rohrlaser-Server starten", "Rohrlaser-Server Dienst", "Rohrlaser-Server Rechner",  # Rechner: bis 0.9.612
            "Rohrlaser-Server Sicherung")


class EntfernenFehler(sb.ServerFehler):
    pass


def _innerhalb(p, ordner):
    try:
        Path(p).resolve().relative_to(Path(ordner).resolve())
        return True
    except ValueError:
        return False


def pruefen(server, daten_loeschen=False, bestaetigung="", kopie_nach=None):
    """Fehler vor dem Entfernen (Liste Texte)."""
    f = []
    if daten_loeschen:
        if (bestaetigung or "").strip() != BESTAETIGUNG:
            f.append(f"Daten löschen nur mit der Bestätigung „{BESTAETIGUNG}“ (--bestaetigung).")
        if not kopie_nach:
            f.append("Daten löschen nur mit einer Kopie der Sicherung außerhalb des Server-Ordners (--pfad).")
        elif _innerhalb(kopie_nach, server.daten):
            f.append("Die Kopie der Sicherung muss außerhalb des Server-Ordners liegen.")
    return f


def entfernen(server, ausgabe=print, windows=None, sichern=True, kopie_nach=None, daten_loeschen=False,
              bestaetigung="", freigabe_name=sa.FREIGABE_NAME):
    """Server-Einrichtung entfernen. windows(befehl): PowerShell/Befehle (Vorgabe: echt unter Windows, sonst
    übersprungen). Ergebnis: dict(sicherung, kopie, entfernt=[...], warnungen=[...], daten=„behalten“|„gelöscht“)."""
    fehler = pruefen(server, daten_loeschen, bestaetigung, kopie_nach)
    if fehler:
        raise EntfernenFehler("\n".join(fehler))
    if windows is None and os.name == "nt":
        windows = sa._powershell
    erg = dict(sicherung=None, kopie=None, entfernt=[], warnungen=[], daten="behalten")

    def warn(t):
        erg["warnungen"].append(t)
        ausgabe("Warnung: " + t)

    # 1. Sicherung
    if sichern and server.angelegt:
        try:
            server.starten()
            b = ss.sichern(server, anlass="Deinstallation", melden=lambda t: ausgabe("  " + str(t)))
            if not b.get("gut"):
                raise EntfernenFehler("Rücksicherungsprobe misslungen")
            erg["sicherung"] = str(b["datei"])
            ausgabe(f"Sicherung: {Path(b['datei']).name} ({b.get('mb', 0):.1f} MB), Probe gut")
            if kopie_nach:
                ziel = Path(kopie_nach)
                ziel.mkdir(parents=True, exist_ok=True)
                kopie = ziel / Path(b["datei"]).name
                shutil.copy2(b["datei"], kopie)
                if ss._sha256(kopie) != ss._sha256(b["datei"]):
                    raise EntfernenFehler(f"Kopie {kopie} weicht von der Sicherung ab")
                erg["kopie"] = str(kopie)
                ausgabe(f"Kopie geprüft (SHA-256): {kopie}")
        except Exception as e:      # noqa: BLE001
            if daten_loeschen:
                raise EntfernenFehler(f"Ohne gute Sicherung werden keine Daten gelöscht: {e}") from e
            warn(f"Sicherung vor dem Entfernen misslungen ({e}); die Daten bleiben ohnehin erhalten.")
    elif daten_loeschen:
        raise EntfernenFehler("Daten löschen nur mit Sicherung vorher (ohne --ohne-sicherung).")
    # 2. stoppen
    with contextlib.suppress(Exception):
        if server.laeuft():
            server.stoppen()
            erg["entfernt"].append("Server gestoppt")
            ausgabe("Server gestoppt.")
    # 3. Windows: Dienst, Aufgaben, Firewall, Freigabe
    try:
        if sd.dienst_entfernen(server):
            erg["entfernt"].append(f"Windows-Dienst {sd.DIENST_NAME}")
            ausgabe(f"Windows-Dienst {sd.DIENST_NAME} ausgetragen.")
    except Exception as e:      # noqa: BLE001
        warn(f"Windows-Dienst: {e}")
    if windows is None:
        ausgabe("Aufgaben, Firewall und Freigabe: übersprungen (nur unter Windows).")
    else:
        for name in AUFGABEN:
            try:
                windows(f"schtasks /Delete /F /TN {sa.ps_text(name)} 2>$null | Out-Null; $global:LASTEXITCODE = 0")
                erg["entfernt"].append(f"Aufgabe {name}")
            except Exception as e:      # noqa: BLE001
                warn(f"Aufgabe {name}: {e}")
        for regel in (sa.FIREWALL_REGEL, sa.SUCHE_REGEL):
            try:
                windows(f"Get-NetFirewallRule -DisplayName {sa.ps_text(regel)} -ErrorAction SilentlyContinue | "
                        "Remove-NetFirewallRule")
                erg["entfernt"].append(f"Firewall-Regel {regel}")
            except Exception as e:      # noqa: BLE001
                warn(f"Firewall-Regel {regel}: {e}")
        try:
            windows(f"Get-SmbShare -Name {sa.ps_text(freigabe_name)} -ErrorAction SilentlyContinue | "
                    "Remove-SmbShare -Force")
            erg["entfernt"].append(f"Freigabe {freigabe_name} (Ordner bleibt)")
        except Exception as e:      # noqa: BLE001
            warn(f"Freigabe {freigabe_name}: {e}")
        ausgabe("Aufgaben, Firewall-Regeln und Freigabe entfernt.")
    # 4. Daten
    if daten_loeschen:
        for teil in (server.pg, server.ablage_ordner()):
            if Path(teil).exists():
                shutil.rmtree(teil)
                ausgabe(f"Gelöscht: {teil}")
        erg["daten"] = "gelöscht"
        ausgabe(f"Datenbank und Ablage gelöscht. Sicherungen bleiben in {ss.ordner(server)} und als Kopie in "
                f"{erg['kopie']}.")
    else:
        ausgabe(f"Daten bleiben vollständig in {server.daten} (Datenbank, Ablage, Sicherungen, Zertifikate). Ein "
                "neuer Einrichtungs-Assistent auf diesen Ordner macht dort weiter.")
    with contextlib.suppress(OSError):
        with open(Path(server.daten) / sa.PROTOKOLL, "a", encoding="utf-8") as f:
            f.write(f"\nDeinstallation: entfernt {', '.join(erg['entfernt']) or 'nichts'}; Daten {erg['daten']}; "
                    f"Sicherung {erg['sicherung'] or '–'}; Warnungen {len(erg['warnungen'])}\n")
    return erg


def befehle_text():
    """Für das IT-Handbuch: was entfernt wird."""
    return (f"Windows-Dienst {sd.DIENST_NAME}, Aufgaben {', '.join(AUFGABEN)}, Firewall-Regeln {sa.FIREWALL_REGEL} "
            f"(TCP) und {sa.SUCHE_REGEL} (UDP {sf.SUCH_PORT}), Freigabe {sa.FREIGABE_NAME}")
