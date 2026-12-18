"""Nachmessung, Näherung und Formprüfung beim Klassenwechsel (A-2026-007 P1c/P3b; Patrick 03.12.2026, Freigabe E1-E7).

- N1 Messprogramm --koerper: nur ein Körper der Datei, voll gemessen; Körper, den es nicht gibt = Fehlerzeile.
- N2 Formprüfung (E2, B03): Platte „DIN 933 M8x20“ wird voll gemessen (Hinweis „Form passt nicht“, nur Vorschlag,
  kein Normteil); ein Zylinder mit demselben Namen bleibt Normteil laut Name (nicht gemessen).
- N3 Normteil laut Name → Fertigungsteil (B04): im Prüfdialog mit Nachmessung (Körper neu gemessen, eingesetzt,
  Fertigungsteil); ohne Nachmessung bleibt es Zukaufteil; fehlgeschlagene Nachmessung lässt das Teil, wie es war.
- N4 Art ohne Messung (B10): Dreh-/Frästeil als Näherung aus dem Hüllquader (Zustand „Näherung“), im Prüfdialog und
  im Fenster Klassifizierung wählbar.
- N5 Vierkant mit Bohrung (B12): Frästeil statt Quadratrohr, auch länger als breit; STEP-JSON „klassifizierung“
  mit Regel und Kandidaten; echte Quadratrohre bleiben.

Aufruf: python tests/test_nachmessung_klasse.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
import step_geometrie as g  # noqa: E402
import step_messen  # noqa: E402
from formen_baukasten import ohne, quader, schreibe, zyl  # noqa: E402
from rohrlaser import step, zukaufteile  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.step_dialog import StepPruefDialog  # noqa: E402


def ok(text):
    print("OK    ", text)


def messen(solid, name="Teil", **mehr):
    info = dict(einheit="mm", meldungen=[], bauteile={1: (name, "", "")}, struktur=None)
    t = g.koerper_messen(g.Gelesen("T", [("Volumenkörper", solid)], info, {}), 1, netz=False)
    return dict(dict(zip(step_messen.SPALTEN, step_messen._zeile(t, "T", name, ""))), **mehr)


TMP = Path(tempfile.mkdtemp())
PLATTE = ohne(quader(100, 50, 5), zyl(4, 10, x=20, y=20, z=-1))
STIFT = zyl(4, 40)
schreibe({"platte": PLATTE, "stift": STIFT}, TMP)


def programm(pfad, koerper, *mehr):
    """STEP-Import.exe --koerper (im selben Prozess): Messwerte als Liste von dicts."""
    aus = TMP / f"m_{Path(pfad).stem}_{koerper}.txt"
    step_messen.main([str(pfad), "--ausgabe", str(aus), "--koerper", str(koerper), *mehr])
    g.einstellen(None)          # Vorgaben wie vorher (main stellt sie für den Prozess ein)
    return step.lies_messwerte(aus)


# ------------------------------------------------------------------ N1
z = programm(TMP / "platte.step", 1, "--normteile-voll")
assert len(z) == 1 and z[0]["bauteiltyp"] == "Blech" and not z[0].get("fehler"), z
f = programm(TMP / "platte.step", 2)
assert len(f) == 1 and "Körper 2 gibt es nicht" in f[0]["fehler"], f
ok("N1 Messprogramm --koerper: ein Körper voll gemessen, fehlender Körper als Fehlerzeile")

# ------------------------------------------------------------------ N2
p = messen(PLATTE, "DIN 933 M8x20")
assert p["bauteiltyp"] == "Blech" and zukaufteile.FORM_PASST_NICHT in p["hinweise"], (p["bauteiltyp"], p["hinweise"])
info = zukaufteile.einordnen(p)
assert info["vertrauen"] == zukaufteile.VORSCHLAG and zukaufteile.FORM_PASST_NICHT in info["grund"], info
assert not zukaufteile.anwenden(p) and not p.get("_normteil")
s = messen(STIFT, "DIN 933 M8x20")
assert s["bauteiltyp"] == "Drehteil" and zukaufteile.nur_als_zukauf_gemessen(s) and not s["hinweise"], s["hinweise"]
ok("N2 Formprüfung: Platte „DIN 933“ voll gemessen (nur Vorschlag), Zylinder bleibt Normteil laut Name")

# ------------------------------------------------------------------ N2b (Algorithmus 4.0 R2b, Patrick 17.12.2026)
lg = messen(PLATTE, "UCFL204")       # Flanschlager: sicher benannt, Gehäuse nicht rund
assert lg["bauteiltyp"] == "Frästeil" and zukaufteile.NUR_HUELLE in lg["hinweise"], (lg["bauteiltyp"], lg["hinweise"])
assert zukaufteile.FORM_PASST_NICHT not in lg["hinweise"] and sorted(
    (float(lg["abm_a"]), float(lg["abm_b"]), float(lg["laenge"]))) == [5.0, 50.0, 100.0], lg
info = zukaufteile.einordnen(lg)
assert info["kategorie"] == zukaufteile.LAGER and info["vertrauen"] == zukaufteile.SICHER, info
assert zukaufteile.NUR_HUELLE in info["grund"], info
assert zukaufteile.nur_als_zukauf_gemessen(lg), lg
gross = messen(ohne(quader(200, 50, 5), zyl(4, 10, x=20, y=20, z=-1)), "UCFL204")
assert gross["bauteiltyp"] not in ("Frästeil", "Drehteil") and zukaufteile.NUR_HUELLE not in gross["hinweise"], (gross["bauteiltyp"], gross["hinweise"])
ok("N2b Lager laut Name ohne runde Form: bis 150 mm nur Hüllmaß (Frästeil, sicher Zukauf, Hinweis), größer voll")

# ------------------------------------------------------------------ N3
db = Datenbank(TMP / "n.db")
k = db.kontext()
STIFTNAME = "ISO 2338 8x40"


def stift_teil():
    m = messen(STIFT, STIFTNAME, datei="stift.step", koerper="1", _pfad=str(TMP / "stift.step"))
    zukaufteile.anwenden(m)         # wie beim Import (importprofil.anwenden)
    return m


aufrufe = []


def nachmessen(m):
    aufrufe.append(m.get("koerper"))
    return programm(m["_pfad"], m["koerper"], "--normteile-voll")[0]


mw = [stift_teil()]
d = StepPruefDialog(None, mw, k, "S235-10219", 1, db.zukauf_artikel_liste(), nachmessen=nachmessen)
assert d.messwerte[0].get("_normteil") and zukaufteile.nur_als_zukauf_gemessen(d.messwerte[0])
assert zukaufteile.kann_fertigung(d.messwerte[0], nachmessen=True) and not zukaufteile.kann_fertigung(d.messwerte[0])
assert d.zukauf_ablehnen([0]) == 1 and aufrufe == ["1"]
m = d.messwerte[0]
assert m.get("_nachgemessen") is True and not zukaufteile.nur_als_zukauf_gemessen(m), m.get("art_grund")
assert not m.get("_normteil") and m.get("_fertigung_hand") and m.get("artikel") == STIFTNAME, m.get("_normteil")
assert step.art_gruppe(m) in (step.ART_PROFIL, step.ART_DREHFRAES) and m.get("arten"), m.get("bauteiltyp")
d.close()
mw = [stift_teil()]
d = StepPruefDialog(None, mw, k, "S235-10219", 1, db.zukauf_artikel_liste())
assert d.zukauf_ablehnen([0]) == 0 and d.messwerte[0].get("_normteil"), "ohne Nachmessung: bleibt Zukaufteil"
d.close()
mw = [stift_teil()]
d = StepPruefDialog(None, mw, k, "S235-10219", 1, db.zukauf_artikel_liste(), nachmessen=lambda m: None)
assert d.zukauf_ablehnen([0]) == 0 and d.messwerte[0].get("_normteil") and d.nachmess_meldungen, "fehlgeschlagen"
assert d.messwerte[0]["_nachgemessen"] == "fehlgeschlagen" and not zukaufteile.kann_fertigung(d.messwerte[0], True)
d.close()
ok("N3 Normteil laut Name → Fertigungsteil: nachgemessen und eingesetzt; ohne bzw. fehlgeschlagen bleibt es")

# ------------------------------------------------------------------ N4
FL = dict(bauteiltyp="Profil", profilform="Flachstahl", abm_a="40", abm_b="5", wandstaerke="5", laenge="300",
          huelle="300|40|5", volumen="60000", datei="T", koerper="1", artikel="Lasche", bauteil="Lasche",
          arten=json.dumps({step.ART_BLECH: dict(bauteiltyp="Blech", profilform="Blech", abm_a="300", abm_b="40",
                                                 wandstaerke="5", laenge="300"),
                            step.ART_DREHFRAES: {"grund": "als Dreh-/Frästeil nicht messbar"}}))
x = dict(FL)
assert step.art_weg(x, step.ART_DREHFRAES) == step.WEG_NAEHERUNG and step.art_weg(x, step.ART_BLECH) is None
assert step.art_naeherung(x) and step.art_setzen(x, step.ART_DREHFRAES)
assert step.art_gruppe(x) == step.ART_DREHFRAES and step.klassifizierung(x)["zustand"] == step.KL_NAEHERUNG
assert step.art_setzen(x, step.ART_PROFIL) and x["profilform"] == "Flachstahl", "zurück: Messung wie vorher"
kand = {c["klasse"]: c for c in step.klassifizierung(dict(FL))["kandidaten"]}
assert kand[step.ART_DREHFRAES]["weg"] == step.WEG_NAEHERUNG and not kand[step.ART_DREHFRAES]["messbar"]
d = StepPruefDialog(None, [dict(FL)], k, "S235-10219", 1, db.zukauf_artikel_liste())
art = d.baum.itemWidget(d.zeilen[0].it, d.SP_ART)
i = next(i for i in range(art.count()) if art.itemText(i).startswith(step.ART_DREHFRAES))
assert art.model().item(i).isEnabled() and "Näherung" in art.itemText(i), art.itemText(i)
kd = d.klassifizierung_oeffnen(d.zeilen[0], dialog=lambda dlg: None)
assert kd.waehlen(step.ART_DREHFRAES) and kd.k_uebernehmen.isEnabled() and kd.uebernehmen()
assert step.art_gruppe(d.messwerte[0]) == step.ART_DREHFRAES and step.klasse_text(d.messwerte[0]).startswith(
    step.ART_DREHFRAES)
kd.close()
d.close()
ok("N4 Art ohne Messung: Dreh-/Frästeil als Näherung aus dem Hüllquader, in Spalte Art und Klassifizierung wählbar")

# ------------------------------------------------------------------ N5
for a, b, lg in ((40, 40, 60), (40, 40, 200), (60, 40, 100)):
    t = messen(ohne(quader(a, b, lg), zyl(10, lg + 2, x=a / 2, y=b / 2, z=-1)))
    assert t["bauteiltyp"] == "Frästeil" and "innen rund" in t["art_grund"], (a, b, lg, t["profilform"])
    assert step.art_gruppe(t) == step.ART_DREHFRAES
for a, w in ((40, 3), (50, 8), (40, 10)):
    t = messen(ohne(quader(a, a, 300), quader(a - 2 * w, a - 2 * w, 302, x=w, y=w, z=-1)))
    assert t["profilform"] == "Quadratrohr", (a, w, t["profilform"])
import step_ergebnis  # noqa: E402
info = dict(einheit="mm", meldungen=[], bauteile={1: ("Part1", "", "")}, struktur=None)
tv = g.koerper_messen(g.Gelesen("T", [("Volumenkörper", ohne(quader(40, 40, 60), zyl(10, 62, x=20, y=20, z=-1)))],
                                info, {}), 1, netz=False)
kl = step_ergebnis.koerper(tv)["klassifizierung"]
assert kl["klasse"] == step.ART_DREHFRAES and kl["regel"] == "Vierkant mit Bohrung → Frästeil", kl
assert {k["klasse"]: k["gemessen"] for k in kl["kandidaten"]}[step.ART_PROFIL] is True, kl
ok("N5 Vierkant mit Bohrung = Frästeil (STEP-JSON klassifizierung mit Regel und Kandidaten), Quadratrohre bleiben")
print("Alles in Ordnung.")
