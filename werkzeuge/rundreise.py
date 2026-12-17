"""Rundreise Editor → STEP-Export → Messung → Editor (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“,
Phase 3, Paket J2; Patrick 16.12.2026, Plan https://claude.ai/artifact/6sb1AFAvkscknpPTdYTWPd).

Teile werden wie im Rohr-Editor gebaut (schneidweg-Eingaben), mit dem Programm als STEP geschrieben
(step_export.schreiben, wie Knopf „STEP speichern“), dann wie eine Kunden-STEP gemessen und übernommen
(step_messen + step.uebernehmen, wie der STEP-Import). Verglichen wird, was zurückkommt:

- R1 Profil: Form, Maße, Wand und Eckradius wie eingegeben (0,01 mm, Radius 0,05 mm).
- R2 Länge (0,01 mm).
- R3 Schneidweg je Teil: der übernommene Teil rechnet denselben Schneidweg wie das Original (0,1 %).
- R4 Konturen: gleiche Zahl ausgeschnittener Konturen, gleiche Arten (am Rundrohr wird ein Langloch gewollt zur
  Sonderkontur mit dem Umriss der STEP).
- R5 Gegenprobe: das Programm vergleicht beim Übernehmen das Editor-Modell mit der STEP (step_gegenprobe,
  Grenze 0,1 mm); dieser Wert muss darunter liegen.

Das Werkzeug ändert nichts am Programm. Braucht PostgreSQL und OpenCascade (wie das Programm):
  python werkzeuge/mit_pg.py -- python werkzeuge/rundreise.py [--bericht DATEI.md] [--json DATEI] [--nur QR,U]
Ergebnis 0 = alle Teile ohne Befund, 1 = Befunde.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
PROGRAMM = WURZEL / "programm"
for _p in (PROGRAMM, PROGRAMM / "step_messung"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import schneidweg as sw  # noqa: E402

LAENGE = 300.0
GRENZE_MASS = 0.01
GRENZE_RADIUS = 0.05
GRENZE_SCHNITT = 0.001
RADIUS_FAKTOREN = (0.0, 0.5, 1.0, 2.0, 3.0)
KASTEN = (("QR 40x2", dict(form="Quadratrohr", a=40, b=40, wand=2)),
          ("QR 30x1,5", dict(form="Quadratrohr", a=30, b=30, wand=1.5)),
          ("RE 60x40x3", dict(form="Rechteckrohr", a=60, b=40, wand=3)),
          ("RE 120x60x6", dict(form="Rechteckrohr", a=120, b=60, wand=6)))
RUND = (("RR 42,4x2", dict(form="Rundrohr", a=42.4, wand=2)),
        ("RR 88,9x3", dict(form="Rundrohr", a=88.9, wand=3)))
OFFEN = (("U 60x30x4", dict(form="U-Profil", a=60, b=30, wand=4),
          [("Steg", 0.0), ("Flansch oben", 0.0)]),
         ("L 40x40x4", dict(form="L-Profil", a=40, b=40, wand=4), [("Schenkel a", 2.0), ("Schenkel b", 0.0)]),
         ("T 50x50x5", dict(form="T-Profil", a=50, b=50, wand=5), [("Flansch", 12.0), ("Steg", 0.0)]))
GEHRUNG = dict(winkel=30.0, achse=sw.ACHSEN[0], d3=True)


def _id(form, a, b, wand):
    kurz = {"Quadratrohr": "QR", "Rechteckrohr": "RE", "Rundrohr": "RR", "U-Profil": "U", "L-Profil": "L",
            "T-Profil": "T"}[form]
    return f"{kurz} {a:g}x{b:g}x{wand:g}" if b else f"{kurz} {a:g}x{wand:g}"


def faelle(nur=None):
    """Teile der Rundreise: dict(id, profil, eingaben)."""
    out = []
    for name, p in KASTEN:
        d = round(min(10.0, p["b"] * 0.25), 1)
        for f in RADIUS_FAKTOREN:
            prof = dict(p, r_aussen=round(f * p["wand"], 3))
            prof["profil_id"] = _id(p["form"], p["a"], p["b"], p["wand"])
            flach_b = min(p["a"] / 2 - prof["r_aussen"], p["a"] / 2 - p["wand"] - max(prof["r_aussen"] - p["wand"], 0))
            konturen = [dict(art=sw.BOHRUNG, anzahl=1, d=d, x=90.0, q=round(max(0.0, flach_b - d / 2 - 1), 2),
                             seite="oben"),
                        dict(art=sw.LANGLOCH, anzahl=1, l=3 * d, b=0.8 * d, x=150.0, q=0.0, seite="vorne"),
                        dict(art=sw.RECHTECK, anzahl=1, b=2 * d, h=d, r=0.2 * d, x=210.0, q=0.0, seite="unten")]
            out.append(dict(id=f"{name} r{prof['r_aussen']:g}", profil=prof,
                            eingaben=dict(a=dict(GEHRUNG), b={}, d3=True, konturen=konturen)))
    for name, p in RUND:
        prof = dict(p, b=0, profil_id=_id(p["form"], p["a"], 0, p["wand"]))
        d = round(p["a"] * 0.2, 1)
        konturen = [dict(art=sw.BOHRUNG, anzahl=1, d=d, x=90.0, q=0.0, seite="0"),
                    dict(art=sw.LANGLOCH, anzahl=1, l=2.5 * d, b=0.8 * d, x=160.0, q=0.0, seite="90")]
        out.append(dict(id=name, profil=prof, eingaben=dict(a=dict(GEHRUNG), b={}, d3=True, konturen=konturen)))
    for name, p, seiten in OFFEN:
        prof = dict(p, profil_id=_id(p["form"], p["a"], p["b"], p["wand"]))
        konturen = [dict(art=sw.BOHRUNG, anzahl=1, d=8.0, x=80.0 + 80 * i, q=q, seite=s) for i, (s, q) in
                    enumerate(seiten)]
        out.append(dict(id=name, profil=prof, eingaben=dict(a={}, b={}, konturen=konturen)))
    if nur:
        out = [f for f in out if any(f["id"].startswith(s) for s in nur)]
    return out


def _datei(fid):
    return re.sub(r"[^A-Za-z0-9]+", "_", fid).strip("_")


def schneidweg(eingaben, profil):
    from rohrlaser import rechnen
    erg = sw.rechnen(eingaben, profil, rechnen.kontur_regel(None, rechnen.wand_schneiden(profil)))
    return erg.get("schneidweg") or 0.0


def _ausgeschnitten(eingaben):
    return sorted(k.get("art") for k in eingaben.get("konturen") or ()
                  if k.get("art") not in sw.GRAVUREN and k.get("art") != sw.FLOWDRILL)


def lauf(faelle_, melden=print):
    """Ergebnisse je Teil: dict(id, befunde, werte)."""
    import step_messen
    from rohrlaser import step, step_export as se
    from rohrlaser.datenbank import Datenbank
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        dateien = {}
        for f in faelle_:
            e = sw.v_ergaenzen(dict(f["eingaben"], laenge=LAENGE), f["profil"])
            f["_e"] = e
            name = _datei(f["id"])
            erg = se.schreiben([se.rohr_teil(e, f["profil"], LAENGE, name)], tmp / f"{name}.step", PROGRAMM)
            if not erg.get("ok"):
                out.append(dict(id=f["id"], befunde=[f"Export fehlgeschlagen: {erg}"], werte={}))
                continue
            dateien[name] = f
        db = Datenbank(tmp / "rohrlaser.db")
        step_messen.main(["--ausgabe", str(tmp / "r.csv"), "--netze", str(tmp)] +
                         [str(tmp / f"{n}.step") for n in dateien])
        ms = step.lade_netze(step.lies_messwerte(tmp / "r.csv"), tmp)
        kx = db.kontext()
        erg = step.uebernehmen(list(ms), [], kx, db.zeilen("gewinde"), None, "S235-10219", 1, neue_profile=True)
        je_datei = {}
        for pr in erg.get("profile") or ():          # neu angelegte Profile (neue_profile=True)
            if isinstance(pr, dict) and pr.get("profil_id"):
                kx.profile.setdefault(pr["profil_id"], pr)
        for m, p in zip(ms, erg["positionen"]):
            je_datei.setdefault(Path(str(m.get("datei") or "")).stem, []).append((m, p))
        for name, f in dateien.items():
            treffer = je_datei.get(name) or []
            if len(treffer) != 1:
                out.append(dict(id=f["id"], befunde=[f"{len(treffer)} Positionen statt 1 aus der STEP"], werte={}))
                continue
            out.append(vergleichen(f, *treffer[0], kx))
            melden(f"  {f['id']}: {'; '.join(out[-1]['befunde']) or 'ok'}")
    return out


def vergleichen(f, m, p, kx):
    prof, e = f["profil"], f["_e"]
    befunde, werte = [], {}
    pz = kx.profile.get(p.get("profil_id")) or {}
    werte["profil_id"] = p.get("profil_id")
    werte["form"] = m.get("profilform")
    if m.get("profilform") != prof["form"]:
        befunde.append(f"R1 Profil {m.get('profilform')} statt {prof['form']}")
    for k_m, k_p in (("abm_a", "a"), ("abm_b", "b"), ("wandstaerke", "wand")):
        ist, soll = float(m.get(k_m) or 0), float(prof.get(k_p) or 0)
        if prof["form"] == "Quadratrohr" and k_p == "b":
            continue
        if abs(ist - soll) > GRENZE_MASS:
            befunde.append(f"R1 {k_m} {ist:g} statt {soll:g}")
    if prof["form"] in ("Quadratrohr", "Rechteckrohr"):
        ein = sw.lesen(p.get("technik"))
        r_ist = float(ein.get("r_step") or 0)
        werte["radius"] = r_ist
        if abs(r_ist - prof["r_aussen"]) > GRENZE_RADIUS:
            befunde.append(f"R1 Eckradius {r_ist:g} statt {prof['r_aussen']:g}")
    lg = float(m.get("laenge") or 0)
    werte["laenge"] = round(lg, 4)
    if abs(lg - LAENGE) > GRENZE_MASS:
        befunde.append(f"R2 Länge {lg:.3f} statt {LAENGE:g}")
    neu = sw.lesen(p.get("technik"))
    s_alt = schneidweg(e, prof)
    s_neu = schneidweg(neu, pz) if pz else 0.0
    if not pz:
        befunde.append(f"R3 Profil {p.get('profil_id')} nicht angelegt")
    werte["schnitt_alt"], werte["schnitt_neu"] = round(s_alt, 3), round(s_neu, 3)
    if abs(s_neu - s_alt) > GRENZE_SCHNITT * s_alt:
        befunde.append(f"R3 Schneidweg {s_neu:.2f} statt {s_alt:.2f} mm ({(s_neu / s_alt - 1) * 100:+.2f} %)")
    a_alt, a_neu = _ausgeschnitten(e), _ausgeschnitten(neu)
    if prof["form"] == "Rundrohr":
        # am Rundrohr ist ein Langloch abgewickelt kein Langloch (außen breiter): Sonderkontur mit dem Umriss der STEP
        # ist dort gewollt (step.UMRISS_AUSDUENNUNG, Patrick 31.10.2026)
        a_alt = sorted(sw.SONDERKONTUR if a == sw.LANGLOCH else a for a in a_alt)
    werte["konturen"] = a_neu
    if len(a_alt) != len(a_neu):
        befunde.append(f"R4 {len(a_neu)} Konturen statt {len(a_alt)} ({', '.join(a_neu)})")
    elif a_alt != a_neu:
        befunde.append(f"R4 Arten {', '.join(a_neu)} statt {', '.join(a_alt)}")
    ed = p.get("_step_abweichung")
    werte["gegenprobe"] = ed
    from rohrlaser.step_gegenprobe import GRENZE
    if isinstance(ed, (int, float)) and ed > GRENZE:
        befunde.append(f"R5 Gegenprobe Editor gegen STEP {ed:.2f} mm")
    return dict(id=f["id"], befunde=befunde, werte=werte)


def bericht(ergebnisse, dauer):
    befund = [e for e in ergebnisse if e["befunde"]]
    zeilen = ["# Rundreise Editor → STEP → Messung", "",
              f"{len(ergebnisse)} Teile in {dauer:.0f} s, {len(ergebnisse) - len(befund)} ohne Befund, "
              f"{len(befund)} mit Befund.", "",
              "Regeln: R1 Profil, R2 Länge, R3 Schneidweg, R4 Konturen, R5 Gegenprobe.", "",
              "| Teil | Profil | Schneidweg Editor | nach Rundreise | Gegenprobe | Befund |", "|---|---|---|---|---|---|"]
    for e in ergebnisse:
        w = e["werte"]
        gp = w.get("gegenprobe")
        zeilen.append(f"| {e['id']} | {w.get('profil_id', '')} | {w.get('schnitt_alt', '')} | {w.get('schnitt_neu', '')} "
                      f"| {'' if gp is None else f'{gp:.3f}'} | {'; '.join(e['befunde']) or 'ok'} |")
    return "\n".join(zeilen) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bericht")
    ap.add_argument("--json")
    ap.add_argument("--nur")
    a = ap.parse_args(argv)
    t0 = time.time()
    erg = lauf(faelle(a.nur.split(",") if a.nur else None))
    text = bericht(erg, time.time() - t0)
    if a.bericht:
        Path(a.bericht).write_text(text, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(erg, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(text)
    return 1 if any(e["befunde"] for e in erg) else 0


if __name__ == "__main__":
    sys.exit(main())
