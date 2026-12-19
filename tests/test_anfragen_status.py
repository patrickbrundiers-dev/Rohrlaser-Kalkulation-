"""Paket 5 C-2026-001 (03.12.2026): zentrale Statusfilter, einheitliche Sicherheitsanzeige, Rückstau sichtbar.

- S1 Sicherheit: alle Stufen der Erkennung (Mail-Art, Werte, Kunde, von Hand) auf drei Stufen, überall gleich
  gezeigt (✓ grün, ? gelb, ! rot); Text wird maskiert.
- S2 Statusfilter Neu, Meine (mit Vertretung), Prüfbedürftig, Kalkulation, Warten, Überfällig, Erledigt: richtige
  Akten, Gelöschte und „Keine Anfrage“ nie in aktiven Filtern, Zähler.
- S3 Rückstau: Mails im Outlook-Eingang ohne Akte (mehr als 50 je Abruf) und Mails, die auf einen neuen Versuch
  warten (mit Zeit), stehen im Abrufstatus und in der Statuszeile; nach dem Abarbeiten ist der Rückstau 0.
- S4 Programm: Leiste „Arbeitsliste“ mit Zählern, Filter wählen und wieder abwählen (zurück zum Ordner), Ordner
  wählen hebt den Filter auf; Statuszeile mit Rückstau und „Erneut verarbeiten“; Kennzeichen im Kopf.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_status.py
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
from outlook_nachbau import Outlook  # noqa: E402
from rohrlaser import anfrage_art as aa  # noqa: E402
from rohrlaser import anfrage_aufgabe as aufg  # noqa: E402
from rohrlaser import anfrage_status as ast  # noqa: E402
from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import outlook_anfragen as ol  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
T = datetime.date
JETZT = datetime.datetime(2026, 12, 3, 8, 0)

# ------------------------------------------------------------------ S1 Sicherheit
for wert, st in ((aa.SICHER_ART, ast.SICHER), ("bestätigt", ast.SICHER), ("eindeutig", ast.SICHER),
                 ("sicher", ast.SICHER), (aa.WAHRSCHEINLICH, ast.PRUEFEN), ("prüfen", ast.PRUEFEN),
                 (aa.UNKLAR, ast.UNSICHER), ("unsicher", ast.UNSICHER), ("mehrdeutig", ast.UNSICHER),
                 ("unbekannt", ast.UNSICHER), ("", ""), ("irgendwas", "")):
    assert ast.stufe(wert) == st, (wert, ast.stufe(wert), st)
assert ast.plakette("sicher") == "<span style='color:#2F7D4F'>✓&nbsp;sicher</span>"
assert ast.plakette("wahrscheinlich", "<b>x</b>") == "<span style='color:#A66A00'>?&nbsp;&lt;b&gt;x&lt;/b&gt;</span>"
assert ast.plakette("unklar", farbe=lambda f: "#000001").startswith("<span style='color:#000001'>!&nbsp;")
ok("S1 Sicherheit: alle Stufen auf sicher/prüfen/unsicher, Kennzeichen ✓ ? ! überall gleich, Text maskiert")

# ------------------------------------------------------------------ S2 Statusfilter
abl = ak.OrdnerAblage(tmp / "s2", "PB", platz="P1")
STEP = tmp / "teil.step"
STEP.write_text("ISO-10303-21; A", encoding="utf-8")
N = [0]


def neu(**kopf):
    N[0] += 1
    k = dict(quelle="outlook", betreff=f"Anfrage {N[0]}", absender="einkauf@kunde.example", eingang=JETZT, kurz="x")
    k.update(kopf)
    return abl.anlegen(k, [STEP], f"s2-{N[0]}", jetzt=JETZT)[0]


a_neu = neu()
a_aehnlich = neu(aehnlich=dict(nr="A-2026-00001", grund="gleicher Absender und Betreff"))
a_kalk = abl.uebernehmen(neu(), jetzt=JETZT)
a_senden = abl.angebot_verknuepfen(abl.uebernehmen(neu(), jetzt=JETZT), "2026-00400", jetzt=JETZT)
a_warten = abl.warten(abl.uebernehmen(neu(), jetzt=JETZT), "intern", bis=T(2026, 12, 10), jetzt=JETZT)
a_mk = abl.uebernehmen(neu(), "MK", jetzt=JETZT)
a_erl = abl.erledigen(abl.uebernehmen(neu(), jetzt=JETZT), jetzt=JETZT)
a_weg = abl.loeschen(neu(), jetzt=JETZT)
a_keine = abl.aussortieren(neu(), "Werbung", jetzt=JETZT)
akten = [abl.neu_lesen(x) for x in (a_neu, a_aehnlich, a_kalk, a_senden, a_warten, a_mk, a_erl, a_weg, a_keine)]
HEUTE = T(2026, 12, 3)


def aufgabe(a, heute=HEUTE):
    return aufg.naechste(a, heute=heute, ampel=(None, T(2026, 12, 4), ""))


def nrn(key, ich="PB", vertreten=(), heute=HEUTE):
    return {a.nr for a in akten if ast.passt(key, a, ich, vertreten, aufgabe(a, heute) if ast.aktiv(a) else None)}


assert nrn("neu") == {a_neu.nr, a_aehnlich.nr}
assert nrn("meine") == {a_kalk.nr, a_senden.nr, a_warten.nr}
assert nrn("meine", vertreten={"MK"}) == {a_kalk.nr, a_senden.nr, a_warten.nr, a_mk.nr}
assert nrn("pruefen") == {a_aehnlich.nr}
assert nrn("kalkulation") == {a_kalk.nr, a_senden.nr, a_mk.nr}
assert nrn("warten") == {a_warten.nr}
assert nrn("ueberfaellig") == set()
assert nrn("ueberfaellig", heute=T(2026, 12, 7)) == {a_neu.nr, a_aehnlich.nr, a_kalk.nr, a_senden.nr, a_mk.nr}
assert nrn("erledigt") == {a_erl.nr}
z = ast.zaehlen(akten, "PB", (), aufgabe)
assert z == dict(neu=2, meine=3, pruefen=1, kalkulation=3, warten=1, ueberfaellig=0, erledigt=1), z
ok("S2 Statusfilter: Neu, Meine (mit Vertretung), Prüfbedürftig, Kalkulation, Warten, Überfällig, Erledigt; "
   "Gelöschte und „Keine Anfrage“ nie in aktiven Filtern; Zähler")

# ------------------------------------------------------------------ S3 Rückstau und neuer Versuch
abl3 = ak.OrdnerAblage(tmp / "s3", "PB", platz="P1")
ou = Outlook()
for i in range(120):
    ou.mail(f"<s3-{i}@kunde.example>", f"Anfrage {i}", "Bitte anbieten.", f"kauf{i}@kunde{i}.example",
            eingang=JETZT - datetime.timedelta(minutes=i))
ou.nicht_sicherbar = {"<s3-0@kunde.example>"}
erg = ol.abrufen(abl3, "Anfragen", ausfuehren=ou, jetzt=JETZT)
s = ol.abruf_status(abl3)
assert len(erg["neu"]) == 49 and erg["wartet"] == 1 and erg["rest"] == 70, (len(erg["neu"]), erg["wartet"], erg["rest"])
assert s["rest"] == 70 and s["wartet"] == 1 and s["naechster"], s
t = ol.status_text(s)
assert "noch 70 Mail(s) im Posteingang" in t and "1 Mail(s) warten auf erneuten Versuch (nächster " in t, t
ou.nicht_sicherbar = set()
for _ in range(6):
    erg = ol.abrufen(abl3, "Anfragen", ausfuehren=ou, jetzt=JETZT + datetime.timedelta(hours=2))
assert erg["rest"] == 0 and erg["wartet"] == 0 and len(abl3.alle()) == 120, (erg["rest"], erg["wartet"])
assert "im Posteingang" not in ol.status_text(ol.abruf_status(abl3))
ok("S3 Rückstau: 70 Mails im Posteingang ohne Akte und 1 Mail mit neuem Versuch (Zeit) im Status und in der "
   "Statuszeile; nach dem Abarbeiten 120 Akten, Rückstau 0")

# ------------------------------------------------------------------ S4 Programm
app = QApplication.instance() or QApplication([])
pdb = Datenbank(tmp / "prog" / "rohrlaser.db")
if pdb.con.art != "postgres":
    print("S4 übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
    sys.exit(0)
pdb.einstellung_setzen("benutzer_kuerzel", "MK")
eing = tmp / "Eingang"
eing.mkdir()
alt = (datetime.datetime.now() - datetime.timedelta(minutes=10)).timestamp()
for i, name in enumerate(("Winkel", "Halter", "Rahmen")):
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
abl4 = seite.ablage()
abl4.warten(abl4.uebernehmen(abl4.lesen(nr["Anfrage Halter"])), "kunde", bis=datetime.date.today()
            + datetime.timedelta(days=7))
abl4.uebernehmen(abl4.lesen(nr["Anfrage Rahmen"]))
seite.neu_laden()
texte = {k: b.text() for k, b in seite.status_knoepfe.items()}
assert texte["neu"] == "Neu 1" and texte["meine"] == "Meine 2" and texte["warten"] == "Warten 1" \
    and texte["kalkulation"] == "Kalkulation 1" and texte["erledigt"] == "Erledigt 0", texte
assert seite.status_waehlen("warten") == 1 and seite.tabelle.item(0, 0).text() == nr["Anfrage Halter"]
assert not any(b.isChecked() for b in seite.zaehler.values()) and seite.status_knoepfe["warten"].isChecked()
assert seite.status_waehlen("kalkulation") == 1 and seite.tabelle.item(0, 0).text() == nr["Anfrage Rahmen"]
assert seite.status_waehlen("kalkulation") == 1 and seite.status_filter == "" and seite.zaehler["neu"].isChecked()
seite.status_waehlen("meine")
seite.ordner_waehlen("in_bearbeitung")
assert seite.status_filter == "" and not seite.status_knoepfe["meine"].isChecked() and seite.tabelle.rowCount() == 2
seite.ordner_waehlen(ak.ERLEDIGT)                      # kurzer Zeitraum im Ordner „Erledigt“ (Codex #784)
seite.filter_zeit.addItem("1 Tag (Test)", 1)
seite.filter_zeit.setCurrentIndex(seite.filter_zeit.count() - 1)
assert seite.status_waehlen("meine") == 2, seite.tabelle.rowCount()    # Eingang vor 3 Wochen: trotzdem sichtbar
seite.status_waehlen("meine")
seite.filter_zeit.removeItem(seite.filter_zeit.count() - 1)
ol.status_schreiben(abl4, dict(neu=[], fehler=[], wartet=2, rest=130, naechster="2026-12-03T09:15:00"),
                    jetzt=JETZT)
t = seite.ol_status_zeigen()
assert "noch 130 Mail(s) im Posteingang" in t and "(nächster 09:15)" in t and "erneut:" in t, t
seite.waehlen(nr["Anfrage Winkel"])
html_ = seite.detail_text(html=True) if hasattr(seite.inhalt, "toHtml") else ""
assert "✓" in html_ and "✓ sicher" not in seite.kopf_text(), html_[:300]       # Mail-Art „✓ sicher“ im Inhalt
ok("S4 Programm: Arbeitsliste mit Zählern, Filter wählen/abwählen, Ordner hebt Filter auf; Statuszeile mit "
   "Rückstau, nächstem Versuch und „Erneut verarbeiten“")
print("Alle Tests bestanden.")
sys.stdout.flush()
from qt_beenden import beenden  # noqa: E402
beenden()                     # Qt-Abbau beim Beenden stürzt im Container sonst manchmal ab
