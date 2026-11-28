"""Zugangssystem Paket E Teil 1 (aktivierung.py, lizenz.py, zugang_daten.py, zugang_anmeldung.py, Lizenz-Werkzeug):
Lizenz und Arbeitsplätze. Fälle E1–E12.

Deckt aus dem Auftrag Test 4 (Lizenzprüfung: Kulanz, Testlizenz, Installation, gleichzeitige Benutzer) und Test 6
(Arbeitsplätze: gesperrter Platz, Installation Produktiv/Test) ab. Jeder Lauf erzeugt eigene Test-Schlüssel (K9).
Aufruf: python tests/test_zugang_lizenz.py (mit PostgreSQL)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))
sys.path.insert(0, str(WURZEL / "werkzeuge"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ROHRLASER_ARBEITSPLATZ"] = "PRUEFPLATZ"
PW_WZ = b"test-passwort-zugang-lizenz"
os.environ["ROHRLASER_LIZENZ_PASSWORT"] = PW_WZ.decode()
tmp = Path(tempfile.mkdtemp(prefix="zugang_lizenz_"))
os.environ["APPDATA"] = str(tmp / "profil")

import lizenz2_werkzeug as L2  # noqa: E402
import lizenz_werkzeug as W  # noqa: E402

from rohrlaser import aktivierung as A  # noqa: E402
from rohrlaser import lizenz  # noqa: E402
from rohrlaser import rollen as R  # noqa: E402
from rohrlaser import zugang_berechtigung as B  # noqa: E402
from rohrlaser import zugang_daten as D  # noqa: E402
from rohrlaser import zugang_protokoll as P  # noqa: E402
from rohrlaser.datenbank import Datenbank, KeinRecht  # noqa: E402
from rohrlaser.zugang_anmeldung import Anmeldung  # noqa: E402
from rohrlaser.zugang_pruefstelle import ZugangVerweigert  # noqa: E402

fehler = []
PW = "Pruef-Passwort-2026"
HEUTE = datetime.date(2026, 11, 28)
WZ = tmp / "werkzeug"
SID = "K9"
SCHL = {SID: W.schluessel_erzeugen(WZ, SID, PW_WZ, ausgabe=False)}
PRIVAT = W.privat_laden(WZ, SID, PW_WZ)


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


def zert(**k):
    k.setdefault("gueltig_bis", HEUTE - datetime.timedelta(days=20))
    i = A.zertifikat_inhalt("RL-L-T1", A.schluessel_neu(), "Becker GmbH (erfunden)", "mehrplatz", 3,
                            heute=HEUTE - datetime.timedelta(days=300), schluessel_id=SID, **k)
    return dict(format=A.FORMAT, inhalt=i, signatur=lizenz.signieren(i, PRIVAT))


def zustand(daten, umgebung=None):
    i = A.zertifikat_pruefen(daten, SCHL)
    return lizenz.ermitteln(None, HEUTE, "RL-X", SCHL, durchsetzung=True, umgebung=umgebung,
                            geprueft=A.inhalt_fuer_zustand(dict(aktivierung_id="P-1", ausgestellt="2026-01-01"), i))


def e1():
    assert zustand(zert()).stufe == "lesemodus", "Vorgabe 14 Tage: nach 20 Tagen Lesemodus"
    z = zustand(zert(kulanz_tage=30))
    assert z.stufe == "kulanz" and "Lesemodus ab" in z.hinweis, z
    assert zustand(zert(kulanz_tage=0, gueltig_bis=HEUTE - datetime.timedelta(days=1))).stufe == "lesemodus"
    assert "kulanz_tage" not in zert()["inhalt"], "ohne Angabe bleibt das Zertifikat wie bisher (ältere Programme)"


fall("E1 Kulanz nach Ablauf aus dem Zertifikat (Vorgabe 14 Tage, 0 = sofort Lesemodus)", e1)


def e2():
    d = zert(kulanz_tage=30)
    d["inhalt"]["kulanz_tage"] = 365
    try:
        A.zertifikat_pruefen(d, SCHL)
        raise AssertionError("verändertes Zertifikat angenommen")
    except lizenz.LizenzFehler:
        pass
    i = dict(zert()["inhalt"], kulanz_tage=999)
    try:
        A.zertifikat_pruefen(dict(format=A.FORMAT, inhalt=i, signatur=lizenz.signieren(i, PRIVAT)), SCHL)
        raise AssertionError("Kulanz über 90 Tage angenommen")
    except lizenz.LizenzFehler as e:
        assert "kulanz_tage" in str(e)
    try:
        A.zertifikat_inhalt("X", A.schluessel_neu(), "X", "einzelplatz", 1, kulanz_tage=91)
        raise AssertionError("Werkzeug stellt Kulanz über 90 Tage aus")
    except ValueError:
        pass


fall("E2 Kulanz ist Teil der Signatur und höchstens 90 Tage", e2)


def e3():
    bis = HEUTE + datetime.timedelta(days=100)
    t = zert(test=True, umgebung="test", gueltig_bis=bis)
    assert zustand(t, "test").stufe == "gueltig" and zustand(t, "test").test, "Testlizenz: Aufdruck TESTVERSION"
    z = zustand(t, "produktiv")
    assert z.stufe == "lesemodus" and "Testinstallation" in z.grund, z.grund
    p = zert(umgebung="produktiv", gueltig_bis=bis)
    assert zustand(p, "test").stufe == "lesemodus" and zustand(p, "produktiv").stufe == "gueltig"
    assert zustand(zert(gueltig_bis=bis), "test").stufe == "gueltig", "ohne Umgebung: überall"
    assert zustand(t, None).stufe == "gueltig", "ohne bekannte Installation: nicht prüfen"


fall("E3 Testlizenz und Umgebung: Testzertifikat nur an Testinstallationen", e3)


def e4():
    try:
        W.main(["--ordner", str(WZ), "erstellen", "--art", "benutzer", "--inhaber", "X", "--beliebig"])
        raise AssertionError("Lizenz 1 für Benutzer ausgestellt")
    except SystemExit as e:
        assert str(e) == W.NUR_LIZENZ2
    from lizenz_werkzeug_fenster import ARTEN
    assert "benutzer" not in [a for _, a in ARTEN] and "test" not in [a for _, a in ARTEN]
    assert W.main(["--ordner", str(WZ), "zertifikat", "--lizenznehmer", "Test", "--typ", "mehrplatz", "--plaetze",
                   "2", "--benutzer", "2", "--test", "--kulanz-tage", "7", "--umgebung", "test"]) in (0, None)
    i = list(L2.register_lesen(WZ)["zertifikate"].values())[-1]["zertifikat"]["inhalt"]
    assert (i["test"], i["kulanz_tage"], i["umgebung"], i["benutzer"]) == (True, 7, "test", 2), i
    nr = i["lizenz_nr"]
    neu_nr, _ = L2.aendern(WZ, nr, pw=PW_WZ, plaetze=3)
    j = L2.register_lesen(WZ)["zertifikate"][neu_nr]["zertifikat"]["inhalt"]
    assert (j["test"], j["kulanz_tage"], j["umgebung"], j["plaetze"]) == (True, 7, "test", 3), "Ändern behält Felder"


fall("E4 Lizenz 1 nur lesen (E6a): neue Benutzer-/Testlizenzen nur als Zertifikat, neue Felder im Werkzeug", e4)

db = Datenbank(tmp / "daten" / "rohrlaser.db")
for k, rolle in (("KS", B.KALK_STANDARD), ("AD", B.SYSTEMADMIN), ("BB", B.KALK_STANDARD)):
    assert not R.benutzer_setzen(db, k, k, [R.KALKULATION])
    assert not R.zugang_setzen(db, k, passwort=PW)
    assert not D.konto_speichern(db, k, rollen=[rolle], plus=[], minus=[])


class Stelle:
    """Lizenz mit Grenze für gleichzeitige Benutzer (wie LizenzStelle.sitzungen_max)."""
    zustand = None

    def __init__(self, n):
        self.n = n

    def sitzungen_max(self):
        return self.n


an = Anmeldung(db, Stelle(0))


def e5():
    p = D.arbeitsplaetze(db)
    assert [x["platz"] for x in p] == ["PRUEFPLATZ"] and p[0]["version"], p
    Anmeldung(db, None)
    assert len(D.arbeitsplaetze(db)) == 1, "derselbe Platz wird nur aktualisiert"


fall("E5 Arbeitsplatz trägt sich beim Start ein (zg_arbeitsplaetze, Version, zuletzt gesehen)", e5)


def e6():
    assert an.anmelden("KS", PW).ok
    try:
        D.platz_sperren(db, "PRUEFPLATZ", "Test")
        raise AssertionError("ohne Recht Arbeitsplätze verwalten gesperrt")
    except KeinRecht as e:
        assert "Arbeitsplätze verwalten" in str(e)
    an.abmelden()
    assert an.anmelden("AD", PW).ok
    D.platz_sperren(db, "PRUEFPLATZ", "Rechner wird getauscht", "AD")
    assert D.arbeitsplaetze(db)[0]["status"] == "gesperrt"
    an.abmelden()
    e = an.anmelden("KS", PW)
    assert not e.ok and "Arbeitsplatz ist gesperrt (Rechner wird getauscht)" in e.text, e.text
    falsch = an.anmelden("KS", "falsch-falsch")
    assert not falsch.ok and "gesperrt" not in falsch.text, "Sperre erst nach richtigem Passwort (verrät nichts)"
    p = D.protokoll_lesen(db, aktion=P.ANMELDUNG_FEHLER)
    assert any((x.get("ergebnis") == "nicht_zugelassen") for x in p), p[-3:]
    from rohrlaser import zugang_rechte as ZR
    with ZR.systemvorgang():
        assert D.platz_freigeben(db, "pruefplatz")
    assert an.anmelden("KS", PW).ok and D.arbeitsplaetze(db)[0]["status"] == "aktiv"
    an.abmelden()
    from rohrlaser import admin_schutz
    assert D.PLAETZE_GESPERRT in admin_schutz.einstellungen_geschuetzt(db), "Sperre geht mit den Admin-Vorgaben"


fall("E6 gesperrter Arbeitsplatz: keine Anmeldung, nur mit Recht sperren, Freigeben gilt sofort", e6)


def e7():
    alt = D.andere_online
    try:
        D.andere_online = lambda _db: {"BB": "PC-02", "CC": "PC-03"}
        a2 = Anmeldung(db, Stelle(2))
        e = a2.anmelden("KS", PW)
        assert not e.ok and "2 gleichzeitig angemeldete Benutzer" in e.text and "BB, CC" in e.text, e.text
        assert a2.anmelden("BB", PW).ok, "derselbe Benutzer an einem zweiten Platz zählt nicht doppelt"
        a2.abmelden()
        assert Anmeldung(db, Stelle(3)).anmelden("KS", PW).ok
        assert Anmeldung(db, Stelle(0)).anmelden("KS", PW).ok, "0 = ohne Grenze"
        a2.ps.sitzungen.beenden()
    finally:
        D.andere_online = alt
    assert D.sitzung_frei(db, "KS", 1) == "", "ohne gemeinsamen Ordner/Server ist niemand sonst angemeldet"


fall("E7 gleichzeitige Benutzer laut Lizenz (Feld benutzer): voll = Anmeldung mit Grund abgelehnt", e7)


def e8():
    st = lizenz.LizenzStelle(tmp / "lz", db)
    st.zustand = lizenz.Zustand("gueltig", inhalt=dict(benutzer=4))
    assert st.sitzungen_max() == 4
    st.zustand = lizenz.Zustand("lesemodus", inhalt=dict(benutzer=4))
    assert st.sitzungen_max() == 0, "Lesemodus: niemand ändert etwas, keine Grenze nötig"
    st.zustand = lizenz.Zustand("gueltig", inhalt=dict(benutzer=4), hauptadmin=True)
    assert st.sitzungen_max() == 0
    assert st.umgebung() == "produktiv"


fall("E8 LizenzStelle: Grenze aus der Lizenz, Umgebung aus der Installation", e8)


def e9():
    assert an.anmelden("KS", PW).ok
    try:
        D.umgebung_setzen(db, "test", "Testserver")
        raise AssertionError("ohne Systemeinstellungen umgestellt")
    except ZugangVerweigert:
        pass
    an.abmelden()
    assert an.anmelden("AD", PW).ok is True
    an.abmelden()
    from rohrlaser import zugang_pruefstelle as PS
    s = PS.AKTUELL.sitzungen
    s.anlegen("EW-1", "ENTWICKLER", "Entwickler", (B.ENTWICKLER,), frozenset(B.NAMEN), True)
    i = D.umgebung_setzen(db, "test", "Testserver")
    assert (i["umgebung"], i["name"]) == ("test", "Testserver")
    kopf, test, _, _ = an.kopfzeile()
    assert test and "Testserver" in kopf and "Testinstallation" in kopf and "PRUEFPLATZ" in kopf, kopf
    D.umgebung_setzen(db, "produktiv", "Hauptwerk")
    assert not an.kopfzeile()[1]
    s.beenden()


fall("E9 Installation Produktiv/Test (nur mit Systemeinstellungen), Kopfzeile im Anmeldefenster", e9)


def e10():
    from PySide6.QtWidgets import QApplication
    from rohrlaser.zugang_fenster import AnmeldeDialog
    app = QApplication.instance() or QApplication([])
    from rohrlaser import zugang_pruefstelle as PS
    s = PS.AKTUELL.sitzungen
    s.anlegen("EW-1", "ENTWICKLER", "Entwickler", (B.ENTWICKLER,), frozenset(B.NAMEN), True)
    D.umgebung_setzen(db, "test", "Testserver")
    s.beenden()
    st = Stelle(0)
    st.zustand = lizenz.Zustand("kulanz", hinweis="Lizenz abgelaufen am 01.11.2026, Lesemodus ab 16.11.2026",
                                farbe="rot")
    d = AnmeldeDialog(None, Anmeldung(db, st), beim_start=True)
    assert d.test and "#F79009" in d.styleSheet()
    assert "Testserver" in d.kopf.text() and "abgelaufen" in d.lizenz_hinweis.text()
    assert not d.lizenz_hinweis.isHidden()
    d.close()
    s.anlegen("EW-1", "ENTWICKLER", "Entwickler", (B.ENTWICKLER,), frozenset(B.NAMEN), True)
    D.umgebung_setzen(db, "produktiv", "Hauptwerk")
    s.beenden()
    d2 = AnmeldeDialog(None, Anmeldung(db, Stelle(0)))
    assert not d2.test and d2.lizenz_hinweis.isHidden()
    d2.close()
    app.processEvents()


fall("E10 Anmeldefenster: Testinstallation mit orangem Rahmen, Lizenzhinweis sichtbar", e10)


def e11():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from rohrlaser import admin_schutz, teilen
    from rohrlaser import zugang_pruefstelle as PS
    from rohrlaser.admin_schutz_fenster import PlaetzeSeite
    alt = admin_schutz.plaetze
    meld = []
    try:
        admin_schutz.plaetze = lambda _db: [
            dict(kuerzel="KS", name="Kalk", rechner="pruefplatz", version="0.9", stand="", lizenz={}, recht=admin_schutz.MITARBEITER,
                 ich=True),
            dict(kuerzel="BB", name="Büro", rechner="pc-02", version="0.9", stand="", lizenz={}, recht=admin_schutz.MITARBEITER, ich=False)]
        s = PS.AKTUELL.sitzungen
        s.anlegen("EW-1", "ENTWICKLER", "Entwickler", (B.ENTWICKLER,), frozenset(B.NAMEN), True)
        seite = PlaetzeSeite(db, lambda t, fehler=False: meld.append((t, fehler)))
        seite.stumm = True
        assert seite.tabelle.columnCount() == 8 and seite.tabelle.item(1, 7).text() == "frei"
        assert not seite.platz_umschalten(0, "x") and meld[-1][1], "eigener Platz nicht sperrbar"
        assert seite.platz_umschalten(1, "Urlaub")
        assert "PC-02" in D.plaetze_gesperrt(db) and seite.tabelle.item(1, 7).text() == "gesperrt: Urlaub"
        assert seite.platz_umschalten(1) and "PC-02" not in D.plaetze_gesperrt(db)
        seite.inst_name.setText("Werk 2")
        assert seite.installation_setzen(umgebung="test")["umgebung"] == "test"
        assert seite.installation_setzen(umgebung="produktiv")["name"] == "Werk 2"
        s.beenden()
        assert an.anmelden("KS", PW).ok
        assert not seite.platz_umschalten(1, "x") and "Arbeitsplätze verwalten" in meld[-1][0]
        an.abmelden()
        seite.close()
    finally:
        admin_schutz.plaetze = alt
    app.processEvents()
    assert teilen is not None


fall("E11 Seite Arbeitsplätze und Rechte: Spalte Arbeitsplatz, sperren/freigeben, Installation", e11)


def e12():
    from rohrlaser import zugang_rechte as ZR
    assert ZR.rechte_fuer(db, "einstellung_setzen", (D.PLAETZE_GESPERRT,)) == ("arbeitsplaetze.verwalten",)
    assert "arbeitsplaetze.verwalten" in B.rollen_rechte(B.SYSTEMADMIN)
    assert "arbeitsplaetze.verwalten" not in B.rollen_rechte(B.ADMIN), "wie im Rechtekatalog (Paket A)"
    assert "arbeitsplaetze.verwalten" not in B.rollen_rechte(B.KALK_STANDARD)


fall("E12 Recht Arbeitsplätze verwalten: Systemadministrator ja, Administrator und Kalkulator nein", e12)

db.schliessen()
if fehler:
    print("FEHLER:", *fehler, sep="\n  ")
    sys.exit(1)
print("OK: Zugangssystem Paket E Teil 1 (Lizenz und Arbeitsplätze)")
