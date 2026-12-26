"""Serverversion professionell ausbauen, Paket B (Patrick 29.11.2026): Serververwaltung für Verwalter.

Mit echtem zentralem Server und zwei Arbeitsplätzen (PB Verwalter, AB bearbeiten):
- nur Verwalter im Serverbetrieb (Mitarbeiter und lokaler Betrieb bekommen eine Meldung);
- Status: Lebenszeichen des Server-Dienstes mit Systemwerten, Datenbank, Online, Sicherung; Warnungen, wenn der Dienst
  sich nie meldete;
- Benutzer mit Recht, Online-Platz, letzter Anmeldung und Anmeldeschutz; Entsperren;
- Sitzungen je Mitarbeiter mit Arbeitsplatz, Abmelden (nicht sich selbst), Protokoll; Anmelde-Historie mit Filter;
- Arbeitsplätze mit Version, Online und Problemen (falsche Version, gesperrt), Umbenennen, Deaktivieren/Freigeben;
- Protokolle je Bereich (Fehler, Server, Datenbank, Benutzer, Installation) und Suche;
- Sicherung anfordern: Auftrag an den Server-Dienst, der Dienst sichert in seiner Runde (mit Rücksicherungsprobe),
  Liste der Sicherungen und Auftrag „fertig“; doppelte Anforderung legt keinen zweiten Auftrag an;
- Fenster: alle Reiter laden, Aktionen über die Knöpfe, Menü Datei → Serververwaltung.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_verwaltung.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import pg_lokal, server_betrieb as sb, server_dienst as sd, server_mehrplatz as sm  # noqa: E402
from rohrlaser import server_verwaltung as V  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK     " + text)


if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="rl_verw_"))
PW_PB, PW_AB, PW_CK = "Geheim-PB-123", "Geheim-AB-456", "Geheim-CK-789"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []


def platz(name, kuerzel, pw):
    os.environ["ROHRLASER_ARBEITSPLATZ"] = name
    merk = tmp / name / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True, exist_ok=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden(kuerzel, pw)
    db = Datenbank(merk)
    offen.append(db)
    return db


try:
    datei = server.einrichten("Testfirma", "PB", PW_PB)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
        sb.benutzer_anlegen(con, "CK", PW_CK, sb.RECHT_LESEN, name="Carl Kraus")
    db1 = platz("PC-EINS", "PB", PW_PB)
    db2 = platz("PC-ZWEI", "AB", PW_AB)
    sm.protokollieren(db1, sm.P_ANMELDEN, "PB an PC-EINS")
    sm.protokollieren(db2, sm.P_ANMELDEN, "AB an PC-ZWEI")
    sm.puls(db1)
    sm.puls(db2)

    # ------------------------------------------------------------------ nur Verwalter
    for db in (db2,):
        try:
            V.ueberblick(db)
            raise AssertionError("Mitarbeiter öffnet die Serververwaltung")
        except V.KeinVerwalter:
            pass

    class _Lokal:
        server = None
    try:
        V.pruefen(_Lokal())
        raise AssertionError("lokal ohne Server")
    except V.KeinVerwalter as e:
        assert "Serverbetrieb" in str(e)
    u = V.ueberblick(db1)
    assert any("nie gemeldet" in w for w in u["warnungen"]), u["warnungen"]
    ok("Serververwaltung nur für Verwalter am Server; ohne Server-Dienst steht eine Warnung oben")

    # ------------------------------------------------------------------ Server-Dienst meldet sich
    def app():
        c = server.verwalter_verbinden(sb.DATENBANK)
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        return c
    meldungen = []
    w = sd.Waechter(server, app, lambda: server.verwalter_verbinden(sb.DATENBANK), "9.9.9", meldungen.append)
    w.runde()
    u = V.ueberblick(db1)
    d = u["zustand"]["dienst"]
    assert d and d["version"] == "9.9.9" and d["platte_gesamt"] and u["zustand"]["datenbank_groesse"] > 0
    assert not any("nie gemeldet" in x for x in u["warnungen"]), u["warnungen"]
    assert set(u["zustand"]["benutzer"]) >= {"PB", "AB"} and u["server"]["programm"]
    assert "Serversicherung: noch keine" in u["sicherung"] and u["sicherung_warnen"]
    ok("Status: Systemwerte vom Server-Dienst, Datenbank, wer online ist, Sicherungsstand")

    # ------------------------------------------------------------------ Benutzer, Sitzungen, Abmelden
    b = {x["kuerzel"]: x for x in V.benutzer(db1)}
    assert b["AB"]["online"] and b["AB"]["plaetze"] == ["PC-ZWEI"] and b["AB"]["recht"] == sb.RECHT_BEARBEITEN
    assert b["PB"]["recht"] == sb.RECHT_VERWALTER and b["AB"]["letzte_anmeldung"], b
    s = {x["kuerzel"]: x for x in V.sitzungen(db1)}
    assert "AB" in s and s["AB"]["verbindungen"] >= 1 and s["AB"]["plaetze"] == ["PC-ZWEI"], s
    try:
        V.abmelden(db1, "PB")
        raise AssertionError("sich selbst abmelden")
    except ValueError:
        pass
    assert V.abmelden(db1, "AB", "Wartung") >= 1
    h = V.anmeldehistorie(db1)
    assert any(z["art"] == "abgemeldet" and "Wartung" in z["text"] for z in h), h
    assert all(z["kuerzel"] in ("PB", "AB") for z in V.anmeldehistorie(db1, kuerzel="AB"))
    assert any(z["art"] == sm.P_ANMELDEN for z in V.anmeldehistorie(db1, kuerzel="AB"))
    ok("Benutzer mit Recht/Online/letzter Anmeldung; Sitzungen je Mitarbeiter, Abmelden mit Grund und Protokoll")

    # ------------------------------------------------------------------ Anmeldeschutz entsperren
    with app() as c:
        for _ in range(sd.FEHL_GRENZE):
            sd.fehlversuch_zaehlen(c, "kuerzel", "rl_ab", sd.FEHL_GRENZE)
    b = {x["kuerzel"]: x for x in V.benutzer(db1)}
    assert b["AB"]["schutz_bis"], b["AB"]
    assert V.entsperren(db1, "AB") == 1
    assert not {x["kuerzel"]: x for x in V.benutzer(db1)}["AB"]["schutz_bis"]
    ok("Anmeldeschutz in der Benutzerliste sichtbar, Entsperren hebt ihn auf")

    # ------------------------------------------------------------------ Arbeitsplätze
    db2.con.close()
    db2 = platz("PC-ZWEI", "AB", PW_AB)
    sm.puls(db2)
    with db2.con:
        db2.con.execute(f"UPDATE {sm.ANWESEND} SET version = '0.9.1' WHERE platz = 'PC-ZWEI'")
    pl = {p["platz"]: p for p in V.arbeitsplaetze(db1)}
    assert {"PC-EINS", "PC-ZWEI"} <= set(pl), pl
    assert pl["PC-ZWEI"]["online"] and any("0.9.1" in x for x in pl["PC-ZWEI"]["probleme"]), pl["PC-ZWEI"]
    assert not pl["PC-EINS"]["probleme"], pl["PC-EINS"]
    from rohrlaser import zugang_daten
    if any(p["platz"].upper() == "PC-ZWEI" for p in zugang_daten.arbeitsplaetze(db1)):
        assert V.platz_umbenennen(db1, "PC-ZWEI", "  Werkstatt   Büro ") == "Werkstatt Büro"
        assert {p["platz"]: p for p in V.arbeitsplaetze(db1)}["PC-ZWEI"]["name"] == "Werkstatt Büro"
    try:
        V.platz_sperren(db1, "PC-EINS", True)
        raise AssertionError("eigenen Platz gesperrt")
    except ValueError:
        pass
    V.platz_sperren(db1, "PC-ZWEI", True, "Umbau")
    assert "gesperrt" in {p["platz"]: p for p in V.arbeitsplaetze(db1)}["PC-ZWEI"]["probleme"]
    V.platz_sperren(db1, "PC-ZWEI", False)
    assert "gesperrt" not in {p["platz"]: p for p in V.arbeitsplaetze(db1)}["PC-ZWEI"]["probleme"]
    db3 = platz("LAGER-3", "CK", PW_CK)
    assert db3.server.nur_lesen
    sm.protokollieren(db3, sm.P_ANMELDEN, "CK an LAGER-3")
    assert sm.puls(db3) == set()
    pl = {p["platz"]: p for p in V.arbeitsplaetze(db1)}
    assert pl["LAGER-3"]["online"] and pl["LAGER-3"]["kuerzel"] == "CK", pl
    assert {x["kuerzel"]: x for x in V.benutzer(db1)}["CK"]["letzte_anmeldung"]
    try:
        with db3.con:
            db3.con.execute(f"UPDATE {sm.ANWESEND} SET version = 'x'")
        raise AssertionError("Leser schreibt sonst")
    except Exception as e:      # noqa: BLE001
        assert "Lesemodus" in str(e) or "read-only" in str(e), e
    ok("Nur-Lesen-Platz meldet Anwesenheit und Anmeldung (vorher fehlte er als online), sonst bleibt er gesperrt")
    ok("Arbeitsplätze mit Version, Online und Problemen; Umbenennen, Deaktivieren und Freigeben (nicht der eigene)")

    # ------------------------------------------------------------------ Sicherung über den Dienst
    nr = V.sichern(db1)
    assert V.sichern(db1) == nr, "zweite Anforderung legt keinen neuen Auftrag an"
    assert V.auftraege(db1)[0]["zustand"] == "neu"
    w.runde()
    a = V.auftraege(db1)[0]
    assert a["id"] == nr and a["zustand"] == "fertig" and "Rücksicherungsprobe gut" in a["ergebnis"], a
    liste = V.sicherungen(db1)
    assert liste and liste[0]["gut"], liste
    u = V.ueberblick(db1)
    assert "Rücksicherungsprobe ok" in u["sicherung"], u["sicherung"]
    ok("Jetzt sichern: Auftrag an den Server-Dienst, Sicherung mit Probe, Liste und Status aktualisiert")

    # ------------------------------------------------------------------ Protokolle
    p = V.protokoll(db1)
    arten = {z["art"] for z in p}
    assert {"abgemeldet", "anmeldeschutz", "arbeitsplatz", "sicherung", "kennzahlen"} <= arten, arten
    assert all(z["art"] in V.BEREICHE["benutzer"] for z in V.protokoll(db1, "benutzer"))
    assert any(z["quelle"] == "Datenbank" for z in V.protokoll(db1, "datenbank"))
    assert any(z["art"] == "installation" for z in V.protokoll(db1, "installation"))
    assert all("wartung" in str(z).lower() for z in V.protokoll(db1, suche="Wartung"))
    assert V.protokoll(db1, suche="Wartung")
    assert all(V._fehler_text(z["text"]) or z["quelle"] == "Dienst" for z in V.protokoll(db1, "fehler"))
    try:
        V.protokoll(db1, "quatsch")
        raise AssertionError("unbekannter Bereich")
    except ValueError:
        pass
    ok("Protokolle je Bereich (Benutzer, Datenbank, Installation, Fehler) und Suche")

    # ------------------------------------------------------------------ Fenster
    from PySide6.QtWidgets import QApplication
    from rohrlaser import server_verwaltung_fenster as F
    from rohrlaser.fenster import Hauptfenster
    qapp = QApplication.instance() or QApplication([])
    f1 = Hauptfenster(db1, stumm=True)
    dlg = f1.serververwaltung()
    assert dlg is not None and dlg.reiter.count() == 8 and dlg.reiter.tabText(7) == "Leistung"
    for i in range(dlg.reiter.count()):
        dlg.reiter.setCurrentIndex(i)
        qapp.processEvents()
    dlg.reiter.setCurrentIndex(0)
    dlg.laden()
    assert "Server-Rechner" in dlg.status_text.text(), dlg.status_text.text()
    dlg.reiter.setCurrentIndex(1)
    assert dlg.benutzer_tab.rowCount() >= 2
    dlg.reiter.setCurrentIndex(4)
    assert dlg.platz_tab.rowCount() >= 2
    assert dlg.umbenennen("PC-ZWEI", "Lager") in ("Lager", None)
    dlg.reiter.setCurrentIndex(6)
    assert dlg.sich_tab.rowCount() >= 1 and dlg.auftr_tab.rowCount() >= 1
    nr2 = dlg.sichern()
    assert nr2 and nr2 != nr
    text = dlg.text()
    assert "== Status ==" in text and "== Sicherungen ==" in text and "PC-ZWEI" in text
    from PySide6.QtGui import QAction
    assert any(a.text() == "Serververwaltung …" for a in f1.findChildren(QAction)), "Menü Datei → Serververwaltung"
    dlg.close()
    f1.close()
    f2 = Hauptfenster(db2, stumm=True)
    assert F.oeffnen(f2) is None, "Mitarbeiter bekommt nur eine Meldung"
    f2.close()
    ok("Fenster: 8 Reiter laden (mit Leistung), Umbenennen und Jetzt sichern über die Knöpfe, Text kopieren; Mitarbeiter nicht")
finally:
    for db in offen:
        try:
            db.con.close()
        except Exception:       # noqa: BLE001
            pass
    server.stoppen("immediate")
print("alle Prüfungen bestanden")
