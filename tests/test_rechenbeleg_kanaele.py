"""Systemaudit A-2026-008 SYS-022 (Paket C): Rechenbeleg je Positionsart und Gleichheit der Ausgabekanäle.

Ein synthetisches Angebot mit je einer Positionsart (Rohrlaserteil, Blech als Zukaufteil, Drehteil als Zukaufteil,
Schweißbaugruppe als Satz mit Rohr und Zukaufteil). Für jede Position steht ein Rechenbeleg (Eingaben,
Zwischenwerte, Preis je Teil, Rundung) im Testprotokoll. Geprüft wird, dass derselbe Wert in allen Kanälen steht:
- Rechenkern (rechnen.kalkulation über AngebotSeite._rechnung) und Angebotsdaten fürs PDF (gerundete Preise)
- Angebots-PDF (Text je Position und Nettosumme)
- gespeicherter Versandstand in der Datenbank (Netto beim Versand)
- ERP-CSV (Angebotspositionen.csv: Stückpreis und Preis je Position; Angebotskopf.csv: Preis)
- Auftrag: Auftragsbestätigung (PDF) mit derselben Summe
- Nachkalkulation: Erlös-Soll = angebotene Summe (Patrick 03.12.2026), auch nach erneutem Öffnen
Formeln und Referenzwerte ändert dieser Test nicht; eine Abweichung ist ein Befund für Patrick.

Aufruf: python tests/test_rechenbeleg_kanaele.py   (QT_QPA_PLATFORM=offscreen)
"""
import csv
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pypdfium2 as pdfium  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import baugruppe, nachkalkulation as nk, zukauf  # noqa: E402
from rohrlaser.angebot import BAUGRUPPE, ZUKAUFTEIL  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


def pdf_text(pfad):
    doc = pdfium.PdfDocument(str(pfad))
    try:
        return "\n".join(seite.get_textpage().get_text_range() for seite in doc).replace("\r\n", "\n")
    finally:
        doc.close()


def de(w):
    return f"{w:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
db.einstellung_setzen("mindestpreis", 0)
f = Hauptfenster(db, tmp, stumm=True)


def artikel(nr, bez, preis, aufschlag=0, kategorie=None):
    werte = dict(artikelnr=nr, bezeichnung=bez, einheit="Stück", aufschlag_quelle=zukauf.INDIVIDUELL,
                 aufschlag_methode=zukauf.PROZENT, aufschlag_wert=aufschlag)
    if kategorie:
        werte["kategorie"] = kategorie
    return db.zukauf_speichern(None, werte, [dict(lieferant="L", preiseinheit=1, preise=[dict(ab=1, preis=preis)])])


def eintrag(aid, menge=1):
    return json.dumps([dict(artikel_id=aid, menge=menge, stand=db.zukauf_stand(aid))])


B = dict(laenge=500.0, breite=300.0, dicke=5.0, kontur="rechteckig", fingerabdruck="x")
werte, bezuege = zukauf.blech_artikel(B, "S235-10219", "Rahmen.step")
werte.update(aufschlag_quelle=zukauf.INDIVIDUELL, aufschlag_methode=zukauf.PROZENT, aufschlag_wert=25)
blech = db.zukauf_speichern(None, werte, bezuege)
db.zukauf_ek_eintragen(blech, 20, "Technik")
drehteil = artikel("D-1", "Drehteil Ø50x50", 12.5, aufschlag=15, kategorie="Drehteile")
schraube = artikel("Z-M8", "Schraube M8x25", 0.10)
lasche = artikel("Z-L", "Blechlasche 80x60x8", 1.50, aufschlag=10)

rahmen = baugruppe.leer()
rahmen["naehte"] = [dict(id="n1", knoten="", nr="1", verfahren="MAG", nahtart="Kehlnaht", mass=3, laenge=120,
                         anzahl=8, heftpunkte=2, lage="PA")]
rahmen["arbeitsgaenge"] = [dict(id="a1", knoten="", name="Schleifen", satz=60, zeit_min=6, menge=1),
                           dict(id="a5", knoten="", name="Verzinken", fremd=True, kosten_einheit=1.20, menge=12.5)]

a = db.angebot_neu(dict(kunde="Beleg GmbH", maschine="T11", stange=6000, skonto=2))
db.position_neu(a, dict(pos=10, artikel="R-10", bezeichnung="Rohr", profil_id="RR 42,4x2,0",
                        werkstoff_id="S235-10219", laenge=1000, stueck=17, schneidweg=300, einstiche=2))
db.position_neu(a, dict(pos=20, art=ZUKAUFTEIL, artikel="B-20", bezeichnung="Blech", stueck=4, laenge=500,
                        gewicht_teil=5.888, zukauf=eintrag(blech)))
db.position_neu(a, dict(pos=30, art=ZUKAUFTEIL, artikel="D-30", bezeichnung="Drehteil", stueck=7,
                        zukauf=eintrag(drehteil)))
db.position_neu(a, dict(pos=100, art=BAUGRUPPE, artikel="R1", bezeichnung="Rahmen R1", stueck=3, satz="R1",
                        baugruppe=baugruppe.speichern(rahmen), zukauf=eintrag(schraube, 8)))
db.position_neu(a, dict(pos=110, artikel="QR-110", bezeichnung="Rahmenrohr", profil_id="QR 40x40x3",
                        werkstoff_id="S235-10219", laenge=1000, stueck=12, schneidweg=320, einstiche=2, satz="R1",
                        je_satz=4, bg_knoten=rahmen["id"], je_knoten=4))
db.position_neu(a, dict(pos=120, art=ZUKAUFTEIL, artikel="L-120", bezeichnung="Lasche", stueck=6, satz="R1",
                        je_satz=2, zukauf=eintrag(lasche), bg_knoten=rahmen["id"], je_knoten=2))

s = f.angebot_oeffnen(a)
assert s.optimieren()
s.neu_laden()
kz, summen = s._rechnung()
zeilen = [z for z in s.angebot_daten()["zeilen"] if z["art"] in ("teil", "satz")]
nach_pos = {p["pos"]: (p, z) for p, z in zip(s.positionen, kz)}

# 1. Rechenbeleg je Positionsart: Eingaben, Zwischenwerte, Preis je Teil, Rundung
ARTEN = {10: "Rohrlaserteil", 20: "Blech (Zukaufteil)", 30: "Drehteil (Zukaufteil)", 100: "Schweißbaugruppe",
         110: "Rohr im Satz", 120: "Zukaufteil im Satz"}
for nr, art in ARTEN.items():
    p, z = nach_pos[nr]
    assert z is not None, nr
    teile = {k: round(z.get(k) or 0, 4) for k in ("material_teil", "laser_teil", "herstell_teil", "gewinn_teil",
                                                 "zukauf_einstand_teil", "zukauf_aufschlag_teil", "pauschalen_teil", "selbst_teil",
                                                 "skonto_teil")}
    print(f"BELEG Pos {nr} {art}: Stück {p['stueck']}, Satz {p.get('satz') or '-'} | {teile} | "
          f"Preis je Teil {z['preis_teil']:.4f} -> {round(z['preis_teil'], 2):.2f}")
    if p.get("art") == ZUKAUFTEIL:      # Zukauf: (Einstand + Aufschlag) / (1 - Skonto), ohne Gewinn (26.10.2026)
        assert abs(z["preis_teil"] - (z["zukauf_einstand_teil"] + z["zukauf_aufschlag_teil"]) / 0.98) < 1e-9, nr
        assert z["gewinn_teil"] == 0 and z["material_teil"] == 0, nr
    else:                               # eigene Fertigung: Selbstkosten + Gewinn = Preis ohne Skonto
        assert abs(z["selbst_teil"] + z["gewinn_teil"] - z["preis_teil"] * 0.98) < 1e-6, \
            (nr, z["selbst_teil"], z["gewinn_teil"], z["preis_teil"])
    assert abs(z["skonto_teil"] - z["preis_teil"] * 0.02) < 1e-9, nr
ok("Rechenbeleg je Positionsart (Rohr, Blech, Drehteil, Baugruppe, Rohr und Zukaufteil im Satz)")

# 2. Rechenkern -> Angebotsdaten (PDF-Zeilen): je Position der gerundete Preis je Teil, Satz = Summe seiner Teile
pdf_zeilen = {z["pos"]: z for z in zeilen}
for nr in (10, 20, 30):
    p, z = nach_pos[nr]
    assert pdf_zeilen[nr]["preis"] == round(z["preis_teil"], 2), (nr, pdf_zeilen[nr]["preis"], z["preis_teil"])
    assert pdf_zeilen[nr]["gesamt"] == round(pdf_zeilen[nr]["preis"] * p["stueck"], 2), nr
satz = pdf_zeilen[100]
roh = sum(nach_pos[n][1]["preis_teil"] * (nach_pos[n][0].get("je_satz") or 1) for n in (100, 110, 120))
assert satz["preis"] == round(roh, 2) and satz["menge"] == 3 and satz["gesamt"] == round(satz["preis"] * 3, 2), satz
netto = round(sum(z["gesamt"] for z in zeilen), 2)
# Befund-Grenze: der Rechenkern summiert ungerundet, das Angebot je Zeile gerundet (höchstens ½ Cent je Stück)
grenze = sum(0.005 * z["menge"] for z in zeilen)
assert abs(netto - summen["verkauf"]) <= grenze, (netto, summen["verkauf"], grenze)
print(f"BEFUND Rundung: Rechenkern Verkauf {summen['verkauf']:.4f} €, Angebot (je Zeile gerundet) {netto:.2f} €, "
      f"Unterschied {netto - summen['verkauf']:+.4f} € (Grenze {grenze:.2f} €)")
ok("Rechenkern = Angebotsdaten: Preis je Teil gerundet, Satzpreis = Summe der Teile je Satz, Summe je Zeile")

# 3. Angebots-PDF
t = pdf_text(s.angebot_pdf())
for z in zeilen:
    zeile = [x for x in t.splitlines() if x.startswith(f"{z['pos']} {z['artikel']} ")]
    assert zeile and zeile[0].endswith(f" {de(z['preis'])} {de(z['gesamt'])}"), (z["pos"], zeile)
assert f"Summe netto {de(netto)} €" in t, t
ok(f"Angebots-PDF: jede Zeile mit Preis/Einheit und Gesamt wie die Angebotsdaten, Summe netto {de(netto)} €")

# 4. gespeicherter Versandstand (Datenbank)
versand = db.angebot(a)["versand"][-1]
assert versand["netto"] == netto, (versand["netto"], netto)
for kw in versand["kennwerte"]:
    pz = [z for p, z in zip(s.positionen, kz) if p.get("profil_id") == kw["profil_id"]][0]
    assert kw["preis_teil"] == round(pz["preis_teil"], 4), kw
ok("Datenbank: Versandstand netto = PDF, Kennwerte je Abmessung = Preis je Teil des Rechenkerns")

# 5. ERP-CSV (Format der Einstellung, Vorgabe PROfirst: Satz in seine Teile aufgelöst)
ordner = tmp / "csv"
ordner.mkdir()
dateien = s.csv_export(ordner=str(ordner))
assert dateien, "CSV-Export"


def csv_lesen(pfad):
    roh_b = Path(pfad).read_bytes()
    try:
        text = roh_b.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh_b.decode("cp1252")
    return list(csv.DictReader(text.splitlines(), delimiter=";"))


kopf_csv = [d for d in dateien if "HEADER" in Path(d).name or "kopf" in Path(d).name.lower()]
pos_csv = [d for d in dateien if d not in kopf_csv and "Schweissbaugruppen" not in Path(d).name]
assert len(kopf_csv) == 1 and len(pos_csv) == 1, dateien
kopf_z, pos_z = csv_lesen(kopf_csv[0]), csv_lesen(pos_csv[0])
assert float(kopf_z[0]["Preis"]) == netto, (kopf_z[0]["Preis"], netto)
je_artikel = {z["ArtikelNr."]: z for z in pos_z}
for nr in (10, 20, 30):
    z = je_artikel[nach_pos[nr][0]["artikel"]]
    assert float(z["Stückpr."]) == pdf_zeilen[nr]["preis"] and float(z["Preis"]) == pdf_zeilen[nr]["gesamt"], z
satz_csv = sum(float(je_artikel[nach_pos[n][0]["artikel"]]["Preis"]) for n in (100, 110, 120))
assert abs(satz_csv - satz["gesamt"]) < 0.005, (satz_csv, satz["gesamt"])
assert abs(sum(float(z["Preis"]) for z in pos_z) - netto) < 0.005, pos_z
ok("ERP-CSV: Kopf-Preis = Summe netto, Stückpreis/Preis je Position wie PDF, Satz = Summe seiner Teile")

# 6. Auftrag: Auftragsbestätigung mit derselben Summe
termin = datetime.date.today() + datetime.timedelta(days=20)
f.angebote.vorgang_setzen("Beauftragt", angebot_id=a, auftrag=("BE-BELEG", termin.isoformat()))
p_ab = s.auftragsbestaetigung_pdf()
assert p_ab, "Auftragsbestätigung"
t_ab = pdf_text(p_ab)
assert f"Summe netto {de(netto)} €" in t_ab or de(netto) in t_ab, t_ab
for z in zeilen:
    assert de(z["gesamt"]) in t_ab, (z["pos"], t_ab)
ok("Auftrag: Auftragsbestätigung mit denselben Zeilen und derselben Summe")

# 7. Nachkalkulation: Soll aus derselben Kalkulation, auch nach erneutem Öffnen
v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, {}, kalk=s._rechnung())
# Patrick 03.12.2026 (Befund C-2): Erlös-Soll = angebotene Summe (Versandstand), nicht der ungerundete Verkauf
assert v["erloes"]["soll"] == netto and abs(v["verkauf"] - summen["verkauf"]) < 1e-9, (v["erloes"], netto)
assert abs(v["db"]["soll"] - (netto - v["summe"]["soll"])) < 1e-9, v["db"]
assert nk.erloes_soll({}, 12.345) == 12.345 and nk.erloes_soll(dict(versand=[dict(netto=1.0), dict(netto=None)]), 2) == 1.0
assert nk.erloes_soll(dict(versand=[dict(netto=1.0), dict(art="freigabe", netto=5.0), dict(art="ab", netto=6.0)]), 2) == 1.0
assert all(abs(z["abweichung"]) < 1e-9 for z in v["zeilen"]), "ohne Ist-Werte keine Abweichung"
f.angebot_schliessen(a)
s2 = f.angebot_oeffnen(a)
kz2, summen2 = s2._rechnung()
assert abs(summen2["verkauf"] - summen["verkauf"]) < 1e-9, (summen2["verkauf"], summen["verkauf"])
assert [round(z["preis_teil"], 6) for z in kz2] == [round(z["preis_teil"], 6) for z in kz], "nach Öffnen anders"
v2 = nk.vergleich(s2.kopf, s2.positionen, s2.ergebnis, s2.k, s2.tabellen, s2.einst, {}, kalk=(kz2, summen2))
assert abs(v2["erloes"]["soll"] - v["erloes"]["soll"]) < 1e-9
ok("Nachkalkulation: Erlös-Soll = angebotene Summe netto (ohne Versand: Verkauf), gleich nach erneutem Öffnen, "
   "ohne Ist keine Abweichung")
f.angebot_schliessen(a)
print("test_rechenbeleg_kanaele OK")
