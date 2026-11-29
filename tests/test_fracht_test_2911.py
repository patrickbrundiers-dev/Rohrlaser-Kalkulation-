"""Test: Fracht-Test 29.11.2026 (Kopie 0.9.567, Patricks Fall „20 Pakete statt Europalette“).

R  Regression: viele kleine Teile -> automatisch Palette statt vieler Pakete, wenn die Palette günstiger ist.
H  Versandart „Paket“ im Frachtrechner gewählt: die Packliste blieb 1 × Europalette, Ergebnis „Tarif RW-PAKET ohne
   Preis für Europalette“. Jetzt: Umstellung auf die Kartons aus dem Packvorschlag (zurück auf Palette ebenso), der
   Fehlertext sagt, dass beim Paketversand Kartons zu wählen sind.
I  Preisvergleich empfahl „Eigene Anlieferung 56,00 € (günstigster)“, übernommen wurde ohne Hinweis der
   Palettenversand 105,00 €. Jetzt steht oben, womit gerechnet und übernommen wird, die günstigere Möglichkeit
   darunter mit dem Weg, sie zu wählen; fett ist der übernommene Tarif.
J  Packliste „Europalette 1200×800: Preis fehlt“: Richtpreise der Packmittel in den Stammdaten vorbelegt, bestehende
   Datenbanken bekommen sie einmalig in leere Preisfelder.
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import fracht, fracht_angebot, fracht_richtwerte, paletten, rechnen  # noqa: E402
from rohrlaser.angebot import aktiv  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
db.einstellung_setzen("absender_plz", "33129")
db.fracht_richtwerte_laden("33129")
aid = beispiel_angebot.anlegen(db)
for p in db.positionen(aid):              # nur Pos. 50 (RR 48,3 × 2,6, 345 mm): kleine Teile, passen in Kartons
    if p["pos"] != 50:
        db.positionen_loeschen([p["id"]])
    else:
        db.position_aendern(p["id"], "stueck", 400)
db.angebot_aendern(aid, "fracht_plz", "20095")
k, tab = db.kontext(), db.tabellen()


def lesen():
    a = db.angebot(aid)
    pos = db.positionen(aid)
    return a, pos, [rechnen.position_werte(p, a, k, tab) if aktiv(p) else None for p in pos]


EINST = ("absender_plz", "absender_land", "fracht_versandart", "fracht_lht_standard", "fracht_lht_langgut",
         "fracht_umwegfaktor") + fracht_angebot.PALETTEN_EINST
einst = {n: db.einstellung(n) for n in EINST}

# R: viele kleine Teile -> Palette, wenn günstiger als die vielen Pakete
a, pos, werte = lesen()
netto = fracht_angebot.ware(pos, werte)[0]
d = fracht_angebot.auto_rechnen(db.fracht_daten(), a, pos, werte, None, einst)
assert d["gesamt"] and not fracht_angebot.ist_paket(d["sendung"], d["snapshot"]), d["sendung"]["lht"]
nur_paket = fracht_angebot.auto_rechnen(db.fracht_daten(), a, pos, werte, None,
                                        dict(einst, fracht_versandart=fracht.PAKET, fracht_paket_max=0))
pakete = sum(x["anzahl"] for x in nur_paket["sendung"]["lht"])
assert fracht_angebot.ist_paket(nur_paket["sendung"]) and pakete > 10, nur_paket["sendung"]["lht"]
preis_pakete = fracht.rechnen(db.fracht_daten(), nur_paket["sendung"])["gesamt"]     # die Kartons allein
assert preis_pakete and d["gesamt"] < preis_pakete, (d["gesamt"], preis_pakete)
assert nur_paket["gesamt"] <= d["gesamt"] + 0.005     # auch so übernimmt das Angebot die günstigere Palette
mit_grenze = fracht_angebot.auto_rechnen(db.fracht_daten(), a, pos, werte, None,
                                         dict(einst, fracht_versandart=fracht.PAKET))
assert not fracht_angebot.ist_paket(mit_grenze["sendung"]) and mit_grenze["gesamt"] < preis_pakete
ok(f"R 400 kleine Teile ({netto:.0f} kg): {d['sendung']['lht']} {fracht.euro(d['gesamt'])} statt {pakete} Pakete "
   f"{fracht.euro(preis_pakete)}; auch mit Versandart Paket ab 10 Paketen Palette")

# H: Fehlertext Paket-Tarif mit Europalette
s = dict(d["sendung"], versandart=fracht.PAKET, tarif_id=None, dienstleister=None,
         lht=[dict(lht_id="EUR", anzahl=1)])
e = fracht.rechnen(db.fracht_daten(), s)
assert e["gesamt"] is None and any("Kartons als Ladungsträger" in f for f in e["fehler"]), e["fehler"]
ok("H Fehlertext: " + next(f for f in e["fehler"] if "Kartons" in f))

# H: Frachtrechner stellt beim Wechsel auf Paket auf Kartons um (und zurück)
for p in db.positionen(aid):
    db.position_aendern(p["id"], "stueck", 30)
fenster = Hauptfenster(db, stumm=True)
fenster.resize(1300, 900)
r = fenster.fracht.rechner
fenster.fracht.zeigen(r)
assert r.aus_angebot_laden(aid)
r.plz.setText("20095")
r.timer.stop()
r.versandart.setCurrentText("")
if r.nur_kartons():                           # Vorschlag war schon Paket: erst auf Palette
    assert r.versandart_gewechselt("") == "paletten"
assert not r.nur_kartons() and any(x.get("paket") for x in r.vergleich_liste), r.vergleich_liste
r.versandart.setCurrentText(fracht.PAKET)
assert r.nur_kartons(), r.lht_eintraege()
e = r.rechnen()
assert e["gesamt"] is not None, e.get("fehler")
r.versandart.setCurrentText("")
assert not r.nur_kartons(), r.lht_eintraege()
ok(f"H Versandart Paket -> Kartons {r.vergleich_liste and [x['lht'] for x in r.vergleich_liste if x.get('paket')][0]}"
   f" ({fracht.euro(e['gesamt'])}), zurück -> Paletten")
r.vergleich_liste = []
r.versandart.setCurrentText(fracht.PAKET)
assert not r.nur_kartons() and "keinen Karton" in fenster.letzte_meldung, fenster.letzte_meldung
ok("H Ohne Karton-Variante: klarer Hinweis, dass die Ware nicht in Kartons passt")

# I: Empfehlung und übernommener Tarif widersprechen sich nicht mehr (Kunde in 33154, Zone RW0A)
r.versandart.setCurrentText("")
for p in db.positionen(aid):
    db.position_aendern(p["id"], "stueck", 400)
assert r.aus_angebot_laden(aid)
r.plz.setText("33154")
r.packvorschlag()
r.timer.stop()
e = r.rechnen()
assert e["gesamt"] is not None and e["tarif"]["tarif_id"] == fracht_richtwerte.TARIF, e.get("tarif")
r.rechts_reiter.setCurrentIndex(1)
r._vergleich_zeigen()
v = r.vergleich_daten["empfehlung"]
text = r.empfehlung.text()
assert text.startswith("<b>Gerechnet und übernommen wird:</b>") and fracht.euro(e["gesamt"]) in text, text
if v["automatisch"]["tarif_id"] != e["tarif"]["tarif_id"] and v["automatisch"]["gesamt"] < e["gesamt"]:
    assert "Günstiger:" in text and "Tarif übernehmen" in text, text
    ok(f"I Gerechnet {e['tarif']['tarif_id']} {fracht.euro(e['gesamt'])}, günstiger "
       f"{v['automatisch']['tarif_id']} {fracht.euro(v['automatisch']['gesamt'])} mit Hinweis zum Wählen")
fett = [r.vergleich_tabelle.item(i, 0).font().bold() for i in range(r.vergleich_tabelle.rowCount())]
ids = [r.vergleich_tabelle.item(i, 0).data(0x0100) for i in range(r.vergleich_tabelle.rowCount())]
assert [i for i, f in zip(ids, fett) if f] in ([e["tarif"]["tarif_id"]], []), (ids, fett)
assert r.anbieter_uebernehmen(v["automatisch"]["tarif_id"])
assert r.ergebnis["tarif"]["tarif_id"] == v["automatisch"]["tarif_id"]
r._vergleich_zeigen()
assert "Günstiger:" not in r.empfehlung.text()
ok("I Nach „Tarif übernehmen“ rechnet der Rechner mit der Empfehlung, der Hinweis entfällt")

# J: Richtpreise der Packmittel
lht = {z["lht_id"]: z for z in db.fracht_daten()["lht"]}
assert lht["EUR"]["preis"] == fracht_richtwerte.PACKMITTEL_PREIS["EUR"] and lht["K-M"]["preis"]
pm = paletten.packmittel_kosten([dict(lht_id="EUR", anzahl=1)], db.fracht_daten()["lht"], 0, tausch=[])
assert pm["gesamt"] >= 15 and not any("Preis fehlt" in h for h in pm["hinweise"]), pm
db.con.execute("UPDATE fracht_lht SET preis=NULL, abrechnung=NULL WHERE lht_id IN ('EUR', 'K-M')")
db.con.execute("UPDATE fracht_lht SET preis=11 WHERE lht_id='EW'")
db._packpreis_ergaenzen()
lht = {z["lht_id"]: z for z in db.fracht_daten()["lht"]}
assert lht["EUR"]["preis"] == 15 and lht["K-M"]["preis"] == 3 and lht["EW"]["preis"] == 11, lht["EW"]
assert lht["EUR"]["abrechnung"] == "Kauf"
ok("J Europalette 15 €, Kartons 1,50–3,50 € vorbelegt; bestehende Datenbank: nur leere Preise ergänzt")

fenster.close()
db.schliessen()
print("OK: Fracht-Test 29.11.2026")
