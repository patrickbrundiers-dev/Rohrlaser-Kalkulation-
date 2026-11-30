"""Prüft die überarbeitete Materialanfrage-Mail (Patrick 30.11.2026):
- A Rohr: nie die Artikelnummer des Kundenartikels, stattdessen „Unsere Artikel-Nr.“ des Einkaufsartikels der
  Rohrabmessung aus dem ERP-Import (neuester Kauf, sonst Materialstamm); andere Oberfläche = keine Nummer.
- B Genau eine Begrüßung: Anrede des Empfängers (interner Einkauf „Hallo zusammen“, Lieferant) ersetzt die Anrede
  am Textanfang, auch ohne Komma, nach Leerzeilen, bei {anrede} im Text.
- C Ohne „Mit freundlichen Grüßen“, wenn Outlook seine Signatur setzt (Vorgabe); ohne Outlook-Signatur wie bisher.
- D Blech/Zukauf: „für Artikel …“ ohne Doppelung zur Art.-Nr.; PDF-Materialliste ohne Kundenartikel bei Rohr.

Aufruf: python tests/test_materialanfrage_3011.py
"""
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
import db_roh  # noqa: E402,F401
from rohrlaser import erp_preise as E, materialanfrage as ma, materialanfragen as mv  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.stammdaten import EINSTELLUNG  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
k = db.kontext()
kopf = dict(nummer="A-2026-0500", kunde="Kunde X")
rohr = dict(art="rohr", profil="QR 40x40x3", werkstoff="S235-10219", oberflaeche="", laenge=6000, stangen=3,
            gewicht=None, pos=["10"], artikel=["KD-4711", "KD-4712"], zuschnitte=[], anforderungen="", naht=None)

# ------------------------------------------------------------------ A EK-Artikelnummer statt Kundenartikel
ERP = ("Bestell-Nr.;ArtNr;Bezeichnung;Zusatztext;Menge;Preis;Datum Erf.;PE;\r\n"
       "2026-1;EQRS235-40x40x3-ALT;Quadratrohr 40x40x3 kaltgefertigt;EN 10219- S235;100;3,07;17.09.2025;1;\r\n"
       "2026-2;EQRS235-40x40x3;Quadratrohr 40x40x3 kaltgefertigt;EN 10219- S235;120;3,10;17.10.2026;1;\r\n"
       "2026-3;ERRS235-60x40x3gs;Rechteckrohr 60x40x3;S235 Gestrahlt;12;5,5;18.11.2026;1;\r\n")
d = E.lesen(ERP.encode("cp1252"))
ks, _ = E.kaeufe(d, E.spalten_vorschlag(d["kopf"]))
assert E.speichern(db, ks) == 3
nummern = E.ek_artikelnummern(db, k)
assert nummern[("QR 40x40x3", "S235-10219", "")] == "EQRS235-40x40x3", nummern       # neuester Kauf
assert nummern[("RE 60x40x3", "S235-10219", "gestrahlt")] == "ERRS235-60x40x3gs", nummern
zeilen = ma.ek_eintragen([dict(rohr), dict(rohr, profil="RE 60x40x3"), dict(art="zukauf", artikel=["B-1"])], nummern)
assert zeilen[0]["ek_artikelnr"] == "EQRS235-40x40x3"
assert zeilen[1]["ek_artikelnr"] == "", "ohne Oberfläche ist das gestrahlte Rohr ein anderer Einkaufsartikel"
assert "ek_artikelnr" not in zeilen[2]
blk = ma.zeile_block(zeilen[0], k, artikel=True)
assert "Unsere Artikel-Nr.: EQRS235-40x40x3" in blk and "KD-47" not in blk and "für Artikel" not in blk, blk
blk = ma.zeile_block(zeilen[1], k, artikel=True)
assert "KD-47" not in blk and "Artikel" not in blk, blk                 # ohne EK-Nummer: gar keine Nummer
assert "Artikel" not in ma.zeile_block(zeilen[0], k, artikel=False)
assert mv.artikel_text(rohr) == "" and ma.ek_text(dict(art="zukauf", ek_artikelnr="X")) == ""
leer = Datenbank(tmp / "leer.db")
assert isinstance(E.ek_artikelnummern(leer, leer.kontext()), dict)
ok("A Rohr: nie Kundenartikel, EK-Artikelnummer aus dem ERP-Import (neuester Kauf), Oberfläche muss passen")

# ------------------------------------------------------------------ B Genau eine Begrüßung
einst = dict(einkauf_email="einkauf@muster.example")
ein = mv.einkauf(einst)
std = mv.standard_vorlage({})
assert "Mit freundlichen" not in EINSTELLUNG["anfrage_text"].vorgabe and \
    "Mit freundlichen" not in EINSTELLUNG["bestellung_text"].vorgabe
for text in (EINSTELLUNG["anfrage_text"].vorgabe,
             "Sehr geehrte Damen und Herren\n\nbitte {positionen}",          # ohne Komma
             "\n\nGuten Tag,\nbitte {positionen}",                            # Leerzeilen davor, ohne Leerzeile danach
             "{anrede}\n\nbitte {positionen}",
             "Hallo zusammen!\n\nbitte {positionen}",
             "bitte {positionen}"):
    _, t = mv.mail_bauen(dict(std, text=text), kopf, [zeilen[0]], einst, k, lieferant=ein)
    assert t.startswith("Hallo zusammen,\n\n") and t.count("Hallo") == 1, (text, t)
    for gruss in ("Sehr geehrte", "Guten Tag"):
        assert gruss not in t, (text, t)
lz = dict(name="Stahl Nord", anrede="Sehr geehrter Herr Maier")
_, t = mv.mail_bauen(std, kopf, [zeilen[0]], einst, k, lieferant=lz)
assert t.startswith("Sehr geehrter Herr Maier,\n\nbitte senden") and t.count("Sehr geehrte") == 1, t
_, t = mv.mail_bauen(std, kopf, [zeilen[0]], einst, k)
assert t.startswith("Sehr geehrte Damen und Herren,\n\nbitte senden"), t
assert mv.anrede_weg("Bitte senden Sie uns heute noch ein Angebot,") == "Bitte senden Sie uns heute noch ein Angebot,"
ok("B Genau eine Begrüßung: Einkauf/Lieferant ersetzt Anrede am Textanfang (mit/ohne Komma, Leerzeilen, {anrede})")

# ------------------------------------------------------------------ C Grußformel steht in der Outlook-Signatur
alt = dict(std, text="Sehr geehrte Damen und Herren,\n\nbitte {positionen}\n\nMit freundlichen Grüßen\n")
for v in (std, alt, dict(std, gruss="Viele Grüße"), dict(std, text="bitte {positionen}\n\n{gruss}", gruss="Gruß")):
    _, t = mv.mail_bauen(v, kopf, [zeilen[0]], einst, k, lieferant=ein)
    assert "Grüß" not in t and "Gruß" not in t and not t.endswith("\n"), t
    assert t.rstrip().endswith("Lieferlänge.") or t.rstrip().endswith("EQRS235-40x40x3"), t
assert mv.ohne_gruss(std, {}) and not mv.ohne_gruss(dict(std, signatur="P. Muster"), {})
ohne = dict(einst, anfrage_outlook_signatur="nein")                     # eigene Signatur: Gruß wie bisher
_, t = mv.mail_bauen(std, kopf, [zeilen[0]], ohne, k, lieferant=ein)
assert t.rstrip().endswith("Mit freundlichen Grüßen") and t.count("Mit freundlichen Grüßen") == 1, t
_, t = mv.mail_bauen(alt, kopf, [zeilen[0]], ohne, k, lieferant=ein)
assert t.count("Mit freundlichen Grüßen") == 1 and t.index("EQRS235") < t.index("Mit freundlichen"), t
ok("C Ohne „Mit freundlichen Grüßen“ bei Outlook-Signatur (auch aus altem Text/Vorlage); ohne Outlook wie bisher")

# ------------------------------------------------------------------ D Blech/Zukauf und PDF
bl = dict(art="zukauf", artikelnr="BL-55", zeichnung="BL-55", artikel=["BL-55", "BG-1"], bezeichnung="Blech",
          stangen=10, einheit="Stück")
assert mv.artikel_text(bl) == "für Artikel BG-1", mv.artikel_text(bl)
assert mv.artikel_text(dict(bl, artikel=["BL-55"])) == ""
blk = ma.zeile_block(bl, k, artikel=True)
assert blk.count("BL-55") == 1 and "für Artikel BG-1" in blk, blk
assert "BG-1" not in ma.zeile_block(bl, k, artikel=False)
pdf_src = (HIER.parent / "programm" / "rohrlaser" / "pdf.py").read_text(encoding="utf-8")
assert 'z.get("anforderungen"), ma.ek_text(z)]' in pdf_src
ok("D Blech: für Artikel ohne Doppelung zur Art.-Nr.; PDF-Liste Rohr mit EK-Nummer statt Kundenartikel")
print("ALLE TESTS OK")
