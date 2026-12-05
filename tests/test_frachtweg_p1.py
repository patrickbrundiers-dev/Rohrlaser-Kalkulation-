"""Test: gemeinsamer Frachtweg (C-2026-004 P1, Freigabe Patrick 05.12.2026).

Befunde aus der Bestandsprüfung (docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-004_phase0_packplan_fracht_audit.md):
- D-3 / R1b: Fracht berechnen … und Automatik nehmen den Betriebsstandard vor der günstigsten Ladung, die günstigere
  steht als Hinweis daneben.
- R2: Der Palettenschein ohne Packplan packt auf denselben Ladungsträger wie die Fracht.
- R3: Gewählte Zusatzleistungen bleiben bei der automatischen Neuberechnung erhalten.
- R4/R6: Gilt der Packplan nicht (andere Stückzahlen), steht der Grund in Staffel und Frachtberechnung, und der
  gespeicherte Text passt zum Betrag.
- R7: In einer Kopie bleibt der Packplan wirksam (Positions-IDs umgeschlüsselt).
- R9: Ein beschädigter Plan fällt nicht mehr still auf die Automatik zurück.
Nur synthetische Daten (Beispielangebot).
"""
import copy
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import fracht, fracht_angebot, packplan, paletten, palettenschein, rechnen  # noqa: E402
from rohrlaser.angebot import aktiv  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.fracht_seite import FrachtDialog  # noqa: E402


def ok(text):
    print("OK    ", text)


def ware_von(db, aid):
    a = db.angebot(aid)
    pos = db.positionen(aid)
    werte = [rechnen.position_werte(p, a, db.kontext(), db.tabellen()) if aktiv(p) else None for p in pos]
    return a, pos, werte


def lht_je(lht):
    out = {}
    for x in lht or ():
        out[x["lht_id"]] = out.get(x["lht_id"], 0) + x["anzahl"]
    return out


def schein_je(db, aid):
    out = {}
    for p in palettenschein.zusammenstellen(db, aid)["packliste"]["paletten"]:
        out[p["lht_id"]] = out.get(p["lht_id"], 0) + 1
    return out


# ---------------------------------------------------------------- reine Auswahl (ohne Datenbank)
V = [dict(std_id="EUR", gesamt=100.0, paket=False, lht=[dict(lht_id="EUR", anzahl=1)]),
     dict(std_id="IND", gesamt=120.0, paket=False, lht=[dict(lht_id="IND", anzahl=1)]),
     dict(std_id="K1", gesamt=None, paket=True, lht=[])]
liste, billiger = paletten.standard_zuerst(V, "IND")
assert liste[0]["std_id"] == "IND" and billiger["std_id"] == "EUR" and len(liste) == 3
assert "wäre 100,00 € (günstiger)" in paletten.guenstiger_text(billiger, fracht.euro)
liste, billiger = paletten.standard_zuerst(V, "EUR")
assert liste[0]["std_id"] == "EUR" and billiger is None
liste, billiger = paletten.standard_zuerst(V, "GB")           # Standard kann nicht tragen / fehlt: wie bisher
assert liste == V and billiger is None
mit_paket = [dict(std_id="K2", gesamt=40.0, paket=True, lht=[dict(lht_id="K2", anzahl=2)])] + V
liste, billiger = paletten.standard_zuerst(mit_paket, "IND")  # Paket oder Palette entscheidet der Preis (F1)
assert liste[0]["std_id"] == "K2" and billiger is None
zu_viele = [dict(std_id="K2", gesamt=40.0, paket=True, zu_viele=True, lht=[])] + V
liste, _ = paletten.standard_zuerst(zu_viele, "IND")          # zu viele Pakete: die Palette geht vor
assert liste[0]["std_id"] == "IND"
ok("D-3 Auswahl: Standard vor günstigster, günstigere als Hinweis; Paket/Palette nach Preis; ohne Standard wie bisher")

# ---------------------------------------------------------------- Programm
app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
db.einstellung_setzen("absender_plz", "33129")
db.einstellung_setzen("palette_packkern", "ja")
db.fracht_richtwerte_laden("33129")
fenster = Hauptfenster(db, stumm=True)
fenster.resize(1300, 900)
fd = db.fracht_daten()

aid = beispiel_angebot.anlegen(db)
db.angebot_aendern(aid, "fracht_plz", "20095")
db.angebot_aendern(aid, "fracht_land", "DE")
db.angebot_aendern(aid, "fracht_auto", "ja")
db.einstellung_setzen("fracht_lht_standard", "EUR")
eur = db.fracht_auto_aktualisieren(aid)
assert lht_je(eur["sendung"]["lht"]) == {"EUR": 1}, eur["sendung"]["lht"]


def dialog(seite):
    seite.kopf["fracht_sendung"] = None
    dlg = FrachtDialog(seite)
    dlg.rechner.plz.setText("20095")
    dlg.rechner.packvorschlag()
    return dlg


# D-3: Betriebsstandard teurer als die Europalette
db.einstellung_setzen("fracht_lht_standard", "IND")
auto = db.fracht_auto_aktualisieren(aid)
dlg = dialog(fenster.angebot_oeffnen(aid))
r = dlg.rechner
man = r.rechnen()
assert lht_je(auto["sendung"]["lht"]) == {"IND": 1} == lht_je(r.lht_eintraege()), (auto["sendung"]["lht"],
                                                                                     r.lht_eintraege())
assert round(auto["gesamt"], 2) == round(man["gesamt"], 2) > round(eur["gesamt"], 2)
assert auto["guenstiger"]["gesamt"] == eur["gesamt"] and lht_je(auto["guenstiger"]["lht"]) == {"EUR": 1}
assert any("Betriebsstandard gewählt; 1 × EUR wäre" in h for h in auto["hinweise"]), auto["hinweise"]
assert r.guenstiger and "Betriebsstandard, übernommen" in r.vergleich.text()
dlg.reject()
ok(f"D-3: Automatik und Fracht berechnen … nehmen den Standard (1 × IND, {fracht.euro(auto['gesamt'])}), "
   f"Hinweis auf 1 × EUR {fracht.euro(eur['gesamt'])}")

# R2: Palettenschein wie die Fracht
assert schein_je(db, aid) == {"IND": 1}
db.einstellung_setzen("fracht_lht_standard", "EUR")       # Einstellung später geändert, Fracht nicht neu gerechnet
assert schein_je(db, aid) == {"IND": 1} == lht_je(fracht_angebot.daten(db.angebot(aid))["sendung"]["lht"])
assert fracht_angebot.traeger_der_fracht(None, fd["lht"]) is None
ok("Palettenschein ohne Packplan packt auf den Ladungsträger der Fracht (auch nach geänderter Einstellung)")

# R3: Zusatzleistungen bleiben
dlg = dialog(fenster.angebot_oeffnen(aid))
r = dlg.rechner
zid = next(iter(r.leistungen))
r.leistungen[zid][0].setChecked(True)
mit = r.rechnen()
assert dlg.uebernehmen()
db.angebot_aendern(aid, "fracht_auto", "ja")
neu = db.fracht_auto_aktualisieren(aid)
assert neu["sendung"].get("leistungen") == {zid: 1} or zid in (neu["sendung"].get("leistungen") or {}), neu["sendung"]
assert round(neu["gesamt"], 2) == round(mit["gesamt"], 2), (neu["gesamt"], mit["gesamt"])
ok(f"Zusatzleistung {zid} bleibt bei der automatischen Neuberechnung ({fracht.euro(neu['gesamt'])})")

# R4/R6: Packplan, andere Stückzahlen
db.angebot_aendern(aid, "fracht_auto", None)
dlg = dialog(fenster.angebot_oeffnen(aid))
r = dlg.rechner
ed = r.packplan_dialog(stumm=True)
p1 = ed.plan["packstuecke"][0]
assert ed.verschieben_dialog(p1["inhalt"][0]["pos_id"], p1["id"], "__neu__", stueck=1)
assert ed.aktion("bestaetigen")
r.packplan_setzen(ed.plan)
assert dlg.uebernehmen()
a, pos, werte = ware_von(db, aid)
d = fracht_angebot.daten(a)
assert fracht_angebot.packplan_der(d, pos, werte)[0] is not None
assert fracht_angebot.plan_nicht_genutzt(d, pos, werte) == ""
pos2 = copy.deepcopy(pos)
for p in pos2:
    p["stueck"] = int(p["stueck"]) * 2
w2 = [rechnen.position_werte(p, a, db.kontext(), db.tabellen()) if aktiv(p) else None for p in pos2]
b2, t2, _ = fracht_angebot.stufe(a, pos2, w2)
assert "Packplan gilt für andere Stückzahlen" in t2, t2
ok(f"Staffel mit anderer Menge nennt den Grund: {t2}")

db.angebot_aendern(aid, "fracht_auto", "ja")
db.position_aendern(pos[0]["id"], "stueck", int(pos[0]["stueck"]) + 7)
assert db.fracht_auto_nachfuehren(aid)
a6 = db.angebot(aid)
d6 = fracht_angebot.daten(a6)
assert d6["gesamt"] == a6["fracht"] and fracht.euro(a6["fracht"]) in d6["text"], (a6["fracht"], d6["text"])
assert d6["hinweise"][0].startswith("automatische Packung:"), d6["hinweise"]
assert d6["packplan"] == d["packplan"]
assert not db.fracht_auto_nachfuehren(aid)                    # nichts mehr zu ändern
db.position_aendern(pos[0]["id"], "stueck", int(pos[0]["stueck"]))
assert db.fracht_auto_nachfuehren(aid)
d6b = fracht_angebot.daten(db.angebot(aid))
assert not any(str(h).startswith("automatische Packung:") for h in d6b.get("hinweise") or ())
ok(f"Nachführen: Betrag und Text gemeinsam ({d6['text']}), Grund „{d6['hinweise'][0]}“; zurück: Grund weg")
echt_stufe = fracht_angebot.stufe_details
fracht_angebot.stufe_details = lambda *a, **k: dict(betrag=None, text="", fehler="Fracht nicht berechnet: Gewicht fehlt "
                                                    "bei Pos. 10", ladung="", versand="", brutto=None)
try:
    assert db.fracht_auto_nachfuehren(aid)
finally:
    fracht_angebot.stufe_details = echt_stufe
a7 = db.angebot(aid)
d7 = fracht_angebot.daten(a7)
assert a7["fracht"] is None and d7["gesamt"] is None and d7["text"].startswith("Fracht nicht berechnet"), d7["text"]
assert db.fracht_auto_nachfuehren(aid) and fracht_angebot.daten(db.angebot(aid))["gesamt"] == d6b["gesamt"]
ok("Nachführen ohne Betrag: kein alter Frachttext, sondern der Grund; danach wieder berechnet")
db.angebot_aendern(aid, "fracht_auto", None)

# R7: Kopie mit wirksamem Plan
kopie = db.angebot_kopieren(aid)
an, pn, wn = ware_von(db, kopie)
dn = fracht_angebot.daten(an)
pl_n, _, grund_n = fracht_angebot.packplan_der(dn, pn, wn)
assert pl_n is not None, grund_n
assert {str(x["pos_id"]) for ps in pl_n["packstuecke"] for x in ps["inhalt"]} <= {str(p["id"]) for p in pn}
assert packplan.umschluesseln(dn["packplan"], {}) is None
z = palettenschein.zusammenstellen(db, kopie)
assert len(z["packliste"]["paletten"]) == len(pl_n["packstuecke"])
ok(f"Kopie: Packplan auf die neuen Positionen umgestellt und wirksam ({len(pl_n['packstuecke'])} Packstücke)")

# R9: beschädigter Plan
a, pos, werte = ware_von(db, aid)
d9 = dict(fracht_angebot.daten(a), packplan="{kaputt")
assert "beschädigt" in fracht_angebot.plan_nicht_genutzt(d9, pos, werte)
ok("Beschädigter Packplan: automatische Packung mit Grund")
print("OK: gemeinsamer Frachtweg (C-2026-004 P1)")
