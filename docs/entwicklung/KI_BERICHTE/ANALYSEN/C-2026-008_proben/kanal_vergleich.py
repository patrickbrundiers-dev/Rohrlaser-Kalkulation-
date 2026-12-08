"""C-2026-008 Probe L1: Angebotsdokument (ausgabe.angebot = PDF/AB) gegen CSV-Export (export.daten = ERP-Import)
für Ausgabeoptionen: Standard, Rüsten/Programmierung als Zeile (einmal_zeile), Mindermengenzuschlag als Zeile,
Mindestpreis in den Stückpreisen, Preis je 100 Stück, Satz als Zeile (als_satz)."""
import json, sys, tempfile
from pathlib import Path
REPO = Path(sys.argv[1]); sys.path.insert(0, str(REPO / "programm")); sys.path.insert(0, str(REPO / "tests"))
import beispiel_angebot
from rohrlaser import ausgabe, rechnen, export
from rohrlaser.datenbank import Datenbank
db = Datenbank(Path(tempfile.mkdtemp()) / "r.db")
aid = beispiel_angebot.anlegen(db)
kopf0, pos = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen()
E0 = rechnen.einstellungen_fest(tab, db.einstellungen())
def zahl(t):
    return float(str(t).replace(",", ".")) if str(t).strip() else 0.0
faelle = {"Standard": ({}, {}), "einmal_zeile": (dict(einmal_zeile="ja"), {}),
          "mindermenge_zeile": ({}, dict(mindestpreis=8000.0, mindermenge_zeile="ja")),
          "mindestpreis": ({}, dict(mindestpreis=8000.0)), "preiseinheit_ab_100": ({}, dict(preiseinheit_ab=0.5))}
out = {}
for name, (kw, ew) in faelle.items():
    kopf = dict(kopf0, **kw); e = dict(rechnen.einstellungen_angebot(kopf, E0), **ew)
    erg = rechnen.optimieren(kopf, pos, k, tab, e); kopf["ergebnis"] = erg
    z, s = rechnen.kalkulation(kopf, pos, erg, k, tab, e)
    a = ausgabe.angebot(kopf, pos, z, k, e)
    pdf = {str(x["pos"]): (x["preis"], x["menge"], x["gesamt"], x.get("preiseinheit", 1)) for x in a["zeilen"] if x["art"] == "teil"}
    pdf_extra = [(x["text"][:40], x["gesamt"]) for x in a["zeilen"] if x["art"] == "einmal"]
    for als_satz in (False, True):
        kz, pz = export.daten(kopf, pos, erg, z, s, k, tab, e, als_satz=als_satz)
        ks = dict(zip(export.KOPF_SPALTEN, kz))
        rows = [dict(zip(export.POSITION_SPALTEN, r)) for r in pz]
        csv_summe = round(sum(zahl(r["Preis"]) for r in rows), 2)
        abw = {}
        for r in rows:
            p = r["Pos."].split(",")[0].split(".")[0]
            if p in pdf and abs(zahl(r["Stückpr."]) - pdf[p][0] / pdf[p][3]) > 0.005:
                abw[p] = dict(pdf_stueckpreis=pdf[p][0], pdf_je=pdf[p][3], csv_stueckpreis=zahl(r["Stückpr."]))
        out[f"{name}{' (Satzzeile)' if als_satz else ''}"] = dict(
            pdf_netto=a["netto"], csv_kopf_preis=zahl(ks["Preis"]), csv_summe_positionen=csv_summe,
            differenz_kopf_zu_positionen=round(zahl(ks["Preis"]) - csv_summe, 2), pdf_zusatzzeilen=pdf_extra,
            stueckpreis_abweichungen=abw)
print(json.dumps(out, ensure_ascii=False, indent=1))
db.schliessen()
