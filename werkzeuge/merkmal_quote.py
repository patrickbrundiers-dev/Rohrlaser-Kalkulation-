"""Erkennungsquote je Merkmalsart (goCAD-Abgleich 30.11.2026, Paket 2, Freigabe Patrick 30.11.2026).

Bisher gab es Trefferquoten nur je Teil-Art (werkzeuge/step_benchmark.py) und für Enden/Sonderkonturen der erzeugten
Prüfsätze (werkzeuge/kontur_erkennung.py); die Referenzteile mit Sollmaßen (tests/test_referenz_konturen.py) melden
nur bestanden oder nicht. Dieses Werkzeug zählt je Merkmalsart, was die STEP-Messung aus den Teilen mit Sollwerten
macht: richtig, Schnittlänge daneben, verwechselt (mit welcher Art), fehlt, zu viel. Daraus Trefferquote (richtig ÷
Soll) und Genauigkeit (richtig ÷ alles, was als diese Art gemeldet wurde). Kein zweites Erkennungssystem: es wird nur
gemessen (step_geometrie.analysiere_datei) und mit konturrolle.rolle eingeordnet, wie im Programm.

Merkmalsarten (ARTEN): Ende gerade · Ende Gehrung/schräg · Ende Sattel/Rohranschluss · Ende mit Ausklinkung ·
Bohrung · Langloch · Schlitz · Rechteckausschnitt · Sonderkontur. „Schlitz“ ist hier ein schmaler
Rechteckausschnitt (schmale Seite höchstens SCHLITZ_BREITE mm und mindestens SCHLITZ_VERHAELTNIS-mal so lang); das
Programm führt ihn als Rechteckausschnitt.

Prüfsätze mit Soll:
- Referenzteile tests/step_referenz_konturen (Soll aus der Konstruktion, tests/daten/referenz_konturen_soll.json)
- mit --pruefsatz zusätzlich die erzeugten Endkonturen und Sonderkonturen (kontur_erkennung.pruefsatz; braucht die
  Datenbank, also über werkzeuge/mit_pg.py)

Eigene Dateien ohne Soll (--ordner): je Merkmalsart die Anzahl und jede Kontur mit Schneidbarkeit 3 oder 4
(problematisch, nicht sicher) mit Grund zum Durchsehen; die Dateien werden nur gelesen.

Aufruf:
  python werkzeuge/merkmal_quote.py [--markdown DATEI] [--json DATEI]
  python werkzeuge/mit_pg.py -- python werkzeuge/merkmal_quote.py --pruefsatz
  python werkzeuge/merkmal_quote.py --ordner ORDNER_MIT_STEPS [--csv DATEI]
"""
import argparse
import csv
import json
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
for p in (WURZEL / "programm", WURZEL / "programm" / "step_messung", WURZEL / "tests", HIER):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

ORDNER = WURZEL / "tests" / "step_referenz_konturen"
SOLL = WURZEL / "tests" / "daten" / "referenz_konturen_soll.json"

GERADE, GEHRUNG, SATTEL, AUSKLINKUNG, BOHRUNG, LANGLOCH, SCHLITZ, RECHTECK, SONDER = (
    "Ende gerade", "Ende Gehrung/schräg", "Ende Sattel/Rohranschluss", "Ende mit Ausklinkung", "Bohrung", "Langloch",
    "Schlitz", "Rechteckausschnitt", "Sonderkontur")
ARTEN = (GERADE, GEHRUNG, SATTEL, AUSKLINKUNG, BOHRUNG, LANGLOCH, SCHLITZ, RECHTECK, SONDER)
ENDEN = (GERADE, GEHRUNG, SATTEL, AUSKLINKUNG)
SCHLITZ_BREITE = 6.0        # mm
SCHLITZ_VERHAELTNIS = 3.0
LAGE_TOL = 1.0              # mm: so nah muss eine gemessene Kontur an der Soll-Lage liegen
SPALTEN = ("soll", "richtig", "laenge", "verwechselt", "fehlt", "zuviel")


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _schlitz(lang, breit):
    a, b = sorted((abs(_f(lang)), abs(_f(breit))))
    return 0 < a <= SCHLITZ_BREITE and b >= SCHLITZ_VERHAELTNIS * a


def art_ist(d, rolle):
    """Merkmalsart einer gemessenen Kontur (Zeile konturen_liste, rolle = konturrolle.rolle(d)); None = wird nicht
    geschnitten (Gravur, Sackbohrung …) und zählt nicht."""
    from rohrlaser import konturrolle as kr
    if not rolle.get("schnitt"):
        return None
    art = d.get("art")
    if art in kr.ENDEN:
        if d.get("gegenrohr") or rolle.get("rolle") == kr.ANSCHLUSS:
            return SATTEL
        form = d.get("form") or "gerade"
        if form == "gerade":
            return GERADE
        return GEHRUNG if form in kr.GERADE_FORMEN else AUSKLINKUNG
    if art == "Bohrung":
        return BOHRUNG
    if art == "Langloch":
        return LANGLOCH
    if art in ("Rechteckausschnitt", "Rechteck"):
        return SCHLITZ if _schlitz(d.get("laenge"), d.get("breite")) else RECHTECK
    return SONDER


def art_soll(s):
    """Merkmalsart einer Sollkontur (tests/daten/referenz_konturen_soll.json)."""
    from rohrlaser import konturrolle as kr
    rolle = s.get("rolle")
    if rolle == kr.ANSCHLUSS:
        return SATTEL
    if rolle in (kr.ANFANG, kr.ENDE):
        if s.get("gehrung") is not None:
            return GEHRUNG
        return AUSKLINKUNG if s.get("stufe", kr.EINDEUTIG) >= kr.PROBLEMATISCH else GERADE
    if s.get("merkmal") == "Schlitz":
        return SCHLITZ
    return {"Bohrung": BOHRUNG, "Langloch": LANGLOCH, "Rechteckausschnitt": RECHTECK}.get(s.get("art"), SONDER)


def _tol(soll, tol):
    return max(tol["laenge_mm"], tol["laenge_rel"] * abs(soll))


def _innen_paaren(soll, ist, laenge, gespiegelt):
    """Innere Sollkonturen den gemessenen zuordnen: nächste Lage (höchstens LAGE_TOL), bei gleicher Lage die mit der
    ähnlichsten Schnittlänge. gespiegelt: die Messung hat Ende A und B getauscht (z' = L − z). Ergebnis:
    [(soll, ist | None)], übrige gemessene."""
    frei = list(ist)
    paare = []
    for s in soll:
        z = s.get("z")
        zs = None if z is None else (laenge - z if gespiegelt else z)
        kand = [d for d in frei if zs is None or abs(_f(d[0].get("z")) - zs) <= LAGE_TOL]
        if not kand:
            paare.append((s, None))
            continue
        # gleiche Art zuerst (zwei Konturen an derselben Stelle, z. B. Langloch unten und Schlitz oben), dann Länge
        best = min(kand, key=lambda d: (d[1] != art_soll(s), abs(_f(d[0].get("schnittlaenge")) - s["schnittlaenge"])))
        frei.remove(best)
        paare.append((s, best))
    return paare, frei


def teil_vergleichen(konturen, wand, laenge, soll, tol, sicher=True):
    """Ein gemessenes Teil gegen seine Sollkonturen. konturen = konturen_liste der Messung. Ergebnis: Liste von
    dict(soll=Art | None, ist=Art | None, ergebnis, stufe, grund, text): ergebnis 'richtig', 'laenge' (Art stimmt,
    Schnittlänge außerhalb der Toleranz), 'verwechselt', 'fehlt' oder 'zuviel'."""
    from rohrlaser import konturrolle as kr
    gemessen = []
    for d in konturen or ():
        if not isinstance(d, dict):
            continue
        r = kr.rolle(d, wand, sicher)
        a = art_ist(d, r)
        if a is not None:
            gemessen.append((d, a, r))
    enden_ist = [g for g in gemessen if g[1] in ENDEN]
    innen_ist = [g for g in gemessen if g[1] not in ENDEN]
    enden_soll = [s for s in soll if art_soll(s) in ENDEN]
    innen_soll = [s for s in soll if art_soll(s) not in ENDEN]

    # Enden: die Zuordnung mit der kleineren Summe der Längenabweichungen (die Messung darf Ende A/B tauschen)
    def kosten(paare):
        return sum(abs(_f(g[0].get("schnittlaenge")) - s["schnittlaenge"]) + (0 if g[1] == art_soll(s) else 1e6)
                   for s, g in paare if g is not None)
    gerade = list(zip(enden_soll, enden_ist + [None] * len(enden_soll)))
    getauscht = list(zip(enden_soll, list(reversed(enden_ist)) + [None] * len(enden_soll)))
    tausch = len(enden_ist) == 2 and len(enden_soll) == 2 and kosten(getauscht) < kosten(gerade)
    paare = getauscht if tausch else gerade
    rest = [g for g in enden_ist if all(g is not p for _, p in paare)]
    # innen: Lage wie konstruiert oder gespiegelt – es gilt, was mehr Konturen zuordnet
    normal = _innen_paaren(innen_soll, innen_ist, laenge, False)
    spiegel = _innen_paaren(innen_soll, innen_ist, laenge, True)

    def treffer(x):
        return sum(1 for _, g in x[0] if g is not None)
    innen, innen_rest = spiegel if (treffer(spiegel), tausch) > (treffer(normal), not tausch) else normal
    out = []
    for s, g in paare + innen:
        a = art_soll(s)
        text = f"{s.get('rolle')} {s['schnittlaenge']:.2f} mm ({s.get('formel') or ''})"
        if g is None:
            out.append(dict(soll=a, ist=None, ergebnis="fehlt", stufe=None, grund="", text=text))
            continue
        d, ai, r = g
        diff = abs(_f(d.get("schnittlaenge")) - s["schnittlaenge"])
        if ai != a:
            erg = "verwechselt"
        else:
            erg = "richtig" if diff <= _tol(s["schnittlaenge"], tol) else "laenge"
        out.append(dict(soll=a, ist=ai, ergebnis=erg, stufe=r["stufe"], grund=r["grund"],
                        text=text + f"; gemessen {ai} {_f(d.get('schnittlaenge')):.2f} mm"))
    for d, ai, r in rest + innen_rest:
        out.append(dict(soll=None, ist=ai, ergebnis="zuviel", stufe=r["stufe"], grund=r["grund"],
                        text=f"gemessen {ai} {_f(d.get('schnittlaenge')):.2f} mm bei z = {_f(d.get('z')):.1f}"))
    return out


def zaehlen(zeilen):
    """{Art: dict(soll, richtig, laenge, verwechselt, fehlt, zuviel, als={Art: n}, trefferquote, genauigkeit)} für
    alle Arten, die vorkommen. Trefferquote = richtig ÷ Soll; Genauigkeit = richtig ÷ (alle als diese Art gemessenen:
    richtig + Länge daneben + andere Art als diese gemessen + zu viel). None, wenn der Nenner 0 ist."""
    t = {a: dict({k: 0 for k in SPALTEN}, als={}, gemeldet=0) for a in ARTEN}
    for z in zeilen:
        s, i, e = z["soll"], z["ist"], z["ergebnis"]
        if s is not None:
            t[s]["soll"] += 1
            t[s][e] += 1
            if e == "verwechselt":
                t[s]["als"][i] = t[s]["als"].get(i, 0) + 1
        else:
            t[i]["zuviel"] += 1
        if i is not None:
            t[i]["gemeldet"] += 1
    out = {}
    for a, w in t.items():
        if not w["soll"] and not w["gemeldet"]:
            continue
        w["trefferquote"] = round(w["richtig"] / w["soll"], 4) if w["soll"] else None
        w["genauigkeit"] = round(w["richtig"] / w["gemeldet"], 4) if w["gemeldet"] else None
        out[a] = w
    return out


def referenz(ordner=ORDNER, soll_datei=SOLL):
    """Referenzteile messen und vergleichen: (zeilen mit 'teil', Zeit in s, Zahl der Teile)."""
    from step_geometrie import analysiere_datei
    soll = json.loads(Path(soll_datei).read_text(encoding="utf-8"))
    zeilen, n, uhr = [], 0, time.perf_counter()
    for name, s in soll["teile"].items():
        if "konturen" not in s:
            continue        # Baugruppe: ihre Rohre sind die Einzelteile
        ts = analysiere_datei(str(Path(ordner) / f"{name}.step"))
        n += 1
        if len(ts) != 1:
            zeilen += [dict(teil=name, soll=art_soll(k), ist=None, ergebnis="fehlt", stufe=None, grund="",
                            text=f"{len(ts)} Körper statt 1") for k in s["konturen"]]
            continue
        t = ts[0]
        for z in teil_vergleichen(t.konturen_liste, t.wandstaerke, t.laenge, s["konturen"], soll["toleranz"]):
            zeilen.append(dict(z, teil=name))
    return zeilen, time.perf_counter() - uhr, n


def pruefsaetze():
    """Erzeugte Prüfsätze Endkonturen und Sonderkonturen (kontur_erkennung): {Gruppe: dict(soll, richtig, falsch=[…])}.
    Braucht die Datenbank (werkzeuge/mit_pg.py)."""
    import kontur_erkennung as ke
    with tempfile.TemporaryDirectory() as tmp:
        soll = ke.pruefsatz(tmp)
        teile, _ = ke.einlesen(sorted(Path(tmp).rglob("*.step")))
    out = {"Endkontur-Art (Prüfsatz)": dict(soll=0, richtig=0, falsch=[]),
           "Sonderkontur-Form (Prüfsatz)": dict(soll=0, richtig=0, falsch=[])}
    for n, ok, text in ke.vergleich(teile, soll):
        g = out["Endkontur-Art (Prüfsatz)" if n.startswith("EK_") else "Sonderkontur-Form (Prüfsatz)"]
        g["soll"] += 1
        g["richtig"] += bool(ok)
        if not ok:
            g["falsch"].append(f"{n}: {text}")
    return out


def _pz(x):
    return "–" if x is None else f"{100 * x:.1f} %".replace(".", ",")


def markdown(tabelle, zeilen, n_teile, zeit, saetze=None):
    t = ["# Erkennungsquote je Merkmalsart", "",
         f"{n_teile} Referenzteile mit Sollwerten aus der Konstruktion, {sum(w['soll'] for w in tabelle.values())} "
         f"Sollkonturen, Messzeit {zeit:.1f} s.", "",
         "| Merkmalsart | Soll | richtig | Länge daneben | verwechselt | fehlt | zu viel | Trefferquote | Genauigkeit |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for a, w in tabelle.items():
        verw = str(w["verwechselt"]) + (" (" + ", ".join(f"{n}× als {x}" for x, n in w["als"].items()) + ")"
                                        if w["als"] else "")
        t.append(f"| {a} | {w['soll']} | {w['richtig']} | {w['laenge']} | {verw} | {w['fehlt']} | {w['zuviel']} | "
                 f"{_pz(w['trefferquote'])} | {_pz(w['genauigkeit'])} |")
    falsch = [z for z in zeilen if z["ergebnis"] != "richtig"]
    if falsch:
        t += ["", "## Abweichungen", ""] + [f"- {z['teil']}: {z['ergebnis']} – {z['text']}" for z in falsch]
    pruefen = [z for z in zeilen if (z["stufe"] or 0) >= 3]
    if pruefen:
        t += ["", "## Konturen mit Schneidbarkeit 3 oder 4 (im Programm „prüfen“)", ""] + \
             [f"- {z['teil']}: {z['ist']} Stufe {z['stufe']} – {z['grund']}" for z in pruefen]
    for name, g in (saetze or {}).items():
        t += ["", f"## {name}", "", f"{g['richtig']} von {g['soll']} richtig."] + [f"- {x}" for x in g["falsch"]]
    return "\n".join(t) + "\n"


def ordner_auswerten(ordner):
    """Eigene STEP-Dateien ohne Soll: Zeilen dict(datei, koerper, art, rolle, stufe, grund, z, schnittlaenge)."""
    from rohrlaser import konturrolle as kr
    from step_geometrie import analysiere_datei
    zeilen = []
    for p in sorted(x for x in Path(ordner).rglob("*") if x.suffix.lower() in (".step", ".stp")):
        try:
            teile = analysiere_datei(str(p))
        except Exception as e:  # noqa: BLE001 – Werkzeug: Datei melden und weiter
            zeilen.append(dict(datei=p.name, koerper=0, art="nicht lesbar", rolle="", stufe=4, grund=str(e), z=0.0,
                               schnittlaenge=0.0))
            continue
        for t in teile:
            for d in t.konturen_liste or ():
                r = kr.rolle(d, t.wandstaerke)
                a = art_ist(d, r)
                if a is not None:
                    zeilen.append(dict(datei=p.name, koerper=t.koerper, art=a, rolle=r["rolle"], stufe=r["stufe"],
                                       grund=r["grund"], z=round(_f(d.get("z")), 2),
                                       schnittlaenge=round(_f(d.get("schnittlaenge")), 2)))
    return zeilen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pruefsatz", action="store_true", help="auch die erzeugten End- und Sonderkonturen (Datenbank)")
    ap.add_argument("--markdown")
    ap.add_argument("--json")
    ap.add_argument("--ordner", help="eigene STEP-Dateien ohne Soll auswerten")
    ap.add_argument("--csv")
    args = ap.parse_args(argv)
    if args.ordner:
        zeilen = ordner_auswerten(args.ordner)
        je = {}
        for z in zeilen:
            w = je.setdefault(z["art"], [0, 0])
            w[0] += 1
            w[1] += z["stufe"] >= 3
        for a, (n, p) in sorted(je.items()):
            print(f"{a:28s} {n:5d} Konturen, davon {p} zu prüfen (Schneidbarkeit 3 oder 4)")
        for z in zeilen:
            if z["stufe"] >= 3:
                print(f"  prüfen: {z['datei']} Körper {z['koerper']}: {z['art']} bei z = {z['z']} – {z['grund']}")
        if args.csv:
            with open(args.csv, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(zeilen[0]) if zeilen else ["datei"], delimiter=";")
                w.writeheader()
                w.writerows(zeilen)
            print("CSV:", args.csv)
        return 0
    # Prüfsätze zuerst: ihre Messung läuft in Hilfsprozessen, die vor der ersten Messung in diesem Prozess starten müssen
    saetze = pruefsaetze() if args.pruefsatz else None
    zeilen, zeit, n = referenz()
    tabelle = zaehlen(zeilen)
    text = markdown(tabelle, zeilen, n, zeit, saetze)
    print(text)
    if args.markdown:
        Path(args.markdown).write_text(text, encoding="utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(dict(tabelle=tabelle, pruefsaetze=saetze), ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    schlecht = any(z["ergebnis"] != "richtig" for z in zeilen) or any(g["falsch"] for g in (saetze or {}).values())
    return 1 if schlecht else 0


if __name__ == "__main__":
    sys.exit(main())
