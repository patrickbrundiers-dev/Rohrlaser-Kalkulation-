"""Test: Vertrauensstatus der Fracht (C-2026-004 P2, Freigabe Patrick 05.12.2026).

Jeder Frachtbetrag sagt, wie belastbar er ist: Vertragspreis, Berechnet, Richtwert, Unvollständig, Manuell bestätigt –
mit Grund, im Angebot, in der Staffelspalte Fracht und in der Angebotsakte. Nur synthetische Daten.
"""
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import fracht_angebot as fa  # noqa: E402
from rohrlaser import pdf, rechnen  # noqa: E402
from rohrlaser.angebot import aktiv  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.fracht_seite import FrachtDialog  # noqa: E402
from rohrlaser.staffel_seite import fracht_text  # noqa: E402


def ok(text):
    print("OK    ", text)


# ---------------------------------------------------------------- Regeln ohne Datenbank
def kopf(modus, d=None, fracht=None):
    return dict(fracht_modus=modus, fracht_sendung=json.dumps(d) if d is not None else None, fracht=fracht)


def snap(**tarif):
    return dict(tarif=dict(dict(tarif_id="T1", bezeichnung="Spedition A"), **tarif))


assert fa.tarif_status(snap(tarifart="Kundentarif"))[0] == fa.VERTRAGSPREIS
assert fa.tarif_status(snap(kundennr="10001"))[0] == fa.VERTRAGSPREIS
assert fa.tarif_status(snap(tarifart="Rahmenvertrag"))[0] == fa.VERTRAGSPREIS
assert fa.tarif_status(snap(tarifart="Standardtarif"))[0] == fa.BERECHNET_STATUS
assert fa.tarif_status(snap(tarifart="Sondertarif"))[0] == fa.BERECHNET_STATUS
assert fa.tarif_status(snap(tarif_id="RW-PALETTE", bemerkung="RICHTWERT Recherche"))[0] == fa.RICHTWERT_STATUS
assert fa.tarif_status(snap(tarif_id="BEISPIEL-1"))[0] == fa.RICHTWERT_STATUS
assert fa.tarif_status(snap(basis="Schätzwert"))[0] == fa.RICHTWERT_STATUS     # Basis wie fracht_vergleich.preisart
assert fa.tarif_status(snap(basis="Richtwert", tarifart="Standardtarif"))[0] == fa.RICHTWERT_STATUS
ok("Tarif: Kundentarif/Rahmenvertrag = Vertragspreis, Standard/Sonder = Berechnet, Richtwert/Beispiel = Richtwert")

assert fa.vertrauen(kopf(fa.MANUELL, fracht=120.0))["status"] == fa.BESTAETIGT_STATUS
assert fa.vertrauen(kopf(fa.MANUELL)) is None                       # keine Fracht eingetragen
assert fa.vertrauen(kopf(fa.KEINE)) is None and fa.vertrauen(kopf(fa.ENTHALTEN)) is None
assert fa.vertrauen(kopf(fa.BERECHNET, dict(snapshot=None, gesamt=0.0))) is None       # unfrei / ab Werk
v = fa.vertrauen(kopf(fa.BERECHNET, dict(fehler="Ziel-PLZ fehlt")))
assert v == dict(status=fa.UNVOLLSTAENDIG, grund="Ziel-PLZ fehlt"), v
assert fa.vertrauen(kopf(fa.BERECHNET))["status"] == fa.UNVOLLSTAENDIG
d = dict(snapshot=snap(tarifart="Kundentarif"), gesamt=80.0)
assert fa.vertrauen(kopf(fa.BERECHNET, d))["status"] == fa.VERTRAGSPREIS
v = fa.vertrauen(kopf(fa.BERECHNET, dict(d, korrektur=dict(betrag=-10.0, begruendung="Absprache Spedition"))))
assert v == dict(status=fa.BESTAETIGT_STATUS, grund="Korrektur von Hand: Absprache Spedition"), v
assert "Status: Vertragspreis" in fa.status_html(fa.vertrauen(kopf(fa.BERECHNET, d))) and fa.status_html(None) == ""
ok("Modus: von Hand = Manuell bestätigt, Fehler = Unvollständig, Korrektur mit Begründung = Manuell bestätigt, "
   "keine Fracht = kein Status")

# Gewicht und Maße fehlen
P = [dict(id=1, pos=10, artikel="A1", stueck=5, laenge=900), dict(id=2, pos=20, artikel="A2", stueck=3, laenge=700)]
W = [dict(gewicht=2.0, profil_abm=("Quadratrohr", 40.0, 40.0, 2.0)), dict(gewicht=None, profil_abm=None)]
v = fa.vertrauen(kopf(fa.BERECHNET, d), P, W)
assert v["status"] == fa.UNVOLLSTAENDIG and "Gewicht fehlt bei Pos. 20" in v["grund"] and \
    "Maße fehlen bei Pos. 20" in v["grund"], v
W2 = [W[0], dict(gewicht=1.0, profil_abm=("Quadratrohr", 30.0, 30.0, 2.0))]
assert fa.vertrauen(kopf(fa.BERECHNET, d), P, W2)["status"] == fa.VERTRAGSPREIS
ok("Gewicht oder Maße fehlen: Unvollständig mit Positionsnummer")

# ---------------------------------------------------------------- im Programm (Richtwerte, Packplan, Staffel)
app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
db.einstellung_setzen("absender_plz", "33129")
db.einstellung_setzen("palette_packkern", "ja")
db.fracht_richtwerte_laden("33129")
fenster = Hauptfenster(db, stumm=True)
fenster.resize(1300, 900)

aid = beispiel_angebot.anlegen(db)
db.angebot_aendern(aid, "fracht_plz", "20095")
db.angebot_aendern(aid, "fracht_land", "DE")
db.angebot_aendern(aid, "fracht_auto", "ja")
db.fracht_auto_aktualisieren(aid)


def ware_von(aid):
    a = db.angebot(aid)
    pos = db.positionen(aid)
    return a, pos, [rechnen.position_werte(p, a, db.kontext(), db.tabellen()) if aktiv(p) else None for p in pos]


a, pos, werte = ware_von(aid)
v = fa.vertrauen(a, pos, werte)
assert v["status"] == fa.RICHTWERT_STATUS and "Richtwert" in v["grund"], v
x = fa.stufe_details(a, pos, werte)
assert x["status"]["status"] == fa.RICHTWERT_STATUS
assert "Status Richtwert" in pdf.fracht_text(a, dict(fracht_modus=fa.BERECHNET, fracht=a["fracht"]))
# Kalkulations-PDF: Status mit Positionen vom Aufrufer (fehlende Maße, Packplan) geht vor dem Status nach Tarif
t = pdf.fracht_text(a, dict(fracht_modus=fa.BERECHNET, fracht=a["fracht"],
                            fracht_status=dict(status=fa.UNVOLLSTAENDIG, grund="Maße fehlen bei Pos. 20")))
assert "Status Unvollständig (Maße fehlen bei Pos. 20)" in t and "Status Richtwert" not in t, t
ok(f"Richtwert-Tarife: Status Richtwert ({v['grund']}), auch in Stufe und Angebotsakte")

# Packplan bestätigen, dann Stückzahl ändern: Angebot Unvollständig, Staffel mit anderer Menge nicht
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
a, pos, werte = ware_von(aid)
assert fa.vertrauen(a, pos, werte)["status"] == fa.RICHTWERT_STATUS
pos2 = copy.deepcopy(pos)
for p in pos2:
    p["stueck"] = int(p["stueck"]) * 2
w2 = [rechnen.position_werte(p, a, db.kontext(), db.tabellen()) if aktiv(p) else None for p in pos2]
v = fa.vertrauen(a, pos2, w2)
assert v["status"] == fa.UNVOLLSTAENDIG and "Packplan gilt für andere Stückzahlen" in v["grund"], v
assert fa.vertrauen(a, pos2, w2, stufe=True)["status"] == fa.RICHTWERT_STATUS
assert fa.stufe_details(a, pos2, w2)["status"]["status"] == fa.RICHTWERT_STATUS
d9 = dict(fa.daten(a), packplan="{kaputt")
v = fa.vertrauen(dict(a, fracht_sendung=json.dumps(d9)), pos, werte, stufe=True)
assert v["status"] == fa.UNVOLLSTAENDIG and "beschädigt" in v["grund"], v
ok("Packplan passt nicht zu den Stückzahlen des Angebots: Unvollständig; Staffelmenge: normal; beschädigt: "
   "Unvollständig")

# Staffelspalte Fracht zeigt den Status, Kopfbereich des Angebots ebenso
zeilen = [dict(menge=10, fracht_info=dict(betrag=115.0, ladung="1 × EUR", versand="Palette",
                                          status=dict(status=fa.RICHTWERT_STATUS, grund="RW")))]
assert fracht_text(zeilen).endswith(" · Richtwert"), fracht_text(zeilen)
assert fracht_text([dict(menge=10, fracht_info=dict(betrag=115.0, ladung="1 × EUR", versand="Palette"))]) \
    == "115,00 € · 1 × EUR (Palette) · 11,50 €/Stk."
seite = fenster.angebot_oeffnen(aid)
labels = [w.text() for w in seite.findChildren(QLabel) if "Status: " in (w.text() or "")]
assert any("Status: Richtwert" in t for t in labels), labels[:3]
ok("Staffelspalte Fracht endet mit dem Status; Angebot zeigt „Status: Richtwert“ unter der Fracht")
print("OK: Vertrauensstatus der Fracht (C-2026-004 P2)")
