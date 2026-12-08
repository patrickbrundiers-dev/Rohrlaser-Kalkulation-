import sys; sys.path.insert(0, sys.argv[1])
from rohrlaser import optimierung as O
def g_(teile, **k):
    g = O.Gruppe(profil="RR", werkstoff="S", stange=k.get("stange", 6000), endbeschnitt=10, greiferrest=150, kerf=1, abstand=0)
    g.teile = teile; return g
def T(L, n=1, z=0): return [O.Teil(zeile=z, pos=None, artikel="x", nr=i+1, laenge=L, a_gerade=True, b_gerade=True, a_schnitt=1, b_schnitt=1) for i in range(n)]
for name, teile in [("zu lang 5900", T(5900)), ("genau passend 5838", T(5838)), ("1 mm zu lang 5839", T(5839)), ("Länge 0", T(0, 3)), ("negativ", T(-100, 2)), ("NaN", T(float('nan'))), ("leer", [])]:
    O.merker_leeren()
    try:
        g = g_(teile); e = O.optimiere(g)
        try: O.pruefe([g], [e]); ok = "pruefe ok"
        except AssertionError as x: ok = f"pruefe: {x}"
        print(name, "->", len(e), "Stangen", [round(O.belegt(g, f),2) for f in e], ok)
    except Exception as x:
        print(name, "-> Ausnahme", type(x).__name__, x)
