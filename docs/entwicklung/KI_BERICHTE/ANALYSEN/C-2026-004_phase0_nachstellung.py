"""Nachstellung zu C-2026-004 Phase 0 (Packplan und Frachtberechnung, Bestandsprüfung).

Nur synthetische Daten (Beispielangebot der Tests), keine Kundendaten. Ändert keine Programmdatei.
Aufruf wie ein Test (PostgreSQL-Werkzeuge im PATH, Qt offscreen):
    python3 docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-004_phase0_nachstellung.py
Jeder Abschnitt R1 … R12 gibt den gemessenen Zustand aus; `assert` hält die Befunde fest, damit ein späterer
Fix sichtbar macht, dass sich der Befund geändert hat.
"""
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(WURZEL / "programm"))
sys.path.insert(0, str(WURZEL / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import fracht, fracht_angebot, packplan, palettenschein, rechnen  # noqa: E402
from rohrlaser.angebot import aktiv  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.fracht_seite import FrachtDialog  # noqa: E402

ERG = []


def befund(nr, text):
    ERG.append((nr, text))
    print(f"{nr:5} {text}")


def ware_von(db, aid):
    a = db.angebot(aid)
    pos = db.positionen(aid)
    werte = [rechnen.position_werte(p, a, db.kontext(), db.tabellen()) if aktiv(p) else None for p in pos]
    return a, pos, werte


def lht_kurz(lht):
    return sorted((x["lht_id"], x["anzahl"]) for x in lht or ())


app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
db.einstellung_setzen("absender_plz", "33129")
db.einstellung_setzen("palette_packkern", "ja")
db.fracht_richtwerte_laden("33129")
fenster = Hauptfenster(db, stumm=True)
fenster.resize(1300, 900)
fd = db.fracht_daten()

# ---------------------------------------------------------------- R1 manuell vs. automatisch, gleiche Eingaben
aid = beispiel_angebot.anlegen(db)
db.angebot_aendern(aid, "fracht_plz", "20095")
db.angebot_aendern(aid, "fracht_land", "DE")
db.angebot_aendern(aid, "fracht_auto", "ja")
auto = db.fracht_auto_aktualisieren(aid)
seite = fenster.angebot_oeffnen(aid)
seite.kopf["fracht_sendung"] = None
dlg = FrachtDialog(seite)
r = dlg.rechner
r.plz.setText("20095")
r.packvorschlag()
man = r.rechnen()
dlg.reject()
befund("R1", f"gleiche Sendung: automatisch {fracht.euro(auto['gesamt'])} mit {lht_kurz(auto['sendung']['lht'])}, "
             f"Fracht berechnen … {fracht.euro(man['gesamt'])} mit {lht_kurz(r.lht_eintraege())}")
r1_gleich = round(auto["gesamt"], 2) == round(man["gesamt"], 2)
befund("R1", "Beträge gleich" if r1_gleich else "Beträge VERSCHIEDEN")

# Standard-Ladungsträger teuer: beide Wege nehmen die günstigste Variante, nicht den Betriebsstandard (D-3)
db.einstellung_setzen("fracht_lht_standard", "IND")
auto_ind = db.fracht_auto_aktualisieren(aid)
seite = fenster.angebot_oeffnen(aid)
seite.kopf["fracht_sendung"] = None
dlg = FrachtDialog(seite)
r = dlg.rechner
r.plz.setText("20095")
r.packvorschlag()
man_ind = r.rechnen()
lht_man_ind = lht_kurz(r.lht_eintraege())
dlg.reject()
befund("R1b", f"Standard IND: automatisch {fracht.euro(auto_ind['gesamt'])} {lht_kurz(auto_ind['sendung']['lht'])}, "
              f"manuell {fracht.euro(man_ind['gesamt'])} {lht_man_ind}")
assert "IND" not in dict(lht_man_ind), "Rechner nimmt den günstigsten Träger, nicht den Standard"
befund("R1b", "BESTÄTIGT: beide Wege wählen die günstigste Ladung statt des Betriebsstandards (D-3 nicht umgesetzt)")

# ---------------------------------------------------------------- R2 Palettenschein ohne Packplan
a, pos, werte = ware_von(db, aid)
z = palettenschein.zusammenstellen(db, aid)
schein = sorted((p["lht_id"], 1) for p in z["packliste"]["paletten"])
schein_je = {}
for k_, _ in schein:
    schein_je[k_] = schein_je.get(k_, 0) + 1
fracht_lht = dict(lht_kurz(auto_ind["sendung"]["lht"]))
befund("R2", f"ohne Packplan, Standard IND: Palettenschein {schein_je}, Fracht {fracht_lht}")
r2_abw = schein_je != fracht_lht
befund("R2", "BESTÄTIGT: Palettenschein packt auf den Standard, die Fracht auf die günstigste Ladung"
       if r2_abw else "gleich")
db.einstellung_setzen("fracht_lht_standard", "EUR")

# ---------------------------------------------------------------- R3 Zusatzleistungen manuell vs. automatisch
seite = fenster.angebot_oeffnen(aid)
seite.kopf["fracht_sendung"] = None
dlg = FrachtDialog(seite)
r = dlg.rechner
r.plz.setText("20095")
r.packvorschlag()
gewaehlt = None
for zid, (chk, _spin) in r.leistungen.items():
    chk.setChecked(True)
    gewaehlt = zid
    break
e_l = r.rechnen()
dlg.uebernehmen()
d_man = fracht_angebot.daten(db.angebot(aid))
befund("R3", f"Fracht berechnen … mit Leistung {gewaehlt}: {fracht.euro(e_l['gesamt'])}, gespeichert "
             f"{d_man['sendung'].get('leistungen')}")
d_auto = db.fracht_auto_aktualisieren(aid)
befund("R3", f"danach automatisch neu berechnet: Leistungen {d_auto['sendung'].get('leistungen')}, "
             f"{fracht.euro(d_auto['gesamt'])}")
assert gewaehlt and d_man["sendung"].get("leistungen") and not d_auto["sendung"].get("leistungen")
befund("R3", "BESTÄTIGT: automatische Neuberechnung verwirft gewählte Zusatzleistungen still (leistungen={})")

# ---------------------------------------------------------------- R4 Packplan speichern, Staffel, Palettenschein
db.angebot_aendern(aid, "fracht_auto", None)
seite = fenster.angebot_oeffnen(aid)
seite.kopf["fracht_sendung"] = None
dlg = FrachtDialog(seite)
r = dlg.rechner
r.plz.setText("20095")
r.packvorschlag()
ed = r.packplan_dialog(stumm=True)
p1 = ed.plan["packstuecke"][0]
assert ed.verschieben_dialog(p1["inhalt"][0]["pos_id"], p1["id"], "__neu__", stueck=1)
assert ed.aktion("bestaetigen")
r.packplan_setzen(ed.plan)
assert dlg.uebernehmen()
a, pos, werte = ware_von(db, aid)
d = fracht_angebot.daten(a)
plan, erg, _ = fracht_angebot.packplan_der(d, pos, werte)
n_plan = len(plan["packstuecke"])
z = palettenschein.zusammenstellen(db, aid)
befund("R4", f"bestätigter Plan {n_plan} Packstücke; Palettenschein {len(z['packliste']['paletten'])} Packstücke, "
             f"Fracht-Ladung {lht_kurz(d['sendung']['lht'])}")
assert len(z["packliste"]["paletten"]) == n_plan
b, t, f_ = fracht_angebot.stufe(a, pos, werte)
befund("R4", f"Staffel gleiche Menge: {fracht.euro(b)} ({t}); Angebot {fracht.euro(a['fracht'])}")
pos2 = copy.deepcopy(pos)
for p in pos2:
    p["stueck"] = int(p["stueck"]) * 2
w2 = [rechnen.position_werte(p, a, db.kontext(), db.tabellen()) if aktiv(p) else None for p in pos2]
b2, t2, _ = fracht_angebot.stufe(a, pos2, w2)
d_nach = fracht_angebot.daten(db.angebot(aid))
assert d_nach["packplan"] == d["packplan"]
befund("R4", f"Staffel doppelte Menge: {fracht.euro(b2)} ({t2}); Ursprungsplan unverändert")
befund("R4", "Staffel mit anderer Menge rechnet automatisch (erwartet), Text nennt den Grund nicht"
       if "Packplan" not in t2 else "Staffel nennt den Packplan")

# ---------------------------------------------------------------- R5 Gewicht ändert sich, Menge gleich, Plan passt noch
pos3 = copy.deepcopy(pos)
w3 = copy.deepcopy(werte)
for w in w3:
    if w:
        w["gewicht"] = (w.get("gewicht") or 0) * 1.1
plan5, x5 = packplan.wirksam(d["packplan"], pos3, w3, fd["lht"], d.get("paletten"))
aend = packplan.rechnen(packplan.lesen(d["packplan"]), pos3, w3, fd["lht"], d.get("paletten"))["aenderungen"]
befund("R5", f"Gewicht +10 %: Plan wirksam={plan5 is not None}, erkannte Änderung {aend}")
if plan5 is not None and aend:
    befund("R5", "BESTÄTIGT: Änderung erkannt, aber nirgends angezeigt, solange der Plan noch passt")

# ---------------------------------------------------------------- R6 Mengenänderung im Angebot mit automatischer Fracht
db.angebot_aendern(aid, "fracht_auto", "ja")
a = db.angebot(aid)
pos = db.positionen(aid)
db.position_aendern(pos[0]["id"], "stueck", int(pos[0]["stueck"]) + 7)
geaendert = db.fracht_auto_nachfuehren(aid)
a6 = db.angebot(aid)
d6 = fracht_angebot.daten(a6)
befund("R6", f"Stückzahl +7, automatische Fracht nachgeführt={geaendert}: Feld {fracht.euro(a6['fracht'])}, "
             f"gespeicherter Text „{d6.get('text')}“, Hinweise {(d6.get('hinweise') or [])[:1]}")
befund("R6", "BESTÄTIGT: Plan veraltet, Betrag automatisch, Grund nicht gespeichert/angezeigt"
       if not any("veraltet" in h for h in d6.get("hinweise") or []) else "Grund sichtbar")
db.position_aendern(pos[0]["id"], "stueck", int(pos[0]["stueck"]))
db.angebot_aendern(aid, "fracht_auto", None)

# ---------------------------------------------------------------- R7 Angebot kopieren / neue Fassung
neu = db.angebot_kopieren(aid)
an, pn, wn = ware_von(db, neu)
dn = fracht_angebot.daten(an)
pl_n, _, grund_n = fracht_angebot.packplan_der(dn, pn, wn)
befund("R7", f"Kopie: Packplan übernommen={bool((dn or {}).get('packplan'))}, wirksam={pl_n is not None}, "
             f"Grund „{(grund_n or '')[:90]}“")

# ---------------------------------------------------------------- R8 Ladungsträger deaktiviert
lht2 = copy.deepcopy(fd["lht"])
for zl in lht2:
    if zl.get("lht_id") == "EUR":
        zl["aktiv"] = "nein"
a, pos, werte = ware_von(db, aid)
d = fracht_angebot.daten(a)
pl8, x8 = packplan.wirksam(d["packplan"], pos, werte, lht2, d.get("paletten"))
befund("R8", f"EUR deaktiviert: Plan auf EUR wirksam={pl8 is not None}")

# ---------------------------------------------------------------- R9 beschädigter Plan
d9 = dict(d, packplan="{kaputt")
pl9, _, g9 = fracht_angebot.packplan_der(d9, pos, werte)
befund("R9", f"beschädigter Plan: wirksam={pl9 is not None}, Grund={g9!r} (still automatisch)")

# ---------------------------------------------------------------- R10 altes Rezept palette_hand ohne Packplan
d10 = dict(d)
d10.pop("packplan", None)
d10["paletten"] = dict(d.get("paletten") or {}, palette_hand={"artikel": {str(pos[0]["id"]): {"allein": True}}})
s10, _, _, v10 = fracht_angebot.sendung_der_menge(d10, *fracht_angebot.ware(pos, werte)[:2], pos, werte)
befund("R10", f"altes Rezept: Staffel nutzt Rezept weiter (Ladung {lht_kurz(s10['lht'])}, {v10 or 'kein Vergleich'})")

# ---------------------------------------------------------------- R11 Packmittel und Sicherung aus dem Plan
a, pos, werte = ware_von(db, aid)
pm = fracht_angebot.packmittel(a, pos, werte)
befund("R11", f"Packmittel mit Plan: {fracht.euro(pm.get('gesamt') if pm else None)} "
              f"({len((pm or {}).get('zeilen') or [])} Zeilen)")

# ---------------------------------------------------------------- R12 Tarifkopie: Rechner live, Staffel Kopie
befund("R12", "Fracht berechnen …/Automatik rechnen mit fracht.rechnen (aktuelle Tarife), Staffel und Nachführen "
              "mit fracht.nachrechnen (Tarifkopie): gewollt (Tarifänderung ändert altes Angebot nicht)")

print(json.dumps({"befunde": len(ERG)}))
print("Nachstellung C-2026-004 Phase 0 fertig.")
