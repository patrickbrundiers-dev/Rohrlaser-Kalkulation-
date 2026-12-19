"""Paket 3 C-2026-001 (03.12.2026): keine liegen gebliebenen Anfragen im Mehrplatzbetrieb.

Jede aktive Anfrage hat genau eins: nächste Aktion (mit Zuständigem, Frist, Eskalation) oder ausdrücklichen
Wartezustand (Kunde / intern / Lieferant, mit Wiedervorlage). Abwesenheit mit Vertretung gilt an allen Plätzen.

- A1 Nächste Aktion aus dem Verlauf: Neu ohne/mit Zuweisung, Kalkulieren, Angebot senden, gesendet = wartet auf
  Kunde, zweites Angebot noch nicht gesendet, Rückfrage (wartet bzw. nachfassen), erledigt/aussortiert/gelöscht = keine.
- A2 Wartezustand: Wiedervorlage auf Wochenende bzw. Feiertag gilt am nächsten Arbeitstag; danach nächste Aktion mit
  Eskalation in Arbeitstagen (Wochenende zählt nicht); Antwort des Kunden beendet „wartet auf Kunde“, nicht „intern“;
  erledigt beendet jeden Wartezustand; falsche Eingaben werden abgelehnt.
- A3 Vertretung: abwesender Bearbeiter, Vertretung handelt (Zuständig, „Meine“, Zähler); ohne Vertretung ein Hinweis;
  außerhalb des Zeitraums niemand vertreten; falsche Eingaben werden abgelehnt; löschen.
- A4 Ordner und Datenbank (Serverbetrieb): Wartezustand und Abwesenheit sieht ein zweiter Platz und eine neue
  Ablage (Neustart) gleich; Notbetrieb liest dieselbe Akte (Ordner) ebenso.
- A5 Programm: Kopfzeile „Nächste Aktion“/„Wartet“, Warten setzen und beenden, Schnellfilter „Wartet“,
  Abwesenheit mit Vertretung: Anfrage des Kollegen unter „Meine“.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_aufgaben.py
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

import mail_testdateien  # noqa: E402
from rohrlaser import anfrage_aufgabe as aufg  # noqa: E402
from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_db as adb  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
if db.con.art != "postgres":
    print("Übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
    sys.exit(0)
T = datetime.date
JETZT = datetime.datetime(2026, 12, 3, 8, 0)          # Donnerstag
STEP = tmp / "quelle" / "teil.step"
STEP.parent.mkdir()
STEP.write_text("ISO-10303-21; A", encoding="utf-8")
N = [0]


def neu(abl):
    N[0] += 1
    kopf = dict(quelle="outlook", betreff=f"Anfrage {N[0]}", absender="einkauf@kunde.example", eingang=JETZT, kurz="x")
    return abl.anlegen(kopf, [STEP], f"mid-{N[0]}", jetzt=JETZT)[0]


def fehler(f, art=ak.AblageFehler):
    try:
        f()
    except art as e:
        return e
    raise AssertionError(f"kein {art.__name__}")


def db_ablage(name, kuerzel, platz):
    con = db.con.zweite()
    adb.einrichten(con)
    return adb.DbAblage(tmp / name, kuerzel, platz=platz, con=con)


# ------------------------------------------------------------------ A1 nächste Aktion
abl = ak.OrdnerAblage(tmp / "a1", "PB", platz="P1")
HEUTE = T(2026, 12, 3)
AMPEL = ("gelb", T(2026, 12, 3), "heute")
a = neu(abl)
x = aufg.naechste(a, heute=HEUTE, ampel=AMPEL)
assert (x["art"], x["text"], x["wer"], x["frist"], x["stufe"]) == (aufg.AKTION, "Übernehmen oder zuweisen", "",
                                                                    T(2026, 12, 3), 1), x
a = abl.zuweisen(a, "MK", jetzt=JETZT)
x = aufg.naechste(a, heute=HEUTE, ampel=AMPEL)
assert x["text"] == "Übernehmen (MK zugewiesen)" and x["wer"] == "MK", x
a = abl.uebernehmen(a, jetzt=JETZT)
x = aufg.naechste(a, heute=T(2026, 12, 4), ampel=AMPEL)
assert (x["art"], x["text"], x["wer"], x["stufe"]) == (aufg.AKTION, "Kalkulieren", "PB", 2), x
assert "überfällig" in aufg.text(x) and "PB" in aufg.text(x)
a = abl.angebot_verknuepfen(a, "2026-00301", jetzt=JETZT)
assert aufg.naechste(a, heute=HEUTE)["text"] == "Angebot 2026-00301 senden"
a = abl.angebot_versendet(a, "2026-00301", an="einkauf@kunde.example", erledigen=False, jetzt=JETZT)
x = aufg.naechste(a, heute=HEUTE)
assert x["art"] == aufg.WARTEN and "2026-00301" in x["text"] and "03.12." in x["text"] and x["stufe"] == 0, x
a = abl.angebot_verknuepfen(a, "2026-00302", jetzt=JETZT)       # Variante: zweites Angebot, noch nicht gesendet
assert aufg.naechste(a, heute=HEUTE)["text"] == "Angebot 2026-00302 senden"
b = abl.uebernehmen(neu(abl), jetzt=JETZT)
b = abl.rueckfrage(b, "- Werkstoff?", jetzt=JETZT)
x = aufg.naechste(b, heute=HEUTE, nachfassen=dict(faellig=T(2026, 12, 8), faellig_ist=False, text="…"))
assert x["art"] == aufg.WARTEN and "Rückfrage" in x["text"] and "08.12." in x["text"], x
x = aufg.naechste(b, heute=T(2026, 12, 8), nachfassen=dict(faellig=T(2026, 12, 8), faellig_ist=True,
                                                           text="Rückfrage vom 03.12. ohne Antwort"))
assert x["art"] == aufg.AKTION and x["text"].startswith("Beim Kunden nachfassen") and x["stufe"] == 1, x
c = abl.uebernehmen(neu(abl), jetzt=JETZT)
assert aufg.naechste(abl.erledigen(c, jetzt=JETZT), heute=HEUTE) is None
assert aufg.naechste(abl.aussortieren(neu(abl), "Werbung", jetzt=JETZT), heute=HEUTE) is None
assert aufg.naechste(abl.loeschen(neu(abl), jetzt=JETZT), heute=HEUTE) is None
ok("A1 nächste Aktion aus dem Verlauf (Neu, zugewiesen, Kalkulieren, Angebot senden, gesendet = wartet, zweites "
   "Angebot, Rückfrage/Nachfassen); erledigt, aussortiert, gelöscht: keine")

# ------------------------------------------------------------------ A2 Wartezustand, Wochenende, Feiertag
a = abl.uebernehmen(neu(abl), jetzt=JETZT)
a = abl.warten(a, "intern", bis=T(2026, 12, 5), grund="Konstruktion prüft Zeichnung", jetzt=JETZT)   # Samstag
assert a.stand["warten"]["art"] == "intern" and a.stand["warten"]["von"] == "PB"
x = aufg.naechste(a, heute=T(2026, 12, 4))
assert (x["art"], x["frist"]) == (aufg.WARTEN, T(2026, 12, 7)), x               # Montag
assert "wartet intern (Konstruktion prüft Zeichnung)" in x["text"] and "07.12.2026" in x["text"], x
assert aufg.naechste(a, heute=T(2026, 12, 6))["art"] == aufg.WARTEN              # Sonntag: noch nicht fällig
x = aufg.naechste(a, heute=T(2026, 12, 7))
assert (x["art"], x["stufe"]) == (aufg.AKTION, 1) and x["text"].startswith("Wiedervorlage: wartet intern"), x
assert aufg.naechste(a, heute=T(2026, 12, 9))["stufe"] == 2                       # 2 Arbeitstage drüber
assert aufg.naechste(a, heute=T(2026, 12, 10))["stufe"] == 3                      # 3 Arbeitstage: eskaliert
assert aufg.stufe(T(2026, 12, 4), T(2026, 12, 8)) == 2                            # Fr -> Di: nur 2 Arbeitstage
assert aufg.stufe(T(2026, 12, 4), T(2026, 12, 9)) == 3
a = abl.warten(a, "lieferant", bis=T(2026, 12, 25), jetzt=JETZT)                  # 1. Weihnachtstag (Freitag)
NRW = "Nordrhein-Westfalen"
x = aufg.naechste(a, heute=T(2026, 12, 24), land=NRW)
assert aufg.naechste(a, heute=T(2026, 12, 24))["frist"] == T(2026, 12, 25)      # ohne Bundesland: kein Feiertag
assert x["frist"] == T(2026, 12, 28) and x["art"] == aufg.WARTEN, x               # 26./27. Sa/So -> Montag
assert aufg.stufe(T(2026, 12, 23), T(2026, 12, 28), NRW) == 2                          # 24., 28. (25./26./27. frei)
assert ak.verlauf_text(a.verlauf[-1]).endswith("PB  Wartet auf Lieferant bis 25.12.2026"), ak.verlauf_text(a.verlauf[-1])
a = abl.warten(a, "", jetzt=JETZT)
assert not a.stand["warten"] and aufg.naechste(a, heute=HEUTE)["text"] == "Kalkulieren"
assert ak.verlauf_text(a.verlauf[-1]).endswith("Warten beendet")
assert abl.warten(a, "", jetzt=JETZT).verlauf == a.verlauf                       # nichts zu beenden: kein Eintrag
a = abl.rueckfrage(a, "- Stückzahl?", jetzt=JETZT)
a = abl.warten(a, "kunde", bis=T(2026, 12, 10), jetzt=JETZT)
a = abl.antwort_erhalten(a, jetzt=JETZT)
assert not a.stand["warten"], "Antwort des Kunden beendet „wartet auf Kunde“"
a = abl.warten(a, "intern", bis=T(2026, 12, 10), jetzt=JETZT)
a = abl.rueckfrage(a, "- Oberfläche?", jetzt=JETZT)
a = abl.antwort_erhalten(a, jetzt=JETZT)
assert a.stand["warten"]["art"] == "intern", "Antwort des Kunden beendet kein internes Warten"
a = abl.erledigen(a, jetzt=JETZT)
assert not a.stand["warten"]
a = abl.wieder_oeffnen(a, jetzt=JETZT)
assert not a.stand["warten"] and aufg.naechste(a, heute=HEUTE)["art"] == aufg.AKTION
assert "Unbekannter" in str(fehler(lambda: abl.warten(a, "urlaub", jetzt=JETZT)))
assert "erledigt" in str(fehler(lambda: abl.warten(abl.erledigen(a, jetzt=JETZT), "intern", jetzt=JETZT)))
ok("A2 Wartezustand: Wiedervorlage Sa bzw. 25.12. gilt Montag, danach nächste Aktion mit Eskalation in Arbeitstagen; "
   "Kundenantwort beendet nur „wartet auf Kunde“; erledigt beendet jedes Warten; falsche Eingaben abgelehnt")

# ------------------------------------------------------------------ A3 Vertretung
abl = ak.OrdnerAblage(tmp / "a3", "PB", platz="P1")
mk = ak.OrdnerAblage(tmp / "a3", "MK", platz="P2")
a = abl.uebernehmen(neu(abl), jetzt=JETZT)                   # PB bearbeitet
z = abl.uebernehmen(neu(abl), "SL", jetzt=JETZT)             # für SL übernommen
n = abl.zuweisen(neu(abl), "PB", jetzt=JETZT)                # PB zugewiesen, noch neu
abl.abwesenheit_setzen("PB", T(2026, 12, 3), T(2026, 12, 8), vertretung="MK", jetzt=JETZT)
abw = mk.abwesenheiten()                                     # anderer Platz liest dieselbe Datei
assert abw["PB"]["vertretung"] == "MK" and abw["PB"]["bis"] == T(2026, 12, 8) and abw["PB"]["gesetzt_von"] == "PB"
for heute in (T(2026, 12, 3), T(2026, 12, 8)):
    v = aufg.vertretene(abw, "MK", heute)
    assert v == {"PB"}, v
    x = aufg.naechste(a, heute=heute, abwesenheiten=abw)
    assert (x["wer"], x["vertritt"]) == ("MK", "PB") and "MK (Vertretung für PB)" in aufg.text(x), x
    assert aufg.naechste(n, heute=heute, abwesenheiten=abw)["wer"] == "MK"
    assert ak.ist_meine(a, "MK", v) and ak.ist_meine(n, "MK", v) and not ak.ist_meine(z, "MK", v)
    akten = [mk.neu_lesen(y) for y in (a, z, n)]
    assert ak.zaehlen(akten, "MK", v)["meine"] == 2 and ak.zaehlen(akten, "MK")["meine"] == 0
    assert {y.nr for y in ak.filtern(akten, "meine", "MK", vertreten=v)} == {a.nr, n.nr}
assert aufg.vertretene(abw, "MK", T(2026, 12, 9)) == set()
x = aufg.naechste(a, heute=T(2026, 12, 9), abwesenheiten=abw)
assert (x["wer"], x["vertritt"]) == ("PB", ""), x
abl.abwesenheit_setzen("SL", T(2026, 12, 1), T(2026, 12, 4), jetzt=JETZT)          # ohne Vertretung
x = aufg.naechste(z, heute=HEUTE, abwesenheiten=abl.abwesenheiten())
assert x["abwesend"] and x["wer"] == "SL" and "SL ist abwesend und hat keine Vertretung" in aufg.text(x), x
assert "vor" in str(fehler(lambda: abl.abwesenheit_setzen("PB", T(2026, 12, 8), T(2026, 12, 3))))
assert "anderer" in str(fehler(lambda: abl.abwesenheit_setzen("PB", T(2026, 12, 3), T(2026, 12, 8), "PB")))
mk.abwesenheit_setzen("SL")
assert set(abl.abwesenheiten()) == {"PB"}
ok("A3 Vertretung: Vertretung ist zuständig, Anfragen unter „Meine“ und im Zähler (nur im Zeitraum, nur seine); "
   "ohne Vertretung ein Hinweis; falsche Eingaben abgelehnt; löschen an jedem Platz")

# ------------------------------------------------------------------ A4 Ordner, Datenbank, Neustart, Notbetrieb
with db.con.zweite() as con:
    adb.einrichten(con)
    for t in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN):
        con.execute(f"DELETE FROM {t}")
for art, p1, p2, neustart in (
        ("Ordner", ak.OrdnerAblage(tmp / "a4o", "PB", platz="P1"), ak.OrdnerAblage(tmp / "a4o", "MK", platz="P2"),
         lambda: ak.OrdnerAblage(tmp / "a4o", "MK", platz="P2")),
        ("Datenbank", db_ablage("a4d", "PB", "P1"), db_ablage("a4d", "MK", "P2"),
         lambda: db_ablage("a4d", "MK", "P2"))):
    a = p1.uebernehmen(neu(p1), jetzt=JETZT)
    p1.warten(a, "lieferant", bis=T(2026, 12, 11), grund="Rohr 60x40 angefragt", jetzt=JETZT)
    p1.abwesenheit_setzen("PB", T(2026, 12, 3), T(2026, 12, 4), vertretung="MK", jetzt=JETZT)
    for p in (p2, neustart()):
        b = p.neu_lesen(a) if p is p2 else next(y for y in p.alle() if y.nr == a.nr)
        x = aufg.naechste(b, heute=HEUTE, abwesenheiten=p.abwesenheiten())
        assert (x["art"], x["frist"], x["wer"], x["vertritt"]) == (aufg.WARTEN, T(2026, 12, 11), "MK", "PB"), (art, x)
        assert "Rohr 60x40 angefragt" in x["text"]
    p2.warten(p2.neu_lesen(a), "", jetzt=JETZT + datetime.timedelta(minutes=5))
    assert not p1.neu_lesen(a).stand["warten"]
    ok(f"A4 {art}: Wartezustand und Abwesenheit sieht der zweite Platz und eine neue Ablage (Neustart) gleich; "
       "Warten beenden am zweiten Platz wirkt am ersten")
# Notbetrieb: der Platz arbeitet ohne Server mit seiner Ordnerablage weiter (anfragen_akten.ablage fällt zurück)
nb = ak.OrdnerAblage(tmp / "a4o", "MK", platz="NB")
a = nb.uebernehmen(neu(nb), jetzt=JETZT)
nb.warten(a, "kunde", bis=T(2026, 12, 7), jetzt=JETZT)
b = next(y for y in ak.OrdnerAblage(tmp / "a4o", "PB", platz="P1").alle() if y.nr == a.nr)
assert aufg.naechste(b, heute=HEUTE)["frist"] == T(2026, 12, 7)
ok("A4 Notbetrieb (Ordnerablage): Wartezustand bleibt nach Neustart und an anderen Plätzen erhalten")

# ------------------------------------------------------------------ A5 Programm
app = QApplication.instance() or QApplication([])
pdb = Datenbank(tmp / "prog" / "rohrlaser.db")
pdb.einstellung_setzen("benutzer_kuerzel", "MK")
pdb.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
eing = tmp / "Eingang"
eing.mkdir()
alt = (datetime.datetime.now() - datetime.timedelta(minutes=10)).timestamp()
for i, name in enumerate(("Winkel", "Halter")):
    m = eing / f"Anfrage {name}.eml"
    m.write_bytes(mail_testdateien.eml(f"Anfrage {name}", f"Bitte 5 Stück {name} anbieten.", "Erika Beispiel",
                                       "erika@beispiel-bau.example", datetime.datetime(2026, 11, 12, 15, i),
                                       [(f"{name.lower()}.step", b"ISO-10303-21; " + name.encode())]))
    os.utime(m, (alt, alt))
pdb.einstellung_setzen(anfragen.EINSTELLUNG, str(eing))
fenster = Hauptfenster(pdb, tmp / "prog", stumm=True)
seite = fenster.anfragen_seite
fenster.start.anfragen.neu_laden(erzwingen=True)
seite.neu_laden()
nr = {y.betreff: y.nr for y in seite.akten}
assert len(nr) == 2, nr
pb = ak.OrdnerAblage(seite.ablage().wurzel, "PB", platz="P9")         # Kollege PB übernimmt „Halter“
pb.uebernehmen(next(y for y in pb.alle() if y.nr == nr["Anfrage Halter"]))
seite.neu_laden()
seite.ordner_waehlen("neu")
seite.waehlen(nr["Anfrage Winkel"])
assert "Nächste Aktion: Übernehmen oder zuweisen" in seite.kopf_text(), seite.kopf_text()
assert seite.k_warten.isVisibleTo(seite) and seite.k_abwesend.isEnabled()
seite.warten_setzen("intern", datetime.date.today() + datetime.timedelta(days=30), "Preis Biegen klären")
a = seite.akte(nr["Anfrage Winkel"])
assert a.stand["warten"]["art"] == "intern" and a.stand["warten"]["von"] == "MK"
assert "Wartet: wartet intern (Preis Biegen klären)" in seite.kopf_text() and "weiter" in seite.schritt_aktionen()
status = next(seite.tabelle.item(r, 7) for r in range(seite.tabelle.rowCount())
              if seite.tabelle.item(r, 0).text() == a.nr)
assert "wartet intern" in status.text() and "Wartet: wartet intern" in status.toolTip(), (status.text(),
                                                                                           status.toolTip())
seite.schnell["warten"].setChecked(True)
seite.liste_fuellen()
assert seite.tabelle.rowCount() == 1 and seite.tabelle.item(0, 0).text() == a.nr
seite.schnell["warten"].setChecked(False)
seite.schritt_knoepfe["weiter"].click()      # Knopf „Warten beenden“ im Band „Nächster Schritt“
assert not seite.akte(a.nr).stand["warten"] and "Nächste Aktion" in seite.kopf_text()
seite.ordner_waehlen("meine")
assert seite.tabelle.rowCount() == 0
assert seite.abwesenheit_setzen("PB", datetime.date.today(), datetime.date.today() + datetime.timedelta(days=2),
                                "MK")
assert seite.vertreten() == {"PB"}
assert seite.tabelle.rowCount() == 1 and seite.tabelle.item(0, 0).text() == nr["Anfrage Halter"]
assert "meine" in seite.zaehler and seite.zaehler["meine"].text().endswith("1"), seite.zaehler["meine"].text()
seite.waehlen(nr["Anfrage Halter"])
assert "MK (Vertretung für PB)" in seite.kopf_text(), seite.kopf_text()
assert seite.abwesenheit_setzen("PB") and seite.vertreten() == set()
ok("A5 Programm: Kopfzeile nächste Aktion/Wartet, Warten setzen und beenden, Schnellfilter „Wartet“, Status in der "
   "Liste; Abwesenheit mit Vertretung: Anfrage des Kollegen unter „Meine“ und im Zähler")

# A6 Codex #781: Abwesenheit vom anderen Platz kommt mit dem 30-s-Takt; Dialog zeigt ohne Eintrag die Vorgaben
seite.neu_laden(takt=True)
seite.neu_laden(takt=True)                  # unverändert: Liste bleibt stehen
pb.abwesenheit_setzen("PB", datetime.date.today(), datetime.date.today() + datetime.timedelta(days=6), vertretung="MK")
seite.neu_laden(takt=True)                  # keine Akte geändert, nur die Abwesenheit
assert seite.vertreten() == {"PB"} and seite.tabelle.rowCount() == 1, (seite.vertreten(), seite.tabelle.rowCount())
from PySide6.QtWidgets import QComboBox, QDateEdit, QDialog  # noqa: E402
gesehen = []


def pruefen_exec(d):
    wer, vertretung = d.findChildren(QComboBox)[:2]
    von, bis = d.findChildren(QDateEdit)[:2]
    for k in ("PB", "MK"):
        wer.setCurrentIndex(wer.findData(k))
        gesehen.append((k, von.date().toPython(), bis.date().toPython(), vertretung.currentData()))
    return 0


echt_exec, QDialog.exec = QDialog.exec, pruefen_exec
try:
    assert seite.abwesenheit_dialog() is None
finally:
    QDialog.exec = echt_exec
heute = datetime.date.today()
assert gesehen == [("PB", heute, heute + datetime.timedelta(days=6), "MK"),
                   ("MK", heute, heute + datetime.timedelta(days=4), "")], gesehen
ok("A6 Abwesenheit vom anderen Platz kommt mit dem Takt an, auch ohne geänderte Akte; Dialog: Mitarbeiter ohne "
   "Abwesenheit zeigt die Vorgaben statt der Werte des vorher gewählten")
print("Alle Tests bestanden.")
sys.stdout.flush()
from qt_beenden import beenden  # noqa: E402
beenden()                     # Qt-Abbau beim Beenden (Speicherbereinigung) stürzt im Container sonst manchmal ab
