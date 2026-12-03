"""C-2026-003 F-2 (03.12.2026): Versandstand der Angebote in der Anfrageverwaltung, optionale Wiedervorlage.

Angebote gehen über PPEase bzw. Outlook hinaus; das Programm sendet nie selbst. Als „versendet“ zählt nur ein
bestätigter Versand (Ereignis angebot_versendet nach angebot_mail.bestaetigen: von Hand oder aus den Gesendeten
Elementen). Geprüft für Ordner- und Datenbankablage:

- V1 Angebot angelegt/verknüpft, Mail nicht übergeben: nicht versendet, nächste Aktion „Angebot … senden“.
- V2 an Outlook übergeben (bzw. als Mail-Datei gespeichert), nicht bestätigt: „Versand ausstehend“, nicht versendet.
- V3 Versand bestätigt (Gesendete Elemente): versendet mit Sendezeit und Weg, Anfrage erledigt wie bisher.
- V4 als nicht gesendet markiert: sichtbar „nicht gesendet“, nicht versendet; neu vorbereitet und bestätigt: versendet.
- V5 nach dem Versand ohne Wiedervorlage: neutral „Angebot versendet – Rückmeldung offen“, keine Frist, nie überfällig.
- V6 optionale Wiedervorlage: erscheint, ist änderbar und löschbar, steht im Verlauf.
- V7 Kundenantwort aus Outlook bzw. von Hand: Warten vorbei, „Rückmeldung des Kunden … bearbeiten“ (ohne Frist).
- V8 zwei Angebote (Varianten): Versand und Rückmeldung bleiben je Angebot; der Versand des einen erledigt die Anfrage
  nicht, solange die Mail des anderen noch aussteht.
- V9 Neustart und zweiter Arbeitsplatz zeigen denselben Versand- und Wiedervorlagestand.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_versand_f2.py
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser import anfrage_aufgabe as aufg  # noqa: E402
from rohrlaser import anfrage_status as ast  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_db as adb  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

T0 = datetime.datetime(2026, 12, 3, 8, 0)
HEUTE = T0.date()
KOPF = dict(quelle="outlook", betreff="Anfrage Halter", absender="einkauf@kunde.example", eingang=T0, kurz="x")


def ok(t):
    print("OK    ", t)


def zeit(min_):
    return T0 + datetime.timedelta(minutes=min_)


def main():
    tmp = Path(tempfile.mkdtemp())
    db = Datenbank(tmp / "rohrlaser.db")
    if db.con.art != "postgres":
        print("Übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
        return
    q = tmp / "teil.step"
    q.write_text("ISO-10303-21; A", encoding="utf-8")
    con0 = db.con.zweite()
    adb.einrichten(con0)
    for t in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN):
        with con0:
            con0.execute(f"DELETE FROM {t}")

    def ablage(art, kuerzel="PB", platz="P1"):
        if art == "ordner":
            return ak.OrdnerAblage(tmp / "ordner", kuerzel, platz=platz)
        con = db.con.zweite()
        adb.einrichten(con)
        return adb.DbAblage(tmp / "datenbank", kuerzel, platz=platz, con=con)

    n = [0]

    def akte(abl):
        n[0] += 1
        a, _ = abl.anlegen(KOPF, [q], f"mid-{n[0]}", jetzt=T0)
        return abl.uebernehmen(a, jetzt=zeit(1))

    def nx(a, heute=HEUTE):
        return aufg.naechste(a, heute=heute, ampel=ak.ampel(a, 2, jetzt=T0), land="NW")

    for art in ("ordner", "datenbank"):
        abl = ablage(art)

        # V1 Angebot nur angelegt
        a = abl.angebot_verknuepfen(akte(abl), "2026-00500", jetzt=zeit(5))
        assert aufg.versand(a) == {} and a.stand["versendet"] == [] and a.status == ak.BEARBEITUNG
        assert nx(a)["text"] == "Angebot 2026-00500 senden", nx(a)
        v1 = a

        # V2 übergeben, nicht bestätigt (Outlook bzw. Mail-Datei)
        a = abl.mail_vorbereitet(akte(abl), "2026-00501", an="k@kunde.example", status="uebergeben", kennung="k1",
                                 jetzt=zeit(10))
        v = aufg.versand(a)["2026-00501"]
        assert v["art"] == aufg.AUSSTEHEND and a.stand["versendet"] == [] and a.status == ak.BEARBEITUNG
        assert nx(a)["text"].startswith("Versand von Angebot 2026-00501 bestätigen (an Outlook übergeben 03.12."), nx(a)
        b = abl.mail_vorbereitet(akte(abl), "2026-00502", status="entwurf", kennung="k2", jetzt=zeit(10))
        assert "als Mail-Datei gespeichert" in nx(b)["text"]
        v2 = a

        # V3 bestätigt aus den Gesendeten Elementen
        a = abl.angebot_versendet(v2, "2026-00501", an="k@kunde.example", kennung="k1", wie="Gesendete Elemente",
                                  gesendet_am="2026-12-03T09:12", jetzt=zeit(80))
        v = aufg.versand(a)["2026-00501"]
        assert v["art"] == aufg.GESENDET and v["bestaetigt"] and v["wie"] == "Gesendete Elemente"
        assert v["zeit"] == "2026-12-03T09:12" and a.stand["mail_offen"] == [] and a.status == ak.ERLEDIGT
        assert nx(a) is None                        # erledigt wie bisher (Abschluss: Konzept, keine Änderung)
        v3 = a

        # V4 nicht gesendet, dann neu vorbereitet und bestätigt
        a = abl.mail_vorbereitet(akte(abl), "2026-00503", status="uebergeben", kennung="k3", jetzt=zeit(10))
        a = abl.mail_nicht_gesendet(a, "k3", jetzt=zeit(20))
        v = aufg.versand(a)["2026-00503"]
        assert v["art"] == aufg.NICHT_GESENDET and a.stand["versendet"] == [] and a.status == ak.BEARBEITUNG
        assert nx(a)["text"] == "Angebot 2026-00503 senden (als nicht gesendet markiert 03.12.)", nx(a)
        assert any(e["aktion"] == ak.MAIL_NICHT_GESENDET for e in a.verlauf)
        a = abl.mail_vorbereitet(a, "2026-00503", status="uebergeben", kennung="k4", jetzt=zeit(30))
        assert aufg.versand(a)["2026-00503"]["art"] == aufg.AUSSTEHEND and a.stand["nicht_gesendet"] == []
        a = abl.angebot_versendet(a, "2026-00503", kennung="k4", wie="von Hand", jetzt=zeit(40))
        assert aufg.versand(a)["2026-00503"]["art"] == aufg.GESENDET and a.status == ak.ERLEDIGT

        # V5 neutral warten, ohne Frist (wieder geöffnet bzw. Versand ohne Erledigen)
        a = abl.wieder_oeffnen(v3, jetzt=zeit(100))
        a = abl.uebernehmen(a, jetzt=zeit(101)) if a.status == ak.NEU else a
        for tag in (HEUTE, HEUTE + datetime.timedelta(days=60)):
            x = nx(a, tag)
            assert x["art"] == aufg.WARTEN and x["frist"] is None and x["stufe"] == 0, x
            assert x["text"] == "Angebot versendet – Rückmeldung offen (2026-00501 am 03.12.)", x
            assert not ast.passt("ueberfaellig", a, aufgabe=x) and ast.passt("warten", a, aufgabe=x)
        assert ak.ampel(a, 2, jetzt=T0 + datetime.timedelta(days=30)) == (None, None, "")
        v5 = a

        # V6 optionale Wiedervorlage: setzen, ändern, löschen, im Verlauf
        a = abl.warten(v5, "kunde", bis=datetime.date(2026, 12, 10), grund="Rückmeldung zu Angebot 2026-00501",
                       jetzt=zeit(110))
        x = nx(a)
        assert x["art"] == aufg.WARTEN and "Wiedervorlage 10.12.2026" in x["text"], x
        x = nx(a, datetime.date(2026, 12, 10))
        assert x["art"] == aufg.AKTION and x["text"].startswith("Wiedervorlage: wartet auf Kunde") and x["stufe"] == 1
        a = abl.warten(a, "kunde", bis=datetime.date(2026, 12, 17), grund="nach Messe", jetzt=zeit(120))
        assert "Wiedervorlage 17.12.2026" in nx(a, datetime.date(2026, 12, 10))["text"]
        a = abl.warten(a, "", jetzt=zeit(130))
        assert nx(a)["text"].startswith(aufg.WARTEN_VERSENDET) and nx(a)["frist"] is None
        texte = [ak.verlauf_text(e) for e in a.verlauf if e["aktion"] == ak.WARTEN]
        assert len(texte) == 3 and "10.12.2026" in texte[0] and "17.12.2026" in texte[1], texte
        v6 = a

        # V7 Kundenantwort aus Outlook bzw. von Hand
        a = abl.warten(v6, "kunde", bis=datetime.date(2026, 12, 10), jetzt=zeit(140))
        antwort = tmp / f"antwort_{art}.msg"
        antwort.write_bytes(b"Antwort des Kunden " + art.encode())
        a = abl.neu_lesen(a)
        abl.dateien_dazu(a, [antwort], jetzt=zeit(150), antwort=True, nachrichten_id=f"mid-antwort-{art}")
        a = abl.neu_lesen(a)
        x = nx(a)
        assert a.stand["warten"] == {} and x["art"] == aufg.AKTION and x["frist"] is None and x["stufe"] == 0
        assert x["text"] == "Rückmeldung des Kunden vom 03.12. bearbeiten", x
        a = abl.warten(a, "intern", grund="Preis mit Chef klären", jetzt=zeit(160))      # bearbeitet: weiter
        assert nx(a)["text"].startswith("wartet intern")
        a = abl.warten(a, "", jetzt=zeit(170))
        assert nx(a)["text"].startswith(aufg.WARTEN_VERSENDET)
        a = abl.warten(a, "kunde", jetzt=zeit(175))
        a = abl.antwort_erhalten(a, jetzt=zeit(180))                                     # Anruf, von Hand
        assert a.stand["warten"] == {} and nx(a)["text"] == "Rückmeldung des Kunden vom 03.12. bearbeiten"
        a = abl.angebot_verknuepfen(a, "2026-00510", jetzt=zeit(190))                    # Folgeangebot
        assert nx(a)["text"] == "Angebot 2026-00510 senden", nx(a)

        # V8 zwei Angebote (Varianten)
        a = abl.mail_vorbereitet(akte(abl), "2026-00520", status="uebergeben", kennung="va", jetzt=zeit(10))
        a = abl.mail_vorbereitet(a, "2026-00521", status="uebergeben", kennung="vb", jetzt=zeit(11))
        a = abl.angebot_versendet(a, "2026-00520", kennung="va", wie="von Hand", jetzt=zeit(20))
        vs = aufg.versand(a)
        assert vs["2026-00520"]["art"] == aufg.GESENDET and vs["2026-00521"]["art"] == aufg.AUSSTEHEND
        assert a.status == ak.BEARBEITUNG                        # B wartet noch: Anfrage nicht erledigt
        x = nx(a)
        assert x["text"].startswith("Versand von Angebot 2026-00521 bestätigen") and "2026-00520 versendet" in \
            x["hinweis"], x
        abl.dateien_dazu(a, [q.with_name("teil.step")], jetzt=zeit(25), antwort=True, nachrichten_id="mid-v8")
        a = abl.neu_lesen(a)
        assert aufg.versand(a) == vs                             # Rückmeldung ändert keinen Versandstand
        a = abl.mail_nicht_gesendet(a, "vb", jetzt=zeit(30))
        vs = aufg.versand(a)
        assert vs["2026-00520"]["art"] == aufg.GESENDET and vs["2026-00521"]["art"] == aufg.NICHT_GESENDET
        assert nx(a)["text"].startswith("Angebot 2026-00521 senden (als nicht gesendet markiert")
        a = abl.mail_vorbereitet(a, "2026-00521", status="uebergeben", kennung="vc", jetzt=zeit(40))
        a = abl.angebot_versendet(a, "2026-00521", kennung="vc", wie="Gesendete Elemente", jetzt=zeit(50))
        assert a.status == ak.ERLEDIGT and {n: v["art"] for n, v in aufg.versand(a).items()} == {
            "2026-00520": aufg.GESENDET, "2026-00521": aufg.GESENDET}
        v8 = a

        # V9 Neustart und zweiter Arbeitsplatz
        for zweit in (ablage(art), ablage(art, "MK", "P2")):
            for alt in (v1, v2, v3, v5, v6, v8):
                b = zweit.lesen(alt.nr)
                eins = abl.lesen(alt.nr)
                assert aufg.versand(b) == aufg.versand(eins) and b.stand["warten"] == eins.stand["warten"]
                assert nx(b) == nx(eins), (alt.nr, nx(b), nx(eins))
        if art == "ordner":
            ok("V1-V9 Ordnerablage")
    ok("V1 nur angelegt: nicht versendet · V2 übergeben/Mail-Datei: Versand ausstehend · V3 bestätigt: versendet mit "
       "Sendezeit und Weg")
    ok("V4 nicht gesendet sichtbar, nie still versendet · V5 nach Versand neutral ohne Frist, nie überfällig")
    ok("V6 Wiedervorlage optional: setzen, ändern, löschen, im Verlauf · V7 Antwort aus Outlook bzw. von Hand: "
       "„Rückmeldung bearbeiten“ ohne Frist")
    ok("V8 Varianten je Angebot getrennt, Versand des einen erledigt die Anfrage nicht vorzeitig · V9 Neustart und "
       "zweiter Platz gleich (Ordner + Datenbank)")
    print("Alle Prüfungen bestanden.")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
