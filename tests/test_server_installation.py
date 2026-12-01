"""Serverversion professionell ausbauen, Paket C (Patrick 29.11.2026): Installation und Deinstallation.

Ohne Datenbank:
- Serversuche: Antwort nur auf die richtige Frage, mit eigener Kennung (nonce), Fingerabdruck nachgerechnet, kaputte
  Antworten verworfen, Begrenzung je Sekunde; gezielt eine Adresse fragen; Versionsvergleich;
- Assistent 2.0: Varianten (Standard setzt Vorgaben, Update eigene Schritte), Firewall mit UDP-Regel für die Suche,
  Funktionstest-Schritt, Deinstallation verlangt für das Löschen Bestätigung und Kopie außerhalb.
Mit echtem Server (nicht als root):
- Standard-Einrichtung mit Funktionstest (TLS-Anmeldung mit Zertifikatsprüfung, Schreiben/Lesen mit Umlauten,
  Antwort auf die Serversuche), Zusammenfassung je Schritt;
- Fehler in einem Schritt, Wiederholen ab genau diesem Schritt (die Schritte davor gelten als erledigt);
- Variante Update: Sicherung vor dem Update, Funktionstest;
- Arbeitsplatz-Assistent: Server im Netz finden (Rechner-Dienst antwortet), Adresse prüfen, Verbindungstest, Name
  des Arbeitsplatzes landet in der Merkdatei und in der Liste der Arbeitsplätze;
- Deinstallation: Sicherung mit Kopie (SHA-256), Daten bleiben; Löschen nur mit Bestätigung, Sicherungen bleiben.

Aufruf: python tests/test_server_installation.py
"""
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path


def freier_port(art=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, art) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
os.environ["ROHRLASER_SUCH_PORT"] = str(freier_port(socket.SOCK_DGRAM))
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import pg_lokal, server_assistent as sa, server_betrieb as sb, server_entfernen as se  # noqa: E402
from rohrlaser import server_finden as sf, server_sicherung as ss  # noqa: E402


def ok(text):
    print("OK     " + text)


tmp = Path(tempfile.mkdtemp(prefix="rl_inst_"))
PW = "Geheim-PB-123"

# ------------------------------------------------------------------ Serversuche ohne Datenbank
CA = Path(sb.zertifikate_erzeugen(tmp / "ca", ["test"])["ca"]).read_text(encoding="ascii")
zugang = dict(name="Prüf-Server", adressen=["rohrlaser-srv", "127.0.0.1"], port=5544, datenbank="rohrlaser", ca=CA,
              installation="abc", ablage="\\\\srv\\Ablage")
port = sf.SUCH_PORT
antworten = [sf.antwort_inhalt(zugang, "0.9.566", "109")]
a = sf.Antworter(lambda: antworten[0], port=port, adresse="127.0.0.1")
assert a.starten() and a.starten(), "zweimal starten schadet nicht"
try:
    t = sf.fragen("127.0.0.1", 1.0, port=port)
    assert t and t["name"] == "Prüf-Server" and t["fingerabdruck"] == sb.fingerabdruck(CA) and t["port"] == 5544, t
    assert t["version"] == "0.9.566" and t["schema"] == "109" and t["adressen"][0] == "127.0.0.1"
    assert "passwort" not in json.dumps(t).lower()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:          # falsche Frage: keine Antwort
        s.settimeout(0.5)
        s.sendto(b"HALLO", ("127.0.0.1", port))
        try:
            s.recvfrom(100)
            raise AssertionError("Antwort auf falsche Frage")
        except socket.timeout:
            pass
    antworten[0] = None
    assert sf.fragen("127.0.0.1", 0.6, port=port) is None, "ohne Inhalt keine Antwort"
    antworten[0] = dict(sf.antwort_inhalt(zugang), ca="kaputt")
    assert sf.fragen("127.0.0.1", 0.6, port=port) is None, "kaputtes Zertifikat verworfen"
    antworten[0] = sf.antwort_inhalt(zugang, "0.9.566")
    vorher = a.beantwortet
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:          # Flut: höchstens MAX_ANTWORTEN_S
        for i in range(sf.MAX_ANTWORTEN_S * 3):
            s.sendto(sf._frage(f"n{i}"), ("127.0.0.1", port))
    time.sleep(0.6)
    assert a.beantwortet - vorher <= sf.MAX_ANTWORTEN_S + 1, a.beantwortet - vorher
finally:
    a.stoppen()
assert sf.fragen("gibt-es-nicht.invalid", 0.3, port=port) is None
assert sf.version_vergleich("0.9.566", "0.9.566") == ""
assert "zuerst das Programm" in sf.version_vergleich("0.9.570", "0.9.566")
assert "stellt den Server" in sf.version_vergleich("0.9.560", "0.9.566")
assert "nicht erreichbar" in sf.erreichbar("127.0.0.1", freier_port(), 1.0) or \
    "antwortet nicht" in sf.erreichbar("127.0.0.1", freier_port(), 1.0)
ok("Serversuche: Antwort nur auf die richtige Frage, Fingerabdruck nachgerechnet, kaputte verworfen, begrenzt; "
   "Adresse fragen, Versionsvergleich, Erreichbarkeit")


# ------------------------------------------------------------------ Assistent 2.0 ohne Datenbank
def angaben(**w):
    x = sa.Angaben(ordner=str(tmp / "Server"), firma="Muster GmbH", admin="PB", admin_passwort=PW,
                   adressen=["rohrlaser-srv", "127.0.0.1"], port=freier_port(), konto="FIRMA\\pb",
                   konto_passwort="Win-Geheim-1")
    for k, v in w.items():
        setattr(x, k, v)
    return x


x = angaben(variante="standard", firewall_quelle="10.0.0.0/8", port=6000, freigabe=False, dienst=False)
sa.variante_anwenden(x)
assert x.port == sb.PORT and x.firewall_quelle == "LocalSubnet" and x.freigabe and x.dienst and x.suche
try:
    sa.variante_anwenden(angaben(variante="quatsch"))
    raise AssertionError("unbekannte Variante")
except sa.AssistentFehler:
    pass
s = sa.schritte(angaben())
assert [y.art for y in s][-2:] == ["test", "zustand"] and len(s) == 13, [y.titel for y in s]
fw = next(y for y in s if y.titel.startswith("Firewall"))
assert sa.SUCHE_REGEL in fw.befehl[0] and f"-LocalPort {sf.SUCH_PORT}" in fw.befehl[0] and "UDP" in fw.titel
assert sa.SUCHE_REGEL not in sa.firewall_schritt(angaben(suche=False)).befehl[0]
assert not any(y.art == "dienst" for y in sa.schritte(angaben(dienst=False)))
u = sa.schritte(angaben(variante="update"))
assert [y.befehl[0] for y in u if y.art == "server"] == ["sichern", "starten", "aufgaben"]
assert any(y.art == "test" for y in u) and "Update" in u[1].befehl
assert any("kein Server eingerichtet" in f for f in sa.pruefen(angaben(variante="update")))
assert not [f for f in sa.pruefen(angaben(variante="update", admin="", admin_passwort="")) if "Administrator" in f]
srv0 = sb.ZentralerServer(tmp / "Leer", port=freier_port())
for kw, wort in ((dict(daten_loeschen=True), "Bestätigung"), (dict(daten_loeschen=True, bestaetigung=se.BESTAETIGUNG),
                                                               "Kopie"),
                 (dict(daten_loeschen=True, bestaetigung=se.BESTAETIGUNG, kopie_nach=str(srv0.daten / "x")),
                  "außerhalb")):
    assert any(wort in f for f in se.pruefen(srv0, **kw)), (kw, se.pruefen(srv0, **kw))
assert se.pruefen(srv0) == [] and se.pruefen(srv0, True, se.BESTAETIGUNG, str(tmp / "Kopie")) == []
iss = (HIER.parent / "programm" / "installer" / "server.iss").read_text(encoding="utf-8")
assert "CurUninstallStepChanged" in iss and "--server deinstallieren" in iss
ok("Assistent 2.0: Varianten, Firewall mit Suche, Funktionstest-Schritt, Update-Schritte; Deinstallation prüft "
   "Bestätigung und Kopie außerhalb; Setup ruft sie beim Entfernen auf")

if hasattr(os, "getuid") and os.getuid() == 0:
    print("Durchlauf übersprungen: initdb läuft nicht als root")
    print("alle Prüfungen bestanden")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("Durchlauf übersprungen: keine PostgreSQL-Programme")
    print("alle Prüfungen bestanden")
    sys.exit(0)

# ------------------------------------------------------------------ echter Durchlauf
a = angaben(variante="standard", freigabe=False, erste_sicherung=False)
a.port = freier_port()
ps = []
zust, zeilen = [], []
srv = sb.ZentralerServer(a.ordner, port=a.port)
offen = []
try:
    erg = sa.ausfuehren(a, melden=zeilen.append, fortschritt=lambda *z: zust.append(z), windows=lambda b: ps.append(b))
    assert erg["gut"], "\n".join(zeilen)
    test = next(x for x in erg["schritte"] if x["titel"].startswith("Funktionstest"))
    # „rohrlaser-srv“ gibt es im Testnetz nicht: einzige erlaubte Warnung ist die nicht auflösbare Adresse
    assert test["zustand"] == "gut" or (test["zustand"] == "Warnung" and "rohrlaser-srv ist im Netz nicht auflösbar"
                                         in test["meldung"]), (test, "\n".join(zeilen))
    text = "\n".join(zeilen)
    assert "mit Zertifikatsprüfung: gut (TLSv1." in text and "Schreiben und Lesen: gut" in text, text
    assert "Serversuche: antwortet als „Muster GmbH“" in text, text
    assert "Zusammenfassung:" in text and all(x["zustand"] in ("gut", "Warnung", "übersprungen")
                                              for x in erg["schritte"]), erg["schritte"]
    assert sa.zusammenfassung(erg).count("\n") == len(erg["schritte"]) - 1 and PW not in text
    ok("Standard-Einrichtung mit Funktionstest (TLS mit Zertifikat, Schreiben/Lesen, Serversuche) und "
       "Zusammenfassung je Schritt")

    # Fehler in einem Schritt (Freigabe verweigert), dann Wiederholen ab genau diesem
    b = angaben(ordner=a.ordner, port=a.port, variante="benutzerdefiniert", freigabe=True, erste_sicherung=False,
                nas=str(tmp / "NAS"))
    nr_ziel = next(i for i, y in enumerate(sa.schritte(b), 1) if y.titel.startswith("Freigabe"))

    def verweigert(c):
        if "New-SmbShare" in c:
            raise sa.AssistentFehler("Zugriff verweigert (Freigabe)")
        return ""
    erg2 = sa.ausfuehren(b, melden=lambda t: None, windows=verweigert)
    assert not erg2["gut"] and erg2["fehler_nr"] == nr_ziel, (erg2["fehler_nr"], nr_ziel, erg2["schritte"])
    assert "Zugriff verweigert" in erg2["schritte"][nr_ziel - 1]["meldung"]
    assert all(x["zustand"] == "offen" for x in erg2["schritte"][nr_ziel:])
    z3 = []
    erg3 = sa.ausfuehren(b, melden=lambda t: None, fortschritt=lambda *z: z3.append(z), windows=lambda c: "",
                         ab=erg2["fehler_nr"])
    assert erg3["gut"], erg3["schritte"]
    assert all(x["zustand"] == "erledigt" for x in erg3["schritte"][:nr_ziel - 1])
    assert not any(z[0] < nr_ziel and z[3] == "läuft" for z in z3), "Schritte davor nicht noch einmal"
    assert ss.ziel2_lesen(srv) == str(tmp / "NAS")
    ok("Fehler bei Schritt „Freigabe“, Wiederholen ab genau diesem Schritt, die Schritte davor bleiben erledigt")

    # Variante Update
    time.sleep(1.1)
    u = angaben(ordner=a.ordner, port=a.port, variante="update", admin="", admin_passwort="", freigabe=False)
    zeilen_u = []
    erg4 = sa.ausfuehren(u, melden=zeilen_u.append, windows=lambda c: "")
    assert erg4["gut"], "\n".join(zeilen_u)
    assert any(x["anlass"] == "Update" and x["gut"] for x in ss.sicherungen(srv)), ss.sicherungen(srv)
    assert "Anmeldung mit Passwort übersprungen" in "\n".join(zeilen_u)
    ok("Variante Update: Sicherung vor dem Update mit Probe, Server starten, Funktionstest")

    # Arbeitsplatz-Assistent
    from PySide6.QtWidgets import QApplication, QDialog
    from rohrlaser import datenspeicher, server_dialog, server_mehrplatz as sm, zugang_daten
    from rohrlaser.datenbank import Datenbank
    app = QApplication.instance() or QApplication([])
    antworter = sb.suche_starten(srv, ausgabe=print)
    assert antworter is not None
    try:
        merk = tmp / "PC" / "Daten" / "rohrlaser.db"
        merk.parent.mkdir(parents=True)
        d = server_dialog.VerbindenDialog(None, merk)
        assert d.adresse_fragen("127.0.0.1", 1.0)
        assert d.zugang["fingerabdruck"] == sb.fingerabdruck(srv.ca_pem()) and d.ok.isEnabled()
        assert d.finger.text() == d.zugang["fingerabdruck"] and "passt" in d.version.text(), d.version.text()
        d.adresse.setCurrentText("127.0.0.1")
        d.kuerzel.setText("pb")
        d.passwort.setText("falsch-falsch")
        d.platz_name.setText("  Büro   Anna ")
        from rohrlaser import zertifikate as _Z
        d.code.setText(_Z.server_code(d.zugang["fingerabdruck"]))
        d.verbinden()
        assert d.result() != QDialog.Accepted and d.hinweis.text(), "falsches Passwort"
        d.passwort.setText(PW)
        d.verbinden()
        assert d.result() == QDialog.Accepted, d.hinweis.text()
        m = datenspeicher.merkdatei_lesen(merk)
        assert m["art"] == sb.ART and m["platz_name"] == "Büro Anna" and m["host"] == "127.0.0.1", m
        os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ANNA"
        sb.anmelden("PB", PW)
        db = Datenbank(merk)
        offen.append(db)
        assert db.server.platz_name == "Büro Anna"
        zugang_daten.arbeitsplatz_melden(db, "PC-ANNA")
        assert sm.platz_name_eintragen(db)
        assert {p["platz"]: p for p in zugang_daten.arbeitsplaetze(db)}["PC-ANNA"]["name"] == "Büro Anna"
        assert not sm.platz_name_eintragen(db), "ein eingetragener Name bleibt"
        weg = server_dialog.VerbindenDialog(None, tmp / "PC2" / "rohrlaser.db")
        weg._zeigen(dict(d.zugang, adressen=["127.0.0.1"], port=freier_port()))
        weg.kuerzel.setText("PB")
        weg.passwort.setText(PW)
        weg.code.setText(_Z.server_code(d.zugang["fingerabdruck"]))
        weg.verbinden()
        assert "Verbindungstest" in weg.hinweis.text() and weg.result() != QDialog.Accepted
    finally:
        antworter.stoppen()
    ok("Arbeitsplatz-Assistent: Server per Adresse gefunden, Fingerabdruck/Version, Verbindungstest, falsches Passwort, "
       "Name des PCs in Merkdatei und Arbeitsplatzliste")

    # Deinstallation
    for db in offen:
        db.con.close()
    offen.clear()
    aus = []
    kopie = tmp / "Kopie"
    win = []
    e = se.entfernen(srv, ausgabe=aus.append, windows=lambda c: win.append(c), kopie_nach=str(kopie))
    assert e["daten"] == "behalten" and e["sicherung"] and Path(e["kopie"]).exists(), e
    assert ss._sha256(e["kopie"]) == ss._sha256(e["sicherung"])
    assert not srv.laeuft() and srv.angelegt and (srv.daten / sb.ZUGANG_DATEI).exists()
    assert any("schtasks /Delete" in c for c in win) and any(sa.SUCHE_REGEL in c for c in win)
    assert any("Remove-SmbShare" in c for c in win)
    assert "Deinstallation" in (srv.daten / sa.PROTOKOLL).read_text(encoding="utf-8")
    srv.starten()
    with srv.verwalter_verbinden(sb.DATENBANK) as c:
        assert sb.info_lesen(c).get("name") == "Muster GmbH", "Daten unverändert"
    try:
        se.entfernen(srv, ausgabe=aus.append, windows=lambda c: None, daten_loeschen=True)
        raise AssertionError("gelöscht ohne Bestätigung")
    except se.EntfernenFehler:
        pass
    assert srv.angelegt
    aus2 = []
    assert sb.main(["deinstallieren", "--ordner", str(srv.daten), "--port", str(srv.port), "--daten-loeschen",
                    "--bestaetigung", se.BESTAETIGUNG, "--pfad", str(kopie)], ausgabe=aus2.append) in (None, 0)
    assert not srv.angelegt and not srv.ablage_ordner().exists(), aus2
    assert ss.sicherungen(srv) and len(list(kopie.iterdir())) >= 2, "Sicherungen und Kopien bleiben"
    ok("Deinstallation: Sicherung mit geprüfter Kopie, Dienst/Aufgaben/Firewall/Freigabe weg, Daten bleiben; Löschen "
       "nur mit Bestätigung und Kopie, Sicherungen bleiben")
finally:
    for db in offen:
        try:
            db.con.close()
        except Exception:       # noqa: BLE001
            pass
    if srv.angelegt:
        srv.stoppen("immediate")
print("alle Prüfungen bestanden")
