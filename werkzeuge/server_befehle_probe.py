"""Probe der Server-Befehle am fertigen Programm (Systemaudit A-2026-008, SYS-021; Maßnahme 5 aus dem Audit 29.11.).

Beim Bau des Windows-Pakets (paket.yml, Job windows) richtet diese Probe in einem Probe-Ordner einen zentralen Server
ein (wie „--server einrichten“ und der Assistent-Schritt „Programmdaten anlegen“, nur mit fest vorgegebenem
Probe-Passwort, weil die .exe das Passwort an der Konsole abfragt) und ruft danach die echten Server-Befehle der fertigen .exe auf, so wie der Administrator sie in der
Eingabeaufforderung eingibt:

    status, sichern, sicherungen, lasttest (10 Probe-Plätze, 3 Runden), stoppen, status (muss „läuft nicht“ melden)

Jeder Befehl muss mit dem erwarteten Rückgabewert enden; seine Ausgabe (Datei RL_BEFEHL_PROTOKOLL) wird angezeigt.

    python werkzeuge/server_befehle_probe.py PG_BIN_ORDNER PROBE_ORDNER PROGRAMM [ARG …]

PROGRAMM [ARG …]: Aufruf des Programms, z. B. dist/Rohrlaser-Angebotskalkulation/Rohrlaser-Angebotskalkulation.exe
(unter Linux zum Ausprobieren: python3 programm/start.py). Rückgabewert 0 = alles gut. Der Probe-Ordner wird gelöscht.
"""
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))

from rohrlaser import server_betrieb as sb  # noqa: E402

PASSWORT = "Probe-PW-2026-befehle"
BEFEHLE = (("status", 0), ("sichern", 0), ("sicherungen", 0), ("lasttest", 0), ("stoppen", 0), ("status", 1))


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def befehl(programm, name, ordner, bin_ordner, port, protokoll):
    argv = [*programm, "--server", name, "--ordner", str(ordner), "--bin", str(bin_ordner), "--port", str(port)]
    if name == "lasttest":
        argv += ["--plaetze", "10", "--runden", "3"]
    umgebung = dict(os.environ, RL_BEFEHL_PROTOKOLL=str(protokoll))
    start = time.monotonic()
    erg = subprocess.run(argv, env=umgebung, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=900)
    dauer = time.monotonic() - start
    text = protokoll.read_text(encoding="utf-8", errors="replace") if protokoll.exists() else ""
    return erg.returncode, dauer, (text or erg.stdout or erg.stderr).strip()


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    bin_ordner, ordner, programm = Path(argv[0]).resolve(), Path(argv[1]).resolve(), argv[2:]
    os.environ["ROHRLASER_PG_BIN"] = str(bin_ordner)
    port = freier_port()
    s = sb.ZentralerServer(ordner, bin_ordner=bin_ordner, port=port, namen=("rohrlaser-probe",))
    fehler = []
    try:
        s.einrichten("Probe", "PB", PASSWORT)
        print(f"Server eingerichtet in {s.daten}, Port {port}")
        from rohrlaser import server_assistent as sa      # wie der Assistent: Programmdaten als Administrator anlegen
        sa.programmdaten_anlegen(sa.Angaben(ordner=str(ordner), firma="Probe", admin="PB", admin_passwort=PASSWORT,
                                            port=port))
        protokoll = ordner.parent / (ordner.name + "_befehl.txt")
        for name, soll in BEFEHLE:
            rc, dauer, text = befehl(programm, name, ordner, bin_ordner, port, protokoll)
            ergebnis = "gut" if rc == soll else f"FEHLER (Rückgabe {rc}, erwartet {soll})"
            print(f"\n=== --server {name}: {ergebnis}, {dauer:.1f} s")
            print(text[-4000:])
            if rc != soll:
                fehler.append(name)
    finally:
        try:
            if s.laeuft():
                s.stoppen()
        except Exception as e:  # noqa: BLE001 - Aufräumen darf das Ergebnis nicht verdecken
            print(f"Stoppen beim Aufräumen: {e}")
        shutil.rmtree(ordner, ignore_errors=True)
    if fehler:
        print("\nServer-Befehle mit Fehler: " + ", ".join(fehler))
        return 1
    print("\nAlle Server-Befehle gut.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
