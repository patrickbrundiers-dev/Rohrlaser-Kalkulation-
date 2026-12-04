"""Zugangssystem Paket D (zugang_rechte.py, datenbank.schreibt, rollen.stufe): Einzelrechte in der Fachlogik.
Fälle R1–R14.

Deckt aus dem Auftrag Test 5 (Rechte im Backend, nicht nur in der Oberfläche) und Teile von Test 7 (keine
Rechteausweitung über lokale Einstellungen, verweigerte Zugriffe im Protokoll) ab. R1 ist die Prüfung „keine ändernde
Funktion ohne Recht“: jede @schreibt-Methode der Datenbank muss in zugang_rechte.METHODEN stehen.
Aufruf: python tests/test_zugang_rechte.py (mit PostgreSQL)
"""
import inspect
import os
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))
os.environ["ROHRLASER_ARBEITSPLATZ"] = "PRUEFPLATZ"
tmp = Path(tempfile.mkdtemp(prefix="zugang_rechte_"))
os.environ["APPDATA"] = str(tmp / "profil")

from rohrlaser import rollen as R  # noqa: E402
from rohrlaser import zugang_berechtigung as B  # noqa: E402
from rohrlaser import zugang_daten as D  # noqa: E402
from rohrlaser import zugang_protokoll as P  # noqa: E402
from rohrlaser import zugang_pruefstelle as PS  # noqa: E402
from rohrlaser import zugang_rechte as ZR  # noqa: E402
from rohrlaser.datenbank import ALLE_TABELLEN, Datenbank, KeinRecht, Lesemodus  # noqa: E402
from rohrlaser.zugang_anmeldung import Anmeldung  # noqa: E402

fehler = []
PW = "Pruef-Passwort-2026"


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


def verweigert(f, *a, **k):
    try:
        f(*a, **k)
    except KeinRecht as e:
        return str(e)
    return ""


db = Datenbank(tmp / "daten" / "rohrlaser.db")
an = Anmeldung(db, None)
for k, n, rolle in (("KS", "Kalkulator Standard", B.KALK_STANDARD), ("NL", "Nur Lesen", B.NUR_LESEN),
                    ("PR", "Produktion", B.MITARBEITER), ("AD", "Admin", B.ADMIN)):
    assert not R.benutzer_setzen(db, k, n, [R.KALKULATION])
    assert not R.zugang_setzen(db, k, passwort=PW)
    assert not D.konto_speichern(db, k, rollen=[rolle], plus=[], minus=[])
assert not D.konto_speichern(db, "PR", plus=["auftrag.sehen", "produktion.sehen", "produktion.bearbeiten"])
a0 = db.angebot_neu(dict(kunde="Becker GmbH (erfunden)", kundennr="10023"))


def r1():
    schreibende = sorted(n for n, m in inspect.getmembers(Datenbank, inspect.isfunction)
                         if getattr(m, "zugriff", "") == "schreibt")
    assert len(schreibende) > 60, len(schreibende)
    fehlt = [n for n in schreibende if n not in ZR.METHODEN]
    assert not fehlt, f"ändernde Funktionen ohne Recht: {fehlt}"
    ueberzaehlig = [n for n in ZR.METHODEN if n not in schreibende]
    assert not ueberzaehlig, f"Einträge ohne Funktion: {ueberzaehlig}"


fall("R1 jede ändernde Datenbankfunktion (@schreibt) hat ein Recht oder ist als Systemvorgang begründet", r1)


def r2():
    fehlt = [t.name for t in ALLE_TABELLEN if t.name not in ZR.TABELLEN]
    assert not fehlt, f"Tabellen ohne Recht: {fehlt}"
    namen = set()
    for r in list(ZR.TABELLEN.values()) + list(ZR.RECHTE_EINSTELLUNGEN.values()):
        if r:
            namen.add(r)
    for r in ZR.METHODEN.values():
        if isinstance(r, str):
            namen.add(r)
        elif isinstance(r, tuple):
            namen |= set(r)
    for paar in D.BEREICH_RECHTE.values():
        namen |= set(paar)
    unbekannt = sorted(n for n in namen if n not in B.RECHT)
    assert not unbekannt, unbekannt


fall("R2 jede Stammdatentabelle hat ein Recht; alle genannten Rechte stehen im Katalog", r2)


def r3():
    assert an.anmelden("KS", PW).ok
    a = db.angebot_neu(dict(kunde="Test", kundennr="1"))
    db.angebot_aendern(a, "kunde", "Test 2")
    db.position_neu(a, dict(pos=1, artikel="X", laenge=100, stueck=1))
    assert "Angebote löschen" in verweigert(db.angebot_loeschen, a)
    assert "Maschinenparameter" in verweigert(db.neu, "maschinen", {})
    assert "Materialstammdaten" in verweigert(db.neu, "werkstoffe", {})
    assert "Benutzer verwalten" in verweigert(db.einstellung_setzen, "benutzer_rollen", {})
    db.einstellung_setzen("ansicht_thema", "hell")          # Ansicht: frei
    p = D.protokoll_lesen(db, aktion=P.ZUGRIFF_VERWEIGERT)
    assert p and p[-1]["benutzer"] == "KS" and p[-1]["objekt"] == "einstellung_setzen"
    an.abmelden()


fall("R3 Kalkulator Standard: Angebote ja, löschen/Maschinen/Material/Benutzer nein; Ablehnung im Protokoll", r3)


def r14():
    from rohrlaser import normteil_katalog as NK
    werte = dict(kategorie="Schraube", normfamilie="Werk", normnummer="TEST-RECHT")
    assert an.anmelden("KS", PW).ok
    try:
        NK.familie_speichern(db, werte)
        raise AssertionError("Kalkulator Standard ohne Materialstammdaten darf den Normteilkatalog nicht ändern")
    except NK.KatalogFehler as e:
        assert "Kein Recht" in str(e), e
    assert not NK.familien(db)
    an.abmelden()
    assert an.anmelden("AD", PW).ok
    assert NK.familie_speichern(db, werte)[1] and len(NK.familien(db)) == 1
    an.abmelden()


fall("R14 Normteilkatalog (schreibt direkt): nur mit Materialstammdaten-Recht, sonst KatalogFehler", r14)


def r4():
    assert an.anmelden("KS", PW).ok
    liste = R.benutzer(db)
    liste["KS"]["zg"]["rollen"] = [B.SYSTEMADMIN]
    assert verweigert(db.einstellung_setzen, "benutzer_rollen", liste), "sich selbst zum Admin machen geht nicht"
    assert D.konten(db)["KS"]["rollen"] == [B.KALK_STANDARD]
    assert verweigert(D.konto_speichern, db, "KS", rollen=[B.SYSTEMADMIN])
    assert verweigert(db.einstellung_setzen, "rollen_rechte", {})
    an.abmelden()


fall("R4 keine Rechteausweitung über lokale Einstellungen (benutzer_rollen, rollen_rechte)", r4)


def r5():
    assert an.anmelden("NL", PW).ok
    assert isinstance(KeinRecht("x"), Lesemodus), "die Oberfläche behandelt es wie den Lesemodus"
    assert verweigert(db.angebot_aendern, a0, "kunde", "X")
    assert verweigert(db.angebot_neu, dict(kunde="Y"))
    assert verweigert(db.position_neu, a0, {})
    assert R.stufe(db, R.B_ANGEBOTE) == R.SEHEN and R.stufe(db, R.B_AV) == R.SEHEN
    an.abmelden()


fall("R5 Nur Lesen: jede Änderung am Angebot abgelehnt, überall nur sehen", r5)


def r6():
    assert an.anmelden("PR", PW).ok
    assert R.stufe(db, R.B_PRODUKTION) == R.BEARBEITEN
    assert R.stufe(db, R.B_AUFTRAEGE) == R.SEHEN
    assert R.stufe(db, R.B_AV) == R.KEIN and R.stufe(db, R.B_ANGEBOTE) == R.KEIN
    assert not R.darf(db, R.B_QS)
    try:
        R.pruefen(db, R.B_AV)
        raise AssertionError("AV bearbeiten müsste abgelehnt werden")
    except R.RechteFehler:
        pass
    an.abmelden()


fall("R6 alte Bereichsprüfungen (rollen.stufe/pruefen) lesen die Einzelrechte der Sitzung", r6)


def r7():
    assert an.anmelden("KS", PW).ok
    with ZR.systemvorgang():
        db.einstellung_setzen("rollen_rechte", {})         # z. B. Admin-Vorgaben übernehmen
    assert verweigert(db.einstellung_setzen, "rollen_rechte", {})
    an.sperren()
    assert "gesperrt" in verweigert(db.angebot_aendern, a0, "kunde", "Z")
    assert verweigert(db.position_neu, a0, {})
    an.abmelden()


fall("R7 Systemvorgang (Abgleich, Admin-Vorgaben) ohne Benutzerrecht; gesperrte Sitzung ändert nichts", r7)


def r8():
    assert an.anmelden("KS", PW).ok
    assert verweigert(db.angebot_loeschen, a0)
    with ZR.systemvorgang():
        D.konto_speichern(db, "KS", plus=["angebot.loeschen"])
    assert an.auffrischen() and "angebot.loeschen" in an.sitzung.rechte
    b = db.angebot_neu(dict(kunde="Wegwerf"))
    db.angebot_loeschen(b)
    with ZR.systemvorgang():
        D.konto_speichern(db, "KS", status="gesperrt")
    assert not an.auffrischen() and not an.angemeldet(), "gesperrtes Konto: Sitzung endet"
    with ZR.systemvorgang():
        D.konto_speichern(db, "KS", status="aktiv", plus=[])


fall("R8 geänderte Rechte gelten sofort; gesperrtes Konto beendet die Sitzung", r8)


def r9():
    assert an.anmelden("AD", PW).ok
    assert verweigert(db.neu, "maschinen", {}) == "", "Administrator ändert Maschinen"
    assert not verweigert(db.einstellung_setzen, "benutzer_rollen", R.benutzer(db))
    an.abmelden()


fall("R9 Administrator: Stammdaten und Benutzer ändern erlaubt", r9)


def r10():
    an.abmelden()
    assert PS.AKTUELL is not None and an.sitzung is None
    assert R.stufe(db, R.B_ANGEBOTE) == R.SEHEN, "abgemeldet: bis zur nächsten Anmeldung nur sehen"


fall("R10 nach dem Abmelden gilt nicht das Kürzel des Arbeitsplatzes, sondern nur sehen", r10)


def r11():
    s = PS.AKTUELL.sitzungen
    s.anlegen("EW-1", "ENTWICKLER", "Entwickler", (B.ENTWICKLER,), frozenset(B.NAMEN), True)
    assert not verweigert(ZR.pruefen, db, "neu", ("maschinen", {}), fehler=KeinRecht)
    assert not verweigert(ZR.pruefen, db, "einstellung_setzen", ("benutzer_rollen", {}), fehler=KeinRecht)
    assert R.stufe(db, R.B_QS) == R.BEARBEITEN
    s.beenden()


fall("R11 Entwickler: alles erlaubt", r11)


def r12():
    assert ZR.rechte_fuer(db, "neu", ("unbekannte_tabelle",)) == (ZR.UNBEKANNT,)
    assert ZR.rechte_fuer(db, "ergebnis_speichern") == ()
    assert ZR.rechte_fuer(db, "stammdaten_ersetzen") == ("daten.import", "system.einstellungen")
    assert ZR.rechte_fuer(db, "einstellung_setzen", ("fenster_geometrie",)) == ()


fall("R12 Zuordnung: unbekannte Tabelle nur mit Systemeinstellungen, Rechenergebnis frei, Import braucht beides", r12)


def r13():
    neu = set(B.NAMEN)
    for r in ("av.sehen", "produktion.sehen", "qs.sehen", "versand.sehen"):
        assert r in neu and r in B.rollen_rechte(B.NUR_LESEN) and r in B.rollen_rechte(B.ADMIN)
    tab = R.rechte(db)
    neu_ = D.umrechnen([R.WERKSTATT], tab)
    r = B.wirksame_rechte(neu_["rollen"], neu_["plus"], neu_["minus"])
    assert "produktion.sehen" in r and "av.sehen" not in r


fall("R13 Sehen-Rechte je Auftragsbereich; Umrechnung der Werkstatt ohne AV", r13)

db.schliessen()
if fehler:
    print("FEHLER:", *fehler, sep="\n  ")
    sys.exit(1)
print("OK: Zugangssystem Paket D (Einzelrechte in der Fachlogik)")
