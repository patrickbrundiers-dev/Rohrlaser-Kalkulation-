"""Lückenplan 17.12.2026 Paket 4 (Plan „Anfrageverwaltung Next Level“ 02.12.2026 P1 und P2 B): Vertriebskarte in der
Anfrage und Arbeitskorb „Heute zu erledigen“.

  H1 cockpit.naechster_termin folgt genau der Wiedervorlage der Startseite (steht dort genau dann, wenn ab <= heute)
  H2 Vertriebskarte: alle Fassungen eines Angebots, Vertriebsstand je Angebot (Entwurf, wartet auf Kunde, gewonnen,
     verloren mit Grund, ersetzt), Versand bestätigt/vorbereitet, nächste Aktion, Gesamtstand; auch bei erledigter
     Anfrage; Angebot mit einem Klick (Link angebot:)
  H3 Korb aus Anfragen: Kunde hat geantwortet, neu ohne Bearbeiter, überfällig, Versand nicht bestätigt, fehlende
     Angaben; jede Anfrage nur einmal
  H4 Korb aus Angeboten und Materialanfragen: Wiedervorlage fällig, Bestellung ohne Auftrag (nur junge), Lieferant
     fehlt nur bei Entwurf und eigenen Angeboten
  H5 Nur meine (mit Vertretung und unverteilten), Sortierung nach Dringlichkeit
  H6 Fenster: Größe mittel, Gruppen mit Zählern, nichts abgeschnitten, Öffnen springt zur Anfrage; eine kaputte Quelle
     lässt die anderen stehen
  H7 Lieferantenpreis mit „gültig ab“ (Materialplan 2.1): am Stichtag „heute fällig“, danach noch PREIS_TAGE Tage im
     Korb, Zukunft und abgelaufene nicht; Öffnen springt zum Material auf der Materialseite

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfrage_vertrieb_heute.py
"""
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import anfrage_vertrieb as av  # noqa: E402
from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import cockpit  # noqa: E402
from rohrlaser import heute_korb as hk  # noqa: E402
from rohrlaser import materialanfragen as ma  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


HEUTE = datetime.date.today()


def tag(n):
    return (HEUTE + datetime.timedelta(days=n)).isoformat()


# ---------------------------------------------------------------------------------------------- H1
faelle = 0
for vorgang in ("Entwurf", "Verschickt", "Beauftragt", "Abgelehnt"):
    for alter in (0, 5, 12, 25, 40):
        for versand in ([], [dict(datum=tag(-alter + 1))],
                        [dict(art="mail", status="bestaetigt", datum=tag(-alter), gesendet_am=tag(-alter + 2))],
                        [dict(art="nachgefasst", datum=tag(-3))], [dict(art="wiedervorlage", datum=tag(-9), am=tag(2))],
                        [dict(art="wiedervorlage", datum=tag(-9), am=tag(-1))]):
            for tage, nachfassen in ((30, 10), (14, 0), (0, 7)):
                z = dict(id=1, nummer="X", datum=tag(-alter), vorgang=vorgang, versand=versand)
                drin = bool(cockpit.wiedervorlagen([z], tage, HEUTE, nachfassen=nachfassen))
                t = cockpit.naechster_termin(z, tage, nachfassen=nachfassen)
                assert drin == bool(t and t[0] <= HEUTE), (z, tage, nachfassen, t)
                faelle += 1
assert cockpit.naechster_termin(dict(nummer="X", datum=tag(-1), vorgang="Verschickt", fremd="MK"), 30) is None
ok(f"naechster_termin = Wiedervorlage der Startseite ({faelle} Fälle)")

# ---------------------------------------------------------------------------------------------- Aufbau
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
ALT = (datetime.datetime.now() - datetime.timedelta(minutes=30)).timestamp()
db = Datenbank(tmp / "prog" / "rohrlaser.db")
db.einstellung_setzen("benutzer_kuerzel", "PB")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
db.einstellung_setzen("gueltigkeit", 30)
db.einstellung_setzen("nachfassen_tage", 10)
inbox = tmp / "Eingang"
inbox.mkdir()
db.einstellung_setzen(anfragen.EINSTELLUNG, str(inbox))
for n in ("rohr_a", "rohr_b", "rohr_c", "rohr_d", "rohr_e"):
    o = inbox / n
    o.mkdir()
    p = o / f"{n}.step"
    p.write_bytes(b"ISO-10303-21; " + n.encode())
    os.utime(p, (ALT, ALT))
fenster = Hauptfenster(db, tmp / "prog", stumm=True)
seite = fenster.anfragen_seite
seite.neu_laden()
nr = {a.betreff: a.nr for a in seite.akten}
abl = seite.ablage()


def angebot(nummer, datum, vorgang="Entwurf", netto=1000.0, ersetzt="", versand=(), bearbeiter="PB"):
    i = db.angebot_neu(dict(nummer=nummer, kunde="Muster GmbH"), zaehler=False)
    with db.con:
        db.con.execute("UPDATE angebote SET datum=?, vk_netto=?, ersetzt_durch=?, versand=?, bearbeiter=?, geaendert=? "
                       "WHERE id=?", (datum, netto, ersetzt or None, json.dumps(list(versand)), bearbeiter,
                                      datum, i))
    if vorgang != "Entwurf":
        db.vorgang_setzen(i, vorgang)
    return i


# ---------------------------------------------------------------------------------------------- H2
angebot("2026-07001", tag(-20), ersetzt="2026-07001-2", netto=900.0)
gesendet = dict(art="mail", status="bestaetigt", datum=tag(-5), gesendet_am=tag(-5))
angebot("2026-07001-2", tag(-6), "Verschickt", netto=950.5, versand=[gesendet])
angebot("2026-07002", tag(-6), "Abgelehnt", versand=[dict(art="absage", datum=tag(-2), grund="Preis zu hoch")])
seite.waehlen(nr["rohr_a"])
a = seite.uebernehmen()
a = abl.angebot_verknuepfen(a, "2026-07001")
a = abl.angebot_verknuepfen(a, "2026-07002")
a = abl.mail_vorbereitet(a, "2026-07001-2", status="uebergeben", kennung="k1")
a = abl.angebot_versendet(a, "2026-07001-2", kennung="k1", wie="Gesendete Elemente", gesendet_am=tag(-5) + "T09:00")
assert a.status == ak.ERLEDIGT              # Anfrage erledigt, das Angebot wartet aber auf den Kunden
k = av.karte(db, a, 30, 10)
nummern = [x["nummer"] for x in k["eintraege"]]
assert nummern == ["2026-07001", "2026-07001-2", "2026-07002"], nummern      # Fassung 2 ohne eigene Verknüpfung
e = {x["nummer"]: x for x in k["eintraege"]}
assert e["2026-07001"]["status"] == av.ERSETZT and "durch 2026-07001-2" in e["2026-07001"]["status_text"]
assert e["2026-07001-2"]["status"] == av.OFFEN and e["2026-07001-2"]["versandt"] == HEUTE - datetime.timedelta(5)
assert e["2026-07001-2"]["naechste"].startswith("Wiedervorlage ab ") and not e["2026-07001-2"]["faellig"]
assert e["2026-07001-2"]["netto"] == 950.5 and e["2026-07001-2"]["gueltig_bis"] == HEUTE + datetime.timedelta(24)
assert e["2026-07002"]["status"] == av.VERLOREN and "Preis zu hoch" in e["2026-07002"]["status_text"]
assert e["2026-07002"]["kontakt"] == (HEUTE - datetime.timedelta(2), "Absage")
assert k["gesamt"] == (av.OFFEN, "wartet auf Kunde")
html_ = av.html_text(k)
assert "href='angebot:2026-07001-2'" in html_ and "950,50 €" in html_ and "✕ verloren" in html_
seite.ordner_waehlen(ak.ERLEDIGT)
seite.waehlen(a.nr)
text = seite.inhalt.toPlainText()
assert "Vertrieb / Angebotsentscheidung" in text and "wartet auf Kunde" in text, text
# Bestellung: gewonnen, ohne Auftrag „Auftrag anlegen“; Gesamtstand gewonnen schlägt verloren
db.vorgang_setzen(db.con.execute("SELECT id FROM angebote WHERE nummer='2026-07001-2'").fetchone()[0], "Beauftragt")
k = av.karte(db, seite.akte(a.nr), 30, 10)
e = {x["nummer"]: x for x in k["eintraege"]}
assert e["2026-07001-2"]["status"] == av.GEWONNEN and e["2026-07001-2"]["naechste"] == "Auftrag anlegen"
assert k["gesamt"][0] == av.GEWONNEN
# Entwurf mit vorbereiteter, nicht bestätigter Mail: Versand bestätigen
angebot("2026-07003", tag(0))
seite.waehlen(nr["rohr_b"])
b = seite.uebernehmen()
b = abl.mail_vorbereitet(abl.angebot_verknuepfen(b, "2026-07003"), "2026-07003", status="uebergeben", kennung="k3")
x = av.karte(db, b, 30, 10)["eintraege"][0]
assert x["status"] == av.ENTWURF and x["naechste"] == "Versand bestätigen" and x["faellig"]
assert x["versand_hinweis"] == "Versand vorbereitet, nicht bestätigt"
assert av.karte(db, seite.akte(nr["rohr_c"]), 30) is None                    # ohne Angebot keine Karte
ok("Vertriebskarte: Fassungen, Stand je Angebot, Versand, nächste Aktion, Gesamtstand, auch bei erledigter Anfrage")

# ---------------------------------------------------------------------------------------------- H3
seite.neu_laden()
seite.waehlen(nr["rohr_c"])
c = seite.uebernehmen()
seite.waehlen(c.nr)
seite.warten_setzen("intern", HEUTE - datetime.timedelta(days=7), "Preis klären")      # Wiedervorlage überfällig
seite.waehlen(nr["rohr_d"])
d = seite.uebernehmen()
seite.waehlen(d.nr)
seite.warten_setzen("kunde", HEUTE + datetime.timedelta(days=5), "Zeichnung")
seite.antwort_erhalten()
seite.waehlen(nr["rohr_e"])
seite.neu_laden()
eintraege = hk.aus_akten(seite.akten, seite.aufgabe, lambda akte: ["Werkstoff"] if akte.nr == nr["rohr_b"] else [])
je = {}
for x in eintraege:
    je.setdefault(x["vorgang"], []).append(x["gruppe"])
assert je[f"Anfrage {nr['rohr_c']}"] == ["faellig"], je
assert je[f"Anfrage {nr['rohr_d']}"] == ["antwort"], je
assert je[f"Anfrage {nr['rohr_e']}"] == ["neu"], je
assert je["Angebot 2026-07003"] == ["versand"], je
assert f"Anfrage {nr['rohr_a']}" not in je                    # erledigt, Angebot versendet: nichts zu tun
assert all(len(v) == 1 for k_, v in je.items() if k_.startswith("Anfrage")), je
ziel = next(x for x in eintraege if x["gruppe"] == "versand")["ziel"]
assert ziel == "versand:2026-07003"
ok("Korb aus Anfragen: Antwort, neu, überfällig, Versand nicht bestätigt; jede Anfrage nur einmal")

# ---------------------------------------------------------------------------------------------- H4
zeilen = [dict(id=1, nummer="A1", datum=tag(-40), vorgang="Verschickt", versand=[], bearbeiter="PB", kunde="K"),
          dict(id=2, nummer="A2", datum=tag(-3), geaendert=tag(-3), vorgang="Beauftragt", versand=[], bearbeiter="MK",
               auftragsnr="B-77"),
          dict(id=3, nummer="A3", datum=tag(-90), geaendert=tag(-90), vorgang="Beauftragt", versand=[]),
          dict(id=4, nummer="A4", datum=tag(-3), geaendert=tag(-3), vorgang="Beauftragt", versand=[]),
          dict(id=5, nummer="A5", datum=tag(-3), geaendert=tag(-3), vorgang="Beauftragt", versand=[], fremd="MK")]
korb = hk.aus_angeboten(zeilen, 30, 10, HEUTE, auftrag_nummern={"A4"})
assert [(x["gruppe"], x["vorgang"]) for x in korb] == [("wiedervorlage", "Angebot A1"), ("bestellung", "Angebot A2")]
assert korb[1]["was"] == "Auftrag anlegen (Bestell-Nr. B-77)" and korb[1]["wer"] == "MK" and korb[0]["stufe"] == 2
assert [x["gruppe"] for x in hk.aus_angeboten(zeilen, 30, 10, HEUTE)] == ["wiedervorlage"]   # ohne Auftragsmodul
mas = [dict(status=ma.VERSENDET, nummer="E1", lieferant="Stahl AG", versendet=tag(-4) + "T08:00", kunde="K"),
       dict(status=ma.VERSENDET, nummer="V1", lieferant="Stahl AG"),
       dict(status=ma.ERHALTEN, nummer="E1", lieferant="Rohr KG"),
       dict(status=ma.VERSENDET, nummer="E1", lieferant="Blech KG", fremd="MK")]
korb = hk.aus_materialanfragen(mas, {"E1": "Entwurf", "V1": "Verschickt"}, HEUTE)
assert [x["was"] for x in korb] == ["Antwort von Stahl AG fehlt (seit 4 Tagen)"], korb
ok("Korb aus Angeboten und Materialanfragen: Wiedervorlage, Bestellung ohne Auftrag, Lieferant fehlt")

# ---------------------------------------------------------------------------------------------- H5
alle = [hk._eintrag("technik", "t", "Anfrage 1", "anfrage:1", wer="PB"),
        hk._eintrag("faellig", "f", "Anfrage 2", "anfrage:2", faellig=HEUTE, wer="MK", stufe=1),
        hk._eintrag("faellig", "g", "Anfrage 3", "anfrage:3", faellig=HEUTE - datetime.timedelta(3), wer="AB",
                    stufe=3),
        hk._eintrag("neu", "n", "Anfrage 4", "anfrage:4")]
assert [x["vorgang"] for x in hk.sortieren(alle)] == ["Anfrage 3", "Anfrage 2", "Anfrage 4", "Anfrage 1"]
assert {x["vorgang"] for x in hk.filtern(alle, "PB", {"AB"}, True)} == {"Anfrage 1", "Anfrage 3", "Anfrage 4"}
assert len(hk.filtern(alle, "PB", (), False)) == 4 and len(hk.filtern(alle, "", (), True)) == 4
assert [g for g, _t, _e in hk.gruppiert(alle)] == ["faellig", "neu", "technik"]
ok("Nur meine mit Vertretung und unverteilten; Sortierung nach Dringlichkeit")

# ---------------------------------------------------------------------------------------------- H6
from rohrlaser import dialog_rahmen  # noqa: E402
import dialog_rundgang as dr  # noqa: E402

dialog_rahmen.einrichten(app)
assert seite.heute_knopf.text() == "Heute" and seite.heute_knopf.minimumSizeHint().width() <= seite.ansicht.minimumWidth()
dlg = seite.heute_zeigen(stumm=True)
assert dialog_rahmen.groessenklasse(dlg) == "mittel" and dlg.windowTitle() == "Heute zu erledigen"
titel = [dlg.liste.topLevelItem(i).text(0) for i in range(dlg.liste.topLevelItemCount())]
assert any(t.startswith("Überfällig oder heute fällig (") for t in titel), titel
assert any(t.startswith("Kunde hat geantwortet (") for t in titel), titel
assert any(t.startswith("Angebote: Versand nicht bestätigt (") for t in titel), titel
assert not any(t.startswith("Bestellung ohne Auftrag") for t in titel), titel      # noch kein Auftrag im Programm
dlg.show()
app.processEvents()
app.processEvents()
assert not dr.fenster_pruefen(dlg), dr.fenster_pruefen(dlg)
g = next(dlg.liste.topLevelItem(i) for i in range(dlg.liste.topLevelItemCount())
         if dlg.liste.topLevelItem(i).text(0).startswith("Überfällig"))
dlg.liste.setCurrentItem(g.child(0))
assert dlg.oeffnen() == f"anfrage:{c.nr}" and dlg.ziel == f"anfrage:{c.nr}"
seite.ordner_waehlen("neu")
seite._link(QUrl(dlg.ziel))
assert seite.akte().nr == c.nr
dlg.nur_meine.setChecked(False)
assert not dlg.leer.isVisible() and dlg.liste.topLevelItemCount() >= 4
alt_angebote = db.angebote
db.angebote = lambda *a_, **k_: (_ for _ in ()).throw(RuntimeError("kaputt"))
try:
    eintraege, fehler = hk.sammeln(seite)
finally:
    db.angebote = alt_angebote
assert fehler == ["Angebote"] and any(x["gruppe"] == "faellig" for x in eintraege), (fehler, eintraege)
ok("Fenster: mittel, Gruppen mit Zählern, nichts abgeschnitten, Öffnen springt zur Anfrage, Quellen einzeln")

# ---------------------------------------------------------------------------------------------- H7
from rohrlaser import materialplattform as mp  # noqa: E402

lz = [dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", lieferant="Nord", basis="€/m", preis=3.5,
           gueltig_ab=tag(0)),
      dict(profil_id="RR 42,4x2,0", werkstoff_id="S235-10219", lieferant="Süd", basis="€/kg", preis=1.25,
           gueltig_ab=tag(-3)),
      dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", lieferant="West", preis=4, gueltig_ab=tag(2)),
      dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", lieferant="Ost", preis=4, gueltig_ab=tag(-hk.PREIS_TAGE)),
      dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", lieferant="Alt", preis=4, gueltig_ab=tag(-1),
           gueltig_bis=tag(-1)),
      dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", lieferant="Ohne Datum", preis=4)]
korb = hk.aus_lieferantenpreisen(lz, HEUTE)
assert [(x["was"], x["stufe"]) for x in korb] == [("Preis von Nord gilt ab heute (3,50 €/m)", 1),
                                                   (f"Preis von Süd gilt seit {HEUTE - datetime.timedelta(3):%d.%m.}"
                                                    " (1,25 €/kg)", 0)], korb
assert all(x["gruppe"] == "preis" and not x["wer"] for x in korb)
assert hk.material_aus_ziel(korb[1]["ziel"].partition(":")[2]) == ("RR 42,4x2,0", "S235-10219"), korb[1]["ziel"]
assert QUrl(korb[1]["ziel"]).isValid()
db.neu(mp.LIEFERANTEN_TABELLE, dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", lieferant="Stahl Nord",
                                    basis="€/m", preis=3.75, laenge=6000, gueltig_ab=tag(0)))
eintraege, fehler = hk.sammeln(seite)
preis = [x for x in eintraege if x["gruppe"] == "preis"]
assert not fehler and len(preis) == 1 and preis[0]["was"].startswith("Preis von Stahl Nord gilt ab heute"), preis
dlg = seite.heute_zeigen(stumm=True)
g = next(dlg.liste.topLevelItem(i) for i in range(dlg.liste.topLevelItemCount())
         if dlg.liste.topLevelItem(i).text(0).startswith("Material: neuer Lieferantenpreis wirksam (1)"))
dlg.liste.setCurrentItem(g.child(0))
seite._link(QUrl(dlg.oeffnen()))
m = fenster.material
assert fenster.reiter.currentWidget() is m
akt = m.aktuelle()
assert akt and (akt["profil_id"], akt["werkstoff_id"]) == ("QR 40x40x3", "S235-10219"), akt
ok("Lieferantenpreis am Stichtag im Korb (7 Tage), Zukunft/abgelaufen nicht, Öffnen springt zum Material")
print("Alle Prüfungen bestanden.")
