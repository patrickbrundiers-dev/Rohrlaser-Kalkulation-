"""Paket 1b C-2026-001 (03.12.2026): Deduplizierung getrennt nach Transport und Geschäftsvorgang (Befund F-6).
Bisher legte der Outlook-Abruf eine neue Mail automatisch in eine vorhandene Anfrage, wenn ursprünglicher Absender und
Kern-Betreff gleich waren und höchstens 10 min dazwischen lagen. Zwei echte, getrennte Anfragen desselben Kunden
(„Anfrage“, kurz nacheinander) wurden so eine Anfrage.

- T1 Transport: dieselbe Mail (gleiche Message-ID) auf zweitem Weg (als Anlage weitergeleitet) ergibt weiterhin keine
  zweite Anfrage (automatisch, Vermerk „zweiter Weg“).
- T2 Vorgang: gleiche Absenderadresse, gleicher Betreff, 3 min später, andere Message-ID und andere Zeichnung ergibt
  eine eigene Anfrage; beide zeigen sich gegenseitig als „Gehört vielleicht zu“ mit Begründung, nichts zusammengelegt,
  Schnellfilter „doppelt“ findet die neue.
- T3 mail_zuordnung: dublette() nur über die Message-ID (ohne sie: sekundengleiche Sendezeit), aehnlich() nur
  innerhalb des Zeitfensters.

Aufruf: python tests/test_anfragen_dedupe_trennung.py
"""
import datetime
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import mail_testdateien as t  # noqa: E402
from outlook_nachbau import Outlook  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_sammeln as sa  # noqa: E402
from rohrlaser import mail_zuordnung as mz  # noqa: E402
from rohrlaser import outlook_anfragen as ol  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
D = datetime.datetime(2026, 12, 3, 9, 15)
EIGEN = {"laser.example"}
FIRMA = "Laser Brundiers GmbH"
KUNDEN = [dict(kundennr="10002", name="Stahlbau Neumann GmbH", email="einkauf@stahlbau-neumann.de",
               telefon="0221 778899")]
SIG = "\n\nMit freundlichen Grüßen\nHans Neumann\nStahlbau Neumann GmbH\nTel. 0221 778899\n"
AN = [("Info", "info@laser.example")]


def abrufen(abl, ou):
    return ol.abrufen(abl, "Anfragen", KUNDEN, ausfuehren=ou, eigene=EIGEN, firma=FIRMA)


# ------------------------------------------------------------------ T1 Transport: gleiche Message-ID
abl = ak.OrdnerAblage(tmp / "t1", "PB", platz="BUERO1")
ou = Outlook()
ou.mail("<g1@stahlbau-neumann.de>", "", "", "x@y.de",
        roh=t.msg("Anfrage", "Bitte 5 Gestelle anbieten." + SIG, "Hans Neumann", "einkauf@stahlbau-neumann.de", D,
                  [("gestell.step", b"ISO-10303-21; G")], an=AN, ids={0x1035: "<g1@stahlbau-neumann.de>"}))
erg = abrufen(abl, ou)
assert len(erg["neu"]) == 1, erg
a1 = erg["neu"][0]
innen = dict(betreff="Anfrage", text="Bitte 5 Gestelle anbieten." + SIG, absender_name="Hans Neumann",
             absender="einkauf@stahlbau-neumann.de", datum=D, anhaenge=[], ids={0x1035: "<g1@stahlbau-neumann.de>"})
ou.mail("<w9@laser.example>", "", "", "x@y.de",
        roh=t.msg("WG: Anfrage", "bitte anbieten\nMax", "Max", "max@laser.example", D + datetime.timedelta(minutes=2),
                  [("a.msg", innen)]))
erg = abrufen(abl, ou)
assert not erg["neu"] and [a.nr for a in erg.get("doppelt", [])] == [a1.nr] and not erg.get("aehnlich"), erg
assert len(abl.alle()) == 1 and any(e.get("zweiter_weg") for e in abl.lesen(a1.nr).verlauf)
ok("T1 Transport: dieselbe Mail (Message-ID) auf zweitem Weg bleibt automatisch eine Anfrage")

# ------------------------------------------------------------------ T2 Vorgang: zweite eigene Anfrage, nur Vorschlag
abl = ak.OrdnerAblage(tmp / "t2", "PB", platz="BUERO1")
ou = Outlook()
ou.mail("<h1@stahlbau-neumann.de>", "", "", "x@y.de",
        roh=t.msg("Anfrage", "Bitte 5 Gestelle anbieten." + SIG, "Hans Neumann", "einkauf@stahlbau-neumann.de", D,
                  [("gestell.step", b"ISO-10303-21; G")], an=AN, ids={0x1035: "<h1@stahlbau-neumann.de>"}))
erg = abrufen(abl, ou)
a1 = erg["neu"][0]
ou.mail("<h2@stahlbau-neumann.de>", "", "", "x@y.de",
        roh=t.msg("Anfrage", "Und bitte noch 20 Halter anbieten." + SIG, "Hans Neumann",
                  "einkauf@stahlbau-neumann.de", D + datetime.timedelta(minutes=3),
                  [("halter.step", b"ISO-10303-21; H")], an=AN, ids={0x1035: "<h2@stahlbau-neumann.de>"}))
erg = abrufen(abl, ou)
assert len(erg["neu"]) == 1 and not erg.get("doppelt"), erg
a2 = erg["neu"][0]
assert a2.nr != a1.nr and [a.nr for a in erg.get("aehnlich", [])] == [a2.nr], erg
assert a2.kopf["aehnlich"]["nr"] == a1.nr and "3 min" in a2.kopf["aehnlich"]["grund"], a2.kopf.get("aehnlich")
alle = abl.alle()
assert len(alle) == 2 and not any(e.get("zweiter_weg") for a in alle for e in a.verlauf)
assert [d["name"] for d in abl.lesen(a1.nr).dateien() if d["art"] == "step"] == ["gestell.step"]
assert [d["name"] for d in abl.lesen(a2.nr).dateien() if d["art"] == "step"] == ["halter.step"]
vs2 = sa.vorschlaege(alle, abl.lesen(a2.nr))
vs1 = sa.vorschlaege(alle, abl.lesen(a1.nr))
assert [b.nr for b, _g in vs2] == [a1.nr] and "zweitem Weg" in vs2[0][1], vs2
assert [b.nr for b, _g in vs1] == [a2.nr] and "zweitem Weg" in vs1[0][1], vs1
ok("T2 Vorgang: gleicher Absender und Betreff 3 min später, andere Message-ID: eigene Anfrage, beide schlagen sich "
   "gegenseitig mit Begründung vor, nichts zusammengelegt")

# ------------------------------------------------------------------ T3 mail_zuordnung direkt
k = dict(betreff="Anfrage", zuordnung=dict(internet_id="neu@x",
                                           original=dict(adresse="einkauf@stahlbau-neumann.de",
                                                         datum=(D + datetime.timedelta(minutes=5)).isoformat())))
assert mz.dublette(alle, k) == (None, "")
assert mz.aehnlich(alle, k)[0] is not None
k["zuordnung"]["original"]["datum"] = (D + datetime.timedelta(minutes=30)).isoformat()
assert mz.aehnlich(alle, k) == (None, "")
k["zuordnung"]["internet_id"] = "h1@stahlbau-neumann.de"   # gespeichert ohne < >
assert mz.dublette(alle, k)[0].nr == a1.nr
k = dict(betreff="AW: Anfrage", zuordnung=dict(original=dict(adresse="einkauf@stahlbau-neumann.de", datum=D.isoformat())))
assert mz.dublette(alle, k)[0].nr == a1.nr            # ohne Message-ID: nur sekundengleiche Sendezeit ist Transport
k["zuordnung"]["original"]["datum"] = (D + datetime.timedelta(seconds=40)).isoformat()
assert mz.dublette(alle, k) == (None, "") and mz.aehnlich(alle, k)[0].nr == a1.nr
ok("T3 dublette() nur über Message-ID oder sekundengleiche Sendezeit, aehnlich() nur im Zeitfenster")
print("Alle Prüfungen bestanden.")
