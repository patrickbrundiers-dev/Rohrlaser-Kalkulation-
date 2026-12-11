"""Paket C mannloser Betrieb (Patrick 11.12.2026): Betriebsart je Maschine auf der vorhandenen mannlosen Laufzeit
(J3, preisschicht). Leer = J3 wie bisher (bitgleich), „Bediener erforderlich“ = nie mannlos, „mannlos freigegeben“ =
nur Schneiden/Einstechen/Ecken/Verfahren mannlos, Nebenzeit und Anlaufzeit gebunden, Satz ohne Personalanteil,
Grenze je Lauf, ohne bekannten Personalanteil konservativ. Rechnet mit dem Snapshot des Angebots.

Aufruf: python tests/test_mannlos_betrieb.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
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

from rohrlaser import rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.stammdaten import BETRIEB_BEDIENER, BETRIEB_MANNLOS, MASCHINEN  # noqa: E402

EPS = 1e-6


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
a = db.angebot_neu(dict(kunde="Test", kundennr="4711"))
for pos, profil, laenge, stueck in ((10, "QR 40x40x3", 800, 40), (20, "RR 48,3x2,6", 1000, 60)):
    db.position_neu(a, dict(pos=pos, artikel=f"T{pos}", profil_id=profil, werkstoff_id="S235-10219", laenge=laenge,
                            stueck=stueck, schneidweg=320, einstiche=2))
s = fenster.angebot_oeffnen(a)
assert s.optimieren()
zb0 = copy.deepcopy(s.kopf["zeitbasis"])
assert {"betriebsart", "mannlos_ab", "mannlos_satz", "mannlos_max_h", "mannlos_freigabe"} <= set(zb0["maschine"])
assert {"betriebsart", "mannlos_max_h", "mannlos_freigabe"} <= {f.name for f in MASCHINEN.felder}


FREIGABE = "Betriebsleitung 10.12.2026, Lader voll, Brandschutz geprüft"


def rechnung(**maschine):
    if maschine.get("betriebsart") == BETRIEB_MANNLOS:
        maschine.setdefault("mannlos_freigabe", FREIGABE)      # Abnahme A6: ohne Eintrag nie mannlos
    zb = copy.deepcopy(zb0)
    zb["maschine"].update(maschine)
    return rechnen.kalkulation(dict(s.kopf, zeitbasis=zb), s.positionen, s.ergebnis, s.k, s.tabellen, s.einst)


z0, basis = rechnung()
assert not basis.get("mannlos")
alt = copy.deepcopy(zb0)                       # Snapshot ohne Betriebsart (vor Paket C): J3 wie bisher
for n in ("betriebsart", "mannlos_ab", "mannlos_satz", "mannlos_max_h"):
    alt["maschine"].pop(n)
summen_alt = rechnen.kalkulation(dict(s.kopf, zeitbasis=alt), s.positionen, s.ergebnis, s.k, s.tabellen, s.einst)[1]
assert summen_alt["verkauf"] == basis["verkauf"]
ok(f"C1 ohne Betriebsart bitgleich ({basis['verkauf']:.2f} €)")

for w in (dict(betriebsart=BETRIEB_BEDIENER, mannlos_ab=0, mannlos_satz=10),
          dict(betriebsart=BETRIEB_MANNLOS, mannlos_ab=None, satz_personal=47.5),
          dict(betriebsart=BETRIEB_MANNLOS, mannlos_ab=0, satz_personal=None),
          dict(betriebsart=BETRIEB_MANNLOS, mannlos_ab=0, satz_personal=47.5, mannlos_freigabe=" ")):
    assert rechnung(**w)[1]["verkauf"] == basis["verkauf"], w
ok("C2 Bediener erforderlich, Freigabe ohne gebundene Zeit, Satz von Hand ohne Personalanteil und ohne eingetragene "
   "Freigabe (Abnahme A6): wie mit Bediener")

zeilen, frei = rechnung(betriebsart=BETRIEB_MANNLOS, mannlos_ab=0, satz_personal=47.5)
aktiv = [z for z in zeilen if z and z.get("stueck")]
laser_h = sum(z["laser_netto"] * z["stueck"] for z in aktiv) / 3600
neben_h = sum(z["laser_netto"] * z["stueck"] * rechnen.bausteine(z)["neben"] / sum(rechnen.bausteine(z).values())
              for z in aktiv) / 3600
assert neben_h > 0 and abs(frei["mannlos_h"] - (laser_h - neben_h)) < EPS
assert abs(frei["mannlos_satz"] - (basis["satz_laser"] - 47.5)) < EPS
assert frei["verkauf"] < basis["verkauf"] and abs(frei["mannlos_gebunden_h"] - neben_h) < EPS
ok(f"C3 freigegeben: Laser {laser_h * 60:.1f} min, davon Nebenzeit gebunden {neben_h * 60:.1f} min, mannlos "
   f"{frei['mannlos_h'] * 60:.1f} min mit {frei['mannlos_satz']:.2f} €/h; Preis {basis['verkauf']:.2f} → "
   f"{frei['verkauf']:.2f} €")

ab = frei["mannlos_h"] / 2
_, halb = rechnung(betriebsart=BETRIEB_MANNLOS, mannlos_ab=ab, satz_personal=47.5)
assert abs(halb["mannlos_h"] - frei["mannlos_h"] / 2) < EPS
_, grenze = rechnung(betriebsart=BETRIEB_MANNLOS, mannlos_ab=0, satz_personal=47.5, mannlos_max_h=0.01)
assert abs(grenze["mannlos_h"] - 0.01) < EPS
_, zu_viel = rechnung(betriebsart=BETRIEB_MANNLOS, mannlos_ab=laser_h * 2, satz_personal=47.5)
assert zu_viel["verkauf"] == basis["verkauf"]
_, satz = rechnung(betriebsart=BETRIEB_MANNLOS, mannlos_ab=0, mannlos_satz=50.0)
assert abs(satz["mannlos_satz"] - 50.0) < EPS
ok("C4 gebundene Anlaufzeit je Lauf, Grenze je Lauf, Mannloszeit nie über der fähigen Laserzeit, eigener Satz")

m = s.k.maschinen[s.kopf["maschine"]]
vorher = dict(m)
m.update(betriebsart=BETRIEB_MANNLOS, mannlos_ab=0, mannlos_satz=1.0, mannlos_freigabe=FREIGABE)   # später geändert
assert rechnung()[1]["verkauf"] == basis["verkauf"], "Snapshot gilt, nicht die geänderte Maschine"
m.clear()
m.update(vorher)
ok("C5 Angebot rechnet mit seinem Snapshot, spätere Änderungen an der Maschine wirken nicht")

# Paket E: Anzeige (Zeiten-Seite, internes PDF), ohne Mannlos und Besetzung unverändert
from rohrlaser import pdf  # noqa: E402
from rohrlaser.zeiten_seite import ZeitenSeite, besetzung  # noqa: E402

k0 = rechnen.zeit_summen(basis["zeiten"], basis.get("teile"))
assert rechnen.zeiten_text(k0, basis) == rechnen.zeiten_text(k0) and "mannlos" not in rechnen.zeiten_text(k0, basis)
assert rechnen.mannlos_text(basis) == "" and pdf._besetzung_text(dict(s.kopf, zeitbasis=zb0)) == ""
assert not any("annlos" in a for a, _ in pdf.kennzahlen(dict(s.kopf, zeitbasis=zb0), basis, s.einst))
kf = rechnen.zeit_summen(frei["zeiten"], frei.get("teile"))
assert f"davon mannlos {rechnen.zeit_text(frei['mannlos_h'] * 60)}" in rechnen.zeiten_text(kf, frei)
assert "beim Bediener" in rechnen.mannlos_text(frei)
mann = dict(rechnen.kostenarten(frei, s.einst)[i][::2] for i, (_, n, _) in enumerate(rechnen.KOSTENARTEN)
            if n == "mannlos")
assert any("h Laser beim Bediener" in t for t in mann), mann
zb_e = copy.deepcopy(zb0)
zb_e["maschine"].update(betriebsart=BETRIEB_MANNLOS, mannlos_ab=0, satz_personal=47.5, helfer=1,
                        mannlos_freigabe=FREIGABE)
kz = dict(pdf.kennzahlen(dict(s.kopf, zeitbasis=zb_e), frei, s.einst))
assert kz["Besetzung der Maschine"] == "1 Bediener + 1 Helfer · mannlos freigegeben", kz
assert kz["Mannlose Laufzeit"] == rechnen.mannlos_text(frei)
assert besetzung(dict(art="Personal")) == "" and besetzung(dict(personen=2, helfer=1)) == ", 2 Personen + 1 Helfer"
zs = ZeitenSeite(s)
zs.setzen(frei)
assert "davon mannlos" in zs.summen.text()
zs.setzen(basis)
assert "davon mannlos" not in zs.summen.text() and "Personenzeit" not in zs.summen.text()
ok("E1 Anzeige: Zeiten-Seite und internes PDF zeigen mannlose Laufzeit, Bediener-Laserzeit und Besetzung nur bei "
   "Angaben; ohne Angaben wie bisher")
print("OK: Mannloser Betrieb (Paket C, Anzeige Paket E)")
