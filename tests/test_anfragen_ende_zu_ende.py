"""C-2026-003 Abschnitt 5 (03.12.2026): Ende-zu-Ende-Prüfung der Anfragekette mit dem nachgebauten Outlook, für
Ordnerablage und Datenbankablage (PostgreSQL, Serverbetrieb). Nur erfundene Mails.

Ablauf (Nummern wie im Auftrag): 1 Mail kommt an · 2+3 Akte genau einmal (auch nach Netzabbruch beim ersten Versuch
und bei wiederholtem Abruf) · 4 Kunde und Mail-Art erkannt · 5 ähnliche Mail nur als Vorschlag · 6 Übernahme, zweiter
Platz verliert sauber (14 Mehrplatz) · 7 STEP/PDF/DXF unverändert (Prüfsumme) · 8 Angebot verknüpft · 9 Mail an Outlook
übergeben, Versand erst nach Bestätigung · 10/15 erst der bestätigte Versand erledigt die Anfrage (heutiges Verhalten,
Abschluss siehe Konzept) · 11 keine Frist ohne Wiedervorlage · 12 Kundenantwort landet in der Akte · 16 Verlauf,
Outlook-Ordner, Zähler und Arbeitsliste stimmen überein.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_ende_zu_ende.py
"""
import datetime
import hashlib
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
from rohrlaser import anfrage_aufgabe as aufg  # noqa: E402
from rohrlaser import anfrage_status as ast  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_db as adb  # noqa: E402
from rohrlaser import outlook_anfragen as ol  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

D = datetime.datetime(2026, 12, 3, 8, 15)
EIGEN = {"laser.example"}
FIRMA = "Laser Brundiers GmbH"
KUNDEN = [dict(kundennr="10002", name="Stahlbau Neumann GmbH", email="einkauf@stahlbau-neumann.de",
               telefon="0221 778899")]
SIG = "\n\nMit freundlichen Grüßen\nHans Neumann\nStahlbau Neumann GmbH\nTel. 0221 778899\n"
ANHAENGE = [("Halter.step", b"ISO-10303-21;\nHEADER;\n" + os.urandom(4000)),
            ("Halter.pdf", b"%PDF-1.4\n" + os.urandom(3000)),
            ("Halter.dxf", b"0\nSECTION\n2\nENTITIES\n" + os.urandom(2000))]


def ok(text):
    print("OK    ", text)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    tmp = Path(tempfile.mkdtemp())
    db = Datenbank(tmp / "rohrlaser.db")
    if db.con.art != "postgres":
        print("Übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
        return
    con0 = db.con.zweite()
    adb.einrichten(con0)
    for tab in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN):
        with con0:
            con0.execute(f"DELETE FROM {tab}")

    def ablage(art, kuerzel, platz):
        if art == "ordner":
            return ak.OrdnerAblage(tmp / "ordner", kuerzel, platz=platz)
        con = db.con.zweite()
        adb.einrichten(con)
        return adb.DbAblage(tmp / "datenbank", kuerzel, platz=platz, con=con)

    for art in ("ordner", "datenbank"):
        pb, mk = ablage(art, "PB", "P1"), ablage(art, "MK", "P2")
        ou = Outlook()

        def abruf(abl=pb, jetzt=D):
            return ol.abrufen(abl, "Anfragen", KUNDEN, ausfuehren=ou, eigene=EIGEN, firma=FIRMA, jetzt=jetzt)

        # 1 Mail kommt an
        mid = f"<e2e-1-{art}@stahlbau-neumann.de>"
        ou.mail(mid, "", "", "x@y.de", roh=t.msg("Anfrage Halter 50 Stück", "Bitte 50 Stück Halter anbieten." + SIG,
                                                 "Hans Neumann", "einkauf@stahlbau-neumann.de", D, ANHAENGE,
                                                 ids={0x1035: mid}))
        # 2+3 Netz weg beim ersten Anlegen: Mail bleibt in Outlook, nächster Abruf legt genau eine Akte an
        echt, n = pb.anlegen, [0]

        def wackelig(*a, **k):
            n[0] += 1
            if n[0] == 1:
                raise OSError("Netzlaufwerk nicht erreichbar")
            return echt(*a, **k)
        pb.anlegen = wackelig
        erg = abruf()
        assert not erg["neu"] and erg["fehler"] and ou.wo(mid) == "", (erg, ou.wo(mid))
        erg = abruf()
        del pb.anlegen
        assert len(erg["neu"]) == 1, erg
        a = erg["neu"][0]
        for _ in range(2):
            assert not abruf()["neu"]
        assert len(pb.alle()) == 1 and len(mk.alle()) == 1
        assert [e["aktion"] for e in a.verlauf].count(ak.EINGEGANGEN) == 1
        # 4 Kunde und Mail-Art erkannt, Unsicherheit sichtbar über die Plakette
        assert a.kunde == "10002" and not a.kunde_pruefen(), a.zuordnung
        assert a.einordnung and a.einordnung.get("art"), a.einordnung
        # 5 ähnliche Mail (gleicher Betreff und Absender, andere Message-ID): eigene Akte, nur Vorschlag
        mid2 = f"<e2e-2-{art}@stahlbau-neumann.de>"
        ou.mail(mid2, "", "", "x@y.de", roh=t.msg("Anfrage Halter 50 Stück", "Bitte 50 Stück Halter anbieten." + SIG,
                                                  "Hans Neumann", "einkauf@stahlbau-neumann.de",
                                                  D + datetime.timedelta(minutes=5), ANHAENGE[:1],
                                                  ids={0x1035: mid2}))
        b = abruf()["neu"][0]
        assert b.nr != a.nr and len(pb.alle()) == 2 and (b.kopf.get("aehnlich") or {}).get("nr") == a.nr, b.kopf
        assert ast.pruefbeduerftig(b)
        # 6 + 14 Übernahme; zweiter Platz verliert mit verständlicher Meldung
        a = pb.uebernehmen(a, jetzt=D + datetime.timedelta(hours=1))
        try:
            mk.uebernehmen(mk.lesen(a.nr), jetzt=D + datetime.timedelta(hours=1))
            raise AssertionError("zweite Übernahme ging durch")
        except ak.SchonUebernommen as e:
            assert "PB" in str(e), e
        # 7 Anhänge vollständig und unverändert
        da = {d["name"]: d for d in pb.lesen(a.nr).dateien()}
        for name, inhalt in ANHAENGE:
            assert name in da and da[name]["pfad"].read_bytes() == inhalt and da[name]["sha256"] == sha(inhalt), name
        # 8 + 9 Angebot verknüpft, Mail übergeben, noch nicht versendet
        a = pb.angebot_verknuepfen(a, "2026-00600", jetzt=D + datetime.timedelta(hours=2))
        assert aufg.naechste(a, heute=D.date())["text"] == "Angebot 2026-00600 senden"
        a = pb.mail_vorbereitet(a, "2026-00600", an="einkauf@stahlbau-neumann.de", status="uebergeben", kennung="e1",
                                jetzt=D + datetime.timedelta(hours=3))
        assert a.status == ak.BEARBEITUNG and a.stand["versendet"] == []
        assert aufg.versand(a)["2026-00600"]["art"] == aufg.AUSSTEHEND
        abruf()
        assert ou.wo(mid) == "In Bearbeitung", ou.wo(mid)
        # 10 + 15 bestätigter Versand (Gesendete Elemente) erledigt die Anfrage wie bisher; Outlook zieht mit
        a = pb.angebot_versendet(a, "2026-00600", an="einkauf@stahlbau-neumann.de", kennung="e1",
                                 wie="Gesendete Elemente", gesendet_am="2026-12-03T11:20",
                                 jetzt=D + datetime.timedelta(hours=4))
        assert a.status == ak.ERLEDIGT and aufg.versand(a)["2026-00600"]["art"] == aufg.GESENDET
        abruf()
        assert ou.wo(mid) == "Erledigt", ou.wo(mid)
        # 11 keine Frist, nichts überfällig (auch 60 Tage später)
        spaeter = D.date() + datetime.timedelta(days=60)
        assert aufg.naechste(a, heute=spaeter) is None and ak.ampel(a, 2, jetzt=D + datetime.timedelta(days=60))[0] \
            is None
        # 12 Antwort des Kunden über In-Reply-To landet in derselben Akte (keine neue Akte)
        mid3 = f"<e2e-3-{art}@stahlbau-neumann.de>"
        ou.mail(mid3, "", "", "x@y.de", roh=t.msg("AW: Angebot 2026-00600", "Danke, wir prüfen." + SIG, "Hans Neumann",
                                                  "einkauf@stahlbau-neumann.de", D + datetime.timedelta(hours=6), [],
                                                  ids={0x1035: mid3, 0x1042: mid}))
        erg = abruf(jetzt=D + datetime.timedelta(hours=6))
        assert not erg["neu"] and [x.nr for x in erg["antworten"]] == [a.nr], erg
        a = pb.lesen(a.nr)
        assert a.stand["antworten"] == 1 and a.stand["antwort_offen"] and len(pb.alle()) == 2
        # wieder geöffnet (Entscheidung steht aus): Rückmeldung bearbeiten, ohne Frist
        a = pb.wieder_oeffnen(a, jetzt=D + datetime.timedelta(hours=7))
        x = aufg.naechste(a, heute=spaeter)
        assert x["text"].startswith("Rückmeldung des Kunden vom 03.12.") and x["stufe"] == 0, x
        # 16 Zähler = Länge der gefilterten Liste, an beiden Plätzen gleich
        for abl in (pb, mk):
            akten = abl.alle()

            def auf(x):
                return aufg.naechste(x, heute=D.date())
            z = ast.zaehlen(akten, "PB", aufgabe=auf)
            for key in ast.FILTER:
                liste = [x for x in akten if ast.passt(key, x, "PB", aufgabe=auf(x) if ast.aktiv(x) else None)]
                assert z[key] == len(liste), (key, z[key], len(liste))
            assert z["neu"] == 1 and z["pruefen"] >= 1
        assert [e["aktion"] for e in pb.lesen(a.nr).verlauf] == [e["aktion"] for e in mk.lesen(a.nr).verlauf]
        ok(f"Ende zu Ende {art}: Mail → genau eine Akte (auch nach Netzabbruch) → Kunde/Art erkannt → ähnliche nur "
           "Vorschlag → Übernahme (zweiter Platz verliert) → Anhänge unverändert → Angebot → Versand erst nach "
           "Bestätigung → Outlook-Ordner folgen → Antwort in derselben Akte → Zähler = Liste an beiden Plätzen")
    print("Alle Prüfungen bestanden.")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
