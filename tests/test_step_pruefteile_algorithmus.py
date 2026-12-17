"""Prüfteile Algorithmus 2.0 Paket 1 (tests/step_algorithmus, Generator tests/erzeuge_pruefteile_algorithmus.py).

P1 Vieleckrohr 6-/8-kant (AA-08, seit 3.0 Q2 eigene Profilform „Vieleckrohr“, Profil-ID 'PG6 40x2'),
   Schneidweg je Ende = n × Seite genau, Bohrungen wie STEP.
P2 Kegelrohr (AA-09): nie als Rohr mit Maßen gemessen, gemeldet.
P3 Große Koordinaten: dasselbe Rohr 10 / 100 / 1000 km vom Ursprung misst genau wie im Ursprung.
P4 Spiegelung: gespiegeltes Teil hat denselben Schneidweg und dieselbe Länge, die Konturen liegen gespiegelt am Umfang
   (u → Umfang − u).

Aufruf: python tests/test_step_pruefteile_algorithmus.py
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
MESSEN = HIER.parent / "programm" / "step_messung" / "step_messen.py"
ORDNER = HIER / "step_algorithmus"
fehler = []


def pruef(bed, text):
    if not bed:
        fehler.append(text)
        print("FEHLER", text)


def messen():
    with tempfile.TemporaryDirectory() as tmp:
        erg = Path(tmp) / "m.json"
        r = subprocess.run([sys.executable, str(MESSEN), "--abwicklungskern", "an", "--enden", "geometrie", "--ausgabe",
                            str(erg.with_suffix(".txt")), "--json", str(erg), *map(str, sorted(ORDNER.glob("*.step")))],
                           capture_output=True, text=True, timeout=3000)
        assert r.returncode in (0, 1), r.stderr[-2000:]
        return {Path(f["datei"]).stem: f for f in json.loads(erg.read_text(encoding="utf-8"))["dateien"]}


def k1(m, name):
    return (m[name].get("koerper") or [{}])[0]


def main():
    m = messen()
    pruef(len(m) == 9, f"{len(m)} statt 9 Dateien gemessen")
    for name, n, sw in (("V6_Vieleckrohr6_SW40x2_L1000", 6, 40), ("V8_Vieleckrohr8_SW60x3_L1000", 8, 60)):
        k = k1(m, name)
        seite = sw * math.tan(math.pi / n)
        # Algorithmus 3.0 Q2 (E-4): eigene Profilform Vieleckrohr mit Profil-ID 'PG6 40x2' (vorher Sonderprofil
        # mit Hinweis „Vieleckrohr erkannt“)
        pruef(k.get("profiltyp") == "Vieleckrohr", f"{name}: Profil {k.get('profiltyp')}")
        pruef(k.get("profil_id_vorschlag") == f"PG{n} {sw}x{2 if n == 6 else 3}",
              f"{name}: Profil-ID {k.get('profil_id_vorschlag')}")
        sw_ = k.get("schneidweg") or {}
        for e in ("ende_a", "ende_b"):
            pruef(abs((sw_.get(e) or 0) - n * seite) < 0.02, f"{name} {e}: {sw_.get(e)} statt {n * seite:.2f}")
        if n == 8:      # Bohrung durch eine ebene Seite: 2 × π × 10 (6-kant: über eine Kante, länger)
            pruef(abs((sw_.get("innen") or 0) - 2 * math.pi * 10) < 0.05, f"{name}: Innenkonturen {sw_.get('innen')}")
        else:
            pruef((sw_.get("innen") or 0) > 2 * math.pi * 10, f"{name}: Innenkonturen {sw_.get('innen')}")
    print("OK     P1 Vieleckrohr 6-/8-kant als Profilform Vieleckrohr, Schneidweg n × Seite genau, Bohrungen wie STEP")
    k = k1(m, "K1_Kegelrohr_D60-40x2_L500")
    pruef(k.get("pruefstatus") == "nicht messbar" and not k.get("laenge"), f"Kegelrohr gemessen: {k.get('pruefstatus')}")
    pruef(any("keine Maße übernommen" in w for w in k.get("warnungen") or ()), "Kegelrohr ohne Meldung")
    print("OK     P2 Kegelrohr nicht als Rohr gemessen, gemeldet")
    w0 = k1(m, "W0_RR42-4x2_L1000_Ursprung")
    felder = lambda k: (k.get("profil_id_vorschlag"), k.get("laenge"), k.get("schneidweg"),  # noqa: E731
                        [(c.get("art"), c.get("durchmesser"), c.get("u"), c.get("z")) for c in k.get("konturen") or ()])
    for km in (10, 100, 1000):
        name = next(n for n in m if n.endswith(f"_{km}km"))
        pruef(felder(k1(m, name)) == felder(w0), f"{name} misst anders als im Ursprung: {felder(k1(m, name))}")
    print("OK     P3 Rohr 10 / 100 / 1000 km vom Ursprung misst genau wie im Ursprung")
    s1, s2 = k1(m, "S1_QR40x3_Gehrung30_Bohrung"), k1(m, "S2_QR40x3_Gehrung30_Bohrung_gespiegelt")
    pruef(s1.get("schneidweg") == s2.get("schneidweg") and s1.get("laenge") == s2.get("laenge"),
          f"Spiegelung: {s1.get('schneidweg')} / {s2.get('schneidweg')}")
    u = s1.get("kontur_umfang") or 0
    lage1 = sorted((round(c["u"], 1), c["z"]) for c in s1.get("konturen") or ())
    lage2 = sorted((round(u - c["u"], 1), c["z"]) for c in s2.get("konturen") or ())
    pruef(lage1 and all(abs(a[0] - b[0]) <= 0.1 and a[1] == b[1] for a, b in zip(lage1, lage2)),
          f"Spiegelung: Konturen {lage1} / gespiegelt {lage2}")
    print("OK     P4 Spiegelung: Schneidweg und Länge gleich, Konturen gespiegelt am Umfang")
    if fehler:
        print(f"{len(fehler)} Fehler")
        sys.exit(1)
    print("Alle Prüfungen bestanden.")


if __name__ == "__main__":
    main()
