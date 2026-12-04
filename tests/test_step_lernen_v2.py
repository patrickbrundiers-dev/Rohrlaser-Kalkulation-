"""Lernen v2 beim STEP-Import (A-2026-007 P4, Befunde B07/B08; Patrick 03.12.2026, Freigabe E1-E7).

- L1 Fingerabdruck v2 (Messung 1.32, Spalte kennung): gleiche Platte mit Bohrung an anderer Stelle = anderer Schlüssel
  (der alte art_schluessel ist gleich, B07); verschobene/gedrehte Kopie = gleicher Schlüssel; ein Winkel und sein
  Spiegelbild unterscheiden sich nur in der Händigkeit (+/-), eine ebene Platte ist mit ihrem Spiegelbild
  deckungsgleich (0).
- L2 step.lern_kennung: v2, sonst der alte Schlüssel; Altbestand wird über den alten Schlüssel gefunden.
- L3 Art je Kunde (B08): gilt nur für den Kunden, mit Datum, Quelle und Häufigkeit; Freigabe für alle Kunden in der
  Lernzentrale; Kunde vor freigegeben vor Altbestand; Funktion „Lernen“ aus = nichts.
- L4 Zukauf-/Fertigungsteil je Kunde (Name + Fingerabdruck), Altbestand mit altem Schlüssel.
- L5 Lernzentrale: Zeilen je Kunde, Für alle Kunden freigeben, Nicht mehr lernen, Vergessen; STEP-Viewer merkt je
  Kunde des geöffneten Angebots.

Aufruf: python tests/test_step_lernen_v2.py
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
from formen_baukasten import lage, ohne, plus, quader, zyl  # noqa: E402
from rohrlaser import funktionen, lernen, step, step_lernen, step_viewer, zukaufteile  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


def messen(solid, name="Body1"):
    info = dict(einheit="mm", meldungen=[], bauteile={1: (name, "", "")}, struktur=None)
    t = g.koerper_messen(g.Gelesen("T", [("Volumenkörper", solid)], info, {}), 1, netz=False)
    return dict(zip(step_messen.SPALTEN, step_messen._zeile(t, "T", name, "")))


# ------------------------------------------------------------------ L1
P = quader(200, 100, 5)
a = messen(ohne(P, zyl(5, 20, x=30, y=30, z=-5)))
b = messen(ohne(P, zyl(5, 20, x=150, y=70, z=-5)))
a_lage = messen(lage(ohne(P, zyl(5, 20, x=30, y=30, z=-5))))
assert step.art_schluessel(a) == step.art_schluessel(b), "alter Schlüssel kollidiert (B07)"
assert a["kennung"].startswith("2|") and a["kennung"] != b["kennung"], (a["kennung"], b["kennung"])
assert a["kennung"] == a_lage["kennung"] and a["kennung"].endswith("|0"), (a["kennung"], a_lage["kennung"])
winkel = plus(quader(100, 40, 5), quader(5, 40, 60), quader(5, 10, 30, x=95, y=0, z=5))
spiegel = plus(quader(100, 40, 5), quader(5, 40, 60), quader(5, 10, 30, x=95, y=30, z=5))
w, w2, s, s2 = (messen(x)["kennung"] for x in (winkel, lage(winkel), spiegel, lage(spiegel, ax=(0, 1, 1), grad=200)))
assert w == w2 and s == s2 and w != s and w[:-1] == s[:-1] and {w[-1], s[-1]} == {"+", "-"}, (w, w2, s, s2)
assert len(messen(P)) == len(step_messen.SPALTEN)
ok("L1 Fingerabdruck v2: Bohrungslage und Spiegelteil unterschieden, Lage/Drehung egal")

# ------------------------------------------------------------------ L2
assert step.lern_kennung(a) == a["kennung"]
alt_teil = dict(a, kennung="")
assert step.lern_kennung(alt_teil) == step.art_schluessel(a) != ""
assert step._gelernt_suchen({step.art_schluessel(a): ["Blech", "01.12.2026"]}, a) == ["Blech", "01.12.2026"]
ok("L2 lern_kennung: v2, sonst alter Schlüssel; Altbestand über den alten Schlüssel")

# ------------------------------------------------------------------ L3
db = Datenbank(Path(tempfile.mkdtemp()) / "l.db")
db.einstellung_setzen("benutzer_kuerzel", "TS")
POOL = json.dumps({step.ART_PROFIL: dict(bauteiltyp="Profil", profilform="Flachstahl", abm_a="100", abm_b="5",
                                          wandstaerke="5", laenge="200")})     # Platte auch als Flachstahl messbar
a.update(bauteil="Lasche", datei="T", koerper="1", arten=POOL)
b.update(bauteil="Lasche", datei="T", koerper="2", arten=POOL)
ziel = step.ART_PROFIL
n = step_lernen.merken(db, "10001", arten={step.lern_kennung(a): ziel}, titel=step_lernen.titel([a]), angebot_id=7)
assert n == 1
w_a = step_lernen.arten_wirksam(db, "10001")
assert w_a[a["kennung"]][0] == ziel and w_a[a["kennung"]][2] == "Kunde 10001" and w_a[a["kennung"]][3] == 1
assert step_lernen.arten_wirksam(db, "20002") == {}, "anderer Kunde: nichts (B08)"
step_lernen.merken(db, "10001", arten={step.lern_kennung(a): ziel}, angebot_id=8)
assert step_lernen.arten_wirksam(db, "10001")[a["kennung"]][3] == 2, "Häufigkeit"
alt = {step.art_schluessel(a): [step.ART_PROFIL, "01.11.2026"]}          # Altbestand (global, alter Schlüssel)
w_b = step_lernen.arten_wirksam(db, "20002", alt)
assert w_b[step.art_schluessel(a)][2] == step_lernen.QUELLE_ALT
x, y = dict(a), dict(b)
assert step.arten_gelernt_anwenden([x, y], step_lernen.arten_wirksam(db, "10001", alt)) >= 1
assert step.art_gruppe(x) == ziel and x["_art_gelernt_quelle"] == "Kunde 10001", x.get("_art_gelernt_quelle")
assert "Kunde 10001" in step.art_gelernt_text(x)
assert step.art_gruppe(y) != ziel or y.get("_art_gelernt_quelle") == step_lernen.QUELLE_ALT, "Platte b: nicht v2"
step_lernen.angewendet(db, "10001", [x])
z = lernen._zeile(db, step_lernen.KLASSE, "10001", a["kennung"])
assert z["angewendet"] == 1 and z["kuerzel"] == "TS" and z["titel"] == "Lasche"
db.einstellung_setzen(funktionen.LERNEN, "nein")
assert step_lernen.arten_wirksam(db, "10001") == {} and step_lernen.merken(db, "10001", arten={"k": "Blech"}) == 0
db.einstellung_setzen(funktionen.LERNEN, "ja")
ok("L3 Art je Kunde: Quelle, Datum, Häufigkeit, Zähler angewendet; Altbestand nur als Rückfall; Lernen aus = nichts")
x = dict(a)
gemessen = step.art_gruppe(x)
assert step.arten_gelernt_anwenden([x], {x["kennung"]: [ziel, "01.12.2026", "Kunde 10001"]}) == 1
assert step.arten_gelernt_zuruecknehmen([x]) == 1 and step.art_gruppe(x) == gemessen and not x.get("_art_gelernt")
assert step.arten_gelernt_anwenden([x], {x["kennung"]: [ziel, "01.12.2026", "Kunde 10001"]}) == 1
assert step.art_setzen(x, gemessen) and step.arten_gelernt_zuruecknehmen([x]) == 0, "von Hand umgestellt: bleibt"
ok("L3b Kundenwechsel im Prüfdialog: gelernte Art des alten Kunden zurückgenommen, von Hand Gewähltes bleibt")

# ------------------------------------------------------------------ L4
t = dict(a, bauteil="Lasche:2")
t["_zukauf_hand"] = zukaufteile.SONST
neu = zukaufteile.entscheidungen([t], step_lernen.zukauf_wirksam(db, "10001"))
assert list(neu) == [zukaufteile.lern_schluessel(a)] and zukaufteile.lern_schluessel(a).startswith("2|")
step_lernen.merken(db, "10001", zukauf=neu, titel=step_lernen.titel([t]))
wz = step_lernen.zukauf_wirksam(db, "10001")
u = dict(a)
assert zukaufteile.gelernt_anwenden(u, wz) == zukaufteile.ZUKAUF and "Kunde 10001" in u["_zukauf_gelernt_am"]
assert zukaufteile.gelernt_anwenden(dict(b), wz) == "", "andere Bohrungslage: nicht übertragen"
assert zukaufteile.gelernt_anwenden(dict(a), step_lernen.zukauf_wirksam(db, "20002")) == ""
alt_zk = {zukaufteile.lern_schluessel_alt(a): [zukaufteile.FERTIGUNG, "", "02.11.2026"]}
v = dict(a)
assert zukaufteile.gelernt_anwenden(v, step_lernen.zukauf_wirksam(db, "20002", alt_zk)) == zukaufteile.FERTIGUNG
assert step_lernen.QUELLE_ALT in v["_zukauf_gelernt_am"]
assert not zukaufteile.entscheidungen([dict(a, _zukauf_hand=zukaufteile.SONST)], wz), "unverändert: nicht neu"
ok("L4 Zukauf-/Fertigungsteil je Kunde mit Name + Fingerabdruck; Altbestand über den alten Schlüssel")

# ------------------------------------------------------------------ L5
eintraege = [e for e in lernen.uebersicht(db, mit_kennwerten=False) if e.get("art") in step_lernen.ARTEN]
assert len(eintraege) == 2 and all(e["gelernt"] and "Lasche" in e["was"] for e in eintraege), eintraege
art_e = next(e for e in eintraege if e["art"] == step_lernen.KLASSE)
assert "2× so entschieden" in art_e["was"] and "1× selbst angewendet" in art_e["was"], art_e["was"]
assert "freigegeben" in step_lernen.freigeben(db, art_e)
w_b = step_lernen.arten_wirksam(db, "20002")
assert w_b[a["kennung"]][2] == step_lernen.QUELLE_ALLE, w_b
assert step_lernen.arten_wirksam(db, "10001")[a["kennung"]][2] == "Kunde 10001", "Kunde vor freigegeben"
alle = [e for e in lernen.uebersicht(db, mit_kennwerten=False) if e.get("art") == step_lernen.KLASSE]
assert {e["kunde"] for e in alle} >= {"alle Kunden (freigegeben)"}
lernen.sperren(db, art_e)
assert a["kennung"] not in {k for k, v in step_lernen.arten_wirksam(db, "10001").items() if v[2] == "Kunde 10001"}
lernen.vergessen(db, art_e)
assert lernen._zeile(db, step_lernen.KLASSE, "10001", a["kennung"]) is None
m = dict(b, _art_gemessen=step.art_gruppe(b))
assert step.art_setzen(m, step.ART_PROFIL) and m.get("_art_gemessen"), m.get("_art_gemessen")
assert step_viewer.korrekturen_merken(db, [m], "30003") >= 1
assert step_lernen.arten_wirksam(db, "30003")[b["kennung"]][2] == "Kunde 30003"


from PySide6.QtWidgets import QPushButton, QWidget  # noqa: E402


class F(QWidget):
    def __init__(self):
        super().__init__()
        self.db, self.texte = db, []

    def meldung(self, text, **_):
        self.texte.append(text)


from rohrlaser import lernen_dialog  # noqa: E402

d = lernen_dialog.zeigen(F(), dialog=lambda d: d.close())

assert "Für alle Kunden freigeben" in {b.text() for b in d.findChildren(QPushButton)}
ok("L5 Lernzentrale: je Kunde, für alle Kunden freigeben, sperren, vergessen; STEP-Viewer merkt je Kunde")
print("Alles in Ordnung.")
