"""PDF-Prüfung 11.12.2026 (Pakete 1, 2, 4, 5): Angebots-PDF verschlankt, Schutzprüfung aller Kunden-PDFs,
Angebotsakte wie das Angebot.

- Paket 1: Summe nicht allein auf Seite 2 (nur Summe + Anfang der Konditionen bleiben zusammen), Folgeseiten mit
  „Angebot … · Fortsetzung“, Metadaten (Firma, Betreff), englisch ohne Übersetzung der Kundenbezeichnung, Muster-Satz
  ganz übersetzt, Bezeichnung „Muster“ sichtbar, kein „Satz Satz“, Frachthinweis bei manueller Fracht.
- Paket 4: kundenschutz findet interne Begriffe (deutsch/englisch, ganze Wörter) und interne Beträge (auf den Cent),
  lässt eigene Texte und Angebotspreise durch; Angebots-PDF mit Fund wird nur mit Begründung gespeichert.
- Paket 5: Akte-Kundenteil: Bezeichnung, Versand wie im Angebot, AGB nicht doppelt, Technikseite ohne Einzelteile
  der Schweißbaugruppe, ohne „Zukaufteil“ und ohne Platzhalter „keine 3D-Daten“.
Kalkulation bleibt bitgleich, das PDF rechnet nicht.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
from PySide6.QtWidgets import QApplication  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import akte_pdf, ausgabe, englisch, kundenschutz, pdf, rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ Paket 4: Schutzprüfung ohne Programm
assert kundenschutz.begriffe_in("Die Gewinnung; Lieferanten; profit margins; Kalkulationen; intern; INTERN") == \
    {"Lieferant", "Kalkulation", "profit", "margin", "INTERN"}
assert not kundenschutz.begriffe_in("Rohr intern entgratet, Nachkalkulation folgt"), "ganze Wörter, INTERN groß"
assert [c for c, _, _ in kundenschutz.betraege_in("1.234,56 € · 1,234.56 · 3,74 je 100 · 11.12.2026 · 2026-00001")] \
    == [123456, 123456, 374], "Beträge deutsch und englisch, kein Datum"
funde = kundenschutz.seiten_pruefen(["Pos. 10 Stückpreis 12,50 € Material 7,31 €", "Unser Lieferant liefert"],
                                    erlaubt=(), intern={731: "Materialeinkauf je Stück", 1250: "Selbstkosten"},
                                    kunde={1250})
assert [(f.seite, f.art) for f in funde] == [(1, kundenschutz.BETRAG), (2, kundenschutz.BEGRIFF)], funde
assert "7,31" in funde[0].was and "Material 7,31" in funde[0].kontext and "Lieferant" in funde[1].kontext
assert kundenschutz.seiten_pruefen(["Unser Lieferant liefert"], erlaubt={"Lieferant"}) == [], "eigener Text"
e = kundenschutz.eintrag(funde, " Kunde will Aufschlüsselung ")
assert e["begruendung"] == "Kunde will Aufschlüsselung" and e["funde"][0]["seite"] == 1
ok("Schutzprüfung: Begriffe deutsch/englisch als ganze Wörter, Beträge auf den Cent, eigene Texte und Preise frei")

# ------------------------------------------------------------------ Paket 1: Englisch, Satz, Bezeichnung
ang = englisch.angebot(dict(zeilen=[dict(art="teil", pos=10, text="Rundrohr Ø42,4x2\nMuster – im Serienpreis enthalten",
                                         bezeichnung="Halter mit Gehrung, geschliffen")],
                            muster="Die Muster (Pos. 10) sind im Serienpreis enthalten. Wird bis 11.03.2027 keine "
                                   "Serie bestellt, berechnen wir die Muster mit 1.092,69 € netto."), {})
z = ang["zeilen"][0]
assert z["bezeichnung"] == "Halter mit Gehrung, geschliffen", "Bezeichnung des Kunden bleibt"
assert z["text"].startswith("Round tube") and "Sample – included" in z["text"]
assert ang["muster"] == ("The samples (item 10) are included in the series price. If no series order is placed by "
                         "11.03.2027, the samples will be invoiced at 1,092.69 € net."), ang["muster"]
assert englisch.angebot(dict(zeilen=[], muster="Muster kosten bis 1.1.2027 extra."), {})["muster"] == \
    "Muster kosten bis 1.1.2027 extra.", "eigener Satz bleibt deutsch statt halb übersetzt"
assert englisch.angebot(dict(zeilen=[dict(art="teil", bezeichnung="Halter")]),
                        {"englisch_woerter": "Halter = Bracket"})["zeilen"][0]["bezeichnung"] == "Bracket"
ok("Englisch: Bezeichnung bleibt (eigene Wörter gelten), Muster-Satz ganz oder gar nicht")
assert pdf.bezeichnung_zeile(dict(bezeichnung="Muster", text="Rundrohr\nMuster – im Serienpreis enthalten")) == "Muster"
assert pdf.bezeichnung_zeile(dict(bezeichnung="Rohr", text="Rundrohr 42")) == "Rohr"
assert pdf.bezeichnung_zeile(dict(bezeichnung="Blechlasche", text="4 x Blechlasche 80x60")) == ""
assert ausgabe.satz_titel("Satz 0") == "Satz 0" and ausgabe.satz_titel("Rahmen") == "Satz Rahmen"
ok("Bezeichnung „Muster“/„Rohr“ sichtbar, „Satz Satz 0“ entfällt")

# ------------------------------------------------------------------ Angebot im Programm
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "r.db")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
db.einstellung_setzen("pdf_vorschau", "nein")
for n, w in dict(briefkopf_1="Muster Rohrlaser GmbH · Industriestraße 12 · 12345 Musterstadt",
                 briefkopf_2="Tel. 01234 5678-0 · info@muster-rohrlaser.example",
                 briefkopf_3="Amtsgericht Musterstadt HRB 1234 · USt-IdNr. DE123456789 · GF Max Muster",
                 briefkopf_4="Musterbank · IBAN DE12 3456 7890 1234 5678 90 · BIC MUSTDEFFXXX",
                 bedingungen=("Rechtsverbindlich gelten ausschließlich unsere Allgemeinen Verkaufs- und "
                              "Lieferbedingungen. ") * 8).items():
    db.einstellung_setzen(n, w)
f = Hauptfenster(db, tmp, stumm=True)
a = beispiel_angebot.anlegen(db)
db.angebot_aendern(a, "fracht", 80)
db.angebot_aendern(a, "fracht_modus", "manuell")
s = f.angebot_oeffnen(a)
assert s.optimieren()
zeilen, summen = s._rechnung()
vorher = (summen["verkauf"], [z["preis_teil"] for z in zeilen if z])
zaehler = {"n": 0}
_orig = rechnen.kalkulation


def _zaehl(*x, **k):
    zaehler["n"] += 1
    return _orig(*x, **k)


pfad = s.angebot_pdf(oeffnen=False, hinweis=False)
assert pfad, "Angebots-PDF ohne Fund gespeichert"
seiten = kundenschutz.pdf_text(pfad)
_d = pdfium.PdfDocument(str(pfad))
meta = _d.get_metadata_dict()
_d.close()
assert meta.get("Author") == "Muster Rohrlaser GmbH" and s.kopf["nummer"] in meta.get("Subject", ""), meta
assert "Die Frachtkosten sind in den Preisen enthalten." in " ".join(seiten)
if len(seiten) > 1:
    assert all("Fortsetzung" in t for t in seiten[1:]) and "Fortsetzung" not in seiten[0]
    assert "Gesamtbetrag" in seiten[0] or "Konditionen" in seiten[1], "Summe nicht allein auf Seite 2"
ok(f"Angebots-PDF: {len(seiten)} Seite(n), Metadaten Firma/Betreff, Frachthinweis bei manueller Fracht, Folgekopf")

# interner Betrag im Text: Speichern nur mit Begründung
mat = next(z for z in zeilen if z and z.get("material_teil", 0) >= 1)
p0 = next(p for p in s.positionen if p.get("pos") == mat["pos"])
betrag = ausgabe.euro_text(round(mat["material_teil"], 2))
db.position_aendern(p0["id"], "bezeichnung", f"Teil Einkauf {betrag}")
s.neu_laden()
fragen = []
s.schutz_frage = lambda funde: (fragen.append(funde), (False, ""))[1]
anzahl = len((db.angebot(a) or {}).get("versand") or [])
assert s.angebot_pdf(oeffnen=False, hinweis=False) is None, "Fund ohne Freigabe: nichts gespeichert"
assert fragen and any(x.art == kundenschutz.BETRAG and betrag in x.was for x in fragen[0]), fragen
assert len((db.angebot(a) or {}).get("versand") or []) == anzahl, "kein Versandeintrag ohne PDF"
s.schutz_frage = lambda funde: (True, "Kunde hat Materialanteil angefragt")
assert s.angebot_pdf(oeffnen=False, hinweis=False)
v = (db.angebot(a) or {}).get("versand")[-1]
assert v["schutz"]["begruendung"] == "Kunde hat Materialanteil angefragt" and v["schutz"]["funde"], v
ok("Schutzprüfung im Angebots-PDF: interner Betrag gefunden, ohne Freigabe nichts gespeichert, mit Begründung vermerkt")

# Rechnung unverändert, keine Kalkulation nur für die Prüfung
db.position_aendern(p0["id"], "bezeichnung", p0.get("bezeichnung"))
s.neu_laden()
zeilen, summen = s._rechnung()
assert (summen["verkauf"], [z["preis_teil"] for z in zeilen if z]) == vorher, "Kalkulation bitgleich"
ang_t = s.angebot_daten(zeilen=zeilen)
schreiben, zustand = s._geschuetzt("Angebot", lambda p: pdf.angebot_pdf(p, s.kopf, ang_t, s.einst), ang_t, zeilen,
                                   summen)
rechnen.kalkulation = _zaehl
try:
    schreiben(tmp / "probe.pdf")        # PDF schreiben und prüfen
finally:
    rechnen.kalkulation = _orig
assert zaehler["n"] == 0 and not zustand["funde"], (zaehler, zustand)
ok("Schutzprüfung rechnet nicht, Kalkulation bitgleich")

# ------------------------------------------------------------------ Paket 5: Angebotsakte Kundenteil
akte = s.akte_sammeln(bilder=False)
k = akte["kunde"]
assert k["versand"] == "im Preis enthalten", k["versand"]
assert not any("Frachtkosten" in t for t in k["texte"]), "Fracht nicht doppelt"
pk = tmp / "kunde.pdf"
akte_pdf.schreiben(pk, akte, s.einst, "kunde")
text = " ".join(akte_pdf.text_der_seiten(pk))
assert "keine 3D-Daten" not in text and "Zukaufteil" not in text
assert "Es gelten unsere Allgemeinen Geschäftsbedingungen" not in text, "AGB-Hinweis nicht zusätzlich"
assert "BIC MUSTDEFFXXX" in text.replace("\r", " ").replace("\n", " ") or "MUSTDEFF" in text, "Fuß nicht abgeschnitten"
sichtbar = {str(z["pos"]) for z in k["zeilen"] if z.get("pos")}
assert all(str(t["pos"]) in sichtbar for t in akte_pdf.kunden_technik(akte))
for z in k["zeilen"]:
    if z.get("bezeichnung"):
        assert z["bezeichnung"] in text, z["bezeichnung"]
assert akte_pdf.kunde_pruefen(pk) == [], akte_pdf.kunde_pruefen(pk)
ok("Akte-Kunde: Versand wie Angebot, AGB einmal, Bezeichnung, Technik nur sichtbare Positionen, Fuß vollständig")
# ------------------------------------------------------------------ H7: lange Listen im Kalkulations-PDF zweispaltig
from reportlab.lib.units import mm  # noqa: E402

bearb = [(10 * (i + 1), [dict(text=f"Kontur {k}", art="Kontur", klasse="groß", laenge=100.0 + k, einstiche=1, s=1.0,
                             eur=0.04) for k in range(4)]) for i in range(40)]


def _bearb_pdf(name, zwei):
    ziel = tmp / name
    doc, leinwand = pdf._dokument(ziel, "Probe", "Probe", quer=True, zweispaltig=zwei)
    doc.build(pdf._bearbeitungen_abschnitt(bearb, 273 * mm, zweispaltig=zwei), canvasmaker=leinwand)
    return kundenschutz.pdf_text(ziel)


eins, zwei = _bearb_pdf("bearb1.pdf", False), _bearb_pdf("bearb2.pdf", True)
assert len(zwei) < len(eins), (len(eins), len(zwei))
alles = " ".join(zwei)
assert all(f"Summe Pos. {p}" in alles for p, _ in bearb), "jede Position im zweispaltigen Satz"
kurz = pdf._bearbeitungen_abschnitt(bearb[:3], 273 * mm, zweispaltig=True)
assert not any(type(x).__name__ == "NextPageTemplate" for x in kurz), "kurze Liste bleibt einspaltig"
wp = ausgabe.werkstatt(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen)
muster = wp["muster"] * 8
teile = pdf._stangenbild(s.kopf, s.einst, muster, zweispaltig=True)
assert sum(type(x).__name__ == "NextPageTemplate" for x in teile) == 2
ziel = tmp / "stangen.pdf"
doc, leinwand = pdf._dokument(ziel, "Probe", "Probe", quer=True, zweispaltig=True)
doc.build(teile, canvasmaker=leinwand)
assert len(kundenschutz.pdf_text(ziel)) >= 2
ok(f"H7: Bearbeitungen {len(eins)} -> {len(zwei)} Seiten zweispaltig, alle Positionen; Stangenbild ab Seite 2 "
   "zweispaltig, kurze Listen einspaltig")
print("OK: PDF-Prüfung 11.12.2026")
