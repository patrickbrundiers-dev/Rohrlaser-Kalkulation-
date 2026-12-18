"""Trefferquote der Gewindeerkennung (Plan „Gewindeerkennung deutlich verbessern“, Paket G0, Freigabe Patrick 18.12.2026
„Alle Empfehlungen“). Nur Analyse: misst, vergleicht und schreibt einen Bericht, ändert nichts und schickt nichts nach
außen.

Zwei Quellen, beide nur lesend:
- --rechenprobe DATEI (mehrfach): Rechenprobe eines Angebots (Supportpaket, rechenprobe.json). Die im Fenster
  „Bohrungen prüfen“ bestätigten und abgelehnten Zeilen sind die Wahrheit; dazu je Position die Widersprüche
  (gewinde.widersprueche) zwischen Gewinde geprüft und Bohrungen.
- --ordner ORDNER: STEP-Dateien (Unterordner eingeschlossen), gemessen wie im Programm (step_messen.zeilen). Kunden-
  STEPs liegen nie im Repository: der Ordner muss außerhalb liegen (Prüf-STEPs aus tests/ erlaubt --pruefsteps).

Je Bohrungs-Ø: Anzahl, Vorschlag bis 0.9.785 (vor G1) (Kern-Ø D1 ± 0,05 mm), Vorschlag jetzt (D1 ± TOL_D1, Doppelsinn mit
Durchgangsloch nach ISO 273) und alle Deutungen (bohrbild.deutungen). Zusammenfassung: Vorschläge alt/neu, davon
doppeldeutig, geändert; mit Rechenprobe zusätzlich richtig/falsch gegen die bestätigten Zeilen.

Aufruf (aus dem Repository bzw. Programmordner):
  python werkzeuge/gewinde_quote.py --rechenprobe X/rechenprobe.json [--markdown bericht.md] [--json ergebnis.json]
  python werkzeuge/gewinde_quote.py --ordner D:/Pruefsammlung [--markdown bericht.md]
  python werkzeuge/gewinde_quote.py --pruefsteps        (alle STEP-Dateien unter tests/)
"""
import argparse
import collections
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
BAUM = HIER.parent
sys.path[:0] = [str(BAUM / "programm"), str(BAUM / "programm" / "step_messung")]

from rohrlaser import bohrbild, gewinde  # noqa: E402


def vorschlag_alt(d, tab):
    """Gewinde-Vorschlag wie bis 0.9.785: Kernloch und Kern-Ø D1 beide ± TOL_KERNLOCH."""
    return bohrbild._gewinde(d, tab, d1_tol=bohrbild.TOL_KERNLOCH)


def vorschlag_neu(d, tab):
    """(Gewinde, doppeldeutig) wie jetzt beim STEP-Import (bohrbild.aus_messung)."""
    g = bohrbild.gewinde_neu(d, tab)
    return g, bool(g and bohrbild.doppelsinn(d, g))


def bohrung(d, n, tab, quelle, wahr=None):
    alt = vorschlag_alt(d, tab)
    neu, doppelt = vorschlag_neu(d, tab)
    return dict(d=round(d, 2), anzahl=n, quelle=quelle, alt=alt, neu=neu, doppelt=doppelt, wahr=wahr,
                deutungen=[f"{x['art']} {x['gewinde']}" for x in bohrbild.deutungen(d, tab)])


def aus_rechenprobe(pfad, tab):
    """Bohrungen und Widersprüche einer Rechenprobe; wahr = Gewinde der bestätigten Zeile, '' = abgelehnt, None = offen
    bzw. ohne Zeile (Bohrung ohne Gewinde-Vorschlag gilt als „kein Gewinde“, wenn das Bohrbild geprüft ist)."""
    d = json.loads(Path(pfad).read_text(encoding="utf-8"))
    out, wid = [], []
    for p in d.get("positionen") or ():
        bild = bohrbild.lesen(p.get("bohrbild")) if p.get("bohrbild") else []
        zeilen = {round(float(z.get("d") or 0), 2): z for z in bild if z.get("art") == "Bohrung"}
        geprueft = bool(bild) and not bohrbild.offen(bild)
        name = f"{Path(pfad).parent.name} Pos. {p.get('pos')}"
        for dm, n in gewinde._gemessen(p.get("bohrungen")):
            z = zeilen.get(round(dm, 2))
            if z is None:
                wahr = "" if geprueft else None
            else:
                wahr = z.get("gewinde") if z.get("status") == bohrbild.BESTAETIGT else \
                    "" if z.get("status") == bohrbild.ABGELEHNT else None
            out.append(bohrung(dm, n, tab, name, wahr))
        for t in gewinde.widersprueche(p):
            wid.append(f"{name}: {t}")
    return out, wid


def aus_ordner(ordner, tab):
    import step_messen
    dateien = sorted({p for p in Path(ordner).rglob("*") if p.suffix.lower() in (".stp", ".step")})
    out, fehler = [], []
    for i, f in enumerate(dateien, 1):
        print(f"[{i}/{len(dateien)}] {f.name}", file=sys.stderr)
        try:
            zeilen = step_messen.zeilen(f)
        except Exception as e:  # noqa: BLE001 – eine kaputte Datei bricht den Lauf nicht ab
            fehler.append(f"{f.name}: {e}")
            continue
        for z in zeilen:
            m = dict(zip(step_messen.SPALTEN, z))
            for (dm,), n in bohrbild._paare(m.get("bohrungen")):
                out.append(bohrung(dm, n, tab, f"{f.name} K{m.get('koerper')}"))
    return out, fehler


def zusammenfassen(bohrungen):
    s = collections.Counter()
    for b in bohrungen:
        n = b["anzahl"]
        s["Bohrungen"] += n
        s["Vorschlag alt"] += n * bool(b["alt"])
        s["Vorschlag neu"] += n * bool(b["neu"])
        s["davon doppeldeutig (nicht mit „Alle bestätigen“)"] += n * bool(b["doppelt"])
        s["Vorschlag geändert"] += n * (b["alt"] != b["neu"])
        if b["wahr"] is not None:
            s["mit Wahrheit (bestätigt/abgelehnt)"] += n
            s["alt richtig"] += n * ((b["alt"] or "") == b["wahr"])
            s["neu richtig"] += n * ((b["neu"] or "") == b["wahr"] and not b["doppelt"])
            s["neu doppeldeutig, Wahl bei Patrick"] += n * b["doppelt"]
    return s


def je_durchmesser(bohrungen):
    zeilen = collections.OrderedDict()
    for b in sorted(bohrungen, key=lambda x: x["d"]):
        k = b["d"]
        e = zeilen.setdefault(k, dict(d=k, anzahl=0, alt=b["alt"], neu=b["neu"], doppelt=b["doppelt"],
                                      deutungen=b["deutungen"], wahr=collections.Counter()))
        e["anzahl"] += b["anzahl"]
        if b["wahr"] is not None:
            e["wahr"][b["wahr"] or "kein Gewinde"] += b["anzahl"]
    return list(zeilen.values())


def markdown(bohrungen, widersprueche, fehler):
    s = zusammenfassen(bohrungen)
    t = ["# Trefferquote Gewindeerkennung (G0)", "", "| Kennzahl | Bohrungen |", "| --- | --- |"]
    t += [f"| {k} | {v} |" for k, v in s.items()]
    t += ["", "## Je Durchmesser", "",
          "| Ø | Anzahl | Vorschlag alt | Vorschlag neu | bestätigt als | Deutungen |", "| --- | --- | --- | --- | --- | --- |"]
    for e in je_durchmesser(bohrungen):
        neu = (e["neu"] or "–") + (" (doppeldeutig)" if e["doppelt"] else "")
        wahr = ", ".join(f"{k} {v}×" for k, v in e["wahr"].items()) or "–"
        t.append(f"| {bohrbild.dez(e['d'])} | {e['anzahl']} | {e['alt'] or '–'} | {neu} | {wahr} | "
                 f"{', '.join(e['deutungen']) or '–'} |")
    if widersprueche:
        t += ["", "## Widersprüche Gewinde ↔ Bohrung", ""] + [f"- {w}" for w in widersprueche]
    if fehler:
        t += ["", "## Nicht gemessen", ""] + [f"- {f}" for f in fehler]
    return "\n".join(t) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rechenprobe", action="append", default=[])
    ap.add_argument("--ordner")
    ap.add_argument("--pruefsteps", action="store_true")
    ap.add_argument("--markdown")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    tab = list(bohrbild.step_kernloch())
    bohrungen, wid, fehler = [], [], []
    for r in a.rechenprobe:
        b, w = aus_rechenprobe(r, tab)
        bohrungen += b
        wid += w
    ordner = BAUM / "tests" if a.pruefsteps else a.ordner
    if ordner:
        p = Path(ordner).resolve()
        if not a.pruefsteps and (p == BAUM or BAUM in p.parents):
            sys.exit(f"Abgelehnt: {p} liegt im Repository (Kunden-STEPs nie einchecken); Prüf-STEPs mit --pruefsteps.")
        b, f = aus_ordner(p, tab)
        bohrungen += b
        fehler += f
    if not bohrungen and not wid:
        ap.error("nichts zu prüfen: --rechenprobe, --ordner oder --pruefsteps angeben")
    text = markdown(bohrungen, wid, fehler)
    if a.markdown:
        Path(a.markdown).write_text(text, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(dict(bohrungen=bohrungen, widersprueche=wid, fehler=fehler),
                                           ensure_ascii=False, indent=1), encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
