"""Befunde aus dem Sonderfunktionen-Test auf Patricks Laptop (29.11.2026):

- S1 Preisleiter: Preisuntergrenzen als Angebotspreis vor Skonto (langfristig = Gewinn 0, vorher −Skonto)
- S2 Zielpreis wird exakt getroffen (Gewinnsatz nicht auf 0,01 % gerundet; vorher 580,00 € -> 579,98 €)
- S3 Fracht: die Zone des Absenders heißt „Abgangszone (Absender)“ mit Absender-PLZ (nicht „Versandzone“)
- S4 Fracht: mehr Pakete als „Paketversand: höchstens … Pakete“ -> Palette (Patrick: 20 Pakete statt Europalette)
- S5 Materialanfrage: „Als E-Mail-Datei speichern“ speichert nur; Text ohne Gruß bekommt den Gruß ans Ende

Aufruf: python tests/test_sonderfunktionen_2911.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402
import beispiel_angebot  # noqa: E402
from rohrlaser import fracht, fracht_angebot, fracht_seite, materialanfragen as man, preisleiter as pl, rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


app = QApplication.instance() or QApplication([])

# ---------------------------------------------------------------- S1 Untergrenzen vor Skonto
s = dict(selbst=478.51, gewinn=0.0, verkauf=600.0, skonto=18.0, skonto_satz=3.0, untergrenze_lang=478.51,
         untergrenze_kurz=300.0)
kurz, lang = pl.untergrenzen(s)
assert abs(lang - 478.51 / 0.97) < 1e-9 and abs(kurz - 300 / 0.97) < 1e-9
z = next(x for x in pl.zeilen(s, {}) if x["art"] == pl.ART_LANG)
assert abs(z["netto"] - 493.309) < 0.01, z
ok(f"S1 Preisuntergrenze langfristig {z['netto']:.2f} € (= 478,51 ÷ 0,97, vorher 478,51 € mit Gewinn −14,36 €)")

# ---------------------------------------------------------------- S2 Zielpreis exakt
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)
f.resize(1366, 728)
f.show()
a = db.angebot_neu(dict(kunde="Kunde", skonto=0, stange=6000, maschine="T03", datum="2026-11-29"))
for i, (profil, laenge, n) in enumerate((("QR 40x40x3,0", 1250, 20), ("RR 42,4x2,0", 800, 30))):
    db.position_neu(a, dict(pos=10 * (i + 1), artikel=f"T{i}", profil_id=profil, werkstoff_id="S235-10219",
                            laenge=laenge, stueck=n, schneidweg=300, einstiche=2))
sv = f.angebot_oeffnen(a)
sv.optimieren()
sv.neu_laden()
ziel = round(sv._verkauf() * 1.13, 0)
erg = sv.zielpreis(ziel=ziel, setzen=True)
sv.neu_laden()
QApplication.processEvents()
gew = db.angebot(a)["gewinn"]
assert abs(sv._verkauf() - ziel) < 0.005, (sv._verkauf(), ziel, gew)
ok(f"S2 Zielpreis {ziel:.2f} € exakt getroffen (Gewinn {gew} %)")

# ---------------------------------------------------------------- S3 Abgangszone
html = fracht_seite.ergebnis_html(dict(status="ok", zeilen=[], eingaben=dict(absender_plz="33129"),
                                       zone_empfang=dict(text="RW2 Palette 200–450 km", zone=dict(zone_id="RW2")),
                                       zone_versand=dict(text="RW0A bis 50 km", zone=dict(zone_id="RW0A"))))
assert "Abgangszone (Absender)" in html and "33129" in html and "Versandzone" not in html, html
ok("S3 Zone des Absenders heißt Abgangszone (Absender) mit Absender-PLZ")

# ---------------------------------------------------------------- S4 viele Pakete -> Palette
db2 = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
db2.einstellung_setzen("absender_plz", "33129")
db2.fracht_richtwerte_laden("33129")
db2.einstellung_setzen("fracht_versandart", fracht.PAKET)
aid = beispiel_angebot.anlegen(db2)
for p in db2.positionen(aid):
    if p["pos"] != 50:
        db2.positionen_loeschen([p["id"]])
    else:
        db2.position_aendern(p["id"], "stueck", 400)
db2.angebot_aendern(aid, "fracht_auto", "ja")
db2.angebot_aendern(aid, "fracht_plz", "20095")
db2.angebot_aendern(aid, "fracht_modus", fracht_angebot.BERECHNET)
k, tab = db2.kontext(), db2.tabellen()
a2 = db2.angebot(aid)
pos = db2.positionen(aid)
werte = [rechnen.position_werte(p, a2, k, tab) if rechnen.position_aktiv(p) else None for p in pos]
EINST = ("absender_plz", "absender_land", "fracht_versandart", "fracht_lht_standard", "fracht_lht_langgut",
         "fracht_umwegfaktor") + fracht_angebot.PALETTEN_EINST
einst = {n: db2.einstellung(n) for n in EINST}
assert einst["fracht_paket_max"] == 10
d0 = fracht_angebot.auto_rechnen(db2.fracht_daten(), a2, pos, werte, None, dict(einst, fracht_paket_max=0))
pakete = sum(x["anzahl"] for x in d0["sendung"]["lht"]) if fracht_angebot.ist_paket(d0["sendung"]) else 0
grenze = max(1, pakete - 1) if pakete > 1 else 1
d1 = fracht_angebot.auto_rechnen(db2.fracht_daten(), a2, pos, werte, None, dict(einst, fracht_paket_max=grenze))
assert not d1.get("fehler") and d1["gesamt"], d1.get("fehler")
if pakete > 1:
    assert not fracht_angebot.ist_paket(d1["sendung"]), d1["sendung"]["lht"]
    assert any("Palette gerechnet" in h for h in d1.get("hinweise", [])), d1.get("hinweise")
assert fracht_angebot.zu_viele_pakete([dict(lht_id="K-M", anzahl=20)], dict(fracht_paket_max=10))
assert not fracht_angebot.zu_viele_pakete([dict(lht_id="K-M", anzahl=20)], {})
ok(f"S4 {pakete} Pakete ohne Grenze; mit Grenze {grenze}: {d1['sendung']['lht']} {fracht.euro(d1['gesamt'])}")

# ---------------------------------------------------------------- S5 Materialanfrage
v = dict(text="Sehr geehrte Damen und Herren,\n\nbitte Angebot.", gruss="", anrede="")
t = man.text_aus(v, dict(positionen="RR 42,4 x 2: 3 Stangen"))
assert t.rstrip().endswith("Mit freundlichen Grüßen"), t
assert t.index("RR 42,4") < t.index("Mit freundlichen"), t
v = dict(text="Hallo,\n\nbitte Angebot.\n\nMit freundlichen Grüßen", gruss="", anrede="")
t = man.text_aus(v, dict(positionen="RR 42,4 x 2: 3 Stangen"))
assert t.count("Mit freundlichen Grüßen") == 1 and t.rstrip().endswith("Mit freundlichen Grüßen") \
    and t.index("RR 42,4") < t.index("Mit freundlichen"), t
ok("S5 Gruß am Ende, Materialdaten davor, kein doppelter Gruß")
src = (HIER.parent / "programm" / "rohrlaser" / "materialanfrage_dialog.py").read_text(encoding="utf-8")
assert "self.als_datei(oeffnen=False)" in src
ok("S5 „Als E-Mail-Datei speichern“ speichert nur")
print("ALLE TESTS OK")
