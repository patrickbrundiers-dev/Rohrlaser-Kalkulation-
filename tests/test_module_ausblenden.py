"""Ausgeschaltete Module sind unsichtbar (Auftrag A-2026-004 Ergänzung A, Patrick 03.12.2026, Pakete M2/M3).

Testmatrix A.5 je Schalter (alle Funktionen aus funktionen.FUNKTIONEN und alle Bereiche aus funktionen.BEREICHE):
  aktiviert                   alle Einstiege wie vorher
  deaktiviert (Sitzung)       kein Reiter, keine Aktion (auch nicht grau), keine Einstellungsseite/-zeile, kein Treffer
                              in der Befehlssuche
  deaktiviert, Neustart       Beispiel aus A.6: Aufträge und Lager aus, kein Einstieg mit „Aufträge“ oder „Lager“
  wieder aktiviert            dieselben Einstiege wie vorher, Daten unverändert
  direkter Aufruf             Seite zeigen, Kürzel, Einstellung zeigen, Kundenbereich: tut nichts, kein halbes Fenster
  ohne Recht, Modul an        Rechte greifen weiter (Reiter weg)
  andere Module               bleiben sichtbar
Eine Quelle: funktionen.an (Einstellungen, Vorgaben, Abhängigkeit Reststücke → Lager)."""
import re
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
sys.path.insert(0, str(HIER))

import beispiel_angebot  # noqa: E402
import modul_rundgang as rg  # noqa: E402 – startet QApplication ohne Bildschirm
from rohrlaser import aktionen, anfragen_anzeige, befehlspalette, einstellungen_ordnung as ordnung  # noqa: E402
from rohrlaser import funktionen, rollen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.stammdaten import EINSTELLUNG  # noqa: E402

app = rg.app


def ok(text):
    print("OK    ", text)


# ---------------------------------------------------------------- 1. Zentrale Konfiguration (ohne Fenster)
class Einst:
    def __init__(self, **w):
        self.w = w

    def einstellung(self, name):
        return self.w.get(name)


assert funktionen.an(funktionen.LAGER, None) and funktionen.an(funktionen.AUFTRAEGE, None)     # ohne Datenbank: an
leer = Einst()
assert not funktionen.an(funktionen.LAGER, leer) and not funktionen.an(funktionen.RESTE, leer)   # Vorgabe nein
assert all(funktionen.an(b.name, leer) for b in funktionen.BEREICHE if b.vorgabe == "ja")
assert not funktionen.an(funktionen.RESTE, Einst(reste_aktiv="ja"))                  # Reststücke nur mit Lager
assert funktionen.an(funktionen.RESTE, Einst(reste_aktiv="ja", lager_aktiv="ja"))
assert not funktionen.an(funktionen.ANFRAGEN, Einst(anfragen_verwaltung="nein"))
for b in funktionen.BEREICHE:           # gleiche Einstellung, gleiche Vorgabe, auf der Seite Funktionen schaltbar
    assert b.name in EINSTELLUNG and EINSTELLUNG[b.name].vorgabe == b.vorgabe, b.name
    assert b.name in funktionen.VORHANDEN and "e_funktionen" in ordnung.seiten_von(b.name), b.name
assert set(funktionen.REITER.values()) <= set(funktionen.SCHALTER)
assert set(funktionen.EINSTELLUNG_ZU) <= set(EINSTELLUNG), set(funktionen.EINSTELLUNG_ZU) - set(EINSTELLUNG)
for a in aktionen.AKTIONEN:             # jede Funktionsbindung nennt einen echten Schalter
    for n in (a.funktion if isinstance(a.funktion, tuple) else (a.funktion,) if a.funktion else ()):
        assert n in funktionen.SCHALTER, (a.id, n)
aus = Einst(lager_aktiv="nein", auftraege_aktiv="nein")
assert not funktionen.reiter_an("lager", aus) and not funktionen.reiter_an("produktion", aus)
assert funktionen.reiter_an("angebote", aus) and funktionen.reiter_an("versand", aus)
assert not funktionen.einstellung_an("produktionsschritte", aus) and not funktionen.einstellung_an("fuellteile", aus)
assert not funktionen.seite_an("e_lager", aus)              # nur noch der Schalter: Seite weg (steht auf Funktionen)
assert funktionen.seite_an("e_fertigung", aus)              # Laser-Einstellungen bleiben, nur die Zeilen der Aufträge weg
assert funktionen.einstellung_zeigen(funktionen.LAGER, "e_funktionen", aus)
assert not funktionen.einstellung_zeigen(funktionen.LAGER, "e_lager", aus)
ok("Eine Quelle funktionen.an: Bereiche mit Vorgaben, Reststücke nur mit Lager, Reiter, Seiten, Einstellungen")

# ---------------------------------------------------------------- 2. Fenster: Sitzung
basis = Path(tempfile.mkdtemp())
db = Datenbank(basis / "rohrlaser.db")
db.einstellung_setzen("passwort", "")
db.einstellung_setzen("benutzer_kuerzel", "PB")
SCHALTER = [x.name for x in funktionen.FUNKTIONEN] + [b.name for b in funktionen.BEREICHE]
for n in SCHALTER:
    db.einstellung_setzen(n, "ja")
angebot_id = beispiel_angebot.anlegen(db)
f = rg.fenster(db, basis)
f.einstellungen.felder          # alle Einstellungsseiten bauen (sonst filtern sie erst beim Zeigen)
voll = rg.einsammeln(f)
assert ("Reiter", "Lager") in voll and ("Reiter", "Aufträge") in voll and ("Reiter", "Anfragen") in voll
assert ("Aktion", "Lager") in voll and ("Einstellung", "Lager") in voll
VERGLEICH = ("Reiter", "Menü", "Aktion", "Einstellung")          # Startseite zählt Uhrzeit/Zahlen, nicht vergleichen


def stabil(eintraege):
    return {k for k in eintraege if k[0] in VERGLEICH or (k[0] == "Palette" and not k[1].startswith("Knopf"))}


def zeilen_sichtbar(name):
    """Sichtbare Zeilen der Einstellung name auf ihren Themenseiten (nicht Funktionen)."""
    aus = []
    for w in f.einstellungen.seiten:
        if w.schluessel == "e_funktionen":
            continue
        for e, form, zeile, _ in w.zeilen:
            if e.name == name and form.isRowVisible(zeile):
                aus.append(w.schluessel)
    return aus


for n in SCHALTER:
    db.einstellung_setzen(n, "nein")
    f.funktionen_anwenden()
    app.processEvents()
    jetzt = rg.einsammeln(f)
    # keine graue Aktion „ausgeschaltet“ (Ergänzung A: weg, nicht grau)
    grau = [k for k, v in jetzt.items() if v.startswith("grau:")]
    assert not grau, (n, grau)
    # Reiter des Schalters weg, direkter Aufruf zeigt nichts
    for attr, zu in funktionen.REITER.items():
        if zu != n or not hasattr(f, attr):
            continue
        w = getattr(f, attr)
        assert not f.reiter.isTabVisible(f.reiter.indexOf(w)), (n, attr)
        vorher = f.reiter.currentWidget()
        assert aktionen._seite_zeigen(f, attr) is None and f.reiter.currentWidget() is vorher, (n, attr)
    # Aktionen mit dieser Funktion oder auf eine ausgeschaltete Seite: nicht sichtbar
    for a in aktionen.AKTIONEN:
        namen = a.funktion if isinstance(a.funktion, tuple) else (a.funktion,)
        if a.funktion and all(x == n or not funktionen.an(x) for x in namen):
            assert not aktionen.sichtbar(a), (n, a.id)
        if a.id in aktionen.SEITE and funktionen.REITER.get(aktionen.SEITE[a.id]) == n:
            assert not aktionen.sichtbar(a), (n, a.id)
    # Einstellungen des Schalters: keine Zeile, keine Seite, kein Treffer in der Befehlssuche, kein direkter Aufruf
    titel = {e.titel for e in befehlspalette.eintraege(f) if e.art == "Einstellung"}
    eigene = [x for x, zu in funktionen.EINSTELLUNG_ZU.items() if zu == n]
    for x in eigene:
        assert not zeilen_sichtbar(x), (n, x, zeilen_sichtbar(x))
        assert EINSTELLUNG[x].titel not in titel, (n, x)
        assert f.einstellung_zeigen(x) is None, (n, x)
    fu = funktionen.FUNKTION.get(n)
    for s in (fu.seiten if fu else ()):
        assert s not in ordnung.SEITE or ("Einstellung", ordnung.SEITE[s].titel) not in jetzt, (n, s)
    assert EINSTELLUNG[n].titel in titel or n not in EINSTELLUNG, n        # der Schalter selbst bleibt (Funktionen)
    # andere Module unverändert: Angebote, Kunden, Einstellungen bleiben
    assert ("Reiter", "Angebote") in jetzt and ("Reiter", "Kunden") in jetzt
    # wieder an: dieselben Einstiege wie vorher
    db.einstellung_setzen(n, "ja")
    f.funktionen_anwenden()
    app.processEvents()
    wieder = rg.einsammeln(f)
    fehlt, neu = stabil(voll) - stabil(wieder), stabil(wieder) - stabil(voll)
    assert not fehlt and not neu, (n, sorted(fehlt)[:5], sorted(neu)[:5])
assert db.angebot(angebot_id) is not None and len(db.positionen(angebot_id)) == len(beispiel_angebot.POSITIONEN)
ok(f"{len(SCHALTER)} Schalter in der Sitzung: aus = Reiter, Aktionen, Seiten, Zeilen und Treffer weg (nicht grau), "
   "direkter Aufruf tut nichts; wieder an = alles wie vorher, Daten unverändert")

# Einzelheiten der Lücken L1-L11 (M1-Bericht)
db.einstellung_setzen(funktionen.AUFTRAEGE, "nein")
f.funktionen_anwenden()
kb = f.kunden
assert kb.aktion("auftraege") is None
assert not f.kunden_aktionen["auftraege"].isVisible()
assert all(kb.nav.item(i).isHidden() == (kb.nav.item(i).data(0x0100) == "auftraege") for i in range(kb.nav.count()))
assert not kb.profil.reiter.isTabVisible(4) and not kb.profil.kacheln.kacheln["auftraege"].isVisibleTo(kb.profil)
assert not f.start.auftrag_kacheln.isVisibleTo(f.start)
db.einstellung_setzen(funktionen.AUFTRAEGE, "ja")
f.funktionen_anwenden()
assert f.kunden_aktionen["auftraege"].isVisible() and kb.profil.reiter.isTabVisible(4)
db.einstellung_setzen("funktion_materialanfrage", "nein")
f.funktionen_anwenden()
assert not f.kuerzel_aktionen["material"].isVisible() and f.kuerzel("material") is False
db.einstellung_setzen("funktion_materialanfrage", "ja")
f.funktionen_anwenden()
assert f.kuerzel_aktionen["material"].isVisible()
db.einstellung_setzen(funktionen.AUSTAUSCH, "nein")         # Codex-Befund #789: auch Knöpfe bei Auftrag und Kunde
f.funktionen_anwenden()
assert f.auftraege.knopf["austausch"].isHidden() and kb.profil.knopf_austausch.isHidden()
vorher = f.reiter.currentWidget()
assert f.austausch_zeigen(kundennr="10001") is None and f.reiter.currentWidget() is vorher
db.einstellung_setzen(funktionen.AUSTAUSCH, "ja")
f.funktionen_anwenden()
assert not f.auftraege.knopf["austausch"].isHidden() and not kb.profil.knopf_austausch.isHidden()
db.einstellung_setzen(funktionen.ANFRAGEN, "nein")
f.funktionen_anwenden()
assert not f.start.anfragen.karte.isVisibleTo(f.start) and not f.start.anfragen_kacheln.isVisibleTo(f.start)
assert not anfragen_anzeige.an(db)
db.einstellung_setzen(funktionen.ANFRAGEN, "ja")
f.funktionen_anwenden()
assert anfragen_anzeige.an(db)
ok("Kunden: „Aufträge des Kunden“ (Menü, Bereich, Reiter, Kacheln) weg; Kürzel Materialanfrage; Anfragen-Karte und "
   "Anzeige über der Taskleiste")

# ohne Recht, Modul an: Rechte greifen weiter
echt = rollen.darf
try:
    rollen.darf = lambda d, bereich, *a, **k: bereich != rollen.B_AUFTRAEGE and echt(d, bereich, *a, **k)
    f.rechte_anwenden()
    assert funktionen.an(funktionen.AUFTRAEGE) and not f.reiter.isTabVisible(f.reiter.indexOf(f.auftraege))
finally:
    rollen.darf = echt
f.rechte_anwenden()
assert f.reiter.isTabVisible(f.reiter.indexOf(f.auftraege))
ok("Modul an, Benutzer ohne Recht: Reiter bleibt weg (Rechte zusätzlich)")
rg.schliessen(f)

# ---------------------------------------------------------------- 3. Neustart: Beispiel aus A.6 (Aufträge und Lager aus)
db.einstellung_setzen(funktionen.AUFTRAEGE, "nein")
db.einstellung_setzen(funktionen.LAGER, "nein")
f = rg.fenster(db, basis)
jetzt = rg.einsammeln(f)
schalter_titel = {EINSTELLUNG[n].titel for n in funktionen.SCHALTER if n in EINSTELLUNG}
# erlaubt: die Schalter selbst (Seite Funktionen) und fremde Begriffe, die das Wort nur enthalten;
# „Produktionsstatus“ zeigt mit Fertigung an die Seite Fertigung, „Rohrlaser Auslastung“ ist das Auslastungsprogramm
ERLAUBT = re.compile(r"Lagerzins|Zwischenlager|Beauftragt|Rahmenauftr|Auftragsbest|Auftragschance|Auftragswert|"
                     r"je Auftrag|Auftragsnummer|Produktionsdaten|Produktionsstatus|Rohrlaser Auslastung")
spuren = sorted(k for k in jetzt
                if re.search(r"\bLager\b|\bAufträge\b|\bAuftrag übergeben\b|^Produktion|Auswertungen\b", k[1])
                and not any(t in k[1] for t in schalter_titel) and not ERLAUBT.search(k[1]))
assert not spuren, spuren
assert not f.reiter.isTabVisible(f.reiter.indexOf(f.lager)) and not f.reiter.isTabVisible(f.reiter.indexOf(f.auftraege))
assert ("Reiter", "Angebote") in jetzt and ("Reiter", "Versand") in jetzt         # andere Module bleiben
rg.schliessen(f)
ok("Neustart mit Aufträge und Lager aus: keine Spur in Reitern, Menüs, Aktionen, Startseite, Leiste, Befehlssuche, "
   "Einstellungen")
