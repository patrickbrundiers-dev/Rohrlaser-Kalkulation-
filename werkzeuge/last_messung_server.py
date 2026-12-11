"""Lastmessung „Neues Angebot“ im Serverbetrieb (A-2026-010 A10-01, Paket P1). Nur Entwicklung, erzeugte Testdaten.

Gegenstück zu last_messung.py Teil A (dort: alle Benutzer auf EINER lokalen Datenbank, Zeilensperre beim Anlegen).
Hier: echter zentraler Server (wie tests/test_server_last.py) mit n Angeboten Bestand, dann die vorhandene Lastprobe
server_last.lauf mit echten Nummern aus dem gemeinsamen Nummernkreis für 1/5/10/25 Plätze. Zusätzlich gemessen:
P95 je Aktion und die Zeit in server_betrieb.nummer_vergeben (Transaktion mit Advisory-Lock 73101) je Aufruf.
Keine Programmänderung: die Zeiten werden hier über Hüllen um _Platz.mess und nummer_vergeben mitgeschrieben.

Aufruf (initdb verweigert root):
  runuser -u nobody -- env HOME=/tmp python3 werkzeuge/last_messung_server.py [--angebote 10000]
      [--plaetze 1,5,10,25] [--runden 6] [--json DATEI]
"""
import argparse
import json
import os
import shutil
import socket
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "tests"))
sys.path.insert(0, str(HIER))

import programm_messung  # noqa: E402
from rohrlaser import datenspeicher, server_betrieb as sb, server_last  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

_sperre = threading.Lock()
_zeiten = {}                    # Aktion -> [s], für die laufende Stufe


def _merken(name, s):
    with _sperre:
        _zeiten.setdefault(name, []).append(s)


class _MessPlatz(server_last._Platz):
    def mess(self, name, f, *a, **k):
        t = time.perf_counter()
        try:
            return super().mess(name, f, *a, **k)
        finally:
            _merken(name, time.perf_counter() - t)


_nummer_vergeben = sb.nummer_vergeben


def _nummer_vergeben_gemessen(*a, **k):
    t = time.perf_counter()
    try:
        return _nummer_vergeben(*a, **k)
    finally:
        _merken("nummer_vergeben (Lock 73101)", time.perf_counter() - t)


def _werte(liste):
    s = sorted(liste)
    return dict(anzahl=len(s), median_ms=round(statistics.median(s) * 1000, 1),
                p95_ms=round(s[min(len(s) - 1, int(len(s) * 0.95))] * 1000, 1), max_ms=round(s[-1] * 1000, 1))


def _freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--angebote", type=int, default=10000)
    ap.add_argument("--plaetze", default="1,5,10,25")
    ap.add_argument("--runden", type=int, default=6)
    ap.add_argument("--json")
    a = ap.parse_args()
    server_last._Platz = _MessPlatz
    sb.nummer_vergeben = _nummer_vergeben_gemessen
    tmp = Path(tempfile.mkdtemp(prefix="rl_last_server_"))
    server = sb.ZentralerServer(tmp / "Server", port=_freier_port(), namen=("rohrlaser-srv",))
    erg = dict(angebote=a.angebote, runden=a.runden, stufen=[])
    try:
        datei = server.einrichten("Messfirma", "PB", "Geheim-PB-123")
        os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-MESS"
        merk = tmp / "PC-MESS" / "Daten" / "rohrlaser.db"
        merk.parent.mkdir(parents=True)
        sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
        sb.anmelden("PB", "Geheim-PB-123")
        db = Datenbank(merk)
        _, _, s = programm_messung.fuellen(db, a.angebote)
        db.schliessen()
        print(f"Bestand am Server: {a.angebote} Angebote in {s:.0f} s angelegt", flush=True)
        for n in [int(x) for x in a.plaetze.split(",") if x.strip()]:
            _zeiten.clear()
            b = server_last.lauf(server, plaetze=n, runden=a.runden, nummern=True, melden=print, grenze_s=3.0)
            stufe = dict(plaetze=n, dauer_s=round(b["dauer_s"], 2), aktionen=b["aktionen"], fehler=len(b["fehler"]),
                         fehler_beispiele=b["fehler"][:5], nummern=b["nummern"], doppelt=len(b["doppelt"]),
                         verbindungen_max=b["verbindungen_max"],
                         je_aktion={k: _werte(v) for k, v in sorted(_zeiten.items())})
            print(json.dumps(stufe, ensure_ascii=False), flush=True)
            erg["stufen"].append(stufe)
    finally:
        datenspeicher.alle_stoppen()
        server.stoppen()
        shutil.rmtree(tmp, ignore_errors=True)
    if a.json:
        Path(a.json).write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n| Plätze | Neu Median / P95 ms | davon Nummernvergabe Median / P95 ms | Fehler | Doppelte |")
    print("|---|---|---|---|---|")
    for st in erg["stufen"]:
        neu = st["je_aktion"].get("angebot_neu", {})
        nv = st["je_aktion"].get("nummer_vergeben (Lock 73101)", {})
        print(f"| {st['plaetze']} | {neu.get('median_ms')} / {neu.get('p95_ms')} | {nv.get('median_ms')} / "
              f"{nv.get('p95_ms')} | {st['fehler']} | {st['doppelt']} |")


if __name__ == "__main__":
    main()
