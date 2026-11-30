"""Erkennungsquote je Merkmalsart (werkzeuge/merkmal_quote.py; goCAD-Abgleich 30.11.2026, Paket 2, Freigabe Patrick
30.11.2026).

- Q1 Referenzteile: jede Sollkontur wird mit der richtigen Merkmalsart und Schnittlänge gemessen – Trefferquote und
  Genauigkeit je Art 100 %, nichts fehlt, nichts zu viel. Die Anzahl je Art ist festgehalten (STAND), damit eine
  Änderung am Prüfsatz auffällt.
- Q2 Prüfteil mit vielen Merkmalen (R11: Quadratrohr 100 × 100 × 3, 13 Schlitze, 2 Ausschnitte, 1 Langloch,
  2 Bohrungen, 2 Enden): alle 20 Konturen eindeutig (Schneidbarkeit 1)
- Q3 die Zählung selbst: verwechselt, fehlt, zu viel und Länge daneben werden als solche gezählt (erfundene Messung)
- Q4 Bericht als Text mit Tabelle

Aufruf: python tests/test_merkmal_quote.py
"""
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"),
                str(HIER.parent / "werkzeuge")]

import merkmal_quote as mq  # noqa: E402
from rohrlaser import konturrolle as kr  # noqa: E402

STAND = {mq.GERADE: 15, mq.GEHRUNG: 2, mq.SATTEL: 2, mq.AUSKLINKUNG: 1, mq.BOHRUNG: 6, mq.LANGLOCH: 2,
         mq.SCHLITZ: 13, mq.RECHTECK: 4}


def ok(text):
    print("OK:", text)


# Q1 Referenzteile
zeilen, zeit, n = mq.referenz()
tabelle = mq.zaehlen(zeilen)
falsch = [f"{z['teil']}: {z['ergebnis']} – {z['text']}" for z in zeilen if z["ergebnis"] != "richtig"]
assert not falsch, "\n".join(falsch)
assert n == 10, n
assert {a: w["soll"] for a, w in tabelle.items()} == STAND, {a: w["soll"] for a, w in tabelle.items()}
for a, w in tabelle.items():
    assert w["trefferquote"] == 1.0 and w["genauigkeit"] == 1.0, (a, w)
    assert (w["laenge"], w["verwechselt"], w["fehlt"], w["zuviel"]) == (0, 0, 0, 0), (a, w)
ok(f"Q1 {sum(STAND.values())} Sollkonturen in {n} Teilen, je Merkmalsart 100 % ({zeit:.1f} s)")

# Q2 Prüfteil mit vielen Merkmalen
r11 = [z for z in zeilen if z["teil"] == "R11_QR100x3_viele_Merkmale"]
assert len(r11) == 20 and all(z["stufe"] == 1 for z in r11), [(z["ist"], z["stufe"], z["grund"]) for z in r11]
je = {}
for z in r11:
    je[z["ist"]] = je.get(z["ist"], 0) + 1
assert je == {mq.GERADE: 2, mq.SCHLITZ: 13, mq.RECHTECK: 2, mq.LANGLOCH: 1, mq.BOHRUNG: 2}, je
ok("Q2 R11: 13 Schlitze, 2 Ausschnitte, 1 Langloch, 2 Bohrungen, 2 Enden, alle eindeutig")

# Q3 Zählung
TOL = dict(laenge_mm=0.5, laenge_rel=0.01)
soll = [dict(rolle=kr.ANFANG, art="Ende A", schnittlaenge=200.0),
        dict(rolle=kr.ENDE, art="Ende B", schnittlaenge=200.0),
        dict(rolle=kr.INNEN, art="Bohrung", z=50.0, schnittlaenge=31.42),
        dict(rolle=kr.INNEN, art="Langloch", z=100.0, schnittlaenge=70.0),
        dict(rolle=kr.INNEN, art="Rechteckausschnitt", z=150.0, schnittlaenge=120.0),
        dict(rolle=kr.INNEN, art="Bohrung", z=200.0, schnittlaenge=31.42)]
ist = [dict(art="Ende A", form="gerade", z=0.0, schnittlaenge=200.0),
       dict(art="Ende B", form="gerade", z=300.0, schnittlaenge=200.0),
       dict(art="Bohrung", z=50.0, schnittlaenge=40.0, durchmesser=12.7),             # Länge daneben
       dict(art="Rechteckausschnitt", z=100.0, schnittlaenge=70.0, laenge=25.0, breite=10.0),   # verwechselt
       dict(art="Rechteckausschnitt", z=150.0, schnittlaenge=120.0, laenge=40.0, breite=20.0),  # richtig
       dict(art="Bohrung", z=260.0, schnittlaenge=31.42, durchmesser=10.0)]           # zu viel; Bohrung z=200 fehlt
t = mq.zaehlen(mq.teil_vergleichen(ist, 3.0, 300.0, soll, TOL))
assert (t[mq.GERADE]["soll"], t[mq.GERADE]["richtig"]) == (2, 2), t[mq.GERADE]
b = t[mq.BOHRUNG]
assert (b["soll"], b["richtig"], b["laenge"], b["fehlt"], b["zuviel"]) == (2, 0, 1, 1, 1), b
assert b["trefferquote"] == 0.0 and b["genauigkeit"] == 0.0, b
la = t[mq.LANGLOCH]
assert (la["verwechselt"], la["als"]) == (1, {mq.RECHTECK: 1}) and la["trefferquote"] == 0.0, la
r = t[mq.RECHTECK]
assert (r["soll"], r["richtig"], r["gemeldet"]) == (1, 1, 2) and r["genauigkeit"] == 0.5, r
# Ende A und B von der Messung getauscht, innere Konturen gespiegelt: trotzdem richtig zugeordnet
soll2 = [dict(rolle=kr.ANFANG, art="Ende A", schnittlaenge=200.0),
         dict(rolle=kr.ENDE, art="Ende B", schnittlaenge=260.0, gehrung=45.0),
         dict(rolle=kr.INNEN, art="Bohrung", z=50.0, schnittlaenge=31.42)]
ist2 = [dict(art="Ende A", form="Gehrung", z=0.0, schnittlaenge=260.0),
        dict(art="Ende B", form="gerade", z=300.0, schnittlaenge=200.0),
        dict(art="Bohrung", z=250.0, schnittlaenge=31.42, durchmesser=10.0)]
assert all(z["ergebnis"] == "richtig" for z in mq.teil_vergleichen(ist2, 3.0, 300.0, soll2, TOL))
# Schlitz = schmaler Rechteckausschnitt
assert mq._schlitz(20, 4) and mq._schlitz(4, 20) and not mq._schlitz(40, 25) and not mq._schlitz(10, 4)
ok("Q3 verwechselt, fehlt, zu viel und Länge daneben werden gezählt; getauschte Enden werden zugeordnet")

# Q4 Bericht
text = mq.markdown(tabelle, zeilen, n, zeit)
assert "| Schlitz | 13 | 13 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |" in text, text
assert "## Abweichungen" not in text
assert "1× als Rechteckausschnitt" in mq.markdown(t, [], 1, 0.0)
ok("Q4 Bericht mit Tabelle je Merkmalsart")

print("alle Prüfungen bestanden")
