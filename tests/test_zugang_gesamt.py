"""Zugangssystem Paket F: Gesamttest der acht Pflichttests aus Abschnitt 10 des Auftrags. Fälle G1–G8.

Nicht einzelne Funktionen, sondern der Ablauf vom Programmstart bis zur Arbeit mit einer Kalkulation, mit den echten
Teilen des Programms: Datenbank (PostgreSQL), Lizenz 2.0 (Zertifikat und Aktivierung aus dem Lizenz-Werkzeug mit
eigenem Test-Schlüssel K9), Lizenzstelle mit Lesemodus, Anmeldung, Anmeldefenster, Hauptfenster, Rechte in der
Fachlogik, Entwickler-Ausweis vom USB-Stick, Migration mit Sicherung und Kalkulation eines Abnahme-Angebots.

Drei Arbeitsplätze laufen in einem Prozess nacheinander (je eigene Datenbank und eigener Lizenzordner, wie je PC mit
Abgleich über den gemeinsamen Ordner); die Konten legt der Test an beiden Plätzen an, wie sie der Abgleich bringt.
Der Entwickler am zentralen Server (eigener PostgreSQL-Server, Login rl_entwickler) läuft in
tests/test_zugang_server.py (S1–S10), weil er einen eigenen Serverprozess braucht.
Aufruf: python tests/test_zugang_gesamt.py (mit PostgreSQL)
"""
import datetime
import json
import os
import socket
import sys
import tempfile
import types
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))
sys.path.insert(0, str(WURZEL / "tests"))
sys.path.insert(0, str(WURZEL / "werkzeuge"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-1"
PW_WZ = b"test-passwort-zugang-gesamt"
os.environ["ROHRLASER_LIZENZ_PASSWORT"] = PW_WZ.decode()
tmp = Path(tempfile.mkdtemp(prefix="zugang_gesamt_"))
os.environ["APPDATA"] = str(tmp / "profil")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

import db_roh  # noqa: E402
import lizenz2_werkzeug as L2  # noqa: E402
import lizenz_werkzeug as W  # noqa: E402
from abnahme_angebote import ANGEBOTE, programm_positionen  # noqa: E402

from rohrlaser import aktivierung as AK  # noqa: E402
from rohrlaser import db_verbindung, lizenz, module, rechnen, rollen as R, server_betrieb  # noqa: E402
from rohrlaser import zugang_ausweis as AW  # noqa: E402
from rohrlaser import zugang_berechtigung as B  # noqa: E402
from rohrlaser import zugang_daten as D  # noqa: E402
from rohrlaser import zugang_fenster as ZF  # noqa: E402
from rohrlaser import zugang_pruefstelle as PS  # noqa: E402
from rohrlaser import zugang_rechte as ZR  # noqa: E402
from rohrlaser import zugang_uebersicht as U  # noqa: E402
from rohrlaser import zugang_uebersicht_fenster as UF  # noqa: E402
from rohrlaser.datenbank import SCHEMA_VERSION, Datenbank, KeinRecht, Lesemodus, datei_pruefen  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.zugang_anmeldung import LETZTER, Anmeldung  # noqa: E402

app = QApplication.instance() or QApplication([])
fehler = []
PW_MM, PW_AD, PIN_WS, EPW = "Max-Passwort-2026", "Admin-Passwort-2026", "482915", "Entwickler-Passwort-2026!"
HEUTE = datetime.date.today()
BIS = HEUTE + datetime.timedelta(days=365)
WZ = tmp / "werkzeug"
SID = "K9"
SCHL = {SID: W.schluessel_erzeugen(WZ, SID, PW_WZ, ausgabe=False)}
PRIVAT = W.privat_laden(WZ, SID, PW_WZ)
ROH = {p: dict(guid=f"guid-{p}", platte=f"platte-{p}", board=f"board|{p}") for p in ("PC-1", "PC-2", "PC-3", "PC-4")}
_merkmale = AK.merkmale
AK.merkmale = lambda roh=None: _merkmale(roh if roh is not None else ROH[server_betrieb.platz()])


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


def verweigert(f, *a, **k):
    """Text der Ablehnung (KeinRecht/Lesemodus) oder '' wenn die Änderung durchging."""
    try:
        f(*a, **k)
    except (KeinRecht, Lesemodus) as e:
        return str(e) or "Lesemodus"
    return ""


class Uhr:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


uhr = Uhr()
STICK, LEER = tmp / "stick", tmp / "kein_stick"
STICK.mkdir()
LEER.mkdir()


class Platz:
    """Ein Arbeitsplatz: Datenordner mit Datenbank und Lizenzordner, Lizenzstelle, Anmeldung (wie beim Start)."""

    def __init__(self, name):
        self.name = name
        niemand()
        self.po = tmp / name / "Daten"
        os.environ["ROHRLASER_ARBEITSPLATZ"] = name
        self.db = Datenbank(self.po / "rohrlaser.db")
        self.st = lizenz.LizenzStelle(lizenz.ordner(self.po), self.db, schluessel=SCHL, rechner=f"RL-{name}",
                                      durchsetzung=True)
        self.an = None

    def hier(self):
        os.environ["ROHRLASER_ARBEITSPLATZ"] = self.name
        return self

    def start(self, stick=False, heute=None):
        """Programmstart: Lizenz prüfen, Anmeldung anlegen (Arbeitsplatz meldet sich)."""
        self.hier()
        self.st.entwickler_ok = False
        self.st.pruefen(heute)
        self.an = Anmeldung(self.db, self.st, uhr=uhr, stick_wurzeln=[STICK if stick else LEER])
        self.an.ps.sitzungen.uhr = uhr
        return self.an

    def aktivieren(self, schluessel):
        anf = AK.anfrage_erstellen(self.st.ordner, schluessel, self.name, roh=ROH[self.name])
        antwort, _, _ = L2.aktivieren(WZ, anf, heute=HEUTE, pw=PW_WZ)
        AK.antwort_laden(self.st.ordner, antwort, SCHL, ist_merkmale=_merkmale(ROH[self.name]), heute=HEUTE)
        return antwort["inhalt"]["aktivierung_id"]


def konten_anlegen(db):
    """Konten wie vom Admin angelegt (am zweiten Platz kämen sie über den Abgleich)."""
    for k, name, rolle, geheim in (("MM", "Max Muster", B.KALK_STANDARD, dict(passwort=PW_MM)),
                                   ("WS", "Werner Säge", B.MITARBEITER, dict(pin=PIN_WS)),
                                   ("AD", "Anna Admin", B.SYSTEMADMIN, dict(passwort=PW_AD))):
        assert not R.benutzer_setzen(db, k, name, [R.KALKULATION])
        assert not R.zugang_setzen(db, k, **geheim)
        plus = ["auftrag.sehen", "produktion.sehen", "produktion.bearbeiten"] if k == "WS" else []
        assert not D.konto_speichern(db, k, rollen=[rolle], plus=plus, minus=[])


def niemand():
    """Niemand angemeldet (vor dem Anlegen einer weiteren Datenbank im selben Prozess)."""
    if PS.AKTUELL is not None and PS.AKTUELL.sitzung is not None:
        PS.AKTUELL.abmelden()


def kalkulation(db, aid):
    kopf, positionen = db.angebot(aid), db.positionen(aid)
    return rechnen.kalkulation(kopf, positionen, kopf["ergebnis"], db.kontext(), db.tabellen(), db.einstellungen())


def angebot_rechnen(db, nummer, vorlage=ANGEBOTE[0]):
    """Arbeit mit einer Kalkulation: Angebot anlegen, Positionen, Optimierung, Ergebnis speichern, Preis rechnen."""
    aid = db.angebot_neu(dict({n: vorlage[n] for n in ("kunde", "maschine", "stange")}, nummer=nummer))
    for p in programm_positionen(vorlage):
        db.position_neu(aid, p)
    erg = rechnen.optimieren(db.angebot(aid), db.positionen(aid), db.kontext())
    assert not erg["neue_profile"], erg["neue_profile"]
    db.ergebnis_speichern(aid, erg)
    zeilen, summen = kalkulation(db, aid)
    assert zeilen and summen["verkauf"] > 0 and summen["material"] > 0, summen
    return aid, summen


# ------------------------------------------------------------------ Lizenz und Arbeitsplätze einrichten
SCHL_KUNDE, ZERT = L2.zertifikat_ausstellen(WZ, "Testfirma Rohrbau (erfunden)", "mehrplatz", 2, reserve=0, benutzer=2,
                                            module=["blech", "auftrag"], bis=BIS, umgebung="produktiv", heute=HEUTE,
                                            pw=PW_WZ)
pc1, pc2 = Platz("PC-1"), Platz("PC-2")
AKT = {"PC-1": pc1.aktivieren(SCHL_KUNDE), "PC-2": pc2.hier().aktivieren(SCHL_KUNDE)}
for p in (pc1, pc2):
    p.hier()
    konten_anlegen(p.db)
AUSWEIS = AW.erstellen("Patrick", EPW, PRIVAT, SID, "EW-2026-0001", HEUTE + datetime.timedelta(days=700),
                       heute=HEUTE, kdf=dict(n=2 ** 14))
lizenz._schreiben(STICK / AW.DATEI, json.dumps(AUSWEIS))
ERGEBNIS = {}


def g1():
    an = pc1.start()
    assert pc1.st.zustand.stufe == "gueltig" and not pc1.db.nur_lesen, pc1.st.zustand
    assert an.pflicht(), "Anmeldepflicht: es gibt Konten mit Passwort/PIN"
    f = Hauptfenster(pc1.db, pc1.po, stumm=True)
    try:
        f._anmeldung, f.lizenz = an, pc1.st
        d = ZF.AnmeldeDialog(None, an, beim_start=True)
        kuerzel = [d.auswahl.itemData(i) for i in range(d.auswahl.count())]
        assert sorted(kuerzel) == ["AD", "MM", "WS"], f"Dropdown mit allen Benutzern: {kuerzel}"
        d.auswahl.setCurrentIndex(d.auswahl.findData("MM"))
        d.geheim.setText("falsch-falsch")
        d.pruefen()
        assert d.result() != QDialog.Accepted and d.fehler.text() == PS.FALSCH and not an.angemeldet()
        d.geheim.setText(PW_MM)
        d.pruefen()
        assert d.result() == QDialog.Accepted and an.sitzung.kuerzel == "MM"
        f.rechte_anwenden()
        assert "Max Muster" in f.benutzer_info.text(), f.benutzer_info.text()
        aid, summen = angebot_rechnen(pc1.db, "GES-01")
        ERGEBNIS["aid"], ERGEBNIS["summen"] = aid, summen
        assert pc1.db.angebot(aid)["ergebnis"]["stangen"], "Ergebnis gespeichert"
    finally:
        f.close()
    assert not an.angemeldet(), "Programm zu: Sitzung beendet"
    an2 = pc1.start()
    d2 = ZF.AnmeldeDialog(None, an2, beim_start=True)
    assert d2.auswahl.currentData() == "MM" and d2.geheim.text() == "", "Neustart: MM vorgewählt, kein Passwort"


fall("G1 Programmstart: Loginfenster mit Dropdown, falsches Passwort abgewiesen, richtiges angemeldet, Kalkulation "
     "gerechnet, beim Neustart letzter Benutzer vorgewählt", g1)


def g2():
    an = pc1.start()
    f = Hauptfenster(pc1.db, pc1.po, stumm=True)
    try:
        f._anmeldung, f.lizenz = an, pc1.st
        assert f.benutzer_anmelden("MM", PW_MM)
        token_mm = an.sitzung.token
        assert PS.darf("angebot.bearbeiten") and not PS.darf("produktion.bearbeiten")
        pc1.db.angebot_aendern(ERGEBNIS["aid"], "kunde", "Metallbau Krüger (geändert von MM)")
        assert f.benutzer_wechseln(frage=False) and not an.angemeldet()
        try:
            an.ps.sitzungen.pruefen(token_mm)
            raise AssertionError("Token von MM gilt nach dem Wechsel noch")
        except PermissionError:
            pass
        assert f.benutzer_anmelden("WS", PIN_WS) and R.angemeldet(pc1.db) == "WS"
        assert "Werner Säge" in f.benutzer_info.text()
        assert PS.darf("produktion.bearbeiten") and not PS.darf("angebot.bearbeiten"), "Rechte gewechselt"
        assert "Angebote bearbeiten" in verweigert(pc1.db.angebot_aendern, ERGEBNIS["aid"], "kunde", "X")
        assert pc1.db.angebot(ERGEBNIS["aid"])["kunde"] == "Metallbau Krüger (geändert von MM)", "Daten von MM da"
    finally:
        f.close()
    an2 = pc1.start()
    d2 = ZF.AnmeldeDialog(None, an2, beim_start=True)
    assert an2.letzter() == "WS" and d2.auswahl.currentData() == "WS"


fall("G2 Benutzerwechsel: A an- und abmelden, B anmelden, Rechte und Anzeige wechseln, altes Token ungültig, beim "
     "nächsten Start B vorgewählt", g2)


def g3():
    a1 = pc1.start()
    assert a1.anmelden("AD", PW_AD).ok
    a1.abmelden()
    a2 = pc2.start()
    assert a2.anmelden("MM", PW_MM).ok
    a2.abmelden()
    n1, n2 = pc1.start(), pc2.start()                        # beide Programme neu starten
    assert n1.letzter() == "AD" and n2.letzter() == "MM", (n1.letzter(), n2.letzter())
    assert pc1.db.einstellung(LETZTER) == "AD" and pc2.db.einstellung(LETZTER) == "MM"
    assert LETZTER not in __import__("rohrlaser.teilen", fromlist=["x"]).EINSTELLUNGEN_GETEILT, "nicht im Abgleich"
    s1, s2 = (types.SimpleNamespace(platz=p, kuerzel="AD") for p in ("PC-1", "PC-2"))
    assert server_betrieb.bereich(LETZTER) == "platz" and \
        server_betrieb.gespeicherter_name(s1, LETZTER) != server_betrieb.gespeicherter_name(s2, LETZTER), \
        "am zentralen Server: eine Zeile je Arbeitsplatz"
    assert [p["platz"] for p in D.arbeitsplaetze(pc1.db)] == ["PC-1"]
    assert [p["platz"] for p in D.arbeitsplaetze(pc2.db)] == ["PC-2"]


fall("G3 zwei Arbeitsplätze: A an PC-1, B an PC-2, nach Neustart behält jeder seine letzte Auswahl (auch am Server)", g3)


def g4():
    alt = D.andere_online
    try:
        pc3 = Platz("PC-3")                                   # ohne jede Lizenz: Lesemodus
        a3 = pc3.start(stick=True)
        assert pc3.st.zustand.stufe == "lesemodus" and pc3.db.nur_lesen
        e = a3.entwickler_anmelden(EPW, heute=HEUTE)
        assert e.ok, e.text
        assert not pc3.db.nur_lesen and pc3.st.zustand.entwickler, "keine Platzlizenz blockiert den Entwickler"
        assert "Entwickler-Sitzung" in pc3.st.zustand.hinweis
        assert module.erlaubt("funktion_auslastung") and module.erlaubt("funktion_zukauf")
        aid, _ = angebot_rechnen(pc3.db, "GES-EW")
        a3.abmelden()
        assert pc3.db.nur_lesen and pc3.st.zustand.stufe == "lesemodus", "nach dem Abmelden gilt die Lizenz wieder"
        assert verweigert(pc3.db.angebot_aendern, aid, "kunde", "X")
        for p in (pc1, pc2):
            an = p.start(stick=True)
            D.andere_online = lambda _db: {"BB": "PC-8", "CC": "PC-9"}     # Lizenz: 2 gleichzeitige Benutzer
            e = an.anmelden("MM", PW_MM)
            assert not e.ok and "gleichzeitig" in e.text, e.text
            e = an.entwickler_anmelden(EPW, heute=HEUTE)
            assert e.ok, f"{p.name}: {e.text}"
            D.andere_online = alt
            ps = an.ps
            assert all(ps.darf(r) for r in B.NAMEN) and ps.darf("entwickler.dashboard") and U.darf(ps) == ""
            assert R.angemeldet(p.db) == "" and an.sitzung.entwickler and an.sitzung.installation == ps.installation
            assert not R.benutzer_setzen(p.db, "NE", "Neu Eingestellt", [R.KALKULATION])
            assert not R.zugang_setzen(p.db, "NE", passwort="Neu-Passwort-2026")
            assert not D.konto_speichern(p.db, "NE", rollen=[B.ADMIN], plus=[], minus=[])
            D.platz_sperren(p.db, "PC-7", "Test", "ENTWICKLER")
            assert D.platz_freigeben(p.db, "PC-7")
            D.umgebung_setzen(p.db, "produktiv", name=f"Firma {p.name}")
            assert not D.konto_speichern(p.db, "NE", status="gesperrt")
            an.abmelden()
        # im Programm eingebauter Ausweis (Patrick 29.11.): neue Installation ohne Stick, nur Passwort ab 16 Zeichen
        from rohrlaser import entwickler_eingebaut as EE
        lang = "Entwickler-Passwort-ohne-Stick-2026"
        alt_e = EE.AUSWEIS
        try:
            EE.AUSWEIS = AW.erstellen("Patrick", lang, PRIVAT, SID, "EW-2026-0009", HEUTE + datetime.timedelta(days=700),
                                      heute=HEUTE, kdf=dict(n=AW.EINGEBAUT_KDF_N))
            neu_pc = Platz("PC-NEU")
            an = neu_pc.start()                                   # kein Stick, nichts hinterlegt, keine Lizenz
            daten, von_stick, _c, wo = an.ausweis_finden()
            assert daten is not None and not von_stick and wo == AW.EINGEBAUT
            assert not an.entwickler_anmelden("falsch-falsch-falsch-falsch", heute=HEUTE).ok
            e = an.entwickler_anmelden(lang, heute=HEUTE)
            assert e.ok and an.sitzung.entwickler and not neu_pc.db.nur_lesen, e.text
            assert "Hinterlegen geht nur" in an.ausweis_hinterlegen(), "Hinterlegen bleibt dem Stick vorbehalten"
            an.abmelden()
            EE.AUSWEIS = AW.erstellen("Patrick", EPW, PRIVAT, SID, "EW-2026-0010", HEUTE + datetime.timedelta(days=700),
                                      heute=HEUTE, kdf=dict(n=2 ** 14))
            assert neu_pc.start().ausweis_finden()[0] is None, "schneller Tresor wird nicht eingebaut angenommen"
            neu_pc.db.schliessen()
        finally:
            EE.AUSWEIS = alt_e
        i1, i2 = D.installation(pc1.db)["kennung"], D.installation(pc2.db)["kennung"]
        assert i1 != i2, "zwei verschiedene Installationen"
        prot = D.protokoll_lesen(pc2.db)
        assert any(x["aktion"] == "entwickler_zugriff" for x in prot), "Entwicklerzugriff protokolliert"
    finally:
        D.andere_online = alt
        os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-1"


fall("G4 Entwickler: ohne Lizenz, an PC-1, PC-2 und zwei Installationen voller Zugriff, alle Admin-Funktionen, "
     "volle Benutzergrenze blockiert ihn nicht; eingebauter Ausweis an neuer Installation nur mit Passwort", g4)


def g5():
    an = pc1.start()
    f = Hauptfenster(pc1.db, pc1.po, stumm=True)
    try:
        f._anmeldung, f.lizenz = an, pc1.st
        assert f.benutzer_anmelden("MM", PW_MM)
        f.rechte_anwenden()
        assert not f.entwickler_aktion.isEnabled() and UF.oeffnen(f) is None, "Oberfläche: Entwickler-Menü aus"
        assert not R.darf(pc1.db, R.B_BENUTZER) if hasattr(R, "B_BENUTZER") else True
        aid = ERGEBNIS["aid"]
        assert "Angebote löschen" in verweigert(pc1.db.angebot_loeschen, aid)
        assert "Maschinenparameter" in verweigert(pc1.db.neu, "maschinen", {})
        assert "Benutzer verwalten" in verweigert(D.konto_speichern, pc1.db, "MM", rollen=[B.SYSTEMADMIN])
        assert "Arbeitsplätze verwalten" in verweigert(D.platz_sperren, pc1.db, "PC-2", "x")
        g = verweigert(pc1.db.einstellung_setzen, "rollen_rechte", {})
        assert g, "Rechtetabelle ohne Recht geändert"
        try:
            D.umgebung_setzen(pc1.db, "test")
            raise AssertionError("Installation ohne Recht umgestellt")
        except PS.ZugangVerweigert:
            pass
        assert f.benutzer_wechseln(frage=False) and f.benutzer_anmelden("AD", PW_AD)
        assert not D.konto_speichern(pc1.db, "MM", plus=["angebot.loeschen"])
        assert not D.konto_speichern(pc1.db, "MM", minus=["angebot.bearbeiten"])
        assert f.benutzer_wechseln(frage=False) and f.benutzer_anmelden("MM", PW_MM)
        b = pc1.db.angebot_neu(dict(kunde="Löschtest (erfunden)", nummer="GES-LOE"))
        assert "Angebote bearbeiten" in verweigert(pc1.db.angebot_aendern, b, "kunde", "X"), "minus gilt"
        pc1.db.angebot_loeschen(b)                             # plus gilt sofort
        assert f.benutzer_wechseln(frage=False) and f.benutzer_anmelden("AD", PW_AD)
        assert not D.konto_speichern(pc1.db, "MM", plus=[], minus=[])
        an.auffrischen()
    finally:
        f.close()


fall("G5 Berechtigungen: Kalkulator ohne Admin-Rechte über Oberfläche und Fachlogik abgewiesen, Rollen-/"
     "Rechteänderung des Admins gilt bei der nächsten Anmeldung", g5)


def g6():
    st = pc1.st
    an = pc1.start()
    z = st.zustand
    assert z.stufe == "gueltig" and z.inhalt["plaetze"] == 2 and st.sitzungen_max() == 2
    # nicht freigeschaltetes Modul (Einkauf) gegenüber freigeschaltetem (Blech)
    assert an.anmelden("MM", PW_MM).ok
    assert PS.darf("blech.verwenden") and "Modul Einkauf" in an.ps.grund("zukauf.verwenden")
    assert module.erlaubt("funktion_blech") and not module.erlaubt("funktion_zukauf")
    an.abmelden()
    # überschrittene Arbeitsplatzanzahl: dritter Rechner bekommt keine Aktivierung
    pc4 = Platz("PC-4")
    try:
        pc4.aktivieren(SCHL_KUNDE)
        raise AssertionError("dritter Platz bei 2 Plätzen aktiviert")
    except SystemExit as e:
        assert "belegt" in str(e), e
    pc4.start()
    assert pc4.st.zustand.stufe == "lesemodus" and pc4.db.nur_lesen, "fehlende Lizenz: Lesemodus"
    assert "keine Lizenz" in pc4.st.zustand.grund or "Lizenz" in pc4.st.zustand.grund
    # zeitweise ohne Netz: Prüfung läuft rein lokal
    alt_conn, alt_cc = socket.socket.connect, socket.create_connection

    def kein_netz(*_a, **_k):
        raise OSError("kein Netz (Test)")
    socket.socket.connect, socket.create_connection = kein_netz, kein_netz
    try:
        pc1.hier()
        assert st.pruefen().stufe == "gueltig", "ohne Internet bleibt die Lizenz gültig"
    finally:
        socket.socket.connect, socket.create_connection = alt_conn, alt_cc
    # deaktivierter Platz (Sperrliste mit Aktivierungs-ID) und gesperrte Lizenz
    sperr = lizenz.sperrliste_signieren(1, [AKT["PC-1"]], PRIVAT, SID)
    lizenz._schreiben(st.ordner / lizenz.SPERRLISTE, json.dumps(sperr))
    z = st.pruefen()
    assert z.stufe == "lesemodus" and "deaktiviert" in z.grund, z.grund
    nr = json.loads(ZERT.read_text("utf-8"))["inhalt"]["lizenz_nr"]
    lizenz._schreiben(st.ordner / lizenz.SPERRLISTE, json.dumps(lizenz.sperrliste_signieren(2, [nr], PRIVAT, SID)))
    z = st.pruefen()
    assert z.stufe == "lesemodus" and "gesperrt" in z.grund, z.grund
    (st.ordner / lizenz.SPERRLISTE).unlink()
    z = st.pruefen()
    assert z.stufe == "gueltig", z.grund
    # Serverwechsel: dieselbe Aktivierung (am Gerät) mit einer anderen Datenbank; Umgebung der neuen Installation
    niemand()
    neu = Datenbank(tmp / "PC-1" / "Neuer-Server" / "rohrlaser.db")
    try:
        st2 = lizenz.LizenzStelle(st.ordner, neu, schluessel=SCHL, rechner="RL-PC-1", durchsetzung=True)
        assert st2.pruefen().stufe == "gueltig" and not neu.nur_lesen, "Lizenz hängt am Gerät, nicht am Server"
        with ZR.systemvorgang():
            D.installation(neu, "test")
        z = st2.pruefen()
        assert z.stufe == "lesemodus" and "produktiven Installation" in z.grund, z.grund
    finally:
        neu.schliessen()
    pc1.hier()
    # abgelaufen (nach 14 Tagen Kulanz): Lesemodus, Ansehen und Rechnen geht, Ändern nicht
    z = st.pruefen(BIS + datetime.timedelta(days=10))
    assert z.stufe == "kulanz" and not pc1.db.nur_lesen
    z = st.pruefen(BIS + datetime.timedelta(days=16))
    assert z.stufe == "lesemodus" and "abgelaufen" in z.grund and pc1.db.nur_lesen
    an = Anmeldung(pc1.db, st, uhr=uhr, stick_wurzeln=[LEER])
    assert an.anmelden("MM", PW_MM).ok
    assert verweigert(pc1.db.angebot_aendern, ERGEBNIS["aid"], "kunde", "X"), "Lesemodus: nichts ändern"
    assert kalkulation(pc1.db, ERGEBNIS["aid"])[1]["verkauf"] > 0, "Lesemodus: Kalkulation ansehen geht"
    an.abmelden()
    z = st.pruefen()
    assert z.stufe == "lesemodus" and "Systemzeit" in z.grund, "Uhr zurückgedreht: erkannt, kein Weiterarbeiten"
    (st.ordner / lizenz.ZEIT).unlink()                         # nur im Test: gesehenes Datum zurücksetzen
    pc1.db.lesemodus("")
    with ZR.systemvorgang():
        pc1.db.einstellung_setzen(lizenz.EINSTELLUNG_ZULETZT, HEUTE.isoformat())
    assert st.pruefen().stufe == "gueltig" and not pc1.db.nur_lesen
    pc1.start()


fall("G6 Lizenz: gültig, Modul fehlt, dritter Platz abgelehnt, fehlend, ohne Netz, Kulanz/abgelaufen, Platz "
     "deaktiviert, Lizenz gesperrt, Serverwechsel mit Umgebungsprüfung", g6)


def g7():
    an = pc1.start(stick=True)
    # falsches Passwort, wiederholte Fehlversuche, Sperre übersteht Neustart
    assert an.anmelden("MM", "falsch-falsch").text == an.anmelden("NIEMAND", "falsch-falsch").text == PS.FALSCH
    for _ in range(D.FEHL_FREI - 1):
        an.anmelden("MM", "falsch-falsch")
    assert "warten" in an.anmelden("MM", PW_MM).text
    assert "warten" in pc1.start().anmelden("MM", PW_MM).text, "Sperre nach Neustart"
    uhr.t += 7200
    pc1.db.lesemodus("Test: Lizenz abgelaufen")             # auch im Lesemodus zählen Fehlversuche (Datei im
    a = Anmeldung(pc1.db, pc1.st, uhr=uhr, stick_wurzeln=[LEER])   # Datenordner, die Datenbank nimmt nichts an)
    for _ in range(D.FEHL_FREI):
        a.anmelden("AD", "falsch-falsch")
    assert "warten" in a.anmelden("AD", PW_AD).text
    assert "warten" in Anmeldung(pc1.db, pc1.st, uhr=uhr).anmelden("AD", PW_AD).text, "Lesemodus: nach Neustart"
    uhr.t += 7200
    assert a.anmelden("AD", PW_AD).ok
    a.abmelden()
    pc1.db.lesemodus("")
    an = pc1.start(stick=True)
    # manipulierte lokale Dateien: Aktivierung, Ausweis auf dem Stick, Rechte über Einstellungen
    akt = pc1.st.ordner / AK.DATEI_AKTIVIERUNG
    echt = akt.read_text("utf-8")
    roh = json.loads(echt)
    (roh.get("zertifikat") or roh).get("inhalt", {})["plaetze"] = 50
    akt.write_text(json.dumps(roh), "utf-8")
    z = pc1.st.pruefen()
    assert z.stufe == "lesemodus", "veränderte Aktivierung gilt nicht"
    akt.write_text(echt, "utf-8")
    assert pc1.st.pruefen().stufe == "gueltig"
    falsch = json.loads(json.dumps(AUSWEIS))
    falsch["inhalt"]["gueltig_bis"] = (HEUTE + datetime.timedelta(days=5000)).isoformat()
    lizenz._schreiben(STICK / AW.DATEI, json.dumps(falsch))
    e = an.entwickler_anmelden(EPW, heute=HEUTE)
    assert not e.ok and "Signatur" in e.text, e.text
    lizenz._schreiben(STICK / AW.DATEI, json.dumps(AUSWEIS))
    assert an.anmelden("MM", PW_MM).ok
    liste = R.benutzer(pc1.db)
    liste["MM"]["zg"]["rollen"] = [B.SYSTEMADMIN]
    assert verweigert(pc1.db.einstellung_setzen, "benutzer_rollen", liste), "sich selbst zum Admin machen"
    assert D.konten(pc1.db)["MM"]["rollen"] == [B.KALK_STANDARD] and not PS.darf("entwickler.dashboard")
    # abgelaufene Sitzung
    uhr.t += an.sitzung.minuten * 60 + 1
    assert an.ablauf_pruefen() and an.gesperrt() and not PS.darf("angebot.sehen")
    assert "gesperrt" in verweigert(pc1.db.angebot_aendern, ERGEBNIS["aid"], "kunde", "X")
    assert an.entsperren(PW_MM) == ""
    # Wiederverwendung ungültiger Sitzungstoken
    token = an.sitzung.token
    an.abmelden()
    for t in (token, "erfunden-" + token[9:]):
        try:
            an.ps.sitzungen.pruefen(t)
            raise AssertionError("ungültiges Token angenommen")
        except PermissionError:
            pass
    # fremde Unternehmensdaten: Konten und Ausweis gelten nur an ihrer Installation
    fremd = Platz("PC-FREMD")
    try:
        af = fremd.start(stick=True)
        assert af.auswahl() == [] and not af.anmelden("MM", PW_MM).ok, "Konto von Firma A gilt bei Firma B nicht"
        nur_a = AW.erstellen("Patrick", EPW, PRIVAT, SID, "EW-2026-0002", HEUTE + datetime.timedelta(days=300),
                             installationen=[D.installation(pc1.db)["kennung"]], heute=HEUTE, kdf=dict(n=2 ** 14))
        lizenz._schreiben(STICK / AW.DATEI, json.dumps(nur_a))
        e = af.entwickler_anmelden(EPW, heute=HEUTE)
        assert not e.ok and "Installation" in e.text, e.text
        assert pc1.start(stick=True).entwickler_anmelden(EPW, heute=HEUTE).ok, "an Installation A gilt er"
        pc1.an.abmelden()
    finally:
        lizenz._schreiben(STICK / AW.DATEI, json.dumps(AUSWEIS))
        fremd.db.schliessen()
        pc1.hier()
    texte = []
    for t in D.TABELLEN:
        texte += [" ".join(str(x) for x in z) for z in pc1.db.con.execute(f"SELECT * FROM {t}")]
    alles = "\n".join(texte) + (pc1.po / "Sicherheit" / "sicherheit.jsonl").read_text("utf-8")
    for geheim in (PW_MM, PW_AD, PIN_WS, EPW, token):
        assert geheim not in alles, "Geheimnis in Tabellen oder Protokoll"


fall("G7 Sicherheit: Fehlversuche mit Sperre, manipulierte Aktivierung/Ausweis/Rechte, abgelaufene Sitzung, "
     "alte Tokens, fremde Installation", g7)


def g8():
    po = tmp / "Altbestand"
    niemand()
    db = Datenbank(po / "rohrlaser.db")
    aid, summen = angebot_rechnen(db, "ALT-01", ANGEBOTE[1])
    assert not R.benutzer_setzen(db, "KO", "Karl Ott", [R.KALKULATION])
    assert not R.zugang_setzen(db, "KO", passwort=PW_MM)
    assert not R.benutzer_setzen(db, "LE", "Lea Ehlers", [R.WERKSTATT])
    assert not R.zugang_setzen(db, "LE", pin=PIN_WS)
    lz = lizenz.ordner(po)
    inhalt = dict(lizenz_id="L-ALT-1", inhaber="Altkunde (erfunden)", art="benutzer", rechner=[],
                  gueltig_bis=BIS.isoformat(), ausgestellt=HEUTE.isoformat(), schluessel_id=SID)
    lizenz._schreiben(lz / lizenz.AKTIV, json.dumps(dict(format=lizenz.FORMAT, inhalt=inhalt,
                                                          signatur=lizenz.signieren(inhalt, PRIVAT))))
    lizenz_vorher = (lz / lizenz.AKTIV).read_bytes()
    angebote_vorher = [(a["id"], a["nummer"]) for a in db.angebote()]
    pos_vorher = json.dumps(db.positionen(aid), sort_keys=True, default=str)
    db.schliessen()
    con = db_roh.verbinden(po / "rohrlaser.db")                # Stand vor dem neuen Zugangssystem (Schema 108)
    for t in D.TABELLEN:
        con.execute(f"DROP TABLE {t}")
    db_verbindung.schema_version_setzen(con, D.SCHEMA - 1)
    con.commit()
    con.close()
    db = Datenbank(po / "rohrlaser.db")                        # Update: Migration mit Sicherung
    try:
        assert db_verbindung.schema_version(db.con) == SCHEMA_VERSION
        m = D.migrationen(db)
        assert len(m) == 1 and m[0]["von"] == D.SCHEMA - 1, m
        sich = Path(m[0]["sicherung"])
        assert sich.exists() and datei_pruefen(sich)["schema"] == D.SCHEMA - 1, "geprüfte Sicherung vorher"
        k = D.konten(db)
        assert k["KO"]["rollen"] == [B.KALK_PRO] and k["LE"]["rollen"] == [B.MITARBEITER], k
        assert (lz / lizenz.AKTIV).read_bytes() == lizenz_vorher, "Lizenzdatei unverändert"
        z, _ = lizenz.zustand_im_ordner(lz, HEUTE, "RL-ALT", SCHL, durchsetzung=True, merken=False)
        assert z.stufe == "gueltig" and z.inhalt["lizenz_id"] == "L-ALT-1"
        an = Anmeldung(db, None, uhr=uhr, stick_wurzeln=[LEER])
        assert an.anmelden("KO", PW_MM).ok and an.anmelden("LE", PIN_WS).ok, "alte Passwörter/PINs gelten"
        an.abmelden()
        assert [(a["id"], a["nummer"]) for a in db.angebote()] == angebote_vorher
        assert json.dumps(db.positionen(aid), sort_keys=True, default=str) == pos_vorher, "Positionen gleich"
        _, summen_nach = kalkulation(db, aid)
        for n in ("verkauf", "herstell", "material", "laser"):
            assert abs(summen_nach[n] - summen[n]) < 1e-9, (n, summen[n], summen_nach[n])
    finally:
        db.schliessen()
    db = Datenbank(po / "rohrlaser.db")
    try:
        assert len(D.migrationen(db)) == 1, "zweiter Start: keine zweite Migration"
    finally:
        db.schliessen()


fall("G8 Migration: Sicherung vorher, Umstellung, Benutzer und Lizenz geprüft, Angebot geöffnet und identisch "
     "nachgerechnet", g8)

module.setzen(None)
for p in (pc1, pc2):
    p.db.schliessen()
if fehler:
    print("FEHLER:\n  " + "\n  ".join(fehler))
    sys.exit(1)
print("OK: Zugangssystem Gesamttest (Abschnitt 10, Tests 1–8)")
