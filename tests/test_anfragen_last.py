"""Paket 4 C-2026-001 (03.12.2026): Lasttest der Anfragenverwaltung und Befund P-1.

- L1 werkzeuge/anfragen_last.py läuft (kleiner Rückstau, Ordnerablage, 3 Läufe): alle Mails werden Akten, keine
  Fehler, Perzentile und Bericht sind vollständig.
- L2 P-1: ein Abruf liest unveränderte Akten nicht mehr neu (vorher jede Akte bei jedem Abruf, wegen des
  Kategorie-Abgleichs); eine in Outlook geänderte Mitarbeiter-Kategorie wirkt weiter.
- L3 P-2 (C-2026-003): die Message-IDs einer Akte werden je Stand gemerkt (die Dublettenprüfung liest nicht bei jeder
  neuen Mail alle Dateien aller Akten); eine dazugekommene Mail (neuer Stand) zählt sofort mit.

Aufruf: python tests/test_anfragen_last.py
"""
import datetime
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
import anfragen_last as L  # noqa: E402
from outlook_nachbau import Outlook  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import outlook_anfragen as ol  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
# ------------------------------------------------------------------ L1 Werkzeug
j, b = tmp / "last.json", tmp / "last.md"
assert L.main(["--profile", "a,rueckstau", "--ablagen", "ordner", "--rueckstau", "120", "--laeufe", "3",
               "--json", str(j), "--bericht", str(b), "--ordner", str(tmp / "mess")]) == 0
import json  # noqa: E402
erg = json.loads(j.read_text(encoding="utf-8"))
assert [(e["profil"], e["lauf"], e["zustand"]) for e in erg["laeufe"]] == [
    ("a", 1, "kalt"), ("a", 2, "warm"), ("a", 3, "warm"), ("rueckstau", 1, "kalt")]
for e in erg["laeufe"]:
    assert e["neu"] == e["mails"] and not e["fehler_anzahl"], e
    assert e["je_mail"]["anzahl"] == e["mails"] and e["je_mail"]["p50_ms"] <= e["je_mail"]["p95_ms"] <= \
        e["je_mail"]["p99_ms"], e
assert erg["laeufe"][-1]["abrufe"] >= 2                    # 120 Mails in mehreren Abrufen
assert "Container" in b.read_text(encoding="utf-8") and "| ordner | rueckstau |" in b.read_text(encoding="utf-8")
ok("L1 Lasttest-Werkzeug: Profil a (3 Läufe, kalt/warm) und Rückstau 120 Mails, alle als Akte, Bericht vollständig")

# ------------------------------------------------------------------ L2 P-1
JETZT = datetime.datetime(2026, 12, 3, 8, 0)
abl = ak.OrdnerAblage(tmp / "p1", "PB", platz="P1")
ou = Outlook(kategorien=["PB", "MK"])
for i in range(30):
    ou.mail(f"<p1-{i}@kunde.example>", f"Anfrage {i}", "Bitte anbieten.", "kauf@kunde.example",
            eingang=JETZT - datetime.timedelta(minutes=i))
zu, ma = {"PB": "PB", "MK": "MK"}, {"PB": "Patrick", "MK": "Martin"}
while ol.abrufen(abl, "Anfragen", ausfuehren=ou, jetzt=JETZT, zu=zu, mitarbeiter=ma)["neu"]:
    pass
ol.abrufen(abl, "Anfragen", ausfuehren=ou, jetzt=JETZT, zu=zu, mitarbeiter=ma)
gelesen = []
echt = abl.neu_lesen
abl.neu_lesen = lambda a: (gelesen.append(a.nr), echt(a))[1]
ol.abrufen(abl, "Anfragen", ausfuehren=ou, jetzt=JETZT, zu=zu, mitarbeiter=ma)
assert gelesen == [], f"{len(gelesen)} Akten ohne Änderung neu gelesen"
mid = "<p1-7@kunde.example>"
next(m for l in ou.ordner.values() for m in l if m["mid"] == mid)["kat"] = ["MK"]
erg = ol.abrufen(abl, "Anfragen", ausfuehren=ou, jetzt=JETZT, zu=zu, mitarbeiter=ma)
a = next(x for x in abl.alle() if x.kopf.get("nachrichten_id") == mid)
assert a.stand["zugewiesen"] == "MK" and any("zugewiesen an MK" in t for t in erg["gefolgt"]), erg["gefolgt"]
assert set(gelesen) == {a.nr}, gelesen
ok("L2 P-1: Abruf ohne Änderung liest keine Akte neu (30 Akten); geänderte Kategorie in Outlook weist weiter zu")

# ------------------------------------------------------------------ L3 P-2
from rohrlaser import mail_zuordnung as mz  # noqa: E402
akten = abl.alle()
x = akten[0]
vorher = x.internet_ids()
gezaehlt = [0]
echt_dateien = ak.Akte.dateien
ak.Akte.dateien = lambda self, *a, **k: (gezaehlt.__setitem__(0, gezaehlt[0] + 1), echt_dateien(self, *a, **k))[1]
for a in akten:
    a.internet_ids()
gezaehlt[0] = 0
for i in range(20):
    mz.dublette(akten, dict(zuordnung=dict(internet_id=f"<neu-{i}@kunde.example>")))
assert gezaehlt[0] == 0, f"{gezaehlt[0]} Mal Dateien gelesen"
neu_mail = tmp / "antwort.eml"
neu_mail.write_bytes(b"Message-ID: <p2-dazu@kunde.example>\r\nFrom: kauf@kunde.example\r\nSubject: AW\r\n\r\nok\r\n")
abl.dateien_dazu(x, [neu_mail], jetzt=JETZT, internet_id="<p2-dazu@kunde.example>")
ak.Akte.dateien = echt_dateien
assert "<p2-dazu@kunde.example>" in x.internet_ids() and vorher < x.internet_ids(), (vorher, x.internet_ids())
assert mz.dublette(akten, dict(zuordnung=dict(internet_id="<p2-dazu@kunde.example>")))[0] is x
ok("L3 P-2: Message-IDs je Stand gemerkt (20 Prüfungen, keine Datei gelesen); dazugekommene Mail zählt sofort")
print("Alle Tests bestanden.")
