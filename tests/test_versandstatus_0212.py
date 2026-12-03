"""Prüft den Versandstatus der Angebots-Mail (Entwicklungsplan Anfrageverwaltung Next Level, P0, 02.12.2026):
- „In Outlook öffnen“ vermerkt nur „an Outlook übergeben“, „Als E-Mail-Datei speichern“ nur „Entwurf“; beides zählt
  weder fürs Nachfassen noch für die Reaktionszeit, die verknüpfte Anfrage bleibt offen.
- „Versand bestätigen“ (von Hand) bzw. ein Treffer in den Gesendeten Elementen setzt „gesendet“ mit Zeit, Kürzel und
  Weg; erst dann wird die Anfrage erledigt. „Nicht gesendet“ zählt nie.
- Ältere Einträge ohne Status gelten als „nicht bestätigt“, nicht als sicher versendet.
- Gesendete Elemente: nur lesen, Angebotsnummer bzw. Betreff, gesendet nach der Übergabe.
- Kopfband zeigt „Versand bestätigen“, Anfragen-Seite zeigt die vorbereitete Mail.

Aufruf: python tests/test_versandstatus_0212.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import json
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
from rohrlaser import angebot_mail as am  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import cockpit, vertrieb  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
db.einstellung_setzen("briefkopf_1", "Muster Laser GmbH")
db.einstellung_setzen("benutzer_kuerzel", "PB")
db.neu("kunden", dict(kundennr="K-88", name="Gestellbau Weber", ansprechpartner="Herr Weber",
                      email="einkauf@weber.example"))
heute = datetime.date.today().isoformat()
a = db.angebot_neu(dict(kunde="Gestellbau Weber", kundennr="K-88", nummer="2026-00810", datum=heute))
db.position_neu(a, dict(pos=10, artikel="T1", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=1450,
                        stueck=8, schneidweg=200, einstiche=2))

# Anfrage-Akte, aus der das Angebot entstand
abl = ak.ablage(db)
quelle = tmp / "anfrage.step"
quelle.write_text("ISO-10303-21;", encoding="utf-8")
akte, _ = abl.anlegen(dict(quelle="ordner", betreff="Anfrage Gestell", absender="einkauf@weber.example",
                           eingang=datetime.datetime.now() - datetime.timedelta(hours=3)), [quelle], "vs-1")
db.zusatz_setzen(a, "anfrage_akte", akte.nr)

app = QApplication.instance() or QApplication([])
fenster = Hauptfenster(db, stumm=True)
s = fenster.angebot_oeffnen(a)
s.f.datei_oeffnen = lambda p: None
MELD = []
_m = fenster.meldung
fenster.meldung = lambda t, *x, **k: (MELD.append(t), _m(t, *x, **k))
skripte = []


def outlook_ok(befehl):
    skripte.append(Path(befehl[befehl.index("-File") + 1]).read_text(encoding="utf-8-sig"))
    return subprocess.CompletedProcess(befehl, 0, "", "")


def ohne_outlook(befehl):
    return subprocess.CompletedProcess(befehl, 1, "", "Die COM-Klasse Outlook.Application ist nicht registriert.")


def in_outlook(d):
    d.in_outlook()
    return d.result()


def mails():
    return [v for v in db.angebot(a)["versand"] if v.get("art") == "mail"]


# ------------------------------------------------------------------ V1 In Outlook öffnen = nur übergeben
d = s.angebot_mail(dialog=in_outlook, ausfuehren=outlook_ok)
v = mails()[-1]
assert d.ergebnis == "outlook" and v["status"] == am.UEBERGEBEN and v["kennung"] and v["angebot"] == "2026-00810"
assert v["betreff"] and v["pdf"].endswith(".pdf") and len(v["pdf_sha256"]) == 64
assert ".Send" not in skripte[-1] and "Send(" not in skripte[-1]
assert "Versand nicht bestätigt" in am.verlauf_text(v) and am.offene(db.angebot(a)["versand"]) == [v]
assert not am.gesendet(v) and am.versandzeit(v) == ""
# Nachfassen/Reaktionszeit: die Mail zählt nicht (das Angebots-PDF zählt wie bisher)
nur_mail = dict(db.angebot(a), versand=[v])
assert cockpit.verlauf(nur_mail)[0] is None and vertrieb.erster_versand([v]) is None
akte = abl.neu_lesen(akte)
assert akte.status != ak.ERLEDIGT and not akte.stand["versendet"] and akte.stand["mail_offen"][0]["kennung"] == v["kennung"]
assert ak.ampel(akte, 2)[0] is not None                     # Frist läuft weiter: noch nichts beim Kunden
assert any("an Outlook übergeben" in ak.verlauf_text(e) for e in akte.verlauf)
assert "Versand bestätigen" in s.kopfband.versand.text() and not s.kopfband.versand.isHidden()
ok("V1 In Outlook öffnen: Status „an Outlook übergeben“ mit Kennung, Betreff und PDF-Prüfsumme; zählt nicht als "
   "Versand, Anfrage bleibt offen (Ampel läuft), Kopfband zeigt „Versand bestätigen“")

# ------------------------------------------------------------------ V2 Nicht gesendet
n = s.versand_bestaetigen(frage=lambda e: False)
assert n["status"] == am.NICHT_GESENDET and n["bestaetigt_von"] == "PB" and not am.offene(db.angebot(a)["versand"])
assert cockpit.verlauf(dict(db.angebot(a), versand=mails()))[0] is None
akte = abl.neu_lesen(akte)
assert akte.status != ak.ERLEDIGT and not akte.stand["mail_offen"]
assert s.kopfband.versand.isHidden()
assert am.bestaetigen(db, a, n["kennung"], True) is None          # nicht mehr offen: keine zweite Änderung
ok("V2 „Nicht gesendet“: Eintrag bleibt mit Status, zählt nie, Anfrage offen, Hinweis weg, keine Doppeländerung")

# ------------------------------------------------------------------ V3 E-Mail-Datei = Entwurf (auch als Ersatz)
d = s.angebot_mail(dialog=in_outlook, ausfuehren=ohne_outlook)
v = mails()[-1]
assert d.ergebnis == "eml" and v["status"] == am.ENTWURF and v["datei"].endswith(".eml")
assert "als E-Mail-Datei gespeichert" in am.verlauf_text(v)
akte = abl.neu_lesen(akte)
assert akte.status != ak.ERLEDIGT and akte.stand["mail_offen"][-1]["status"] == am.ENTWURF
ok("V3 Outlook nicht erreichbar bzw. E-Mail-Datei: Status „Entwurf“, kein Versand, Anfrage offen")

# ------------------------------------------------------------------ V4 Versand von Hand bestätigen
MELD.clear()
b = s.versand_bestaetigen(frage=lambda e: True)
assert b["status"] == am.BESTAETIGT and b["bestaetigt_wie"] == am.VON_HAND and b["bestaetigt_von"] == "PB"
assert b["anfragen"] == [akte.nr] and am.versandzeit(b) == b["bestaetigt_am"]
assert "gesendet" in am.verlauf_text(b) and "von Hand, PB" in am.verlauf_text(b)
assert cockpit.verlauf(dict(db.angebot(a), versand=mails()))[0] == datetime.date.today()
assert vertrieb.erster_versand(mails()) is not None
akte = abl.neu_lesen(akte)
assert akte.status == ak.ERLEDIGT and akte.stand["versendet"][-1]["kennung"] == b["kennung"]
assert akte.stand["versendet"][-1]["wie"] == am.VON_HAND and not akte.stand["mail_offen"]
assert any("gesendet (von Hand)" in ak.verlauf_text(e) for e in akte.verlauf)
assert any("erledigt" in t for t in MELD), MELD
ok("V4 Versand bestätigen: Status gesendet mit Zeit, Kürzel und Weg; zählt jetzt für Nachfassen und Reaktionszeit; "
   "Anfrage erst jetzt erledigt")

# ------------------------------------------------------------------ V5 ältere Einträge ohne Status
alt = dict(art="mail", datum="2026-11-20", an="x@weber.example", zeit="2026-11-20T10:00")
assert am.status(alt) == am.UNBESTAETIGT and "nicht bestätigt (älterer Eintrag)" in am.verlauf_text(alt)
assert cockpit.verlauf(dict(db.angebot(a), versand=[alt]))[0] is None and vertrieb.erster_versand([alt]) is None
assert not am.offene([alt])
e_alt = dict(zeit="2026-11-20T10:00:00", kuerzel="PB", aktion=ak.VERSENDET, neu="2026-00001", an="x@y.example")
assert "Versand nicht bestätigt (älterer Eintrag)" in ak.verlauf_text(e_alt)
spaet = dict(art="mail", datum="2026-11-20", status=am.BESTAETIGT, gesendet_am="2026-11-25T09:00:00")
assert cockpit.verlauf(dict(db.angebot(a), versand=[spaet]))[0] == datetime.date(2026, 11, 25)   # Review 03.12.
ok("V5 ältere Mail-Einträge ohne Status: „nicht bestätigt“, nicht rückwirkend als versendet gezählt")

# ------------------------------------------------------------------ V6 Gesendete Elemente
d = s.angebot_mail(dialog=in_outlook, ausfuehren=outlook_ok)
v = mails()[-1]
offen = am.offene_angebote(db)
assert [x[0] for x in offen] == [a]
begriffe = am.suchbegriffe(offen)
assert "2026-00810" in begriffe and v["betreff"] in begriffe
vorher = (datetime.datetime.fromisoformat(v["zeit"]) - datetime.timedelta(hours=2)).isoformat()
spaeter = (datetime.datetime.fromisoformat(v["zeit"]) + datetime.timedelta(minutes=3)).isoformat(timespec="seconds")
assert am.gesendet_abgleichen(db, [("Angebot 2026-00810", vorher), ("Angebot 2026-008101", spaeter)]) == []
assert mails()[-1]["status"] == am.UEBERGEBEN           # zu früh bzw. andere Nummer: kein Nachweis
aufrufe = []


def gesendet_fake(befehl):
    skript = Path(befehl[befehl.index("-File") + 1]).read_text(encoding="utf-8-sig")
    aufrufe.append((skript, json.loads(Path(befehl[-2]).read_text(encoding="utf-8"))))
    Path(befehl[befehl.index("-File") + 2]).write_text(json.dumps([dict(betreff="AW: Angebot 2026-00810",
                                                                      zeit=spaeter)]), encoding="utf-8")
    return subprocess.CompletedProcess(befehl, 0, "", "")


okay, liste = am.gesendete(begriffe, gesendet_fake)
skript, ein = aufrufe[-1]
assert okay and liste == [("AW: Angebot 2026-00810", spaeter)] and ein == begriffe
assert "GetDefaultFolder(5)" in skript and not any(w in skript for w in (".Send", ".Delete", ".Move(", "Remove"))
assert am.gesendete([], gesendet_fake) == (True, []) and len(aufrufe) == 1      # ohne offene Mails: kein Outlook
treffer = am.gesendet_abgleichen(db, liste, wer="PB")
assert [(t[0], t[1]) for t in treffer] == [(a, "2026-00810")]
g = mails()[-1]
assert g["status"] == am.BESTAETIGT and g["bestaetigt_wie"] == am.GESENDETE and g["gesendet_am"] == spaeter[:16]
assert am.versandzeit(g) == spaeter[:16] and not am.offene_angebote(db)
ok("V6 Gesendete Elemente: nur lesen, Suchbegriffe Nummer/Betreff, Treffer nach der Übergabe bestätigt mit "
   "Sendezeit; zu früh oder andere Nummer zählt nicht; ohne offene Mails startet Outlook nicht")

# ------------------------------------------------------------------ V7 Anfragen-Seite
seite = fenster.anfragen_seite
d = s.angebot_mail(dialog=in_outlook, ausfuehren=outlook_ok)
v = mails()[-1]
akte = abl.neu_lesen(abl.wieder_oeffnen(abl.neu_lesen(akte)))
seite.neu_laden()
seite.waehlen(akte.nr)
akte = abl.neu_lesen(akte)
assert akte.stand["mail_offen"] and akte.stand["mail_offen"][-1]["kennung"] == v["kennung"]
seite._gesendet_zuletzt = -1e9
assert seite._gesendet_begriffe() and seite._gesendet_begriffe() == []          # höchstens alle 5 Minuten
neu = seite._gesendet_uebernehmen((True, [("Angebot 2026-00810", spaeter[:11] + "23:59:00")]))
assert [x[1] for x in neu] == ["2026-00810"] and mails()[-1]["status"] == am.BESTAETIGT
assert abl.neu_lesen(akte).status == ak.ERLEDIGT
assert seite._gesendet_uebernehmen((False, "Outlook nicht erreichbar")) == []
ok("V7 Anfragen-Seite: vorbereitete Mail in der Akte, Gesendete Elemente höchstens alle 5 Minuten, Treffer "
   "bestätigt den Versand und erledigt die Anfrage; Outlook-Fehler ändert nichts")

fenster.close()
db.schliessen() if hasattr(db, "schliessen") else None
print("Alle Prüfungen bestanden.")
