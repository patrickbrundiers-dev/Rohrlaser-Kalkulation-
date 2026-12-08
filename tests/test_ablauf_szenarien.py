"""Systemaudit A-2026-008 Paket F: Pflicht-Szenarien 2 und 5 als ein durchgehender Rundgang (Qt offscreen,
nur erfundene Daten).

Ablauf: Mail ohne Anhang im Anfrage-Ordner -> Anfrage mit Kennzeichen „ohne Anhang“ -> Kalkulieren legt ein Angebot
ohne Positionen mit Kundendaten an -> Positionen erfasst, optimiert -> Angebots-PDF verschickt -> Beauftragt mit
Auftragsbestätigung -> Fertigungsauftrag übernommen und freigegeben -> Rückmeldungen (Laser 20 % länger, 1 Teil
Ausschuss) -> Nachkalkulation aus den Rückmeldungen -> Erlös = angebotene Summe, Deckungsbeitrag kleiner als geplant,
Fall in der Auswertung. Jeder Schritt prüft, dass der vorige Stand erhalten bleibt (gleiche Summe, gleiche Teile).

Aufruf: python tests/test_ablauf_szenarien.py   (QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pypdfium2 as pdfium  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import mail_testdateien  # noqa: E402
from rohrlaser import anfragen, auftraege as au, auftrag_av as av, auftrag_produktion as pr  # noqa: E402
from rohrlaser import nachkalk_rueckmeldung as nr, nachkalkulation as nk  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


def pdf_text(pfad):
    doc = pdfium.PdfDocument(str(pfad))
    try:
        return "\n".join(seite.get_textpage().get_text_range() for seite in doc)
    finally:
        doc.close()


def de(w):
    return f"{w:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


tmp = Path(tempfile.mkdtemp())
eingang = tmp / "Eingang"
eingang.mkdir()
alt = datetime.datetime.now() - datetime.timedelta(hours=2)
mail = eingang / "preisanfrage.eml"
mail.write_bytes(mail_testdateien.eml("Preisanfrage Rohre", "Guten Tag,\nunsere Anfrage-Nr. A-5501: was kosten 40 "
                                      "Stück RR 42,4x2, Länge 1000 mm, S235?\nGruß", "Einkauf Becker",
                                      "einkauf@becker.example", alt))
os.utime(mail, (alt.timestamp(), alt.timestamp()))

app = QApplication.instance() or QApplication([])
db = Datenbank(tmp / "prog" / "rohrlaser.db")
db.einstellung_setzen("benutzer_kuerzel", "PB")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
db.einstellung_setzen("mindestpreis", 0)
db.neu("kunden", dict(kundennr="K-55", name="Becker GmbH", ansprechpartner="Frau Probe",
                      email="einkauf@becker.example"))
db.einstellung_setzen(anfragen.OHNE_STEP, "ja")
f = Hauptfenster(db, tmp / "prog", stumm=True)
db.einstellung_setzen(anfragen.EINSTELLUNG, str(eingang))
f.start.anfragen.neu_laden(erzwingen=True)

# 1. Anfrage ohne Anhang -> Angebot ohne Positionen mit Kundendaten (Szenario 2)
seite = f.anfragen_seite
seite.neu_laden()
akten = {x.betreff: x for x in seite.akten}
akte = akten["Preisanfrage Rohre"]
assert akte.daten_art() == "leer", akte.daten_art()
seite.waehlen(akte.nr)
a_seite = seite.kalkulieren(kundennr="K-55")
assert a_seite is not None and not db.positionen(a_seite.id)
a = a_seite.id
kopf = db.angebot(a)
assert kopf["kundennr"] == "K-55" and kopf["kundenreferenz"] == "A-5501", kopf
ok("Szenario 2: Mail ohne Anhang -> Anfrage -> Angebot ohne Positionen, Kunde und Anfrage-Nr. aus der Mail")

# 2. Positionen erfassen, optimieren, Angebot verschicken
for n, (art, laenge, stueck) in enumerate((("R-1", 1000, 40), ("R-2", 600, 20))):
    db.position_neu(a, dict(pos=10 * (n + 1), artikel=art, bezeichnung=f"Rohr {art}", profil_id="RR 42,4x2,0",
                            werkstoff_id="S235-10219", laenge=laenge, stueck=stueck, schneidweg=300, einstiche=2))
f.angebot_schliessen(a)
s = f.angebot_oeffnen(a)
assert s.optimieren()
s.neu_laden()
t = pdf_text(s.angebot_pdf())
netto = db.angebot(a)["versand"][-1]["netto"]
assert netto > 0 and f"Summe netto {de(netto)} €" in t, (netto, t[-600:])
assert "A-5501" in t or "A-5501" in str(db.angebot(a).get("kundenreferenz")), t[:600]
f.angebot_schliessen(a)
ok(f"Angebot mit 2 Positionen optimiert und als PDF verschickt, Summe netto {de(netto)} €")

# 3. Beauftragt mit Auftragsbestätigung, Fertigungsauftrag (Szenario 5)
termin = datetime.date.today() + datetime.timedelta(days=15)
assert f.angebote.vorgang_setzen("Beauftragt", angebot_id=a, auftrag=("PO-5501", termin.isoformat()))
s = f.angebot_oeffnen(a)
p_ab = s.auftragsbestaetigung_pdf()
assert p_ab and de(netto) in pdf_text(p_ab), "AB mit gleicher Summe"
f.angebot_schliessen(a)
uid = au.uebernehmen(db, [a])
assert av.alle_uebernehmen(db, uid) >= 1 and av.freigeben(db, uid, "Rundgang ohne Prüfliste") is True
auf = au.auftrag(db, uid)
assert len(auf["positionen"]) == 2, auf["positionen"]
ok("Beauftragt: Auftragsbestätigung mit gleicher Summe, Fertigungsauftrag übernommen und freigegeben")

# 4. Rückmeldungen: Laser an Pos. 10 20 % länger und 1 Teil Ausschuss, Pos. 20 wie geplant
for i, p in enumerate(auf["positionen"]):
    laser = next(x for x in p["arbeitsgaenge"] if x["aktiv"] and nr._art(x) == "laser")
    soll, menge = laser["sollzeit"], laser["sollmenge"]
    aus = 1 if i == 0 else 0
    assert pr.rueckmelden(db, uid, p["uid"], laser["uid"], pr.ABGESCHLOSSEN, menge=menge - aus, ausschuss=aus,
                          minuten=round(soll * (1.2 if i == 0 else 1.0), 1))
assert nr.uebernehmen(db, uid) >= 3
ist = db.angebot(a)["nachkalkulation"]
assert ist["ausschuss_stk"] == 1 and nr.aus_rueckmeldung(ist, "laser_h"), ist
ok("Rückmeldungen übernommen: Laserzeit aus Ist ÷ Soll, Ausschuss gezählt")

# 5. Nachkalkulation: Erlös = angebotene Summe, Laser teurer -> Deckungsbeitrag Ist < Soll, Fall in der Auswertung
s = f.angebot_oeffnen(a)
v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, ist, kalk=s._rechnung())
assert abs(v["erloes"]["soll"] - netto) < 0.01 * len(s.positionen) * 40, (v["erloes"], netto)   # Rundung je Zeile
laser = next(z for z in v["zeilen"] if z["text"] == "Laserzeit")
assert laser["ist"] > laser["soll"] and laser["erfasst"] == "ja", laser
assert v["db"]["ist"] < v["db"]["soll"], v["db"]
s.nachkalk.neu_laden()
f.angebot_schliessen(a)
assert len(nk.faelle(db)[0]) == 1, nk.faelle(db)
ok("Nachkalkulation: Erlös wie Angebot, Laserzeit Ist > Soll, Deckungsbeitrag Ist < Soll, Fall gezählt")
print("test_ablauf_szenarien OK")
