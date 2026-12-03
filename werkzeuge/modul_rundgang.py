"""Modul-Rundgang (Auftrag A-2026-004, Ergänzung A, Paket M1, 03.12.2026). Nur Entwicklung, ändert nichts am Programm.

Startet das echte Hauptfenster ohne Bildschirm einmal mit allen Modulen an und danach je Schalter einmal mit genau
diesem Schalter aus (wie nach einem Neustart). Gesammelt werden alle sichtbaren Einstiege:
  Reiter        Seitenleiste / Hauptreiter (sichtbar)
  Menü          Menüpunkte der Menüleiste (sichtbar; grau = sichtbar, aber gesperrt)
  Palette       Ziele der Befehlssuche (befehlspalette.eintraege: Reiter, Befehle, Knöpfe, Einstellungen)
  Aktion        Aktionsbibliothek (aktionen.AKTIONEN, die aktionen.sichtbar zeigt; mit Sperrgrund)
  Start         Beschriftungen und Knöpfe der Startseite
  Leiste        Knöpfe der Werkzeugleiste „Meine Werkzeugleiste“
  Einstellung   Seiten der Einstellungen (funktionen.seite_an)
Ein Einstieg, der bei ausgeschaltetem Schalter noch sichtbar ist und ein Schlagwort des Moduls trägt, wird als
Verdacht gemeldet; „grau“ heißt sichtbar, aber gesperrt (Ergänzung A verlangt: ganz weg). Die Schlagworte stehen in
SCHLAGWORTE bzw. kommen aus funktionen.FUNKTIONEN (Titel, Reiter, Datei-Menü). Verdachte sind von Hand zu prüfen.

Aufruf (nicht als root, braucht PostgreSQL):
  python werkzeuge/mit_pg.py -- python werkzeuge/modul_rundgang.py AUSGABE.md [--nur funktion_fracht,lager_aktiv]
"""
import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QLocale  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel  # noqa: E402

QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
app = QApplication.instance() or QApplication([])

from rohrlaser import aktionen, befehlspalette, einstellungen_ordnung, funktionen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

# Schalter außerhalb von funktionen.FUNKTIONEN: (Einstellung, Wert „an“, Wert „aus“, Schlagworte)
EINZEL = {
    "auftraege_aktiv": ("ja", "nein", ("Auftrag", "Aufträge", "Produktion", "Auswertung", "Rahmenauftr")),
    "versand_aktiv": ("ja", "nein", ("Versand", "Palettenschein", "Lieferschein")),
    "fertigung_aktiv": ("ja", "nein", ("Fertigung",)),
    "lager_aktiv": ("ja", "nein", ("Lager",)),
    "reste_aktiv": ("ja", "nein", ("Reste", "Reststück", "Restelager")),
    "anfragen_verwaltung": ("ja", "nein", ("Anfragen", "Outlook")),
    "rahmen_aktiv": ("ja", "nein", ("Rahmenauftr", "Abruf")),
    "austausch_aktiv": ("ja", "nein", ("Austausch",)),
}
# zusätzliche Schlagworte je Funktion (Titel allein trifft nicht alles)
SCHLAGWORTE = {
    "funktion_fracht": ("Fracht",),
    "funktion_zukauf": ("Zukauf",),
    "funktion_materialanfrage": ("Materialanfrage",),
    "funktion_auslastung": ("Auslastung",),
    "funktion_schweissen": ("Schweiß",),
    "funktion_blech": ("Blech",),
    "funktion_reklamation": ("Reklamation",),
    "funktion_etiketten": ("Etikett",),
    "funktion_ab": ("Auftragsbestätigung",),
    "funktion_nachkalkulation": ("Nachkalkulation",),
    "funktion_muster": ("Muster",),
    "funktion_abruf": ("Abruf", "Rahmen"),
    "funktion_angebot_mail": ("per E-Mail", "Versand bestätigen"),
    "funktion_nachfassen": ("Nachfassen",),
    "funktion_wiedervorlage": ("Wiedervorlage",),
    "funktion_simulator": ("Simulator",),
    "funktion_vergleich": ("Angebotsvergleich",),
    "funktion_chance": ("Auftragschance",),
    "funktion_onlinepreise": ("Online-Preis", "Onlinepreis"),
    "funktion_teuerung": ("Teuerung",),
    "funktion_erp_preise": ("ERP-Preis", "Preise aus ERP", "Materialpreise aus"),
    "funktion_knick_steck": ("Knickrahmen", "Steckverbindung"),
    "funktion_lernen": ("Lernzentrale", "Lernen"),
    "funktion_co2": ("CO₂", "CO2"),
    "funktion_schnellpreis": ("Schnellpreis",),
    "funktion_maschinenvergleich": ("Maschinenvergleich",),
    "funktion_preis_hinweise": ("Preis-Hinweis", "Preishinweis", "Termin-Hinweis"),
    "funktion_regelvorschlaege": ("Regelvorschl", "Vorschläge aus Hand"),
    "funktion_zukauf_stamm": ("Artikelstamm", "Zukaufartikelverwaltung"),
    "funktion_schnellimport": ("Schnellimport",),
}
STOPP = {"und", "oder", "für", "mit", "der", "die", "das", "aus", "von", "neue", "neuer", "eigene"}


def schlagworte(name):
    f = funktionen.FUNKTION.get(name)
    worte = set(SCHLAGWORTE.get(name, ()))
    if f is not None and not worte:
        worte |= {w for w in re.split(r"[\s,/()–-]+", f.titel) if len(w) >= 5 and w.lower() not in STOPP}
        worte |= {d.rstrip(" …") for d in f.datei}
    if name in EINZEL:
        worte |= set(EINZEL[name][2])
    return sorted(worte, key=str.lower)


def einsammeln(f):
    """{(Art, Text): Zusatz} aller sichtbaren Einstiege des Hauptfensters f."""
    aus = {}
    for i in range(f.reiter.count()):
        if f.reiter.isTabVisible(i):
            aus[("Reiter", re.sub(r"\s*\(\d+\)$", "", f.reiter.tabText(i)))] = ""

    def menue(m, pfad):
        for a in m.actions():
            if a.isSeparator() or not a.isVisible():
                continue
            text = a.text().replace("&", "").strip()
            if a.menu() is not None:
                menue(a.menu(), f"{pfad} → {text}")
            elif text:
                aus[("Menü", f"{pfad} → {text}")] = "" if a.isEnabled() else "grau"
    for a in f.menuBar().actions():
        if a.menu() is not None and a.isVisible():
            menue(a.menu(), a.text().replace("&", ""))
    try:
        for e in befehlspalette.eintraege(f):
            if e.art in ("Reiter", "Befehl", "Knopf", "Einstellung"):
                aus[("Palette", f"{e.art}: {e.titel}")] = ""
    except Exception as fehler:                 # noqa: BLE001 – Rundgang meldet, bricht nicht ab
        aus[("Fehler", f"Befehlspalette: {type(fehler).__name__}: {fehler}")] = ""
    for a in aktionen.AKTIONEN:
        if aktionen.sichtbar(a):
            try:
                g = aktionen.grund(f, a)
            except Exception:                   # noqa: BLE001
                g = ""
            aus[("Aktion", a.titel)] = "grau: " + g if g and "ausgeschaltet" in g else ""
    for start in (getattr(f, "start", None),):
        if start is None:
            continue
        for w in start.findChildren(QAbstractButton) + start.findChildren(QLabel):
            if w.isVisibleTo(start) and w.text().strip() and len(w.text()) < 80 and "<" not in w.text():
                aus[("Start", w.text().strip())] = ""
    leiste = getattr(f, "meine_leiste", None)
    if leiste is not None:
        for w in leiste.findChildren(QAbstractButton):
            t = (w.text() or w.toolTip() or "").strip().split("\n")[0]
            if t and w.isVisibleTo(leiste):
                aus[("Leiste", t)] = ""
    for s in einstellungen_ordnung.SEITEN:
        if funktionen.seite_an(s.schluessel, f.db):
            aus[("Einstellung", s.titel)] = ""
    return aus


def fenster(db, basis):
    f = Hauptfenster(db, basis, stumm=True)
    f.resize(1600, 900)
    f.show()
    for _ in range(3):
        app.processEvents()
    return f


def schliessen(f):
    try:
        f.close()
        f.deleteLater()
    except Exception:                           # noqa: BLE001
        pass
    for _ in range(3):
        app.processEvents()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ausgabe")
    p.add_argument("--nur", default="")
    arg = p.parse_args()
    basis = Path(tempfile.mkdtemp())
    db = Datenbank(basis / "rohrlaser.db")
    db.einstellung_setzen("benutzer_kuerzel", "PB")
    schalter = [x.name for x in funktionen.FUNKTIONEN] + list(EINZEL)
    if arg.nur:
        schalter = [s for s in schalter if s in arg.nur.split(",")]

    def alles_an():
        for x in funktionen.FUNKTIONEN:
            db.einstellung_setzen(x.name, "ja")
        for name, (an, _aus, _w) in EINZEL.items():
            db.einstellung_setzen(name, an)
    alles_an()
    f = fenster(db, basis)
    voll = einsammeln(f)
    schliessen(f)
    zeilen = ["# Modul-Rundgang (A-2026-004 Ergänzung A, Paket M1)", "",
              f"Alles an: {len(voll)} sichtbare Einstiege. Je Schalter: was verschwindet, was mit Modul-Schlagwort "
              "sichtbar bleibt (Verdacht, von Hand prüfen).", "",
              "| Schalter | verschwindet | Verdacht sichtbar | davon grau |", "|---|---|---|---|"]
    details = []
    for name in schalter:
        alles_an()
        db.einstellung_setzen(name, EINZEL[name][1] if name in EINZEL else "nein")
        f = fenster(db, basis)
        jetzt = einsammeln(f)
        schliessen(f)
        weg = sorted(set(voll) - set(jetzt))
        worte = schlagworte(name)
        verdacht = sorted(k for k in jetzt if k[0] != "Fehler"
                          and any(w.lower() in k[1].lower() for w in worte))
        grau = [k for k in verdacht if jetzt[k]]
        zeilen.append(f"| `{name}` | {len(weg)} | {len(verdacht)} | {len(grau)} |")
        details += ["", f"## `{name}`", "", f"Schlagworte: {', '.join(worte) or '–'}", "",
                    f"Verschwindet ({len(weg)}): " + ("; ".join(f"{a}: {t}" for a, t in weg) or "nichts"), ""]
        if verdacht:
            details.append("Verdacht, noch sichtbar:")
            details += [f"- {a}: {t}" + (f" ({jetzt[(a, t)]})" if jetzt[(a, t)] else "") for a, t in verdacht]
        fehler = [t for a, t in jetzt if a == "Fehler"]
        details += [f"- Fehler beim Einsammeln: {t}" for t in fehler]
        print(f"{name}: weg {len(weg)}, Verdacht {len(verdacht)}", flush=True)
    Path(arg.ausgabe).write_text("\n".join(zeilen + details) + "\n", encoding="utf-8")
    print("Bericht:", arg.ausgabe)


if __name__ == "__main__":
    main()
