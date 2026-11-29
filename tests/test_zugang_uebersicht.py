"""Zugangssystem Paket F: Entwickler-Übersicht (zugang_uebersicht.py, zugang_uebersicht_fenster.py). Fälle U1–U6.

Abschnitt 2.4 des Auftrags: Programmversion, Server/Verbindung, Sitzungen, Arbeitsplätze, Lizenzen (aktiv,
abgelaufen, gesperrt) mit Modulen, Datenbank, Protokolle, Anmelde- und Lizenzhistorie, Rollen und Rechte; verwalten
über die vorhandenen Seiten. Nur mit Entwickler-Ausweis, keine Geheimnisse in der Anzeige.
Aufruf: python tests/test_zugang_uebersicht.py (mit PostgreSQL)
"""
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ROHRLASER_ARBEITSPLATZ"] = "PRUEFPLATZ"
tmp = Path(tempfile.mkdtemp(prefix="zugang_ue_"))
os.environ["APPDATA"] = str(tmp / "profil")

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import lizenz, rollen as R  # noqa: E402
from rohrlaser import zugang_authentifizierung as A  # noqa: E402
from rohrlaser import zugang_ausweis as AW  # noqa: E402
from rohrlaser import zugang_daten as D  # noqa: E402
from rohrlaser import zugang_uebersicht as U  # noqa: E402
from rohrlaser import zugang_uebersicht_fenster as UF  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.zugang_anmeldung import Anmeldung  # noqa: E402

app = QApplication.instance() or QApplication([])
fehler = []
PW, PIN, EPW = "Max-Passwort-2026", "482915", "Entwickler-Passwort-2026!"
HEUTE = datetime.date.today()
privat = Ed25519PrivateKey.generate()
SCH = {"K9": lizenz.oeffentlich_text(privat)}


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


class Stelle:
    """Lizenzstelle für den Test: eigener Lizenzordner, Test-Schlüssel K9."""
    def __init__(self, ordner):
        self.ordner = Path(ordner)
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.schluessel = SCH
        self.hauptadmin_ok = self.admin_ok = False
        self.hauptadmin_seed = None
        self.zustand = None

    def _spaetestes(self):
        return None

    def text(self):
        return "Testlizenz"

    def sitzungen_max(self):
        return 3


def lizenzdatei(lid, bis, **mehr):
    inhalt = dict(lizenz_id=lid, inhaber="Testfirma (erfunden)", art="benutzer", rechner=[],
                  gueltig_bis=bis.isoformat(), ausgestellt=HEUTE.isoformat(), schluessel_id="K9", **mehr)
    return dict(format=lizenz.FORMAT, inhalt=inhalt, signatur=lizenz.signieren(inhalt, privat))


po = tmp / "daten"
db = Datenbank(po / "rohrlaser.db")
stelle = Stelle(po / "Lizenz")
stick = tmp / "stick"
stick.mkdir()
an = Anmeldung(db, stelle, stick_wurzeln=[stick])
assert not R.benutzer_setzen(db, "MM", "Max Muster", [R.KALKULATION])
assert not R.zugang_setzen(db, "MM", passwort=PW)
assert not R.benutzer_setzen(db, "WS", "Werner Säge", [R.WERKSTATT])
assert not R.zugang_setzen(db, "WS", pin=PIN)
GEHEIM = A.totp_geheimnis_neu()
assert not D.konto_speichern(db, "WS", totp=GEHEIM)
AUSWEIS = AW.erstellen("Patrick", EPW, privat, "K9", "EW-2026-0001", HEUTE + datetime.timedelta(days=700),
                       heute=HEUTE, kdf=dict(n=2 ** 14))
lizenz._schreiben(stick / AW.DATEI, json.dumps(AUSWEIS))
# Lizenzordner: eine aktive, eine abgelaufene, eine gesperrte (Sperrliste) im Ordner alt
lizenz._schreiben(stelle.ordner / lizenz.AKTIV, json.dumps(lizenzdatei("L-AKTIV", HEUTE + datetime.timedelta(days=90),
                                                                       module=["basis", "blech"])))
lizenz._schreiben(stelle.ordner / lizenz.ALT / "alt1.lizenz",
                  json.dumps(lizenzdatei("L-ALT", HEUTE - datetime.timedelta(days=5))))
lizenz._schreiben(stelle.ordner / lizenz.ALT / "alt2.lizenz",
                  json.dumps(lizenzdatei("L-GESPERRT", HEUTE + datetime.timedelta(days=30))))
sperr = dict(stand=1, gesperrt=["L-GESPERRT"], schluessel_id="K9")
lizenz._schreiben(stelle.ordner / lizenz.SPERRLISTE, json.dumps(dict(sperr, signatur=lizenz.signieren(sperr, privat))))


def u1():
    assert an.anmelden("MM", PW).ok
    assert "Nur für den Entwickler" in U.darf(an.ps), "Kalkulator sieht die Übersicht nicht"
    an.abmelden()
    assert U.darf(an.ps), "abgemeldet: nein"
    assert U.darf(None) == "Niemand angemeldet."
    e = an.entwickler_anmelden(EPW, heute=HEUTE)
    assert e.ok, e.text
    assert U.darf(an.ps) == ""


fall("U1 nur der Entwickler (Ausweis) sieht die Übersicht; Kalkulator und abgemeldet nicht", u1)


def u2():
    teile = {t.name: t for t in U.sammeln(db, stelle, HEUTE)}
    assert list(teile) == [n for n, _ in U.TEILE], list(teile)
    for t in teile.values():
        assert not t.text.startswith("Nicht lesbar"), (t.name, t.text)
    sysw = dict(teile["system"].zeilen)
    from rohrlaser import VERSION
    assert sysw["Programmversion"] == VERSION and sysw["Arbeitsplatz"] == "PRUEFPLATZ"
    assert "PostgreSQL" in sysw["Datenbank"] and sysw["Schema"].isdigit(), sysw
    assert sysw["Lizenz"] == "Testlizenz"
    assert any(z[0] == "ENTWICKLER" and z[2] == "ja" for z in teile["sitzungen"].zeilen), teile["sitzungen"].zeilen
    assert any(z[0] == "PRUEFPLATZ" for z in teile["arbeitsplaetze"].zeilen)
    konten = {z[0]: z for z in teile["konten"].zeilen}
    assert set(konten) == {"MM", "WS"} and konten["WS"][7] == "ja" and konten["MM"][7] == "nein"
    assert "Kalkulator" in konten["MM"][2]


fall("U2 alle Teile lesbar: Version, Datenbank, Schema, Lizenz, Sitzungen, Arbeitsplätze, Konten", u2)


def u3():
    t = {t.name: t for t in U.sammeln(db, stelle, HEUTE)}["lizenzen"]
    zustand = {z[1]: z[6] for z in t.zeilen}
    assert zustand == {"L-AKTIV": "gültig", "L-ALT": "abgelaufen", "L-GESPERRT": "gesperrt"}, zustand
    aktiv = [z for z in t.zeilen if z[1] == "L-AKTIV"][0]
    assert aktiv[0] == "aktiv" and "Blech" in aktiv[5], aktiv
    assert "höchstens 3" in t.text and "Gesperrte Lizenzen laut Sperrliste: 1" in t.text
    lizenz._schreiben(stelle.ordner / lizenz.ALT / "kaputt.lizenz", "kein json")
    t = {t.name: t for t in U.sammeln(db, stelle, HEUTE)}["lizenzen"]
    assert any(z[0] == "kaputt.lizenz" and z[6].startswith("ungültig") for z in t.zeilen)
    (stelle.ordner / lizenz.ALT / "kaputt.lizenz").unlink()


fall("U3 Lizenzen: aktiv, abgelaufen, gesperrt (Sperrliste), ungültige Datei; Module und Benutzerzahl", u3)


def u4():
    an.abmelden()
    an.anmelden("MM", "falsch-falsch")
    assert an.anmelden("MM", PW).ok
    an.abmelden()
    assert an.entwickler_anmelden(EPW, heute=HEUTE).ok
    teile = {t.name: t for t in U.sammeln(db, stelle, HEUTE)}
    erg = [z[3] for z in teile["versuche"].zeilen if z[1] == "MM"]
    assert "ok" in erg and any(e != "ok" for e in erg), erg
    assert teile["protokoll"].zeilen, "Sicherheitsprotokoll leer"
    assert teile["protokoll"].zeilen[0][0] >= teile["protokoll"].zeilen[-1][0], "neueste zuerst"
    rechte = teile["rechte"]
    assert len(rechte.zeilen) == len(__import__("rohrlaser.zugang_berechtigung", fromlist=["x"]).RECHTE)
    assert "Systemadministrator" in rechte.spalten


fall("U4 Anmeldeversuche, Sicherheitsprotokoll (neueste zuerst), Rechte je Rolle", u4)


def u5():
    ganz = json.dumps([t._asdict() for t in U.sammeln(db, stelle, HEUTE)], ensure_ascii=False, default=str)
    konten = D.konten(db)
    for geheim in (PW, PIN, EPW, GEHEIM, konten["MM"]["hash"], konten["WS"]["pin"]):
        assert geheim and geheim not in ganz, "Geheimnis in der Übersicht"
    assert an.sitzung.token not in ganz, "Sitzungs-Token in der Übersicht"


fall("U5 keine Passwörter, PINs, Prüfwerte, TOTP-Geheimnisse oder Tokens in der Übersicht", u5)


def u6():
    f = Hauptfenster(db, po, stumm=True)
    try:
        f._anmeldung = an
        f.lizenz = stelle
        an.abmelden()
        assert an.anmelden("MM", PW).ok
        f.rechte_anwenden()
        assert not f.entwickler_aktion.isEnabled() and UF.oeffnen(f) is None
        an.abmelden()
        assert an.entwickler_anmelden(EPW, heute=HEUTE).ok
        f.rechte_anwenden()
        assert f.entwickler_aktion.isEnabled() and f.entwickler_aktion.shortcut().toString() == "Ctrl+Alt+E"
        d = UF.oeffnen(f)
        assert d is not None and d.reiter.count() == len(U.TEILE)
        assert "== Lizenzen ==" in d.text() and "L-AKTIV" in d.text()
        titel = [d.knoepfe.buttons()[i].text() for i in range(len(d.knoepfe.buttons()))]
        assert "Arbeitsplätze, Benutzer und Rechte …" in titel and "Lizenz …" in titel, titel
        d._springen("plaetze_seite")
        assert f.reiter.currentWidget() is f.bereich, "springt auf Arbeitsplätze und Rechte"
        d.close()
        an.abmelden()
        f.rechte_anwenden()
        assert not f.entwickler_aktion.isEnabled()
    finally:
        f.close()


fall("U6 Menü Entwickler im Hauptfenster nur mit Ausweis (Strg+Alt+E); Fenster mit allen Reitern, Sprung", u6)

if fehler:
    print("FEHLER:\n  " + "\n  ".join(fehler))
    sys.exit(1)
print("OK: Zugangssystem Paket F (Entwickler-Übersicht)")
