"""Lokale vertrauliche Prüfsammlung echter STEP-Dateien (Algorithmus 2.0 Paket 1, Audit 11.12.2026 AA-15 und E-2).

Kunden-STEPs gehören NIE ins Repository (es ist öffentlich). Dieses Werkzeug misst eine Sammlung in einem Ordner
außerhalb des Repositorys mit dem aktuellen Programmstand wie das Programm, legt das Ergebnis in ORDNER/_ergebnisse ab
und vergleicht mit der gemerkten Basis (bitgleich, step_benchmark vergleich) sowie STEP ↔ Schneidweg-Rechner
(werkzeuge/laengenbilanz.py). Es schickt nichts nach außen; alle Dateien bleiben im Ordner.

Aufruf (auf dem PC mit den Dateien, aus dem Programmordner bzw. Repository):
    python werkzeuge/pruefsammlung.py lauf ORDNER [--als-basis] [--prozesse 0]
        misst ORDNER (Unterordner eingeschlossen), Bericht ORDNER/_ergebnisse/<Zeit>/bericht.md;
        --als-basis: dieser Lauf wird die neue Basis für spätere Vergleiche (z. B. nach einer freigegebenen Änderung)
    python werkzeuge/pruefsammlung.py heilung ORDNER [--mm 0.01]
        E-2: misst ORDNER einmal wie das Programm (Heilung bis 1 mm, Vorgabe OpenCascade) und einmal mit
        RL_HEILUNG_MAX_MM=--mm und listet, welche Messwerte sich ändern. Grundlage für Patricks Entscheidung.
    python werkzeuge/pruefsammlung.py katalog ORDNER [--editor] [--prozesse 4]
        Geometrie-Katalog mit echten Dateien (Paket G6): welche Geometriearten des Katalogs (tests/daten/
        geometrie_katalog.json) kommen in ORDNER wie oft vor, welche Rohre fallen auf (3D-Linie, Bilanz, mit --editor
        Rohr-Editor gegen STEP), welche Rohre hat der Katalog noch nicht. --editor braucht die Datenbank wie
        werkzeuge/mit_pg.py. Bericht ORDNER/_ergebnisse/<Zeit>_katalog/bericht.md und ergebnis.json.
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
BAUM = HIER.parent
ERGEBNISSE = "_ergebnisse"


def ordner_pruefen(ordner):
    """Der Ordner muss existieren und außerhalb des Repositorys liegen (Kunden-STEPs nie einchecken)."""
    p = Path(ordner).resolve()
    if not p.is_dir():
        sys.exit(f"Ordner nicht gefunden: {p}")
    if p == BAUM or BAUM in p.parents:
        sys.exit(f"Abgelehnt: {p} liegt im Repository. Echte STEP-Dateien gehören in einen Ordner außerhalb "
                 f"(das Repository ist öffentlich).")
    return p


def _lauf(ordner, ziel, prozesse, umgebung=None):
    befehl = [sys.executable, str(HIER / "step_benchmark.py"), "lauf", str(BAUM), str(ziel), str(ordner),
              "--wie-programm", "--prozesse", str(prozesse)]
    r = subprocess.run(befehl, env=dict(os.environ, **(umgebung or {})), capture_output=True, text=True)
    (Path(str(ziel) + ".log")).write_text(r.stdout + r.stderr, encoding="utf-8")
    return r.returncode


def _vergleich(alt, neu, bericht, ohne=("schema_version",)):
    r = subprocess.run([sys.executable, str(HIER / "step_benchmark.py"), "vergleich", str(alt), str(neu),
                        "--bericht", str(bericht), "--ohne", *ohne], capture_output=True, text=True)
    return (r.stdout or "").strip().splitlines()[:1]


def _bilanz(messung, bericht):
    r = subprocess.run([sys.executable, str(HIER / "laengenbilanz.py"), str(messung), "--bericht", str(bericht)],
                       capture_output=True, text=True)
    return r.returncode, (r.stdout or "").strip().splitlines()[-1:]


def lauf(x):
    ordner = ordner_pruefen(x.ordner)
    erg = ordner / ERGEBNISSE
    stempel = time.strftime("%Y-%m-%d_%H%M%S")
    ziel = erg / stempel
    erg.mkdir(exist_ok=True)
    zeilen = [f"# Prüfsammlung {ordner.name} – {stempel}", ""]
    rc = _lauf(ordner, ziel / "messung", x.prozesse)
    zeilen.append(f"- Messung: Rückgabe {rc}, Ergebnis `{ziel / 'messung'}`")
    rc_b, b = _bilanz(ziel / "messung", ziel / "laengenbilanz.md")
    zeilen.append(f"- Längenbilanz STEP ↔ Rechner: {' '.join(b)} (`laengenbilanz.md`)")
    basis = (erg / "basis.txt").read_text(encoding="utf-8").strip() if (erg / "basis.txt").exists() else ""
    if basis and (erg / basis / "messung").exists():
        v = _vergleich(erg / basis / "messung", ziel / "messung", ziel / "vergleich_basis.md")
        zeilen.append(f"- Vergleich mit Basis {basis}: {' '.join(v)} (`vergleich_basis.md`)")
    else:
        zeilen.append("- Noch keine Basis: mit --als-basis festlegen.")
    if x.als_basis:
        (erg / "basis.txt").write_text(stempel, encoding="utf-8")
        zeilen.append("- Dieser Lauf ist jetzt die Basis.")
    (ziel / "bericht.md").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    print("\n".join(zeilen))
    return 0 if rc in (0, 1) and rc_b == 0 else 1


def heilung(x):
    ordner = ordner_pruefen(x.ordner)
    ziel = ordner / ERGEBNISSE / (time.strftime("%Y-%m-%d_%H%M%S") + f"_heilung_{x.mm:g}")
    ziel.mkdir(parents=True, exist_ok=True)
    _lauf(ordner, ziel / "vorgabe", x.prozesse)
    _lauf(ordner, ziel / f"heilung_{x.mm:g}", x.prozesse, {"RL_HEILUNG_MAX_MM": repr(x.mm)})
    v = _vergleich(ziel / "vorgabe", ziel / f"heilung_{x.mm:g}", ziel / "vergleich.md",
                   ("schema_version", "FixShape.MaxTolerance3d"))       # die Einstellung selbst nicht mitzählen
    text = (f"# Heilungsgrenze 1 mm (Vorgabe) gegen {x.mm:g} mm – {ordner.name}\n\n{' '.join(v)}\n\n"
            f"Einzelheiten je Datei: `vergleich.md`. „gleich“ heißt: die kleinere Heilungsgrenze ändert an diesen "
            f"Dateien keinen Messwert.\n")
    (ziel / "bericht.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


def katalog(x):
    import json

    import geometrie_katalog as gk
    import geometrie_sammlung as gs
    ordner = ordner_pruefen(x.ordner)
    ziel = ordner / ERGEBNISSE / (time.strftime("%Y-%m-%d_%H%M%S") + "_katalog")
    ziel.mkdir(parents=True, exist_ok=True)
    dateien = sorted(str(p) for p in ordner.rglob("*") if p.suffix.lower() in (".step", ".stp")
                     and ERGEBNISSE not in p.parts)
    t0 = time.time()
    messungen = gk.messen(dateien, x.prozesse)
    editor = None
    if x.editor:
        import geometrie_katalog_editor as gke
        editor = gke.pruefen([d for d in dateien if not messungen[d].get("fehler")])
    if str(BAUM / "programm") not in sys.path:
        sys.path.insert(0, str(BAUM / "programm"))
    from rohrlaser.step_gegenprobe import GRENZE
    erg = gs.auswerten(gk.laden(), messungen, editor, GRENZE)
    text = gs.markdown(ordner.name, erg, editor is not None, time.time() - t0)
    (ziel / "bericht.md").write_text(text, encoding="utf-8")
    (ziel / "ergebnis.json").write_text(json.dumps({"ergebnis": erg, "messungen": messungen, "editor": editor},
                                                   ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(text)
    print(f"Bericht: {ziel / 'bericht.md'}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="befehl", required=True)
    a = sub.add_parser("lauf")
    a.add_argument("ordner")
    a.add_argument("--als-basis", action="store_true")
    a.add_argument("--prozesse", type=int, default=0)
    h = sub.add_parser("heilung")
    h.add_argument("ordner")
    h.add_argument("--mm", type=float, default=0.01)
    h.add_argument("--prozesse", type=int, default=0)
    k = sub.add_parser("katalog")
    k.add_argument("ordner")
    k.add_argument("--editor", action="store_true")
    k.add_argument("--prozesse", type=int, default=4)
    x = ap.parse_args()
    return {"lauf": lauf, "heilung": heilung, "katalog": katalog}[x.befehl](x)


if __name__ == "__main__":
    sys.exit(main())
