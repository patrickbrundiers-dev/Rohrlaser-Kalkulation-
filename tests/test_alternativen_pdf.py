"""Alternativpositionen im Angebots-PDF und in der Angebotsakte (C-2026-007 P5, Patrick 05.12.2026).

P1 Szenario 14: Angebotssumme mit und ohne Alternativen bitgleich (nie in netto)
P2 Darstellung A (Vorgabe): „Alternative 10A …“ unter der Hauptposition mit Preis je Stück, Hinweis „nicht in der
   Angebotssumme“; abgelehnte/inaktive nie im PDF
P3 Darstellung B (Einstellung pdf_alternativen): eigene Zeile „10A“, Gesamt in Klammern
P4 Preis im PDF = Preis des Austauschlaufs; nach einer Änderung im Entwurf vor dem PDF neu gerechnet
P5 Szenario 15: verschicktes Angebot – PDF-Daten mit Alternativen ändern die Fassung nicht (bitgleich)
P6 Angebotsakte: Kundenseite nennt die Alternativen, Seite 7 intern mit Selbstkosten, Summe damit, Prüfsumme
P7 Englisches Angebot: feste Texte übersetzt
P8 Funktion aus: keine Alternativen im PDF

Aufruf: python tests/test_alternativen_pdf.py (mit werkzeuge/mit_pg.py)
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import akte_pdf, alternativen as alt, englisch, pdf  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


def text(pfad):
    return " ".join(subprocess.run(["pdftotext", str(pfad), "-"], capture_output=True, text=True).stdout.split())


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
f = Hauptfenster(db, tmp, stumm=True)
s = f.angebot_oeffnen(aid)
assert s.optimieren()
s.neu_laden()
p10 = next(p for p in s.positionen if p["pos"] == 10)
ws = next(w for w in sorted(s.k.werkstoffe) if w != p10["werkstoff_id"])
a_id = alt.erstellen(db, aid, p10["id"], {"werkstoff_id": ws}, titel="Edelstahl", k=s.k)
b_id = alt.erstellen(db, aid, p10["id"], {"stueck": int(p10["stueck"]) * 5}, k=s.k)
c_id = alt.erstellen(db, aid, p10["id"], {"stueck": 3}, k=s.k)
alt.status_setzen(db, aid, b_id, alt.AUSGEWAEHLT)
alt.status_setzen(db, aid, c_id, alt.ABGELEHNT)
s.neu_laden()

# --- P1
ohne = s.angebot_daten(alternativen=False)
mit = s.angebot_daten()
assert mit["netto"] == ohne["netto"] and mit["brutto"] == ohne["brutto"], (mit["netto"], ohne["netto"])
z10 = next(z for z in mit["zeilen"] if z.get("pos") == 10)
assert [x["nummer"] for x in z10["alternativen"]] == ["10A", "10B"], "abgelehnte 10C nie im PDF"
assert not any(z.get("alternativen") for z in ohne["zeilen"])
ok(f"P1 Angebotssumme mit/ohne Alternativen gleich ({mit['netto']:.2f} €), 10C (abgelehnt) fehlt")

# --- P4 Preis = Austauschlauf
erg = {a["id"]: alt.ergebnis(a) for a in alt.alle(db, aid) if alt.ist_alternative(a)}
assert z10["alternativen"][0]["preis"] == erg[a_id]["preis"] and erg[a_id]["preis"] > z10["preis"]
s.db.position_aendern(next(p for p in s.positionen if p["pos"] == 20)["id"], "stueck", 41)
s.neu_laden()
kopf = db.angebot(aid)
haupt, _ = alt.trennen(alt.alle(db, aid))
assert alt.veraltet(next(a for a in alt.alle(db, aid) if a["id"] == a_id), kopf, haupt, s.k, s.tabellen, s.einst)
neu = s.angebot_daten()
a_neu = next(a for a in alt.alle(db, aid) if a["id"] == a_id)
assert not alt.veraltet(a_neu, kopf, haupt, s.k, s.tabellen, s.einst), "vor dem PDF neu gerechnet und gespeichert"
assert next(z for z in neu["zeilen"] if z.get("pos") == 10)["alternativen"][0]["preis"] == alt.ergebnis(a_neu)["preis"]
ok("P4 Preis im PDF aus dem Austauschlauf; nach Änderung vor dem PDF neu gerechnet")

# --- P2 / P3 PDF
for art, marke in ((alt.UNTER, "A"), (alt.EIGENE, "B")):
    s.einst = dict(s.einst, pdf_alternativen=art)
    ang = s.angebot_daten()
    assert ang["alternativen_darstellung"] == art
    ziel = tmp / f"angebot_{marke}.pdf"
    pdf.angebot_pdf(str(ziel), s.kopf, ang, s.einst)
    t = text(ziel)
    assert "nicht in der Angebotssumme" in t and "10C" not in t, t[:400]
    if marke == "A":
        assert "Alternative 10A – Edelstahl: Werkstoff" in t and "Alternative 10B" in t, t[:1500]
        assert "vom Kunden ausgewählt" in t
    else:
        assert "10A" in t and "Alternative zu Pos. 10: Edelstahl" in t and "(" in t
s.einst = dict(s.einst, pdf_alternativen=alt.UNTER)
ok("P2/P3 PDF: Darstellung A unter der Hauptposition, B als eigene Zeilen 10A/10B, Hinweis nicht in der Summe")

# --- P7 englisch
en = englisch.angebot(s.angebot_daten(), s.einst)
ziel = tmp / "angebot_en.pdf"
pdf.angebot_pdf(str(ziel), dict(s.kopf, **{englisch.FELD: "ja"}), en, s.einst)
t = text(ziel)
assert "not included in the quotation total" in t, t[:1500]
de_alt = [a for z in s.angebot_daten()["zeilen"] for a in z.get("alternativen") or ()]
en_alt = [a for z in en["zeilen"] for a in z.get("alternativen") or ()]
assert en_alt and all(e["text"] == englisch.text(d["text"]) and e["kurz"] == englisch.text(d["kurz"])
                      for d, e in zip(de_alt, en_alt)), "Texte der Alternativen übersetzt (Codex #845)"
ok("P7 englisches Angebot: Alternative – not included in the quotation total")

# --- P6 Angebotsakte
akte = s.akte_sammeln(bilder=False)
zk = next(z for z in akte["kunde"]["zeilen"] if z["pos"] == "10")
assert [x["nummer"] for x in zk["alternativen"]] == ["10A", "10B"] and "selbst_teil" not in zk["alternativen"][0]
assert [x["nummer"] for x in akte["alternativen"]] == ["10A", "10B"]
assert all(x["selbst_teil"] and x["netto_mit"] and x["kennung"] for x in akte["alternativen"])
assert akte["kunde"]["netto"] == mit["netto"] or abs(akte["kunde"]["netto"] - s.angebot_daten()["netto"]) < 0.005
pfad = tmp / "akte.pdf"
akte_pdf.schreiben(str(pfad), akte, s.einst)
t = text(pfad)
assert "Alternative 10A" in t and "Alternativpositionen (nicht in der Angebotssumme)" in t
kpfad = tmp / "akte_kunde.pdf"
akte_pdf.schreiben(str(kpfad), akte, s.einst, art="kunde")
tk = text(kpfad)
assert "Alternative 10A" in tk and "Selbstkosten je Stk." not in tk, "intern bleibt intern"
ok("P6 Angebotsakte: Kundenseite mit Alternativen, Seite 7 intern mit Selbstkosten, Summe damit, Prüfsumme")

# --- P5 verschickt bitgleich
db.vorgang_setzen(aid, "Verschickt")
s.db.position_aendern(next(p for p in s.positionen if p["pos"] == 50)["id"], "stueck", 61)
s.neu_laden()
vorher = db.angebot_stand(aid)
ang = s.angebot_daten()
assert db.angebot_stand(aid)["positionen"] == vorher["positionen"], "verschickte Fassung unverändert"
assert next(z for z in ang["zeilen"] if z.get("pos") == 10)["alternativen"], "im Speicher gerechnet"
ok("P5 verschickt: Alternativen im Speicher gerechnet, Fassung bitgleich")

# --- P8 Funktion aus
db.einstellung_setzen("funktion_alternativen", "nein")
assert not any(z.get("alternativen") for z in s.angebot_daten()["zeilen"])
db.einstellung_setzen("funktion_alternativen", "ja")
ok("P8 Funktion aus: keine Alternativen im PDF")

# Kleinteile je 100 Stück: Akte Seite 7 nennt die Preiseinheit (Codex-Befund #840)
from rohrlaser import angebotsakte  # noqa: E402
x = angebotsakte._alternativen(dict(netto=100.0, zeilen=[dict(preis=2.0, preiseinheit=1, alternativen=[dict(
    nummer="10A", preis=150.0, preiseinheit=100, netto_mit=90.0)])]))[0]
assert x["preiseinheit"] == 100 and x["haupt_preiseinheit"] == 1 and x["differenz"] == -10.0, x
ok("Akte: Preis der Alternative mit Preiseinheit")
print("Alle Prüfungen bestanden.")
