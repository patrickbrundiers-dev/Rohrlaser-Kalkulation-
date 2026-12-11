"""Paket D Materialvorbereitung (Patrick 11.12.2026): Auspacken der Lieferstangen nach Werkstoff-Kategorie,
Oberfläche und Verpackung (Materialstamm). Edelstahl K240 mit Schutzfolie → „Auspacken und Schutzfolie abziehen“,
Aluminium mit Papier → eigener Schritt, unbekannte Verpackung → kein Wert, Zeit je Stange und Bund (nie je Teil),
Kosten nach Länge auf die Teile, Snapshot, Hinweis neben Materialbereitstellung. Ohne Angaben bitgleich.

Aufruf: python tests/test_materialvorbereitung.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import copy
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.stammdaten import beispiel_materialvorbereitung  # noqa: E402

EPS = 1e-6


def ok(text):
    print("OK    ", text)


regeln = beispiel_materialvorbereitung()
k240 = rechnen.vorbereitung_regel(regeln, "Edelstahl", "K240", "Schutzfolie")
assert k240["regel"] == "Edelstahl K240 – Auspacken und Schutzfolie abziehen" and "nicht aufbringen" in k240["bemerkung"]
assert rechnen.vorbereitung_regel(regeln, "Aluminium", "", "Papier")["regel"].startswith("Aluminiumrohr – Auspacken")
assert rechnen.vorbereitung_regel(regeln, "Edelstahl", "K240", None) is None, "unbekannt: kein Wert"
assert rechnen.vorbereitung_regel(regeln, "Edelstahl", "", "Schutzfolie") is None, "Regel K240 nur für K240"
allg = dict(regeln[0], regel="Edelstahl Folie allgemein", oberflaeche=None)
assert rechnen.vorbereitung_regel(regeln + [allg], "Edelstahl", "K240", "Schutzfolie")["regel"] == k240["regel"]
assert rechnen.vorbereitung_regel(regeln + [allg], "Edelstahl", "K320", "Schutzfolie")["regel"] == allg["regel"]
ok("D1 Regeln: K240+Folie → Folie abziehen, Alu+Papier eigener Schritt, unbekannt nichts, genaueste Regel zuerst")

app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
assert len(db.zeilen("materialvorbereitung")) == 2
fenster = Hauptfenster(db, tmp, stumm=True)
a = db.angebot_neu(dict(kunde="Test", kundennr="4711"))
db.position_neu(a, dict(pos=10, artikel="T10", profil_id="RR 42,4x2,0", werkstoff_id="1.4301", oberflaeche="K240",
                        laenge=1450, stueck=40, schneidweg=200, einstiche=1))
db.position_neu(a, dict(pos=20, artikel="T20", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=900,
                        stueck=10, schneidweg=200, einstiche=1))
s = fenster.angebot_oeffnen(a)
assert s.optimieren()
assert len(s.kopf["zeitbasis"]["vorbereitung"]) == 2, "Regeln im Snapshot"


def rechnung(tabellen=None, zb=None):
    kopf = dict(s.kopf, zeitbasis=zb) if zb is not None else s.kopf
    return rechnen.kalkulation(kopf, s.positionen, s.ergebnis, s.k, tabellen or s.tabellen, s.einst)


z0, basis = rechnung()
assert not any(z.get("vorbereitung") for z in basis["zeiten"]), "ohne Verpackung im Materialstamm nichts"
tab = copy.deepcopy(s.tabellen)
tab["material_verpackung"] = list(tab.get("material_verpackung") or []) + [
    dict(profil_id="RR 42,4x2,0", werkstoff_id="1.4301", oberflaeche="K240", verpackung="Schutzfolie")]
zeilen, mit = rechnung(tab)
v = [z for z in mit["zeiten"] if z.get("vorbereitung")]
n = sum(1 for st in s.ergebnis["stangen"] if st["werkstoff"] == "1.4301")
assert len(v) == 1 and v[0]["menge"] == n and "Schutzfolie abziehen" in v[0]["schritt"] and "Schätzwert" in v[0]["quelle"]
assert abs(v[0]["gesamt_min"] - (5 + 3 * n)) < EPS, (v[0]["gesamt_min"], n)
satz = s.kopf["zeitbasis"]["saetze"]["Rüstpersonal"]
assert abs(v[0]["kosten"] - (5 + 3 * n) / 60 * satz) < EPS
umgelegt = sum(z["arbeit_teil"] * z["stueck"] for z in zeilen if z) - sum(z["arbeit_teil"] * z["stueck"] for z in z0 if z)
assert abs(umgelegt - v[0]["kosten"]) < 1e-6 and mit["verkauf"] > basis["verkauf"]
qr = [z for z, p in zip(zeilen, s.positionen) if z and p["profil_id"] == "QR 40x40x3"]
qr0 = [z for z, p in zip(z0, s.positionen) if z and p["profil_id"] == "QR 40x40x3"]
assert qr[0]["arbeit_teil"] == qr0[0]["arbeit_teil"], "anderes Material trägt nichts"
ok(f"D2 K240 mit Folie: {n} Stangen, ein Bund: 5 min + {n} × 3 min = {v[0]['gesamt_min']:.0f} min, "
   f"{v[0]['kosten']:.2f} € auf die 40 Teile (nicht 40 × 3 min)")

tab["material_ve"] = list(tab.get("material_ve") or []) + [
    dict(profil_id="RR 42,4x2,0", werkstoff_id="1.4301", lieferant="X", ve_stangen=4, bevorzugt="ja")]
v = [z for z in rechnung(tab)[1]["zeiten"] if z.get("vorbereitung")][0]
assert v["n_ruest"] == math.ceil(n / 4) and abs(v["gesamt_min"] - (5 * math.ceil(n / 4) + 3 * n)) < EPS
ok(f"D3 Verpackungseinheit 4 Stangen: {v['n_ruest']} Bunde × 5 min + {n} × 3 min")

alt = copy.deepcopy(s.kopf["zeitbasis"])
alt.pop("vorbereitung")
assert rechnung(tab, alt)[1]["verkauf"] == basis["verkauf"], "Snapshot vor Paket D: keine Vorbereitung"
ok("D4 älterer Snapshot ohne Regeln rechnet wie bisher")

zb = copy.deepcopy(s.kopf["zeitbasis"])
for z in zb["schritte"]:
    if z["schritt"] == "Materialbereitstellung":
        z.update(zeit=30.0, bezug="Stange")
h = rechnung(tab, zb)[1].get("personal_hinweise") or []
assert any("Auspacken nicht zusätzlich" in x for x in h) and not any("doppelt bezahlt" in x and "abziehen" in x for x in h)
ok("D5 Hinweis bei Materialbereitstellung neben Materialvorbereitung; kein Bediener-Hinweis für die Vorbereitung")

# Abnahme C21: eine Änderung auf der Seite Zeiten bleibt im Angebot (Snapshot), die Stammdaten bleiben
from rohrlaser.zeiten_seite import ZeitenSeite  # noqa: E402

tab6 = copy.deepcopy(s.tabellen)
tab6["material_verpackung"] = [dict(profil_id="RR 42,4x2,0", werkstoff_id="1.4301", oberflaeche="K240",
                                    verpackung="Schutzfolie")]
v6 = [z for z in rechnung(tab6)[1]["zeiten"] if z.get("vorbereitung")][0]
assert v6["vorbereitung_regel"] == k240["regel"]
zs = ZeitenSeite(s)
zs.aendern(v6, 4, 120.0)                                   # 2 min je Stange statt 3
zs.aendern(dict(v6), 3, 8.0)                              # 8 min je Bund statt 5
r6 = next(x for x in db.angebot(a)["zeitbasis"]["vorbereitung"] if x["regel"] == k240["regel"])
assert (r6["zeit_stange"], r6["ruestzeit"]) == (120.0, 8.0), r6
v7 = [z for z in rechnung(tab6)[1]["zeiten"] if z.get("vorbereitung")][0]
assert abs(v7["gesamt_min"] - (8 + 2 * n)) < EPS, v7["gesamt_min"]
assert next(x for x in db.zeilen("materialvorbereitung") if x["regel"] == k240["regel"])["zeit_stange"] == 180
ok(f"D6 Änderung auf der Seite Zeiten bleibt im Angebot: 8 min + {n} × 2 min = {v7['gesamt_min']:.0f} min; "
   "Stammdaten unverändert")
print("OK: Materialvorbereitung (Paket D)")
