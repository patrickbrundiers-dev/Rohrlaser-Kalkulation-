"""Lückenplan 17.12.2026, Paket 2 (L02): Klickwege der Auftragskette, die bisher nur über die Logik geprüft waren.

Die Abdeckungsmessung vom 17.12. zeigte: Arbeitsvorbereitung, Produktion und Auswertung werden über die Oberfläche
schon in test_auftraege.py bedient. Ohne Klickweg waren die Reiter Qualität und Auslieferung (auftrag_qs_seite.py,
57 %) und die Seite Versand (versand_seite.py, 52 %). Dieser Test bedient sie so, wie ein Mitarbeiter klickt:

- K1 Versand: ohne Markierung nur Hinweis; Lieferdatum für markierte Aufträge, Palettenschein drucken (Halle und
  Kunde), Verladeliste, Status „Fertig zur Verladung“ und „Versendet“, archivieren und zurückholen.
- K2 Qualität: ohne Position nur Hinweis; Prüfung erfassen, Prüfung stornieren (mit Grund) und neu erfassen,
  Sonderfreigabe einer Position, Fertigmeldung, Dokument ablegen.
- K3 Auslieferung: Lieferung erfassen, Lieferung stornieren (Lieferschein bleibt), erneut liefern, abschließen.

Jeder Schritt wird an der Datenbank und an der Anzeige geprüft (Status, Historie, Meldung).

Aufruf: python tests/test_klickweg_auftragskette.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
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
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import auftraege as au  # noqa: E402
from rohrlaser import auftrag_av as av  # noqa: E402
from rohrlaser import auftrag_produktion as pr  # noqa: E402
from rohrlaser import auftrag_qs as qs  # noqa: E402
from rohrlaser import palettenschein  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)
assert f.auftraege_an() and f.versand_an()


def angebot(kunde, kundennr, artikel):
    a = db.angebot_neu(dict(kunde=kunde, kundennr=kundennr, stange=6000, maschine="T03"))
    for n, art in enumerate(artikel):
        db.position_neu(a, dict(pos=n + 1, artikel=art, bezeichnung=f"Teil {art}", profil_id="RR 42,4x2,0",
                                werkstoff_id="S235-10219", laenge=1200 - 200 * n, stueck=20 + 10 * n, schneidweg=300,
                                einstiche=2))
    s = f.angebot_oeffnen(a)
    s.optimieren()
    s.neu_laden()
    f.angebot_schliessen(a)
    return a


def fehler_meldung(teil):
    assert teil in (f.letzte_meldung or ""), f.letzte_meldung
    f.letzte_meldung = ""


termin = (datetime.date.today() + datetime.timedelta(days=10)).isoformat()
a1 = angebot("Versand GmbH", "10601", ("V-1", "V-2"))
a2 = angebot("Becker GmbH", "10602", ("B-1",))
for a, po in ((a1, "PO-601"), (a2, "PO-602")):
    assert f.angebote.vorgang_setzen("Beauftragt", angebot_id=a, auftrag=(po, termin))

# ------------------------------------------------------------------ K1 Versand
vs = f.versand
vs.neu_laden()
ids = [z["id"] for z in vs.zeilen]
assert a1 in ids and a2 in ids, ids
vs.tabelle.clearSelection()
for aktion in (vs.drucken, vs.kunde_drucken, vs.verladeliste, vs.archivieren, vs.angebot_oeffnen,
               lambda: vs.status_alle(palettenschein.VERSENDET), lambda: vs.lieferdatum(datetime.date.today())):
    assert aktion() is None
    fehler_meldung("Bitte zuerst einen oder mehrere Aufträge markieren")
ok("K1 Versand: ohne Markierung nur der Hinweis, nichts geändert")

vs.waehlen([a1, a2])
assert sorted(vs.gewaehlt()) == sorted([a1, a2])
neu = datetime.date.today() + datetime.timedelta(days=12)
assert vs.lieferdatum(neu) == 2
assert db.angebot(a1)["liefertermin"] == db.angebot(a2)["liefertermin"] == neu.isoformat()
assert db.angebot(a1)["auftragsnr"] == "PO-601"                        # Bestellnummer bleibt
assert sorted(vs.gewaehlt()) == sorted([a1, a2])                       # Auswahl bleibt nach dem Neuladen
schein = vs.drucken()
assert schein and Path(schein).is_file() and Path(schein).stat().st_size > 0, schein
assert db.palettenschein(a1).get("gedruckt_am") and db.palettenschein(a2).get("gedruckt_am")
vs.waehlen([a1])
kunde = vs.kunde_drucken()
assert kunde and Path(kunde).is_file() and "Kunde" in Path(kunde).name, kunde
vs.waehlen([a1, a2])
liste = vs.verladeliste(tmp / "Verladeliste.pdf")
assert liste == tmp / "Verladeliste.pdf" and liste.is_file() and liste.read_bytes()[:4] == b"%PDF"
assert "Verladeliste gespeichert" in f.letzte_meldung
ok("K1 Versand: Lieferdatum für zwei markierte Aufträge, Palettenschein Halle (gedruckt am) und Kunde, Verladeliste")

vs.waehlen([a1])
assert vs.status_alle(palettenschein.VERLADEBEREIT) == 1
assert palettenschein.ist_verladebereit(db.palettenschein(a1))
assert palettenschein.stand(db.palettenschein(a1)) == palettenschein.VERLADEBEREIT
assert not palettenschein.ist_verladebereit(db.palettenschein(a2))
assert vs.status_alle(palettenschein.VERSENDET) == 1
assert palettenschein.ist_versendet(db.palettenschein(a1)) and db.palettenschein(a1).get("versendet_am")
assert a1 not in [z["id"] for z in vs.zeilen]                         # „Aktuell“ zeigt Versendete nicht mehr
ok("K1 Versand: Status „Fertig zur Verladung“ und „Versendet“ nur für den markierten Auftrag")

vs.waehlen([a2])
assert vs.archivieren() == 1 and "archiviert" in f.letzte_meldung
assert db.palettenschein(a2).get("archiviert")
assert a2 not in [z["id"] for z in vs.zeilen]                         # „Aktuell“ zeigt ihn nicht mehr
vs.filter.setCurrentIndex(list(palettenschein.FILTER).index("Archiviert"))
vs.neu_laden()
assert a2 in [z["id"] for z in vs.zeilen]
vs.waehlen([a2])
assert vs.archivieren() == 1 and "zurückgeholt" in f.letzte_meldung
d2 = db.palettenschein(a2)
assert not d2.get("archiviert") and d2.get("zurueckgeholt")
vs.filter.setCurrentIndex(0)
vs.neu_laden()
assert a2 in [z["id"] for z in vs.zeilen]
ok("K1 Versand: archivieren und im Filter Archiviert zurückholen")

# ------------------------------------------------------------------ Auftrag bis zur Qualitätsprüfung
u = au.uebernehmen(db, [a2], ordner_von=lambda i: f.angebot_ordner(db.angebot(i)))
f.auftrag_zeigen(u)
assert f.auftraege.av.vorschlaege_uebernehmen() == 1                   # Arbeitsgänge aus der Kalkulation
assert av.freigeben(db, u, "Klickweg-Test: Sonderfreigabe der AV") is True
for p in au.auftrag(db, u)["positionen"]:
    for x, z in pr.position_stand(p)[0]:
        if qs._art(x) not in qs.OHNE_PRODUKTION and z["status"] != pr.FERTIG:
            assert pr.rueckmelden(db, u, p["uid"], x["uid"], pr.ABGESCHLOSSEN, menge=max(0, z["soll"] - z["gut"]))
assert au.auftrag(db, u)["status"] == au.QS

f.auftrag_zeigen(u)
seite = f.auftraege
r = seite.qs
assert r.a and r.a["uid"] == u and r.tabelle.rowCount() == 1
r.tabelle.clearSelection()
r.tabelle.setCurrentCell(-1, -1)
assert r.pruefen(dict(geprueft=1, gut=1)) is False
fehler_meldung("Bitte zuerst eine Position wählen")
assert r.sonderfreigabe("x") is False
fehler_meldung("Bitte zuerst eine Position wählen")

# ------------------------------------------------------------------ K2 Qualität
p = au.auftrag(db, u)["positionen"][0]
m = p["menge"]
assert r.waehlen(p["nr"]) and r.position() == p["uid"]
assert r.pruefen(dict(geprueft=m, gut=m - 2, ausschuss=0, nacharbeit=2, pruefer="Q. Meier", bemerkung="Grat"))
assert "Prüfung Pos." in f.letzte_meldung
assert qs.qs_stand(au.auftrag(db, u)["positionen"][0])["status"] == qs.QS_NACHARBEIT
r = seite.qs                                                           # nach neu_laden: dieselbe Seite, neu gezeigt
assert r.waehlen(p["nr"]) and r.verlauf.rowCount() == 1
assert r.stornieren(zeile=0, grund="") is False                        # ohne Grund nichts
assert r.stornieren(zeile=0, grund="falsch gezählt")
assert r.waehlen(p["nr"])
assert r.verlauf.rowCount() == 1 and "(storniert)" in r.verlauf.item(0, 6).text()
assert r.stornieren(zeile=0, grund="noch einmal") is False             # stornierte Prüfung nicht zweimal
fehler_meldung("nicht stornierte")
assert qs.qs_stand(au.auftrag(db, u)["positionen"][0])["status"] == qs.QS_OFFEN
assert r.waehlen(p["nr"])
assert r.pruefen(dict(geprueft=m, gut=m, pruefer="Q. Meier"))
assert qs.qs_stand(au.auftrag(db, u)["positionen"][0])["status"] == qs.QS_FERTIG
assert any("storniert" in (x.get("ereignis") or "").lower() and "falsch gezählt" in str(x.get("bemerkung") or "")
           for x in au.historie(db, u)), [x["ereignis"] for x in au.historie(db, u)]
beleg = tmp / "Messbericht.pdf"
beleg.write_bytes(b"%PDF-1.4")
assert r.dokument([str(beleg)]) and "1 Datei(en)" in f.letzte_meldung
assert qs.dokumente(au.auftrag(db, u), "Qualität")[0]["name"] == "Messbericht.pdf"
ok("K2 Qualität: Prüfung erfassen, stornieren nur mit Grund und nur einmal, neu prüfen, Dokument ablegen")

assert au.auftrag(db, u)["status"] == au.FERTIG                      # alles geprüft: von selbst fertig
assert r.fertigmelden() is False
fehler_meldung("steht auf „Fertiggestellt“")                           # zweite Fertigmeldung: nur Hinweis
ok("K2 Qualität: nach der letzten Prüfung von selbst fertig, Fertigmelden danach nur Hinweis")

# Sonderfreigabe einer Position (zweiter Auftrag, Pos. 2 ohne vollständige Prüfung)
u1 = au.uebernehmen(db, [a1], ordner_von=lambda i: f.angebot_ordner(db.angebot(i)))
f.auftrag_zeigen(u1)
assert f.auftraege.av.vorschlaege_uebernehmen() == 2
assert av.freigeben(db, u1, "Klickweg-Test") is True
f.auftrag_zeigen(u1)
r = seite.qs
p2 = au.auftrag(db, u1)["positionen"][1]
assert r.waehlen(p2["nr"])
assert r.sonderfreigabe("") is False
assert r.waehlen(p2["nr"]) and r.sonderfreigabe("Kunde nimmt ungeprüft ab (Telefonat)")
st = qs.qs_stand(au.auftrag(db, u1)["positionen"][1])
assert st["status"] == qs.QS_SONDER, st
assert not qs.fertig_moeglich(au.auftrag(db, u1))                     # Pos. 1 ist noch nicht geprüft
assert r.fertigmelden(grund="Teillieferung vorab, Rest folgt") and "fertiggestellt" in f.letzte_meldung
assert au.auftrag(db, u1)["status"] == au.FERTIG
assert any("Teillieferung vorab" in str(x.get("bemerkung") or "") for x in au.historie(db, u1))
ok("K2 Qualität: Sonderfreigabe einer Position nur mit Grund; Fertigmeldung trotz offener Position mit Grund")

# ------------------------------------------------------------------ K3 Auslieferung
f.auftrag_zeigen(u)
lr = seite.lief
assert lr.a and lr.a["uid"] == u
assert lr.stornieren(zeile=0, grund="x") is False                      # noch keine Lieferung
fehler_meldung("nicht stornierte")
puid = au.auftrag(db, u)["positionen"][0]["uid"]
assert lr.liefern(dict(mengen={puid: m}, art=qs.LIEFERARTEN[1], datum=datetime.date.today().isoformat(),
                       verpackung="Gitterbox"))
assert "Lieferung zum Auftrag" in f.letzte_meldung
assert au.auftrag(db, u)["status"] == au.AUSGELIEFERT
lr = seite.lief
assert lr.lieferungen.rowCount() == 1
assert lr.stornieren(zeile=0, grund="") is False
assert lr.stornieren(zeile=0, grund="falscher Lieferschein")
assert au.auftrag(db, u)["status"] == au.FERTIG                      # zurück auf Fertiggestellt (Fix 17.12.)
assert any("Lieferung storniert: falscher Lieferschein" in str(x.get("bemerkung") or "") for x in au.historie(db, u))
lr = seite.lief
assert lr.lieferungen.rowCount() == 1                                  # stornierte Lieferung bleibt sichtbar
assert lr.liefern(dict(mengen={puid: m}, art=qs.LIEFERARTEN[0], verpackung="Palette", paletten=1))
assert au.auftrag(db, u)["status"] == au.AUSGELIEFERT
ok("K3 Auslieferung: liefern, stornieren nur mit Grund, erneut liefern")

lr = seite.lief
assert lr.abschliessen() and "abgeschlossen" in f.letzte_meldung
assert au.auftrag(db, u)["status"] == au.ABGESCHLOSSEN
ok("K3 Auslieferung: Auftrag abschließen")

print("test_klickweg_auftragskette OK")
from qt_beenden import beenden  # noqa: E402

beenden()
