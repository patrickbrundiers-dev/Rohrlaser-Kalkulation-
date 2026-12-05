"""Kennzahlen der Anfrageerkennung je Feld (A-2026-006 P4, Patrick 03.12.2026 „Plan freigegeben alle Empfehlungen“).

Läuft lokal über Referenzfälle (Standard: tests/daten/a2026006_faelle.json, erfundene Fälle; Patricks anonymisierte
Fälle nach F6 kommen dazu oder als eigene Datei) und zählt je Feld getrennt:
  richtig      Wert wie Soll (sicher oder gelb)
  falsch_sicher  ein falscher Wert ohne Hinweis – die wichtigste Zahl, Ziel 0
  gelb_falsch  falscher Wert, aber als „bitte prüfen“ markiert
  fehlt        Soll nennt einen Wert, das Programm keinen
  zu_viel      Vorschlag, den Soll nicht nennt (Zusatzarbeiten, unbekannte Anforderungen)
Kein Netz, kein Sprachmodell, nichts wird gespeichert; Ausgabe nur Zahlen (mit --einzeln die Fall-IDs).

Aufruf: python werkzeuge/anfrage_kennzahlen.py [DATEI.json] [--einzeln]
Ende mit Code 1, wenn falsch_sicher > 0.
"""
import argparse
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
STANDARD = HIER.parent / "tests" / "daten" / "a2026006_faelle.json"
FELDER = ("menge", "werkstoff", "zusatz", "unbekannt")
ARTEN = ("richtig", "falsch_sicher", "gelb_falsch", "fehlt", "zu_viel")


def auswerten(faelle):
    """{Feld: {Art: Anzahl}}, [(Fall-ID, Feld, Art, Ist, Soll)] der Abweichungen."""
    from rohrlaser import anforderungen, formular, mail
    from rohrlaser.stammdaten import beispieldaten
    b = beispieldaten()
    ws = b["werkstoffe"]
    katalog = [dict(z, aktiv="ja") for z in b["zusatzarbeiten"]]
    zahlen = {f: dict.fromkeys(ARTEN, 0) for f in FELDER}
    abweichung = []

    def zaehle(fid, feld, art, ist=None, soll=None):
        zahlen[feld][art] += 1
        if art != "richtig":
            abweichung.append((fid, feld, art, ist, soll))

    for f in faelle:
        text, fid = f["text"], f["id"]
        if "menge" in f:
            ist = formular.stueckzahlen(text, f.get("teile") or [])
            for teil, soll in f["menge"].items():
                wert, sicher = ist.get(teil, (None, False))
                if soll is None:
                    zaehle(fid, "menge", "falsch_sicher" if wert is not None and sicher else "richtig", wert, soll)
                elif wert == soll:
                    zaehle(fid, "menge", "richtig")
                elif wert is None:
                    zaehle(fid, "menge", "fehlt", wert, soll)
                else:
                    zaehle(fid, "menge", "falsch_sicher" if sicher else "gelb_falsch", wert, soll)
        if "werkstoff" in f:
            wid = mail.werkstoff(text, ws)[0]
            soll = f["werkstoff"]
            if wid == soll:
                zaehle(fid, "werkstoff", "richtig")
            elif wid is None:
                zaehle(fid, "werkstoff", "fehlt", wid, soll)
            else:
                zaehle(fid, "werkstoff", "falsch_sicher", wid, soll)
        lesen = anforderungen.lesen(text, katalog)
        for feld, ist in (("zusatz", {x["name"] for x in anforderungen.vorschlaege(text, katalog)}),
                          ("unbekannt", {x["name"] for x in lesen if x["unbekannt"] and x["art"] in (
                              anforderungen.FORDERUNG, anforderungen.OPTIONAL)})):
            if feld not in f:
                continue
            soll = set(f[feld])
            for n in sorted(ist & soll):
                zaehle(fid, feld, "richtig")
            for n in sorted(soll - ist):
                zaehle(fid, feld, "fehlt", None, n)
            for n in sorted(ist - soll):        # Vorschläge sind gelb: zu viel, nicht falsch-sicher
                zaehle(fid, feld, "zu_viel", n, None)
    return zahlen, abweichung


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("datei", nargs="?", default=str(STANDARD))
    ap.add_argument("--einzeln", action="store_true", help="Abweichungen je Fall zeigen")
    a = ap.parse_args(argv)
    faelle = json.loads(Path(a.datei).read_text(encoding="utf-8"))["faelle"]
    zahlen, abweichung = auswerten(faelle)
    print(f"{len(faelle)} Fälle")
    print(f"{'Feld':<10}" + "".join(f"{x:>15}" for x in ARTEN))
    for feld in FELDER:
        print(f"{feld:<10}" + "".join(f"{zahlen[feld][x]:>15}" for x in ARTEN))
    if a.einzeln:
        for fid, feld, art, ist, soll in abweichung:
            print(f"  {fid} {feld}: {art} (ist {ist!r}, soll {soll!r})")
    return 1 if any(zahlen[f]["falsch_sicher"] for f in FELDER) else 0


if __name__ == "__main__":
    sys.exit(main())
