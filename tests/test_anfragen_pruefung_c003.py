"""C-2026-003 Abschnitt 4 (03.12.2026): Lücken aus der Codeprüfung der Pakete 1b und 5, mit dem nachgebauten Outlook.

- G1 Wechselnde Outlook-Kennung (EntryID neu, z. B. nach Verschieben in ein anderes Postfach), gleiche Message-ID:
  keine zweite Akte, die neue Kennung gehört zur vorhandenen Akte.
- G2 Fehlende Message-ID, gleicher Absender und Betreff, 2 min auseinander: zwei Akten, nichts zusammengelegt, die
  zweite zeigt die erste nur als Vorschlag.
- G3 Antwort nur über die Outlook-Konversation (ohne In-Reply-To, ohne AW:): landet in der Akte.
- G4 Arbeitsliste „Erledigt“: Zähler und Liste nutzen denselben Zeitraum (Letzte 90 Tage); ein Wechsel des Zeitraums
  zieht den Zähler nach.

Aufruf: python tests/test_anfragen_pruefung_c003.py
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
import mail_testdateien as t  # noqa: E402
from outlook_nachbau import Outlook  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import outlook_anfragen as ol  # noqa: E402

D = datetime.datetime(2026, 12, 3, 9, 0)
KUNDEN = [dict(kundennr="10002", name="Stahlbau Neumann GmbH", email="einkauf@stahlbau-neumann.de")]
VON = "einkauf@stahlbau-neumann.de"


def ok(text):
    print("OK    ", text)


def main():
    tmp = Path(tempfile.mkdtemp())

    # G1 neue EntryID, gleiche Message-ID
    abl, ou = ak.OrdnerAblage(tmp / "g1", "PB"), Outlook()

    def abruf(abl=abl, ou=ou):
        return ol.abrufen(abl, "Anfragen", KUNDEN, ausfuehren=ou, eigene={"laser.example"}, jetzt=D)
    roh = t.msg("Anfrage Konsole", "Bitte 10 Stück.", "Hans Neumann", VON, D, [("k.step", b"ISO-10303-21; k")],
                ids={0x1035: "<k1@stahlbau-neumann.de>"})
    ou.mail("ENTRY-1", "", "", VON, roh=roh)
    a = abruf()["neu"][0]
    ou.mail("ENTRY-2", "", "", VON, roh=roh)               # dieselbe Mail, neue Outlook-Kennung
    erg = abruf()
    assert not erg["neu"] and [x.nr for x in erg.get("doppelt", [])] == [a.nr], erg
    assert len(abl.alle()) == 1 and abl.schluessel_akte(ol.schluessel("ENTRY-2")) == a.nr
    ok("G1 neue Outlook-Kennung, gleiche Message-ID: keine zweite Akte, Kennung gehört zur vorhandenen")

    # G2 ohne Message-ID, 2 min auseinander
    abl, ou = ak.OrdnerAblage(tmp / "g2", "PB"), Outlook()
    for i, (mid, minuten, datei) in enumerate((("E-A", 0, b"ISO A"), ("E-B", 2, b"ISO B"))):
        ou.mail(mid, "", "", VON, roh=t.msg("Anfrage Konsole", "Bitte anbieten.", "Hans Neumann", VON,
                                            D + datetime.timedelta(minutes=minuten), [(f"k{i}.step", datei)]))
    neu = abruf(abl, ou)["neu"]
    assert len(neu) == 2 and len(abl.alle()) == 2, neu
    zweite = abl.lesen(neu[1].nr)
    assert (zweite.kopf.get("aehnlich") or {}).get("nr") == neu[0].nr, zweite.kopf.get("aehnlich")
    assert all(len(x.dateien()) == 2 for x in abl.alle())     # Mail + eigene STEP, nichts verschoben
    ok("G2 ohne Message-ID: zwei Akten, die zweite nur mit Vorschlag „gehört vielleicht zu“, nichts verschoben")

    # G3 Antwort nur über die Konversation
    abl, ou = ak.OrdnerAblage(tmp / "g3", "PB"), Outlook()
    ou.mail("E-1", "", "", VON, konversation="KONV-1",
            roh=t.msg("Anfrage Rahmen", "Bitte anbieten.", "Hans Neumann", VON, D, ids={0x1035: "<r1@x.example>"}))
    a = abruf(abl, ou)["neu"][0]
    ou.mail("E-2", "", "", VON, konversation="KONV-1",
            roh=t.msg("Zeichnung", "anbei", "Hans Neumann", VON, D + datetime.timedelta(hours=1),
                      [("r.pdf", b"%PDF-1.4 r")], ids={0x1035: "<r2@x.example>"}))
    erg = abruf(abl, ou)
    assert not erg["neu"] and [x.nr for x in erg["antworten"]] == [a.nr], erg
    ok("G3 Antwort nur über die Outlook-Konversation landet in der Akte")

    # G4 Zähler „Erledigt“ = Liste (Zeitraum)
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from rohrlaser import anfragen
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.fenster import Hauptfenster
    db = Datenbank(tmp / "prog" / "rohrlaser.db")
    db.einstellung_setzen("benutzer_kuerzel", "PB")
    eing = tmp / "Eingang"
    eing.mkdir()
    db.einstellung_setzen(anfragen.EINSTELLUNG, str(eing))
    f = Hauptfenster(db, tmp / "prog", stumm=True)
    s = f.anfragen_seite
    pb = ak.OrdnerAblage(s.ablage().wurzel, "PB")
    jetzt = datetime.datetime.now().replace(microsecond=0)
    for i, alt in enumerate((200, 3)):
        q = tmp / f"q{i}.step"
        q.write_text(f"ISO {i}", encoding="utf-8")
        x, _ = pb.anlegen(dict(quelle="ordner", betreff=f"Anfrage {i}", eingang=jetzt - datetime.timedelta(days=alt),
                               kurz=""), [q], f"g4-{i}")
        pb.erledigen(pb.uebernehmen(x))
    s.neu_laden()
    app.processEvents()
    s.status_waehlen("erledigt")
    assert s.filter_zeit.currentData() == 90, s.filter_zeit.currentData()
    assert s.status_knoepfe["erledigt"].text() == "Erledigt 1" and len(s.sichtbare()) == 1, \
        (s.status_knoepfe["erledigt"].text(), len(s.sichtbare()))
    s.filter_zeit.setCurrentIndex(s.filter_zeit.findData(0) if s.filter_zeit.findData(0) >= 0 else
                                  s.filter_zeit.count() - 1)
    app.processEvents()
    n = len(s.sichtbare())
    assert s.status_knoepfe["erledigt"].text() == f"Erledigt {n}", (s.status_knoepfe["erledigt"].text(), n)
    ok(f"G4 Arbeitsliste „Erledigt“: Zähler = Liste (90 Tage: 1, anderer Zeitraum: {n})")
    print("Alle Prüfungen bestanden.")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
