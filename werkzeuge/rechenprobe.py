"""Rechenprobe nachrechnen und messen (Performance-Plan 15.12.2026, Paket P0). Nur Entwicklung.

Die Rechenprobe (programm/rohrlaser/rechenprobe.py) kommt im Support-Paket als rechenprobe.json mit, wenn der Haken
„Offenes Angebot beilegen“ gesetzt ist. Dieses Werkzeug baut daraus die Eingaben wie im offenen Angebot und rechnet
ohne Oberfläche und ohne Datendatei: Optimieren (wie Knopf Optimieren, mit dem bisherigen Plan als Vorlage),
Kalkulation und Maschinenvergleich. Je Rechnung: Dauer (Median), CPU-Zeit, Fingerabdruck über das ungerundete Ergebnis
und die längsten Abschnitte des Zeitwächters (tempo.abschnitt). Kundendaten nie ins Repository.

Aufruf:
  python werkzeuge/rechenprobe.py lauf PROBE ERGEBNIS.json [--wdh 1] [--profil DATEI.prof] [--ohne-hilfsprozesse]
         [--nur optimieren,kalkulation,maschinenvergleich]
  python werkzeuge/rechenprobe.py vergleich ALT.json NEU.json      (Rückgabe 1 bei anderem Fingerabdruck)
PROBE = rechenprobe.json oder das Support-Paket (ZIP). --profil schreibt cProfile des ersten Optimierens und zeigt
die 25 teuersten Funktionen (kumuliert).
"""
import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import maschinen_vergleich, parallel, rechenprobe, rechnen, tempo  # noqa: E402

sys.path.insert(0, str(HIER))
import rechen_benchmark  # noqa: E402

RECHNUNGEN = ("optimieren", "kalkulation", "maschinenvergleich")


def _messen(name, f, wdh, profil=None):
    zeiten, cpu, erg, abschnitte = [], [], None, []
    for i in range(wdh):
        tempo._abschnitte.clear()
        rechen_benchmark._merker_leeren()      # kalt wie beim ersten Rechnen nach dem Öffnen
        t, c = time.perf_counter(), time.process_time()
        if profil and i == 0:
            import cProfile
            pr = cProfile.Profile()
            erg = pr.runcall(f)
            pr.dump_stats(profil)
        else:
            erg = f()
        zeiten.append(time.perf_counter() - t)
        cpu.append(time.process_time() - c)
        if i == 0:
            abschnitte = list(tempo._abschnitte)
    m = dict(name=name, median_s=round(statistics.median(zeiten), 3), max_s=round(max(zeiten), 3),
             cpu_s=round(statistics.median(cpu), 3), laeufe=len(zeiten),
             fingerabdruck=rechenprobe.fingerabdruck(erg),
             abschnitte=tempo._abschnitte_text(abschnitte) if abschnitte else "")
    print(f"{name:<22} {m['median_s']:9.3f} s  CPU {m['cpu_s']:8.3f} s  {m['fingerabdruck']}", flush=True)
    if m["abschnitte"]:
        print(f"    {m['abschnitte']}")
    return m, erg


def lauf(a):
    probe = rechenprobe.laden(a.probe)
    tempo._HAUPT[0] = __import__("threading").get_ident()      # Abschnitte wie im Oberflächen-Ablauf sammeln
    tempo.ABSCHNITT_MIN_S = 0.0                                   # alle Abschnitte, die längsten zuerst
    if a.ohne_hilfsprozesse:
        parallel.PARALLEL_AB_TEILE = 10 ** 12
    nur = set((a.nur or ",".join(RECHNUNGEN)).split(","))
    print(f"Rechenprobe {probe.get('nummer')} aus {probe.get('version')} ({probe.get('erstellt')}): "
          f"{probe.get('positionen_anzahl')} Positionen, {probe.get('teile')} Teile, Selbstprüfung "
          f"{(probe.get('pruefung') or {}).get('bitgleich')}", flush=True)
    from rohrlaser import VERSION
    out = dict(probe=probe.get("nummer"), probe_version=probe.get("version"), version=VERSION,
               kerne=os.cpu_count(), messungen=[])
    e = rechenprobe.eingaben(probe)
    erg = e["kopf"].get("ergebnis")
    if "optimieren" in nur:
        m, erg = _messen("Optimieren", lambda: rechnen.optimieren(e["kopf"], e["positionen"], e["k"],
                                                                  e["nesting_tabellen"], e["einst"],
                                                                  frueher=e["frueher"]), a.wdh, a.profil)
        alt = e["kopf"].get("ergebnis") or {}
        m["stangen"] = len(erg["stangen"])
        m["stangen_programm"] = len(alt.get("stangen") or ()) if alt else None
        out["messungen"].append(m)
        if a.profil:
            import pstats
            pstats.Stats(a.profil).sort_stats("cumulative").print_stats(25)
    if "kalkulation" in nur and erg:
        m, _ = _messen("Kalkulation", lambda: rechnen.kalkulation(e["kopf"], e["positionen"], erg, e["k"],
                                                                  e["tabellen"], e["einst"]), a.wdh)
        out["messungen"].append(m)
    if "maschinenvergleich" in nur:
        m, _ = _messen("Maschinenvergleich", lambda: maschinen_vergleich._vergleich(
            e["kopf"], e["positionen"], e["k_aktuell"], e["tabellen_aktuell"], e["einst_db"]), a.wdh)
        out["messungen"].append(m)
    Path(a.ergebnis).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def vergleich(a):
    alt = {m["name"]: m for m in json.loads(Path(a.alt).read_text(encoding="utf-8"))["messungen"]}
    neu = {m["name"]: m for m in json.loads(Path(a.neu).read_text(encoding="utf-8"))["messungen"]}
    rc = 0
    for name in alt:
        if name not in neu:
            continue
        x, y = alt[name], neu[name]
        gleich = x["fingerabdruck"] == y["fingerabdruck"]
        rc |= not gleich
        faktor = x["median_s"] / y["median_s"] if y["median_s"] else float("inf")
        print(f"{name:<22} {x['median_s']:9.3f} -> {y['median_s']:9.3f} s  ×{faktor:5.2f}  "
              f"{'bitgleich' if gleich else 'ANDERS: ' + x['fingerabdruck'] + ' / ' + y['fingerabdruck']}")
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="befehl", required=True)
    p = sub.add_parser("lauf")
    p.add_argument("probe")
    p.add_argument("ergebnis")
    p.add_argument("--wdh", type=int, default=1)
    p.add_argument("--profil")
    p.add_argument("--ohne-hilfsprozesse", action="store_true")
    p.add_argument("--nur")
    p = sub.add_parser("vergleich")
    p.add_argument("alt")
    p.add_argument("neu")
    a = ap.parse_args(argv)
    return lauf(a) if a.befehl == "lauf" else vergleich(a)


if __name__ == "__main__":
    sys.exit(main())
