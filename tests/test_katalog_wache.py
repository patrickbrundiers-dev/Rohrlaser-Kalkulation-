"""Katalog-Wache vor dem Sammel-Update (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Phase 3, Paket
J7; Patrick 16.12.2026, K4: ein Sammel-Update nur mit grünem Katalogbericht).

Läuft in der Liste LANGSAM (tests/alle.py --langsam, beim Sammel-Release) und hält das Release an, wenn
- W1 der Geometrie-Katalog eine unerwartete Abweichung meldet (werkzeuge/geometrie_katalog.py --editor, Ergebnis 1),
- W2 ein Eintrag schlechter steht als im festen Stand tests/daten/katalog_wache_basis.json (Status, Erkennung E,
  Abdeckung L, Schnittlänge S), die Gegenprobe Ed eines Eintrags, die ok war, nicht mehr ok ist oder eine bekannte
  Abweichung um mehr als 0,02 mm wächst,
- W3 die Rundreise Editor → STEP → Messung einen Befund hat (werkzeuge/rundreise.py, alle Teile).

Steht ein Eintrag besser als der feste Stand, meldet die Wache das als Hinweis: dann den Stand neu schreiben mit
  python tests/test_katalog_wache.py --basis
(nur nach Prüfung, dass die Verbesserung gewollt ist). Braucht PostgreSQL und OpenCascade.
"""
import json
import re
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
BASIS = HIER / "daten" / "katalog_wache_basis.json"
RANG = {"Lücke": 0, "Grenze, wird gemeldet": 1, "teilweise": 2, "erkannt und dargestellt": 3}
ED_ZUWACHS = 0.02

import geometrie_katalog as gk  # noqa: E402


def _ed(x):
    """'ok (0.03 mm)' -> (True, 0.03), 'nein 3.00 mm' -> (False, 3.0), sonst None."""
    if not x or not isinstance(x, str):
        return None
    m = re.search(r"(\d+(?:\.\d+)?) mm", x)
    return (x.startswith("ok"), float(m.group(1)) if m else 0.0) if x.startswith(("ok", "nein")) else None


def _gut(x):
    return isinstance(x, str) and x.startswith("ok")


def vergleichen(basis, jetzt):
    """-> (Fehler, Hinweise) je Eintrag gegen den festen Stand."""
    fehler, hinweise = [], []
    for nr, b in sorted(basis.items()):
        j = jetzt.get(nr)
        if j is None:
            fehler.append(f"{nr}: fehlt im Katalog")
            continue
        rb, rj = RANG.get(b["status"], 0), RANG.get(j["status"], 0)
        if rj < rb:
            fehler.append(f"{nr}: Status {j['status']} statt {b['status']}")
        elif rj > rb:
            hinweise.append(f"{nr}: Status jetzt {j['status']} (Stand {b['status']})")
        for sp in ("E", "L", "S"):
            if _gut(b.get(sp)) and not _gut(j.get(sp)):
                fehler.append(f"{nr}: {sp} {j.get(sp)} statt {b.get(sp)}")
        eb, ej = _ed(b.get("Ed")), _ed(j.get("Ed"))
        if eb and eb[0] and (not ej or not ej[0]):
            fehler.append(f"{nr}: Gegenprobe Ed {j.get('Ed')} statt {b.get('Ed')}")
        elif eb and not eb[0] and ej and ej[1] > eb[1] + ED_ZUWACHS:
            fehler.append(f"{nr}: Gegenprobe Ed {j.get('Ed')} (Stand {b.get('Ed')})")
        elif eb and not eb[0] and ej and ej[0]:
            hinweise.append(f"{nr}: Gegenprobe Ed jetzt {j.get('Ed')} (Stand {b.get('Ed')})")
    return fehler, hinweise


def katalog():
    with tempfile.TemporaryDirectory() as tmp:
        pfad = Path(tmp) / "katalog.json"
        code = gk.main(["--editor", "--json", str(pfad)])
        erg = json.loads(pfad.read_text(encoding="utf-8"))["ergebnisse"]
    return code, {e["id"]: dict(status=e["status"], E=e["E"], L=e["L"], S=e["S"], Ed=e.get("Ed")) for e in erg}


def _selbsttest():
    b = {"X1": dict(status="erkannt und dargestellt", E="ok", L="ok", S="ok", Ed="ok (0.03 mm)"),
         "X2": dict(status="teilweise", E="ok", L="ok", S="ok", Ed="nein 0.12 mm")}
    f, _ = vergleichen(b, b)
    assert not f, f
    f, _ = vergleichen(b, {"X1": dict(b["X1"], status="teilweise"), "X2": dict(b["X2"], Ed="nein 0.20 mm")})
    assert len(f) == 2, f
    f, h = vergleichen(b, {"X1": dict(b["X1"], Ed="nein 0.11 mm"), "X2": dict(b["X2"], Ed="ok (0.05 mm)")})
    assert len(f) == 1 and len(h) == 1, (f, h)
    print("OK     W0 Vergleichsregeln (schlechter = Fehler, besser = Hinweis)")


def main(argv):
    _selbsttest()
    code, jetzt = katalog()
    if "--basis" in argv:
        BASIS.write_text(json.dumps(dict(stand="neu geschrieben mit --basis", eintraege=jetzt), ensure_ascii=False,
                                    indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"Stand geschrieben: {BASIS}")
        return 0
    fehler = []
    if code:
        fehler.append("W1 Geometrie-Katalog meldet unerwartete Abweichungen (siehe Ausgabe oben)")
    else:
        print("OK     W1 Geometrie-Katalog ohne unerwartete Abweichung")
    basis = json.loads(BASIS.read_text(encoding="utf-8"))["eintraege"]
    f, h = vergleichen(basis, jetzt)
    for t in h:
        print(f"HINWEIS {t} – Stand mit --basis neu schreiben, wenn gewollt")
    if f:
        fehler += [f"W2 {t}" for t in f]
    else:
        print(f"OK     W2 {len(basis)} Einträge mindestens wie der feste Stand")
    import rundreise
    if rundreise.main([]):
        fehler.append("W3 Rundreise Editor → STEP → Messung mit Befund (Tabelle oben)")
    else:
        print("OK     W3 Rundreise ohne Befund")
    for t in fehler:
        print(f"FEHLER {t}")
    if fehler:
        print("\nKatalog-Wache rot: kein Sammel-Update (Patrick 16.12.2026, K4).")
        return 1
    print("\nKatalog-Wache grün.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
