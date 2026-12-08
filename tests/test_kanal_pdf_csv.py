"""Kanalvergleich Angebots-PDF (ausgabe.angebot) gegen CSV-/ERP-Export (export.daten), C-2026-008 C8-01/C8-02:
- K1 je Ausgabeoption (Standard, Rüsten/Programmierung als Zeile, Mindermengenzuschlag als Zeile, Mindestpreis,
  Preis je 100 Stück) und mit/ohne „Satz als Zeile“: Summe der CSV-Positionen = PDF-Netto = CSV-Kopf „Preis“
- K2 Stückpreise im CSV wie im PDF (auch bei Rüsten/Mindermenge als eigene Zeile)
- K3 Rüsten/Programmierung und Mindermengenzuschlag stehen als eigene Zeile im CSV (Betrag wie im PDF), auch im
  PROfirst-Format; dessen Kopf „Preis“ (Summe der Zeilen) = PDF-Netto
Einzige bekannte Ausnahme: Mindestpreis ohne Satzzeile – das PDF rundet den Satzpreis einmal auf, der CSV jede
Teil einzeln auf (höchstens 1 Cent je Stück mehr; Beispiel Satz Rahmen: 4 × 0,06 € = 0,24 €).

Aufruf: python tests/test_kanal_pdf_csv.py
"""
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

import beispiel_angebot  # noqa: E402

from rohrlaser import ausgabe, export, rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


def zahl(t):
    return float(str(t).replace(",", ".")) if str(t).strip() else 0.0


db = Datenbank(Path(tempfile.mkdtemp()) / "r.db")
aid = beispiel_angebot.anlegen(db)
kopf0, pos = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen()
E0 = rechnen.einstellungen_fest(tab, db.einstellungen())
FAELLE = {"Standard": ({}, {}), "einmal_zeile": (dict(einmal_zeile="ja"), {}),
          "mindermenge_zeile": ({}, dict(mindestpreis=8000.0, mindermenge_zeile="ja")),
          "mindestpreis": ({}, dict(mindestpreis=8000.0)), "preiseinheit_ab_100": ({}, dict(preiseinheit_ab=0.5))}
P = {s: i for i, s in enumerate(export.POSITION_SPALTEN)}
gesehen = set()
for name, (kw, ew) in FAELLE.items():
    kopf = dict(kopf0, **kw)
    e = dict(rechnen.einstellungen_angebot(kopf, E0), **ew)
    erg = rechnen.optimieren(kopf, pos, k, tab, e)
    kopf["ergebnis"] = erg
    z, s = rechnen.kalkulation(kopf, pos, erg, k, tab, e)
    a = ausgabe.angebot(kopf, pos, z, k, e)
    pdf_teil = {str(x["pos"]): x for x in a["zeilen"] if x["art"] == "teil"}
    pdf_extra = {("ruesten" if x.get("ruesten") else "mindermenge"): x["gesamt"] for x in a["zeilen"]
                 if x["art"] == "einmal" and (x.get("ruesten") or x.get("mindermenge"))}
    for als_satz in (False, True):
        fall = f"{name}{' (Satzzeile)' if als_satz else ''}"
        kz, pz = export.daten(kopf, pos, erg, z, s, k, tab, e, als_satz=als_satz)
        kopf_preis = zahl(dict(zip(export.KOPF_SPALTEN, kz))["Preis"])
        summe = round(sum(zahl(r[P["Preis"]]) for r in pz), 2)
        assert kopf_preis == a["netto"], (fall, kopf_preis, a["netto"])
        if name == "mindestpreis" and not als_satz:
            # Satz ohne Satzzeile: CSV rundet jeden Teilpreis auf (Mindestpreis), das PDF den Satzpreis einmal
            stueck = sum(zahl(r[P["Menge"]]) for r in pz if r[P["ArtikelNr."]] not in export.EINMAL_ARTIKEL.values())
            assert 0 <= round(summe - a["netto"], 2) <= 0.01 * stueck, (fall, summe, a["netto"])
        else:
            assert summe == a["netto"], (fall, summe, a["netto"])
        for r in pz:                                                    # K2 Stückpreise wie im PDF
            x = pdf_teil.get(r[P["Pos."]])
            if x is not None and r[P["ArtikelNr."]] == (x["artikel"] or ""):
                assert abs(zahl(r[P["Stückpr."]]) - x["preis"] / x.get("preiseinheit", 1)) < 0.005, (fall, r, x)
        extra = {art: zahl(r[P["Preis"]]) for art, text in export.EINMAL_ARTIKEL.items() for r in pz
                 if r[P["ArtikelNr."]] == text}
        assert extra == pdf_extra, (fall, extra, pdf_extra)              # K3 eigene Zeilen
        assert [r[P["Art"]] for r in pz] == [str(i) for i in range(1, len(pz) + 1)], fall
        pf_kopf, pf_pos = export.profirst(kopf, kz, pz)
        assert zahl(pf_kopf[export.KOPF_SPALTEN.index("Preis")]) == (summe if name == "mindestpreis" else a["netto"])
        if extra:
            gesehen.add(fall)
assert gesehen == {"einmal_zeile", "einmal_zeile (Satzzeile)", "mindermenge_zeile", "mindermenge_zeile (Satzzeile)"}, \
    gesehen
ok("K1 Summe CSV-Positionen = PDF-Netto = CSV-Kopf für 5 Ausgabeoptionen × mit/ohne Satzzeile")
ok("K2 Stückpreise im CSV wie im PDF, auch mit Rüsten/Mindermenge als eigene Zeile")
ok("K3 Rüsten/Programmierung und Mindermengenzuschlag als eigene CSV-Zeile, PROfirst-Kopf = PDF-Netto")
db.schliessen()
print("Alle Tests Kanalvergleich PDF/CSV bestanden.")
