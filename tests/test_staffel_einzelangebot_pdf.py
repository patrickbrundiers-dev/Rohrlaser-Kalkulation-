"""C-2026-005 P6-C: PDF, Mail und Versandverlauf des Einzelangebots einer Stufe.

Geprüft wird (Auftrag P6, Testfälle 11, 13, 14):
1. PDF des Einzelangebots (aus dem Angebotsfenster): Nummer 2026-00042-S1, Zeile „Mengenstaffel S1 zu Angebot
   2026-00042 (…)“ mit den Mengen, Preis = Staffelpreis, keine Staffeltabelle; englisch „Quantity break …“.
2. PDF des Hauptangebots unverändert: ohne diese Zeile, mit Staffelpreisen.
3. Mail: Betreff mit der S-Nummer; Versand bestätigt nur beim Einzelangebot, das Hauptangebot behält seinen
   Verlauf (nur den Eintrag „Einzelangebot … erstellt“); die Anfrage des Hauptangebots bleibt verknüpft und offen,
   der Hinweis nennt sie (E11).
4. Versandverlauf des Hauptangebots zeigt „Einzelangebot 2026-00042-S1 aus Stufe S1 erstellt“.

Aufruf: python tests/test_staffel_einzelangebot_pdf.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import angebot_mail, anfragen_akten, ausgabe, englisch, pdf, rechnen  # noqa: E402
from rohrlaser import staffel_einzelangebot as se  # noqa: E402
from rohrlaser.angebot_oben import _versand_text  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


try:
    from pypdf import PdfReader
except ImportError:         # ohne pypdf nur erzeugen
    PdfReader = None


def pdf_text(pfad):
    return "".join(s.extract_text() for s in PdfReader(str(pfad)).pages) if PdfReader else None


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db, dict(nummer="2026-00042"))
db.zusatz_setzen(aid, "anfrage_akte", "A-2026-0815")            # Hauptangebot aus einer Anfrage
sid = db.staffel_stufe_neu(aid, dict(bezeichnung="Großserie"))
db.staffel_neu(aid, dict(schluessel="Rahmen", menge=6, stufe_id=sid))
db.staffel_neu(aid, dict(schluessel="10", menge=72, stufe_id=sid))
haupt = db.angebot(aid)
k, tab = rechnen.preisbasis_anwenden(haupt, db.kontext(), db.tabellen())
neu = se.erstellen(db, aid, sid, k, tab, rechnen.einstellungen_fest(tab, db.einstellungen()))
e = db.angebot(neu)
assert e["nummer"] == "2026-00042-S1"
assert anfragen_akten.akten_zum_angebot(db, neu) == [] and anfragen_akten.akten_zum_angebot(db, aid) == ["A-2026-0815"]
assert e["staffel_bezug"]["anfrage_akte"] == "A-2026-0815"
assert e["staffel_bezug"]["mengen"] == [["Rahmen", 6, "Satz"], ["10", 72, "Stück"]]
zeile = se.pdf_zeile(e)
assert zeile == "Mengenstaffel S1 zu Angebot 2026-00042 (6 Sätze Rahmen · Pos. 10: 72 Stück)", zeile
assert se.pdf_zeile(e, englisch=True) == "Quantity break S1 to quotation 2026-00042 (6 sets Rahmen · item 10: 72 pcs)"
assert se.pdf_zeile(haupt) == ""
ok("Verknüpfung: Mengen der Stufe für das PDF, Anfrage nur als Hinweis (bleibt beim Hauptangebot)")

# ------------------------------------------------------------------ 1/2 PDF
fenster = Hauptfenster(db, tmp, stumm=True)


def pdf_aus_fenster(i, name):
    w = fenster.angebot_oeffnen(i)
    assert w.optimieren()
    ang = ausgabe.angebot(w.kopf, w.positionen, w._rechnung()[0], w.k, w.einst,
                          staffelpreise=(w.kopf.get("staffelpreise") or {}).get("zeilen") or ())
    if englisch.aktiv(w.kopf):          # wie das Angebotsfenster (angebot_ausgabe)
        ang = englisch.angebot(ang, w.einst)
    pdf.angebot_pdf(tmp / name, w.kopf, ang, w.einst)
    assert (tmp / name).stat().st_size > 1000
    return ang


ang = pdf_aus_fenster(neu, "einzel.pdf")
preis10 = next(z["preis"] for z in ang["zeilen"] if z.get("art") == "teil" and str(z.get("pos")) == "10")
assert abs(preis10 - e["staffel_bezug"]["preis_stufe"]["10"]) < se.CENT
db.angebot_aendern(neu, "englisch", "ja")
pdf_aus_fenster(neu, "einzel_en.pdf")
db.angebot_aendern(neu, "englisch", None)
w = fenster.angebot_oeffnen(aid)
w.staffelpreise_rechnen()
pdf_aus_fenster(aid, "haupt.pdf")
t = pdf_text(tmp / "einzel.pdf")
if t is not None:
    flach = " ".join(t.split())
    assert "2026-00042-S1" in flach and zeile in flach, flach[:600]
    assert f"{preis10:.2f}".replace(".", ",") in flach
    assert "Ab 24" not in flach and "Staffel" not in flach.replace("Mengenstaffel", ""), "keine Staffeltabelle"
    en = " ".join(pdf_text(tmp / "einzel_en.pdf").split())
    assert "Quantity break S1 to quotation 2026-00042" in en, en[:600]
    h = " ".join(pdf_text(tmp / "haupt.pdf").split())
    assert "Mengenstaffel" not in h and "2026-00042" in h and "2026-00042-S1" not in h
    ok(f"PDF: Einzelangebot mit Zeile „{zeile}“, Pos. 10 {preis10:.2f} € = Staffelpreis, ohne Staffeltabelle; "
       "englisch; Hauptangebot unverändert")
else:
    ok("PDF erzeugt (pypdf fehlt: Text nicht geprüft)")

# ------------------------------------------------------------------ 3 Mail
einst = db.einstellungen()
assert "2026-00042-S1" in angebot_mail.betreff(e, einst), angebot_mail.betreff(e, einst)
haupt_versand = db.angebot(aid)["versand"]
m = angebot_mail.eintrag("einkauf@beispiel.de", pdf=tmp / "einzel.pdf", angebot=e["nummer"],
                         betreff_=angebot_mail.betreff(e, einst))
db.versand_setzen(neu, [m])
v = angebot_mail.bestaetigen(db, neu, m["kennung"], True, wer="PB")
assert v and v["anfragen"] == [], v
assert [x["status"] for x in db.angebot(neu)["versand"]] == [angebot_mail.BESTAETIGT]
assert db.angebot(aid)["versand"] == haupt_versand, "Hauptangebot: Versandverlauf unverändert"
hinweis = se.anfrage_hinweis(db.angebot(neu))
assert "A-2026-0815" in hinweis and "bleibt offen" in hinweis
assert se.anfrage_hinweis(db.angebot(aid)) == ""
ok("Mail: Betreff mit 2026-00042-S1, Versand nur im Einzelangebot, Anfrage A-2026-0815 bleibt offen (Hinweis)")

# ------------------------------------------------------------------ 4 Versandverlauf des Hauptangebots
eintraege = [x for x in haupt_versand if x.get("art") == se.VERSAND_ART]
assert len(eintraege) == 1
text = _versand_text(eintraege[0])
assert text.endswith("Einzelangebot 2026-00042-S1 aus Stufe S1 erstellt") and "als verschickt" not in text, text
ok(f"Versandverlauf des Hauptangebots: „{text}“")
db.schliessen()
print("test_staffel_einzelangebot_pdf OK")
