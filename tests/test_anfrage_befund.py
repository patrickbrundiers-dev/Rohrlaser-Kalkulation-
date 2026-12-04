"""A-2026-006 P1 (Patrick 03.12.2026, „Plan freigegeben alle Empfehlungen“): gemeinsames Anforderungsmodell
(anfrage_befund.py). Alle Funde je Feld bleiben erhalten (Quelle, Fundstelle, Weg, Stufe), der geltende Wert folgt den
Quellenregeln und stimmt mit dem überein, was die Leser in die Messwerte schreiben; gespeichert in
step_merkmale['anfrage_befund'] (F1, kein Schema-Sprung). Ohne Qt, ohne Datenbank, ohne Netz.

Aufruf: python tests/test_anfrage_befund.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import anfrage_befund as ab, pdf_art, step_pruefung  # noqa: E402
from rohrlaser.stammdaten import beispieldaten  # noqa: E402

WS = beispieldaten()["werkstoffe"]


def ok(text):
    print("OK    ", text)


def gilt(m, feld):
    g = ab.aus_messwerte(m).gilt(feld)
    return None if g is None else g.wert


# --- Menge: Formular-Tabelle, Fundstelle, Zeichnung weicht ab (F4: Formular gilt, gelb)
FORMULAR = [dict(datei="Anfrage.pdf", text="1 MG-01 1.4301 10 Stk",
                 tabelle=[dict(pos="1", artikel="MG-01", werkstoff="1.4301", menge="10", text="1 MG-01 1.4301 10")],
                 zeichnungen=[dict(datei="MG-01.pdf", seite=1, artikel="MG-01", stueck=12, werkstoff_text="S235JR",
                                   text="Werkstoff S235JR")])]
m = dict(datei="MG-01.stp", artikel="MG-01", profilform="Rechteckrohr", _werkstoff="S235-10219", _werkstoff_auto="STEP")
pdf_art.anwenden([m], FORMULAR, WS, WS)
b = ab.aus_messwerte(m)
assert m["_stueck"] == 10 and gilt(m, "menge") == 10, m
g = b.gilt("menge")
assert g.weg == "tabelle" and g.quelle == "Anfrage.pdf" and g.stufe == ab.SICHER, g
assert [w.wert for w in b.widersprueche("menge")] == [12] and b.stufe("menge") == ab.WIDERSPRUCH, b.werte
ok("Menge aus der Tabelle gilt, Zeichnung mit 12 Stück bleibt als Widerspruch erhalten")

# --- Werkstoff: Formular vor Zeichnung vor STEP (F2), alle drei Funde bleiben
assert m["_werkstoff"] == "1.4301" and gilt(m, "werkstoff") == "1.4301", m
wege = {w.weg: w.wert for w in b.werte["werkstoff"]}
assert wege["formular"] == "1.4301" and wege["step"] == "S235-10219" and wege["zeichnung"] == "S235JR", wege
assert b.stufe("werkstoff") == ab.WIDERSPRUCH
ok("Werkstoff: Anfrageformular gilt, STEP-Vorbelegung und Zeichnung als abweichende Funde")

# --- von Hand im Prüfdialog: bestätigt, geht allem vor, Funde bleiben
m["_stueck"] = 15
m["_werkstoff"] = "S235-10219"
b = ab.aus_messwerte(m)
assert b.gilt("menge").wert == 15 and b.stufe("menge") == ab.BESTAETIGT, b.werte["menge"]
assert {w.wert for w in b.werte["menge"]} == {15, 10, 12}
assert b.gilt("werkstoff").wert == "S235-10219" and b.gilt("werkstoff").weg == "hand", b.werte["werkstoff"]
m["_werkstoff"] = "1.0570"          # keiner der Funde: von Hand
assert ab.aus_messwerte(m).gilt("werkstoff").weg == "hand"
ok("Werte von Hand gelten (Stufe „von Hand“), die gelesenen Funde bleiben sichtbar")

# --- Mail-Werkstoff (P0-3) und fehlende Menge
teile = [dict(datei="A.stp", profilform="Rechteckrohr", _werkstoff="S235-10219", _werkstoff_auto="STEP")]
pdf_art.mail_werkstoff(teile, "1.4301")
b = ab.aus_messwerte(teile[0])
assert b.gilt("werkstoff").wert == "1.4301" and b.gilt("werkstoff").weg == "mail", b.werte
assert [w.wert for w in b.widersprueche("werkstoff")] == ["S235-10219"]
m = dict(datei="X-99.stp", artikel="X-99", profilform="Rechteckrohr")
pdf_art.anwenden([m], [dict(datei="Anfrage.pdf", text="MG-01 10 Stk")], None)
assert m.get("_stueck_fehlt") and ab.aus_messwerte(m).stufe("menge") == ab.FEHLT, m
ok("Mail-Werkstoff vor STEP; Menge nicht gefunden = Stufe „nicht erkannt“, nie erfunden")

# --- Satzbezug (F4) und Staffel als eigene Felder
m = dict(datei="MG-01.stp", artikel="MG-01", profilform="Rechteckrohr", _stueck=10, _stueck_formular=False,
         _stueck_vorschlag=10, _stueck_quelle="Anfrage.pdf", _stueck_hinweis="(10 je Satz/BG × 4 = 40 gesamt?)",
         _stueck_staffel=[10, 25, 50], _stueck_je_bg="Zeichnung BG.pdf S. 1 Stückliste Pos. 3: 2 je Baugruppe")
b = ab.aus_messwerte(m)
assert b.gilt("menge").bezug == "satz" and b.stufe("menge") == ab.PRUEFEN
assert b.gilt("staffel").wert == (10, 25, 50) and b.gilt("menge_je_bg").wert == 2
ok("Menge mit Satzbezug bleibt „bitte prüfen“, Staffel und Stück je Baugruppe als eigene Felder")

# --- Revision: Importprofil vor Dateiname, unklare Revision mehrdeutig
m = dict(datei="MG-01 Rev. B.stp", artikel="MG-01", _revision="C")
assert gilt(m, "revision") == "C" and [w.wert for w in ab.aus_messwerte(m).widersprueche("revision")] == ["Rev. B"]
m = dict(datei="MG-01 Rev. B.stp", artikel="MG-01", _stueck_fehlt=True,
         _stueck_hinweis="mehrere Dateien zu MG-01: MG-01 Rev. A.stp, MG-01 Rev. B.stp – bitte Revision prüfen")
assert ab.aus_messwerte(m).stufe("revision") == ab.MEHRDEUTIG, ab.aus_messwerte(m).werte
ok("Revision: Importprofil vor Dateiname; mehrere Revisionen = mehrdeutig")

# --- Menge nur aus der Zeichnung, danach im Prüfdialog geändert: von Hand, der gelesene Wert bleibt (Codex #815)
m = dict(datei="MG-07.stp", artikel="MG-07", profilform="Rechteckrohr")
pdf_art.anwenden([m], [dict(datei="Anfrage.pdf", text="Anfrage", zeichnungen=[
    dict(datei="MG-07.pdf", seite=1, artikel="MG-07", stueck=6, text="")])], None)
assert m["_stueck"] == 6 and ab.aus_messwerte(m).gilt("menge").weg == "zeichnung", m
m["_stueck"] = 9
b = ab.aus_messwerte(m)
assert b.gilt("menge").wert == 9 and b.gilt("menge").weg == "hand" and {w.wert for w in b.werte["menge"]} == {9, 6}
ok("Menge nur aus der Zeichnung: Änderung im Prüfdialog gilt als von Hand, die 6 der Zeichnung bleibt")

# --- Speichern in step_merkmale und zurücklesen
m = dict(datei="MG-01.stp", artikel="MG-01", profilform="Rechteckrohr", _werkstoff="S235-10219", _werkstoff_auto="STEP")
pdf_art.anwenden([m], FORMULAR, WS, WS)
d = json.loads(step_pruefung.speicherwert(m))
assert "anfrage_befund" in d and d["anfrage_befund"]["menge"][0]["wert"] == 10, d.get("anfrage_befund")
b2 = ab.lesen(json.dumps(d))
assert b2.gilt("menge").wert == 10 and b2.gilt("werkstoff").wert == "1.4301"
assert [w.wert for w in b2.widersprueche("menge")] == [12]
assert ab.lesen(json.dumps(dict(merkmale=[]))) is None and ab.speicherform(dict(datei="A.stp")) == {}
assert len(json.dumps(d["anfrage_befund"])) < 1500, len(json.dumps(d["anfrage_befund"]))
ok("Befund in step_merkmale gespeichert (kompakt), zurückgelesen gilt dasselbe")

# --- Anzeige: Zeilen und Einzelheiten
z = ab.zeilen(b2)
assert z[0].startswith("Stückzahl: 10 (Anfrage.pdf)") and "Widerspruch" in z[0], z
assert any(x.strip().startswith("abweichend: 12") for x in z), z
assert "gilt: 10" in ab.details(b2) and "Quelle Anfrage.pdf" in ab.details(b2)
assert ab.zeilen(None) == [] and ab.details(None) == ""
ok("Prüfdialog-Text: geltender Wert, Stufe, abweichende Funde; Einzelheiten mit Quelle")

# --- Sätze: kein Befund (Menge kommt aus dem Satz)
assert ab.aus_messwerte(dict(datei="S.stp", _saetze=[1], _stueck=3, _stueck_formular=True)).werte == {}
ok("Sätze ohne Befund")
print("\nAlle Prüfungen bestanden.")
