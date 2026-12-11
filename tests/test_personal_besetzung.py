"""Paket B mannloser Betrieb/Personal (Patrick 11.12.2026): Personen und Helfer je Arbeitsschritt, Besetzung der
Maschine (Standard 1 Bediener, 0 Helfer), Personalanteil des Maschinensatzes im Snapshot, Hinweise auf mögliche
Doppelzählung. Ohne neue Angaben rechnet jedes Angebot bitgleich wie bisher.

Aufruf: python tests/test_personal_besetzung.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import copy
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import angebot_check, rechnen, stundensatz  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

EPS = 1e-9


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ B1 Stundensatz-Ermittlung mit Besetzung
M = dict(satz_art="ermittelt", anschaffung=600000, nutzungsdauer=10, flaeche=100, instandhaltung=3, wartung=10000,
         leistung_kw=30, verschleiss=5, bediener_anteil=100, last_anteil=60, schicht_stunden=16)
E = {}
vorher = stundensatz.ermitteln(M, E)
assert abs(vorher - 114.10984848484847) < EPS
assert stundensatz.bediener(M) == 1 and stundensatz.helfer(M) == 0, "Standard 1 Bediener, 0 Helfer"
assert stundensatz.ermitteln(dict(M, bediener=1, helfer=0), E) == vorher, "ausdrücklich 1/0 = bitgleich"
assert [z[0] for z in stundensatz.posten(M, E)[0]].count("Helfer") == 0
assert abs(stundensatz.personal_je_h(M, E) - 47.5) < EPS                 # 38 €/h × 100 % × 1,25
mit_helfer = stundensatz.ermitteln(dict(M, helfer=1), E)
assert abs(mit_helfer - vorher - 40.0) < EPS                             # 32 €/h × 100 % × 1,25
assert abs(stundensatz.ermitteln(dict(M, bediener=2), E) - vorher - 47.5) < EPS
assert stundensatz.personal_je_h(dict(stundensatz=120), E) is None, "Satz von Hand: Personalanteil unbekannt"
assert stundensatz.personal_je_h(dict(stundensatz=120, satz_bediener=45), E) == 45.0
ok(f"B1 Ermittlung: Standard 1 Bediener {vorher:.2f} €/h (davon Personal 47,50), mit Helfer {mit_helfer:.2f}, "
   "Satz von Hand ohne Angabe unbekannt")

# ------------------------------------------------------------------ B2 Personen und Helfer je Arbeitsschritt
zb = dict(maschine=dict(stundensatz=114.11), saetze={"Rüstpersonal": 38.0, "Helfer": 32.0},
          schritte=[dict(schritt="Prüfen", satz="Rüstpersonal", art="Personal", parallel="nein", ruestzeit=0,
                         zeit=600, bezug="Position")])
eins = rechnen.weitere_schritte(zb, 10, 3, {}, 1)[0]
assert eins["satz"] == 38.0 and "personen" not in eins, "ohne Angabe: eine Person, Zeile wie bisher"
zb2 = copy.deepcopy(zb)
zb2["schritte"][0].update(personen=1, helfer=1, satz_helfer="Helfer")
zwei = rechnen.weitere_schritte(zb2, 10, 3, {}, 1)[0]
assert zwei["satz"] == 70.0 and zwei["personen"] == 1 and zwei["helfer"] == 1
p = dict(profil_id="QR 40x40x3", stueck=10)
k1, k2 = eins["teil"](p, 10) * 10, zwei["teil"](p, 10) * 10
assert abs(k1 - 6.3333333333) < 1e-6 and abs(k2 - 11.6666666667) < 1e-6, (k1, k2)
zb3 = copy.deepcopy(zb)
zb3["schritte"][0].update(helfer=1)                                     # Helfer ohne eigenen Satz: Satz des Schritts
assert rechnen.weitere_schritte(zb3, 10, 3, {}, 1)[0]["satz"] == 76.0
ok(f"B2 10 min Bediener + Helfer: 20 Personenminuten, 10 min verstrichen, {k2:.2f} € (statt doppelte Zeit "
   f"{2 * k1:.2f} €)")

# ------------------------------------------------------------------ B3 im Angebot: bitgleich, Kosten, Kennzahlen
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
a = db.angebot_neu(dict(kunde="Test", kundennr="4711"))
for pos, profil, laenge, stueck in ((10, "QR 40x40x3", 800, 4), (20, "RR 48,3x2,6", 1000, 10)):
    db.position_neu(a, dict(pos=pos, artikel=f"T{pos}", profil_id=profil, werkstoff_id="S235-10219", laenge=laenge,
                            stueck=stueck, schneidweg=320, einstiche=2))
s = fenster.angebot_oeffnen(a)
assert s.optimieren()


def rechnung():
    return rechnen.kalkulation(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst)[1]


def schritt(summen, name):
    return next(z for z in summen["zeiten"] if z["schritt"] == name)


zb = s.kopf["zeitbasis"]
assert "personal_hinweise" not in rechnung()
ohne = rechnung()
alt = copy.deepcopy(zb)                                    # Snapshot wie vor Paket B: ohne die neuen Felder
for z in alt["schritte"]:
    for n in ("personen", "helfer", "satz_helfer"):
        z.pop(n, None)
for n in ("bediener", "helfer", "satz_personal"):
    alt["maschine"].pop(n, None)
summen_alt = rechnen.kalkulation(dict(s.kopf, zeitbasis=alt), s.positionen, s.ergebnis, s.k, s.tabellen,
                                 s.einst)[1]
assert summen_alt["verkauf"] == ohne["verkauf"] and summen_alt["zeiten"] == ohne["zeiten"]
for z in zb["schritte"]:
    if z["schritt"] == "Qualitätskontrolle":
        z.update(zeit=600.0, bezug="Position", parallel="nein", personen=1, helfer=1)
db.zeitbasis_speichern(a, zb)
s.neu_laden()
mit = rechnung()
q = schritt(mit, "Qualitätskontrolle")
satz_q = s.kopf["zeitbasis"]["saetze"]["Qualitätskontrolle"]
assert q["helfer"] == 1 and abs(q["satz"] - 2 * satz_q) < EPS and abs(q["personen_min"] - 2 * q["gesamt_min"]) < EPS
assert abs(q["kosten"] - q["gesamt_min"] / 60 * 2 * satz_q) < EPS and "1 Helfer" in q["formel"]
k = rechnen.zeit_summen(mit["zeiten"], mit.get("teile"))
assert abs(k["helfer_min"] - q["gesamt_min"]) < EPS and abs(k["personen_min"] - k["personal_min"] - q["gesamt_min"]) < EPS
assert abs(k["durchlauf_min"] - rechnen.zeit_summen(ohne["zeiten"])["durchlauf_min"] - q["gesamt_min"]) < EPS, \
    "Durchlauf zählt die verstrichene Zeit einmal"
assert "Personenzeit" in rechnen.zeiten_text(k)
satz_text = rechnen.schritt_texte(q)[4]                  # Paket E: Satz der Besetzung, Bearbeiten nimmt den Einzelsatz
assert satz_text.startswith(rechnen.zahl(q["satz"], 2) + " (1 × ") and "Qualitätskontrolle + 1 Helfer × " in satz_text
assert rechnen.schritt_texte(schritt(ohne, "Qualitätskontrolle"))[4].endswith("(Qualitätskontrolle)")
ok(f"B3 Angebot: ohne Angaben bitgleich (auch alter Snapshot); Qualitätskontrolle {q['gesamt_min']:.0f} min mit Helfer "
   f"= {q['personen_min']:.0f} Personenminuten, Kosten {q['kosten']:.2f} €")

# ------------------------------------------------------------------ B4 Hinweise Doppelzählung
zb = s.kopf["zeitbasis"]
zb["maschine"]["satz_personal"] = 47.5
for z in zb["schritte"]:
    if z["schritt"] == "Materialbereitstellung":
        z.update(zeit=60.0, bezug="Stange", parallel="ja")
db.zeitbasis_speichern(a, zb)
s.neu_laden()
h = rechnung().get("personal_hinweise") or []
assert len(h) == 2 and "doppelt bezahlt" in h[0] and "Auflegen der Stange" in h[1], h
pkt = angebot_check.punkte(s.kopf, s.positionen, ["OK"] * len(s.positionen), "aktuell", rechnung())
assert sum(1 for x in pkt if x.art == angebot_check.HINWEIS and "doppelt bezahlt" in x.text) == 1
zb["maschine"]["satz_personal"] = None                        # Satz von Hand ohne Angabe: kein D1
db.zeitbasis_speichern(a, zb)
s.neu_laden()
assert len(rechnung().get("personal_hinweise") or []) == 1
ok("B4 Hinweise: paralleler Personalschritt bei Bediener im Maschinensatz (D1), Materialbereitstellung je Stange "
   "neben Stangenwechsel (D2); nur Hinweis im Angebots-Check")

# ------------------------------------------------------------------ B5 Snapshot der Maschine
vorgabe = db.zeitbasis_vorgabe(s.kopf.get("maschine"))["maschine"]
assert "bediener" in vorgabe and "helfer" in vorgabe and "satz_personal" in vorgabe
from rohrlaser.stammdaten import ARBEITSSCHRITTE, MASCHINEN  # noqa: E402
assert {"personen", "helfer", "satz_helfer"} <= {f.name for f in ARBEITSSCHRITTE.felder}
assert {"bediener", "helfer", "satz_bediener"} <= {f.name for f in MASCHINEN.felder}
ok("B5 Snapshot enthält Besetzung und Personalanteil des Maschinensatzes")
print("OK: Personal und Besetzung (Paket B)")
