"""Messreihe „Zeit bis zum ersten Modell“ für die sofortige 3D-Vorschau (Entwicklungsauftrag Patrick 01.12.2026).

Je Datei drei Läufe, jeder in frischen Prozessen und mit leerem Zwischenspeicher:

1. ALT: nur die Messung (STEP-Import mit den Vorgaben des Programms). Bisher kam das erste 3D-Bild erst danach
   (plus Aufbau des Prüfdialogs, hier nicht mitgezählt: zugunsten des alten Stands).
2. NEU: Messung und Vorschau gleichzeitig wie im Programm. Festgehalten: Zeit bis zum groben und bis zum feinen
   Vorschaunetz, Dauer der Messung daneben (bremst die Vorschau sie?), Dreiecke, Bitgleichheit der Messwerte (JSON der
   Messung ungerundet gegen ALT, step_benchmark.unterschiede).
3. SPEICHER: nur die Vorschau noch einmal (Zwischenspeicher aus Lauf 2): Zeit bis zum groben Netz.

Dazu je Datei die Zeit, das Vorschaunetz für die 3D-Ansicht aufzubereiten (ansicht3d.Modell), und am Ende ein
Abbruchtest (Vorschau der größten Datei nach 1 s beenden: Zeit bis der Prozess weg ist).

Aufruf:
    python werkzeuge/step_vorschau_messen.py DATEI … [--json ERGEBNIS.json] [--bericht BERICHT.md]
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

BAUM = Path(__file__).resolve().parents[1]
MESSEN = BAUM / "programm" / "step_messung" / "step_messen.py"
sys.path.insert(0, str(BAUM / "werkzeuge"))
sys.path.insert(0, str(BAUM / "programm"))
sys.path.insert(0, str(BAUM / "programm" / "step_messung"))
# Vorgaben des Programms (step_einstellungen.mess_argumente ohne Datenbank), Flachstahl wie Vorgabe flach_als
VORGABEN = ["--prozesse", "0", "--zeitlimit", "600", "--flach-laenge", "3", "--gekantet-anteil", "0.85",
            "--naht-spalt", "3", "--null-aufmass", "0.1", "--abwicklungskern", "an", "--enden", "geometrie",
            "--flachstahl-bis", "0"]


def _umgebung():
    u = dict(os.environ, PYTHONHASHSEED="0", PYTHONIOENCODING="utf-8")
    return u


def messung_befehl(datei, tmp, cache):
    return [sys.executable, str(MESSEN), "--ausgabe", str(tmp / "m.txt"), "--netze", str(tmp / "netze"),
            "--json", str(tmp / "m.json"), "--cache", str(cache), "--cache-mb", "2000", "--lesecache",
            "--kennung", "vorschau-messreihe"] + VORGABEN + [str(datei)]


def vorschau_befehl(datei, tmp, cache):
    return [sys.executable, str(MESSEN), "--vorschau", str(tmp / "vorschau"), "--cache", str(cache), str(datei)]


def _warten(proz):
    """Auf den Prozess warten; Ergebnis (Rückgabewert, RAM-Spitze dieses Prozesses in MB)."""
    _, status, ru = os.wait4(proz.pid, 0)
    proz.returncode = os.waitstatus_to_exitcode(status)
    return proz.returncode, round(ru.ru_maxrss / 1024)


def _zeilen_lesen(proz, start, ziel):
    for z in iter(proz.stdout.readline, ""):
        if z.startswith("VORSCHAU "):
            try:
                d = json.loads(z[9:])
            except ValueError:
                continue
            d["t"] = time.monotonic() - start
            ziel.append(d)


def alt(datei):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        start = time.monotonic()
        p = subprocess.Popen(messung_befehl(datei, t, t / "cache"), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=_umgebung())
        rc, ram = _warten(p)
        dauer = time.monotonic() - start
        js = json.loads((t / "m.json").read_text(encoding="utf-8")) if (t / "m.json").is_file() else None
    return dict(messung_s=round(dauer, 2), rc=rc, ram_mb=ram), js


def neu(datei, cache):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        start = time.monotonic()
        m = subprocess.Popen(messung_befehl(datei, t, t / "cache"), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=_umgebung())
        v = subprocess.Popen(vorschau_befehl(datei, t, cache), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, env=_umgebung())
        zeilen = []
        leser = threading.Thread(target=_zeilen_lesen, args=(v, start, zeilen), daemon=True)
        leser.start()
        rc_v, ram_v = _warten(v)
        leser.join(5)
        rc, ram = _warten(m)
        dauer = time.monotonic() - start
        js = json.loads((t / "m.json").read_text(encoding="utf-8")) if (t / "m.json").is_file() else None
        erg = dict(messung_s=round(dauer, 2), rc=rc, ram_mb=ram, vorschau_rc=rc_v, vorschau_ram_mb=ram_v)
        modell_s = None
        for z in zeilen:
            st = z.get("stufe")
            if z.get("fehler"):
                erg[f"{st or 'vorschau'}_hinweis"] = z["fehler"]
                continue
            erg[f"{st}_s"] = round(z["t"], 2)
            erg[f"{st}_dreiecke"] = z.get("dreiecke")
            erg["koerper"] = z.get("koerper")
            if st == "grob":
                modell_s = _modell_zeit(z["netz"])
        erg["modell_s"] = modell_s
    return erg, js


def nur_vorschau(datei, cache):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        start = time.monotonic()
        v = subprocess.Popen(vorschau_befehl(datei, t, cache), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, env=_umgebung())
        zeilen = []
        _zeilen_lesen(v, start, zeilen)
        _warten(v)
    g = next((z for z in zeilen if z.get("stufe") == "grob" and not z.get("fehler")), None)
    return dict(speicher_grob_s=round(g["t"], 2) if g else None, speicher_treffer=bool(g and g.get("speicher")))


def _modell_zeit(pfad):
    """Zeit, das Vorschaunetz zu laden und für die 3D-Ansicht aufzubereiten (ohne Fenster)."""
    import step_vorschau3d
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from rohrlaser import ansicht3d
    uhr = time.monotonic()
    kn = step_vorschau3d.netz_lesen(pfad)
    if kn is None:
        return None
    ansicht3d.Modell(kn[1])
    return round(time.monotonic() - uhr, 3)


def abbruch(datei):
    """Vorschau nach 1 s beenden: Zeit, bis der Prozess weg ist."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        v = subprocess.Popen(vorschau_befehl(datei, t, t / "cache"), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=_umgebung())
        time.sleep(1.0)
        uhr = time.monotonic()
        v.kill()
        v.wait()
        return round(time.monotonic() - uhr, 3)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dateien", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--bericht")
    a = ap.parse_args(argv)
    from step_benchmark import unterschiede
    zeilen = []
    for d in map(Path, a.dateien):
        with tempfile.TemporaryDirectory() as cache:
            e_alt, js_alt = alt(d)
            e_neu, js_neu = neu(d, cache)
            e_sp = nur_vorschau(d, cache)
        diff = unterschiede(js_alt, js_neu) if js_alt is not None and js_neu is not None else None
        z = dict(datei=d.name, mb=round(d.stat().st_size / 1e6, 2), alt=e_alt, neu=e_neu, speicher=e_sp,
                 bitgleich=None if diff is None else not diff, unterschiede=(diff or [])[:5])
        zeilen.append(z)
        print(json.dumps(z, ensure_ascii=False, default=str), flush=True)
    groesste = max(map(Path, a.dateien), key=lambda p: p.stat().st_size)
    erg = dict(dateien=zeilen, abbruch=dict(datei=groesste.name, s=abbruch(groesste)),
               rechner=dict(kerne=os.cpu_count(), python=sys.version.split()[0]))
    print(json.dumps(erg["abbruch"]), flush=True)
    if a.json:
        Path(a.json).write_text(json.dumps(erg, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if a.bericht:
        Path(a.bericht).write_text(bericht(erg), encoding="utf-8")
    return 0


def _z(x, n=1):
    return "–" if x is None else f"{x:.{n}f}".replace(".", ",")


def bericht(erg):
    k = ["| Datei | MB | Körper | Messung alt s | Erstes Modell alt s | Vorschau grob s | Vorschau fein s | "
         "Faktor | Messung neben Vorschau s | Dreiecke grob/fein | Netz aufbereiten s | aus Speicher s | "
         "RAM Vorschau MB | Messwerte gleich |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|"]
    for z in erg["dateien"]:
        a_, n_, s_ = z["alt"], z["neu"], z["speicher"]
        faktor = a_["messung_s"] / n_["grob_s"] if n_.get("grob_s") else None
        k.append(f"| {z['datei']} | {_z(z['mb'], 2)} | {n_.get('koerper') or '–'} | {_z(a_['messung_s'])} | "
                 f"≥ {_z(a_['messung_s'])} | {_z(n_.get('grob_s'), 2)} | {_z(n_.get('fein_s'), 2)} | "
                 f"{_z(faktor)} | {_z(n_['messung_s'])} | {n_.get('grob_dreiecke') or '–'}/"
                 f"{n_.get('fein_dreiecke') or '–'} | {_z(n_.get('modell_s'), 2)} | {_z(s_.get('speicher_grob_s'), 2)} | "
                 f"{n_.get('vorschau_ram_mb') or '–'} | {'ja' if z['bitgleich'] else 'NEIN' if z['bitgleich'] is False else '–'} |")
    ab = erg["abbruch"]
    k += ["", f"Abbruch der Vorschau ({ab['datei']}, nach 1 s beendet): Prozess nach {_z(ab['s'], 3)} s weg.",
          f"Rechner: {erg['rechner']['kerne']} Kerne, Python {erg['rechner']['python']}."]
    return "\n".join(k) + "\n"


if __name__ == "__main__":
    sys.exit(main())
