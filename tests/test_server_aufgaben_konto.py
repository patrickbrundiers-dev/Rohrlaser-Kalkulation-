"""Server-Setup: Aufgabenplanung mit Dienstkonto (Echttest 29.11.2026, Windows 11 Home mit Microsoft-Konto).

- „Wiederholen ab Schritt Aufgabenplanung“ fragt Konto und Windows-Passwort neu ab (vorher lief die Wiederholung
  mit dem abgelehnten Passwort und brach sofort mit demselben Fehler ab); Abbrechen startet nichts;
- abgelehntes Passwort: Meldung mit Hinweis Microsoft-Konto (Passwort statt PIN, nur Windows Hello aus,
  MicrosoftAccount\\<E-Mail>); Voraussetzungen erkennen Microsoft-Konto und „nur Windows Hello“;
- Variante „Aufgaben nur bei Anmeldung“: ohne Passwort (schtasks /IT, kein /RP), Anmelde- statt Start-Auslöser;
- Server-Setup hält den Dienst „Rohrlaser-Datenbank“ vor dem Kopieren an und startet ihn danach wieder
  (vorher „DeleteFile Code 5“ auf pgsql\\bin\\*.dll); Merker auch nach abgebrochener Einrichtung.

Aufruf: python tests/test_server_aufgaben_konto.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import server_assistent as sa, server_dienst, server_sicherung as ss  # noqa: E402


def ok(text):
    print("OK     " + text)


tmp = Path(tempfile.mkdtemp())


def angaben(**w):
    a = sa.Angaben(ordner=str(tmp / "Server"), firma="Muster GmbH", admin="PB", admin_passwort="Geheim-123",
                   adressen=["srv"], port=55432, konto="FAM\\patri", konto_passwort="falsch")
    for k, v in w.items():
        setattr(a, k, v)
    return a


# ------------------------------------------------------------------ Aufgaben: XML und schtasks
x = ss.aufgabe_xml("p.exe", "--server starten", beim_start=True)
assert "<LogonType>Password</LogonType>" in x and "<BootTrigger>" in x and "LogonTrigger" not in x
x = ss.aufgabe_xml("p.exe", "--server starten", beim_start=True, nur_angemeldet=True, konto="FAM\\patri",
                   verzoegerung="PT1M")
assert "<LogonType>InteractiveToken</LogonType>" in x and "<LogonTrigger>" in x and "BootTrigger" not in x
assert x.count("<UserId>FAM\\patri</UserId>") == 2 and "<Delay>PT1M</Delay>" in x
x = ss.aufgabe_xml("p.exe", "--server sichern", uhrzeiten=["12:30"], nur_angemeldet=True, konto="FAM\\patri")
assert "<CalendarTrigger>" in x and "InteractiveToken" in x


class Srv:
    port = 5433


aufrufe = []
antwort = {"code": 0, "text": ""}
echt_run = subprocess.run


def run(befehl, **kw):
    aufrufe.append(list(befehl))
    return subprocess.CompletedProcess(befehl, antwort["code"], "", antwort["text"])


subprocess.run = run
try:
    liste = ss.aufgaben(Srv(), "p.exe", "D:\\S", anlegen=True, konto="FAM\\patri", passwort="pw-1")
    alt = [["schtasks", "/End", "/TN", "Rohrlaser-Server Rechner"],
           ["schtasks", "/Delete", "/F", "/TN", "Rohrlaser-Server Rechner"]]
    assert aufrufe[3:] == alt, "alte Aufgabe erst nach den neuen ausgetragen"
    aufrufe[:] = aufrufe[:3]
    assert len(aufrufe) == 3 and all(a[-2:] == ["/RP", "pw-1"] and "/IT" not in a for a in aufrufe), aufrufe
    assert "beim Hochfahren" in liste[0][1] and "pw-1" not in str(liste)
    aufrufe.clear()
    liste = ss.aufgaben(Srv(), "p.exe", "D:\\S", anlegen=True, konto="FAM\\patri", passwort="pw-1",
                        nur_angemeldet=True)
    assert aufrufe[3:] == alt
    aufrufe[:] = aufrufe[:3]
    assert len(aufrufe) == 3 and all("/IT" in a and "/RP" not in a and "pw-1" not in a for a in aufrufe), aufrufe
    assert "bei der Anmeldung" in liste[0][1] and "nur bei Anmeldung" in liste[2][1]
    aufrufe.clear()
    antwort.update(code=1, text="FEHLER: Der Benutzername oder das Kennwort ist falsch.")
    try:
        ss.aufgaben(Srv(), "p.exe", "D:\\S", anlegen=True, konto="FAM\\patri", passwort="1234")
        raise AssertionError("abgelehntes Passwort nicht gemeldet")
    except ss.SicherungFehler as e:
        t = str(e)
        assert "Kennwort ist falsch" in t and "PIN" in t and "Windows Hello" in t and "MicrosoftAccount\\" in t, t
        assert "nur bei Anmeldung" in t
    antwort.update(text="FEHLER: Zugriff verweigert.")
    try:
        ss.aufgaben(Srv(), "p.exe", "D:\\S", anlegen=True, konto="FAM\\patri", passwort="1234")
        raise AssertionError("Fehler nicht gemeldet")
    except ss.SicherungFehler as e:
        assert "PIN" not in str(e), "Hinweis nur bei abgelehntem Passwort"
finally:
    subprocess.run = echt_run
assert ss.kennwort_falsch("ERROR: The user name or password is incorrect.") and ss.kennwort_falsch("0x8007052E")
assert not ss.kennwort_falsch("Zugriff verweigert")
ok("Aufgaben: Passwort-Variante (/RP), „nur bei Anmeldung“ ohne Passwort (/IT, Anmelde-Auslöser), abgelehntes "
   "Passwort mit Hinweis Microsoft-Konto/PIN/Windows Hello")

# ------------------------------------------------------------------ Assistent: Befehl, Wiederholen, Hinweise
a = angaben()
befehl = sa.aufgaben_befehl(a)
assert befehl[0] == "aufgaben" and "--nur-angemeldet" not in befehl and befehl[befehl.index("--konto") + 1] == "FAM\\patri"
assert "--nur-angemeldet" in sa.aufgaben_befehl(angaben(nur_angemeldet=True))
liste = sa.schritte(a)
nr_auf = next(i for i, s in enumerate(liste, 1) if s.befehl and s.befehl[0] == "aufgaben")
assert sa.braucht_konto_passwort(a, nr_auf) and not sa.braucht_konto_passwort(a, 1)
assert not sa.braucht_konto_passwort(a, len(liste) + 1)
u = angaben(variante="update")
nr_u = next(i for i, s in enumerate(sa.schritte(u), 1) if s.befehl and s.befehl[0] == "aufgaben")
assert sa.braucht_konto_passwort(u, nr_u)
assert "nur bei Anmeldung" in sa.schritte(angaben(nur_angemeldet=True))[nr_auf - 1].titel
befehle = []


def ps_ms(b):
    befehle.append(b)
    return "MicrosoftAccount" if "Get-LocalUser" in b else "2"


h = sa.konto_hinweise("FAM\\patri", ps_ms)
assert len(h) == 2 and "PIN" in h[0] and "MicrosoftAccount\\<E-Mail-Adresse>" in h[0] and "Windows Hello" in h[1], h
assert "'patri'" in befehle[0] and "DevicePasswordLessBuildVersion" in befehle[1]
assert sa.konto_hinweise("FAM\\patri", lambda b: "Local" if "Get-LocalUser" in b else "0") == []
assert sa.konto_hinweise("PB", lambda b: "") == []
ok("Assistent: Aufgaben-Schritt erkannt (auch Variante Update), „nur bei Anmeldung“ im Befehl; Hinweise bei "
   "Microsoft-Konto und „nur Windows Hello“")

# Merker auch nach Abbruch (Server-Ordner mit pg vorhanden): das Setup kann den Server vor einem Update anhalten
(tmp / "Server" / "pg").mkdir(parents=True)
gemerkt = []
echt_merken, echt_schritte = sa.merken, sa.schritte
sa.merken = lambda a_, programmordner=None: gemerkt.append(a_.ordner)
sa.schritte = lambda a_: [sa.Schritt("geht schief", "windows", ["Befehl"])]


def windows_fehler(b):
    raise sa.AssistentFehler("Zugriff verweigert")


try:
    erg = sa.ausfuehren(angaben(), melden=lambda t: None, windows=windows_fehler)
    assert not erg["gut"] and erg["fehler_nr"] == 1 and gemerkt == [str(tmp / "Server")], (erg, gemerkt)
finally:
    sa.merken, sa.schritte = echt_merken, echt_schritte
ok("Abgebrochene Einrichtung mit angelegtem Server: Server-Ordner.txt wird trotzdem geschrieben")

# Lebenszeichen: fehlt es, Aufgabe starten und warten; kommt keins, Fehler (vorher „Zustand prüfen: gut“)
from rohrlaser import server_betrieb as sb  # noqa: E402

echt_lz = sa.lebenszeichen
befehle.clear()
werte = iter([None, None, 4.0])
sa.lebenszeichen = lambda a_: next(werte)
try:
    zeilen = []
    sa.lebenszeichen_pruefen(angaben(), befehle.append, zeilen.append, warten_s=5, pause_s=0.01)
    assert befehle == ["Start-ScheduledTask -TaskName 'Rohrlaser-Server Dienst'"] and "läuft" in zeilen[-1], zeilen
    befehle.clear()
    sa.lebenszeichen = lambda a_: 2.0
    sa.lebenszeichen_pruefen(angaben(), befehle.append, lambda t: None)
    assert befehle == [], "frisches Lebenszeichen: nichts starten"
    sa.lebenszeichen = lambda a_: None
    try:
        sa.lebenszeichen_pruefen(angaben(), befehle.append, lambda t: None, warten_s=0.05, pause_s=0.01)
        raise AssertionError("fehlendes Lebenszeichen nicht als Fehler gemeldet")
    except sa.AssistentFehler as e:
        assert "kein Lebenszeichen" in str(e) and "Rohrlaser-Server Dienst" in str(e)
    sa.lebenszeichen = lambda a_: 500.0
    try:
        sa.lebenszeichen_pruefen(angaben(), lambda b: None, lambda t: None, warten_s=0.05, pause_s=0.01)
        raise AssertionError("altes Lebenszeichen nicht als Fehler gemeldet")
    except sa.AssistentFehler:
        pass
finally:
    sa.lebenszeichen = echt_lz
liste = sa.schritte(angaben())
assert liste[-1].art == "zustand" and liste[2].art == "daten" and sa.schritte(angaben(variante="update"))[-1].art == \
    "zustand"


class Con:
    def __init__(self, fehlt):
        self.fehlt = fehlt

    def __enter__(self):
        return self

    def __exit__(self, *x):
        return False

    def execute(self, sql, werte):
        name = werte[0].split(".")[-1]

        class R:
            def fetchone(_):
                return [None if name in self.fehlt else name]
        return R()


meldungen = []
assert not sb.tabellen_abwarten(lambda: Con({"server_anwesenheit"}), meldungen.append, pause_s=0, runden=3)
assert len(meldungen) == 1 and "server_anwesenheit" in meldungen[0] and "wartet" in meldungen[0], meldungen
assert sb.tabellen_abwarten(lambda: Con(set()), meldungen.append, pause_s=0, runden=1) and len(meldungen) == 1
ok("Zustand prüfen: ohne frisches Lebenszeichen Aufgabe Server-Dienst starten, sonst Fehler; Programmdaten-Schritt; "
   "Server-Dienst wartet auf fehlende Server-Tabellen statt Fehlerschleife")

# Adressen (Befund 4): Rechnername aus COMPUTERNAME, Auflösung im Funktionstest
def aufl(x):
    if x == "Brundiers":
        raise OSError("nicht gefunden")


assert sa.adressen_pruefen(["FAM_BRUNDIERS", "Brundiers", "192.168.1.5"], 5432, aufl) == \
    (["FAM_BRUNDIERS", "192.168.1.5"], ["Brundiers"])
assert sa.adressen_pruefen(["localhost"], 5432) == (["localhost"], [])
assert not [f for f in sa.pruefen(angaben(adressen=["FAM_BRUNDIERS"])) if f.startswith("Adresse")], "Unterstrich"
alt_env = os.environ.get("COMPUTERNAME")
os.environ["COMPUTERNAME"] = "FAM_BRUNDIERS"
try:
    assert sa.rechnername() == (sa.socket.gethostname() if os.name != "nt" else "FAM_BRUNDIERS")
finally:
    if alt_env is None:
        os.environ.pop("COMPUTERNAME")
    else:
        os.environ["COMPUTERNAME"] = alt_env
src = (HIER.parent / "programm" / "rohrlaser" / "server_assistent.py").read_text(encoding="utf-8")
assert 'os.environ.get("COMPUTERNAME"' in src and "name = rechnername()" in src
ok("Adressen: Rechnername aus COMPUTERNAME (mit Unterstrich erlaubt), nicht auflösbare Adressen erkannt")

fen = (HIER.parent / "programm" / "rohrlaser" / "fenster.py").read_text(encoding="utf-8")
teil = fen.split("def datenspeicher_anzeigen")[1].split("\n    def ")[0]
assert teil.count('"Mit dem Server verbinden …"') == 2 and "GESCHUETZT_VERBINDEN" in teil
ok("Datenbank-Dialog: „Mit dem Server verbinden …“ immer sichtbar, ohne Freischaltung mit Erklärung")

# Befund 7: „--server …“ endet nie stumm (Ausgabe zusätzlich in einer Datei, die Server.cmd bei Fehler zeigt)
prot = tmp / "befehl.txt"
os.environ["RL_BEFEHL_PROTOKOLL"] = str(prot)
alt_out, alt_err = sys.stdout, sys.stderr
try:
    code_falsch = sb.konsole_main(["gibt-es-nicht", "--ordner", str(tmp)])
    text_falsch = prot.read_text(encoding="utf-8")
    code_aus = sb.konsole_main(["status", "--ordner", str(tmp / "kein-server")])
    text_aus = prot.read_text(encoding="utf-8")
finally:
    sys.stdout, sys.stderr = alt_out, alt_err
    os.environ.pop("RL_BEFEHL_PROTOKOLL")
assert code_falsch == 2 and ("invalid choice" in text_falsch or "ungültige" in text_falsch), text_falsch
assert code_aus != 0 and text_aus.strip(), text_aus
cmd = (HIER.parent / "programm" / "installer" / "Server.cmd").read_text(encoding="utf-8")
assert "RL_BEFEHL_PROTOKOLL" in cmd and "type " in cmd and "setlocal" in cmd
ok("Befehle --server: falscher Befehl und Fehler stehen in der Ausgabe-Datei (Server.cmd zeigt sie), nie stumm")

# ------------------------------------------------------------------ Fenster: Wiederholen fragt neu
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from rohrlaser import server_assistent_fenster as saf  # noqa: E402

app = QApplication.instance() or QApplication([])
QMessageBox.warning = lambda *x: None
w = saf.Assistent(angaben())
w.f_konto.setText("FAM\\patri")
w.f_kpw.setText("1234")
assert w.f_kpw.isEnabled()
w.f_nurang.setChecked(True)
assert not w.f_kpw.isEnabled() and w.angaben().nur_angemeldet
w.f_nurang.setChecked(False)
seite = w.s_lauf
gestartet = []
seite.los = lambda a_, ab=1, faden=True: gestartet.append((ab, a_.konto, a_.konto_passwort, a_.nur_angemeldet))
w.ergebnis = dict(fehler_nr=nr_auf, schritte=[dict(zustand="Fehler", meldung="Der Benutzername oder das Kennwort "
                                                                           "ist falsch.")])
abfragen = []


def exec_ok(self):
    abfragen.append(self)
    assert "Kennwort ist falsch" in "".join(lb.text() for lb in self.findChildren(saf.QLabel))
    assert self.f_konto.text() == "FAM\\patri" and self.f_pw.text() == "", "altes Passwort nicht vorbelegt"
    self.f_konto.setText("MicrosoftAccount\\patri@example.org")
    self.f_pw.setText("Richtig-1")
    return QDialog.Accepted


saf.KontoAbfrage.exec = exec_ok
seite.wiederholen(faden=False)
assert len(abfragen) == 1 and gestartet == [(nr_auf, "MicrosoftAccount\\patri@example.org", "Richtig-1", False)], \
    gestartet
assert w.f_kpw.text() == "Richtig-1"
saf.KontoAbfrage.exec = lambda self: QDialog.Rejected
seite.wiederholen(faden=False)
assert len(gestartet) == 1, "Abbrechen startet nichts"


def exec_nur(self):
    self.f_nurang.setChecked(True)
    assert not self.f_pw.isEnabled()
    return QDialog.Accepted


saf.KontoAbfrage.exec = exec_nur
seite.wiederholen(faden=False)
assert gestartet[-1][0] == nr_auf and gestartet[-1][3] is True and w.f_nurang.isChecked()
abfragen.clear()
w.ergebnis = dict(fehler_nr=1, schritte=[])
saf.KontoAbfrage.exec = exec_ok
w.f_nurang.setChecked(False)
seite.wiederholen(faden=False)
assert not abfragen and gestartet[-1][0] == 1, "andere Schritte ohne Abfrage"
# Angaben ändern (Patrick 29.11.2026): zurück zur Seite des Schritts, danach weiter ab genau diesem Schritt
w2 = saf.Assistent(angaben())
w2.show()
w2.varianten.button(list(sa.VARIANTEN).index("benutzerdefiniert")).setChecked(True)
w2.s_lauf.los = lambda a_, ab=1, faden=True: gestartet.append(("los", ab))
for _ in range(10):
    if w2.currentPage() is w2.s_lauf:
        break
    w2.f_kpw.setText("x")
    w2.f_pw1.setText("Geheim-123")
    w2.f_pw2.setText("Geheim-123")
    w2.next()
assert w2.currentPage() is w2.s_lauf and gestartet[-1] == ("los", 1), (w2.currentId(), gestartet[-1])
liste2 = sa.schritte(w2.angaben())
nr2 = next(i for i, x in enumerate(liste2, 1) if x.befehl and x.befehl[0] == "aufgaben")
w2.ergebnis = dict(fehler_nr=nr2, schritte=[])
w2.angaben_aendern(nr2)
assert w2.currentId() == 5, w2.currentId()
w2.next()
w2.next()
assert w2.currentPage() is w2.s_lauf and gestartet[-1] == ("los", nr2), gestartet[-1]
assert saf.seite_fuer_schritt(liste2, 2) == 2 and saf.seite_fuer_schritt(liste2, 3) == 3
nr_fg = next(i for i, x in enumerate(liste2, 1) if x.titel.startswith("Freigabe"))
assert saf.seite_fuer_schritt(liste2, nr_fg) == 4
iss_ = (HIER.parent / "programm" / "installer" / "server.iss").read_text(encoding="utf-8")
assert "{autodesktop}" in iss_ and "Server-Assistent.cmd" in iss_
assert "--server-assistent" in (HIER.parent / "programm" / "installer" / "Server-Assistent.cmd").read_text()
ok("Fenster: „Angaben ändern …“ führt zur Seite des misslungenen Schritts, danach weiter ab diesem Schritt; "
   "Assistent ohne neues Setup (Desktop, Server-Assistent.cmd)")
ok("Fenster: Wiederholen ab Aufgabenplanung fragt Konto/Passwort neu (mit Windows-Meldung), Abbrechen startet "
   "nichts, „nur bei Anmeldung“ wählbar; andere Schritte ohne Abfrage")

# ------------------------------------------------------------------ Server-Setup: Dienst anhalten
iss = (HIER.parent / "programm" / "installer" / "server.iss").read_text(encoding="utf-8")
assert f'#define Dienst "{server_dienst.DIENST_NAME}"' in iss
vorbereiten = iss.split("function PrepareToInstall")[1].split("\nend;")[0]
assert vorbereiten.index("DienstAnhalten();") < vorbereiten.index("--server stoppen") \
    < vorbereiten.index("ResteBeenden();"), "erst Dienst, dann pg_ctl, dann Reste"
assert "'stop \"{#Dienst}\"'" in iss and "Code = 0" in iss
assert 'Parameters: "start ""{#Dienst}"""; Check: DienstWarAn' in iss
assert "$_.Path -like" in iss and "ExpandConstant('{app}')" in iss, "nur postgres.exe aus dem eigenen Programmordner"
ende = iss.split("procedure CurUninstallStepChanged")[1]
assert "not Merker()" in ende and "sc.exe" in ende and "DienstAnhalten();" in ende
ok("Server-Setup: Dienst „Rohrlaser-Datenbank“ vor dem Kopieren angehalten und danach wieder gestartet, Reste nur "
   "aus dem eigenen Ordner; Deinstallation ohne Merker trägt den Dienst aus")
print("alle Prüfungen bestanden")
