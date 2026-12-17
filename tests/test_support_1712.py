"""Supportpaket Patrick 17.12.2026 17:45 (PC 0.9.728 bis 17:14, danach 0.9.753):

M1 Rechenmerker: um 13:04 „database or disk is full“, danach blieb der Merker bis zum Programmende (17:14) aus –
   über vier Stunden jede Rechnung neu. Jetzt prüft das Hauptfenster alle 5 Minuten (speicher_pruefen): ist wieder
   genug Platz, ist der Merker wieder an; vorher einmal ein Hinweis in der Statuszeile.
M2 Datei beim Öffnen „disk full“ (14.12. A254.db „Datei nicht nutzbar“): wurde als beschädigt gelöscht und ersetzt.
   Jetzt: Datenträger voll, Datei bleibt.
E1 Programmende: Abgleich, Cache, Sicherung beim Beenden liefen ohne Abschnitt; jedes Programmende stand im tempo.log
   als „Hänger seit 10 s“ mit Ort und letztem Klick von vorher (17:14 „Ins Angebot übernehmen“), ohne Dauer. Jetzt
   Abschnitte „Beenden: …“ und eine Zeile „Messung Programmende“.

Aufruf: python tests/test_support_1712.py
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import dauermerker, tempo  # noqa: E402


def ok(text):
    print("OK    ", text)


def platz(gb):
    return lambda _pfad: SimpleNamespace(free=int(gb * 1024 ** 3))


# ---------------------------------------------------------------- M1 Merker nach vollem Datenträger wieder an
with tempfile.TemporaryDirectory() as t:
    dauermerker.einrichten(Path(t) / "Rechenmerker")
    try:
        assert dauermerker.nach_voll_pruefen(platz(0.1)) is None          # nie voll gewesen: nichts zu tun
        dauermerker._voll_melden(Path(t) / "Rechenmerker" / "Angebote" / "A241.db")
        assert dauermerker._aus and dauermerker.voll() and dauermerker._datei(241) is None
        text, fehler = dauermerker.nach_voll_pruefen(platz(0.2))
        assert fehler and "Datenträger voll" in text and "0,2 GB frei" in text, text
        assert dauermerker.nach_voll_pruefen(platz(0.2)) is None          # derselbe Ausfall nur einmal gemeldet
        assert dauermerker._aus
        text, fehler = dauermerker.nach_voll_pruefen(platz(5))
        assert not fehler and "wieder an" in text, text
        assert not dauermerker._aus and dauermerker._datei(241) is not None
        assert dauermerker.voll()                                         # Diagnose weiß weiter: es war voll
        assert dauermerker.nach_voll_pruefen(platz(5)) is None
        # Ablegen und Lesen wie vorher
        s = dauermerker.schluessel("probe", 1)
        dauermerker.ablegen("Probe", s, {"wert": 42}, angebot=241)
        dauermerker.leeren()
        dauermerker._dateien.clear()            # aus der Datei lesen, nicht aus dem Puffer
        assert dauermerker.holen("Probe", s, angebot=241) == {"wert": 42}
        # Ausfall wegen kaputter allgemeiner Datei bleibt aus, auch mit Platz
        dauermerker._voll_melden(Path(t) / "x.db")
        dauermerker._datei_fehler(Path(t) / "Rechenmerker" / dauermerker.DATEI, "Datei nicht nutzbar")
        assert dauermerker.nach_voll_pruefen(platz(5)) is None and dauermerker._aus
    finally:
        dauermerker.einrichten(None)
ok("Rechenmerker nach „Datenträger voll“: einmal Hinweis, mit wieder 1 GB frei wieder an (nicht bis Programmende aus)")

# ---------------------------------------------------------------- M2 disk full beim Öffnen: Datei bleibt
with tempfile.TemporaryDirectory() as t:
    wurzel = Path(t) / "Rechenmerker"
    dauermerker.einrichten(wurzel)
    try:
        pfad = wurzel / "Angebote" / "A254.db"
        pfad.parent.mkdir(parents=True)
        con = sqlite3.connect(pfad)
        con.execute("CREATE TABLE probe (x)")
        con.close()
        d = dauermerker._Datei(pfad, 254)
        alt = d._einrichten

        def voll(_con):
            raise sqlite3.OperationalError("database or disk is full")
        d._einrichten = voll
        assert d.oeffnen() is None
        con = sqlite3.connect(pfad)
        assert con.execute("SELECT name FROM sqlite_master WHERE name='probe'").fetchone(), "Datei ersetzt"
        con.close()
        assert pfad not in dauermerker._kaputt and dauermerker._voll_aus
        d._einrichten = alt
    finally:
        dauermerker.einrichten(None)
ok("„disk full“ beim Öffnen einer Merkerdatei: Datenträger voll, Datei nicht als beschädigt ersetzt")

# ---------------------------------------------------------------- E1 Programmende messen
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import fenster, fenster_merken, teilen, werkzeugleiste_qt  # noqa: E402

aufrufe = []


class Db:
    nur_lesen = False
    server = None

    def __init__(self, fehler=None):
        self.fehler = fehler

    def sicherungen(self, zusatz=None):
        aufrufe.append(("sicherung", zusatz))
        return [Path("x.db")], self.fehler


alt = (teilen.aktiv, fenster_merken.sitzung_merken, werkzeugleiste_qt.zustand_merken)
teilen.aktiv = lambda db: False
fenster_merken.sitzung_merken = lambda f: aufrufe.append("sitzung")
werkzeugleiste_qt.zustand_merken = lambda f: aufrufe.append("leiste")
try:
    stub = SimpleNamespace(stumm=False, db=Db())
    schritte = []
    assert fenster.Hauptfenster._beenden_schritte(stub, schritte) is True
    assert aufrufe == ["sitzung", "leiste", ("sicherung", "beenden")], aufrufe
    assert all(n.startswith("Beenden: ") for n, _ in schritte)

    # Hänger während des Beendens: Zeile nennt den laufenden Schritt statt nur den letzten Klick
    w = tempo.Waechter(None, schreiben=lambda _t: None)
    w.letzte_bedienung = "Klick „Ins Angebot übernehmen“"
    with tempo.abschnitt("Programm beenden"):
        with tempo.abschnitt("Beenden: Sicherung"):
            text = w.haenger_pruefen(jetzt=w._zuletzt + 11)
    assert "läuft: Programm beenden › Beenden: Sicherung" in text, text

    # Messzeile Programmende im tempo.log-Format, auswerten() zählt sie unter Messungen
    with tempfile.TemporaryDirectory() as t:
        import logging
        h = logging.FileHandler(Path(t) / tempo.DATEI, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        tempo._log.handlers = [h]
        tempo._log.setLevel(logging.INFO)
        try:
            zeile = tempo.messung("Programmende", 12.3, "Abschnitte: " + tempo._abschnitte_text(
                [("Beenden: Sicherung", 11.0), ("Beenden: Fenster merken", 0.2)]))
        finally:
            h.close()
            tempo._log.handlers = []
        assert zeile == "Messung Programmende 12.3 s | Abschnitte: Beenden: Sicherung 11.0 s; Beenden: Fenster " \
                        "merken 0.2 s", zeile
        m = tempo.messungen(t)
        assert m and m[-1][1] == "Programmende" and m[-1][2] == 12.3, m
    quelle = Path(fenster.__file__).read_text(encoding="utf-8")
    assert 'tempo.messung("Programmende"' in quelle and 'tempo.abschnitt("Programm beenden")' in quelle
finally:
    teilen.aktiv, fenster_merken.sitzung_merken, werkzeugleiste_qt.zustand_merken = alt
ok("Programmende: Schritte als „Beenden: …“, Hänger nennt den Schritt, Zeile „Messung Programmende“ im tempo.log")

print("Alle Prüfungen bestanden.")
