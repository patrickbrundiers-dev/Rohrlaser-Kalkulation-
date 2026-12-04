"""Abgleich mit dem Normteilkatalog (A-2026-007 P2b, Befund B06; Patrick 03.12.2026, Freigabe E1-E7).

- A1 Messmerkmale: Mutter (s, m, d_innen), Schraube/Drehteil (d, l_gesamt, s), Näherung erkannt.
- A2 Stufen: 1 exakt (Name + Größe), 2 geometrisch (genau eine Größe in Toleranz), 3 kombiniert (Name nennt die
  Familie), 4 mehrdeutig (zwei Größen in Toleranz bzw. Name widerspricht den Maßen), 5 nur Form, 6 kein Treffer;
  Näherung nie 1–3; Variante „Maße fehlen“ nie geometrischer Treffer; Alias wie Name.
- A3 anwenden: Stufe 1–3 macht ein Normteil sicher mit Norm und Größe aus dem Katalog; Stufe 4/5 nur Hinweis.
- A4 B06: Sechskant-Form ohne Name und ohne Katalog ist nur „wahrscheinlich“ (bleibt Normteil), mit passendem
  Katalogeintrag sicher; ohne Katalog kein Abgleich.
- A5 importprofil.anwenden mit Katalog, Klassifizierungsfenster zeigt den Abgleich.
Alle Maße sind erfundene Testwerte (TEST-…), keine Normwerte.

Aufruf: python tests/test_normteil_abgleich.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import importprofil, normteil_abgleich as na, normteil_katalog as nk, step, zukaufteile  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.klassifizierung_dialog import KlassifizierungDialog  # noqa: E402


def ok(text):
    print("OK    ", text)


def mutter(sw, h, bohrung, name="Body7"):
    d = dict(art="Drehteil", durchmesser=round(2 * sw / 3 ** 0.5, 2), laenge=h, normteil="Mutter",
             text=f"Normteil: Mutter SW {sw:g} (Bohrung Ø{bohrung:g})", merkmale=[], nur_abmessung=False)
    return dict(datei="T", koerper="1", bauteil=name, bauteiltyp="Drehteil", profilform="Drehteil",
                drehfraes=json.dumps(d))


def schraube(dm, lang, sw, name="Body3"):
    d = dict(art="Drehteil", durchmesser=dm, laenge=lang, normteil="Schraube/Mutter mit Sechskant",
             text=f"Normteil: Schraube/Mutter mit Sechskant Ø{dm:g} (SW {sw:g})", merkmale=[], nur_abmessung=False)
    return dict(datei="T", koerper="2", bauteil=name, bauteiltyp="Drehteil", profilform="Drehteil",
                drehfraes=json.dumps(d))


# ------------------------------------------------------------------ A1
mm = na.messmerkmale(mutter(17, 13, 9.8))
assert mm["werte"] == dict(s=17.0, m=13.0, d_innen=9.8) and mm["form"] == "Mutter" and not mm["naeherung"], mm
mm = na.messmerkmale(schraube(7.9, 25.3, 13))
assert mm["werte"] == dict(d=7.9, l_gesamt=25.3, s=13.0), mm
f = dict(bauteiltyp="Frästeil", profilform="Frästeil",
         drehfraes=json.dumps(dict(art="Frästeil", merkmale=["nicht erkannt, Maße aus dem Hüllquader"])))
assert na.messmerkmale(f)["naeherung"] and na.messmerkmale(dict(profilform="Vierkantrohr"))["werte"] == {}
ok("A1 Messmerkmale: Mutter s/m/d_innen, Schraube d/l_gesamt/s, Näherung")

# ------------------------------------------------------------------ Katalog
db = Datenbank(Path(tempfile.mkdtemp()) / "k.db")
assert na.katalog_laden(db) is None, "leerer Katalog: kein Abgleich"
TOL = dict(toleranz_plus=0.3, toleranz_minus=0.3)
fm, _ = nk.familie_speichern(db, dict(kategorie="Mutter", normfamilie="Werk", normnummer="TEST-MUTTER",
                                      parameter_def=[dict(name="s", **TOL), dict(name="m", **TOL),
                                                     dict(name="d_innen", pflicht=False, **TOL)]))
m10, _ = nk.variante_speichern(db, dict(familie=fm, groesse="T10", parameter=dict(s=17, m=13, d_innen=9.8),
                                        quelle="Testdaten"))
m12, _ = nk.variante_speichern(db, dict(familie=fm, groesse="T12", parameter=dict(s=19, m=15), quelle="Testdaten"))
fs, _ = nk.familie_speichern(db, dict(kategorie="Schraube", normfamilie="Werk", normnummer="TEST-SECHSKANT",
                                      parameter_def=[dict(name="d", **TOL), dict(name="l_gesamt", **TOL),
                                                     dict(name="s", **TOL)]))
s20, _ = nk.variante_speichern(db, dict(familie=fs, groesse="T8x20", parameter=dict(d=7.9, l_gesamt=25.3, s=13),
                                        quelle="Testdaten"))
s20b, _ = nk.variante_speichern(db, dict(familie=fs, groesse="T8x20B", parameter=dict(d=7.9, l_gesamt=25.3, s=13),
                                         quelle="Testdaten"))
nk.variante_speichern(db, dict(familie=fs, groesse="T8x30"))        # Maße fehlen
nk.alias_setzen(db, m12, "Hausmutter 12", "Kundenbezeichnung")
kat = na.katalog_laden(db)
assert kat and len(kat["eintraege"]) == 5 and kat["stand"] == nk.katalogstand(db)

# ------------------------------------------------------------------ A2
e = na.abgleichen(mutter(17.1, 12.9, 9.8), kat)
assert (e["stufe"], e["kennung"]) == (2, m10), e
assert any(k["vergleich"] for k in e["kandidaten"] if k["kennung"] == m10)
e = na.abgleichen(mutter(17.1, 12.9, 9.8, "Mutter TEST-MUTTER"), kat)
assert (e["stufe"], e["kennung"]) == (3, m10), e
e = na.abgleichen(mutter(17, 13, 9.8, "TEST-MUTTER T10"), kat)
assert (e["stufe"], e["kennung"]) == (1, m10), e
e = na.abgleichen(mutter(19, 15, 10.5, "TEST-MUTTER T10"), kat)
assert e["stufe"] == 4 and not e["kennung"] and "widersprechen" in e["grund"], e
e = na.abgleichen(mutter(19, 15, 10.5, "Hausmutter 12 links"), kat)
assert (e["stufe"], e["kennung"]) == (1, m12), e
e = na.abgleichen(mutter(17.5, 13, 9.8), kat)
assert e["stufe"] == 5 and not e["kennung"], e
e = na.abgleichen(schraube(7.9, 25.3, 13), kat)
assert e["stufe"] == 4 and {s20, s20b} <= {k["kennung"] for k in e["kandidaten"]}, e
assert na.abgleichen(dict(profilform="Vierkantrohr", bauteil="Rohr 40x40"), kat)["stufe"] == 6
n = mutter(17, 13, 9.8)
d = json.loads(n["drehfraes"])
d["merkmale"] = ["nicht erkannt, Maße aus dem Hüllquader"]
n["drehfraes"] = json.dumps(d)
assert na.abgleichen(n, kat)["stufe"] >= 4, "Näherung nie 1–3"
ok("A2 Stufen 1–6: exakt, geometrisch, kombiniert, mehrdeutig, nur Form, kein Treffer; Alias; Näherung nie sicher")

# ------------------------------------------------------------------ A3 / A4 (B06)
x = mutter(17, 13, 9.8, "Distanzstück")
zukaufteile.anwenden(x)
assert x["_zukaufteil"]["vertrauen"] == zukaufteile.WAHRSCHEINLICH and x["_normteil"], x["_zukaufteil"]
from rohrlaser import step_viewer  # noqa: E402
assert step_viewer.gruppe(x) == step_viewer.NORMTEIL, "Form bleibt in der Gruppe Normteil"
assert na.anwenden(x, None) is None and "_katalog" not in x
assert na.anwenden(x, kat)["stufe"] == 2
assert x["_zukaufteil"]["vertrauen"] == zukaufteile.SICHER and x["_zukaufteil"]["groesse"] == "T10"
assert x["_katalog"]["kennung"] == m10 and "Katalog" in x["_zukaufteil"]["grund"]
y = mutter(17.5, 13, 9.8, "Distanzstück")
zukaufteile.anwenden(y)
na.anwenden(y, kat)
assert y["_zukaufteil"]["vertrauen"] == zukaufteile.WAHRSCHEINLICH and "nur Formähnlichkeit" in y["_zukaufteil"]["grund"]
ok("A3/A4 B06: Form allein wahrscheinlich, Katalogtreffer macht sicher mit Größe; Stufe 5 bleibt Hinweis")

# ------------------------------------------------------------------ A5
liste = [mutter(17, 13, 9.8, "Body1"), dict(datei="T", koerper="9", bauteil="Rohr", bauteiltyp="Profil",
                                             profilform="Vierkantrohr")]
assert importprofil.anwenden(liste, katalog=kat) == 1
assert liste[0]["_katalog"]["kennung"] == m10 and liste[1]["_katalog"]["stufe"] == 6
d = KlassifizierungDialog(None, liste[0], "Body1")
assert m10 in d.l_katalog.text() and "geometrisch" in d.l_katalog.text(), d.l_katalog.text()
d.close()
assert "Katalog leer" in KlassifizierungDialog(None, dict(liste[1], _katalog=None), "Rohr").l_katalog.text()
assert step.klassifizierung(liste[0])["katalog"]["stufe"] == 2
ok("A5 Import mit Katalog: Abgleich je Körper, Klassifizierungsfenster zeigt Stufe und Eintrag")
print("Alles in Ordnung.")
