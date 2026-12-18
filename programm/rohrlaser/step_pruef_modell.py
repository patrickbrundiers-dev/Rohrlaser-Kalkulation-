"""Logik des STEP-Prüfdialogs ohne Qt (Masterplan STEP-Import-Dialog, Paket S1, 16.12.2026).

Der StepPruefDialog (step_dialog.py) ist die Oberfläche; was er rechnet und in die Messwerte schreibt, steht hier:
Hinweistexte, Stichwort der Hinweis-Spalte, Satz/Schweißbaugruppe am Namen, der Zustand Anzahl/Sätze/Schweißbaugruppe
je Datei (SatzModell) und das Eintragen der gewählten Werte in einen Messwert (werte_eintragen). So lassen sich die
Regeln ohne Fenster prüfen, und der Umbau der Oberfläche (S2-S9) ändert nichts an dem, was übernommen wird.

Grundregel (Patrick): Eine STEP-Datei mit mehreren Teilen wird nie von selbst ein Satz; nur „Satz“ bzw. „schweiß…“ im
Datei- oder Baugruppennamen wählt vor (03.11.2026), sonst nur per Knopf „Als Satz“.
"""
import re
from pathlib import Path

from .stammdaten import zahl_als_text


def grund(m):
    """Warum ein Teil nicht übernommen werden kann, mit Hüllmaß (zum Wiederfinden in der STEP-Datei)."""
    from . import step
    text = m.get("fehler") or (step.blech_text(m) + ": Blech, kein Rohrlaserteil" if step.blech(m) else "") \
        or m.get("hinweise") or "kein Rohrteil erkannt"
    try:
        masse = sorted((float(x) for x in (m.get("huelle") or "").split("|") if x), reverse=True)
    except ValueError:
        masse = []
    if len(masse) == 3 and masse[0] > 0:
        text += " – Hüllmaß " + " × ".join(zahl_als_text(x, 0) for x in masse) + " mm"
    return text


def hat_huelle(m):
    return len([x for x in (m.get("huelle") or "").split("|") if x]) == 3


# A-2026-007 P1c: Art ohne Messung – Weg dorthin (step.art_weg)
WEG_TEXT = {"nachmessen": "wird nachgemessen", "Näherung": "Näherung aus dem Hüllquader"}
WEG_HILFE = {"nachmessen": "Dafür gibt es noch keine Messung: das Teil wird aus seiner STEP-Datei neu gemessen "
                           "(dauert einige Sekunden).",
             "Näherung": "Als Dreh-/Frästeil nicht messbar: Maße aus dem Hüllquader (Näherung, gelb – bitte prüfen, "
                         "nur mit Haken übernehmbar)."}
ZK_FILTER = ("3D: alle Teile", "3D: ohne Zukaufteile", "3D: nur Zukaufteile", "3D: nur unsichere Vorschläge")


def zk_sichtbar(m, filt):
    """Teil m in der Baugruppen-Ansicht bei Filter filt (Nummer in ZK_FILTER) zeigen?"""
    zukauf = bool(m.get("_normteil"))
    if filt == 1:
        return not zukauf
    if filt == 2:
        return zukauf
    if filt == 3:
        return not zukauf and (m.get("_zukaufteil") or {}).get("vertrauen") == "Vorschlag"
    return True


def zahl(m, name):
    """Messwert name als Zahl (leer oder kein Wert = 0)."""
    try:
        return float(m.get(name) or 0)
    except ValueError:
        return 0.0


STICHWORT_MAX = 12          # Zeichen: so viel Hinweis steht in der schmalen Spalte (M1), der Rest im Infofeld


def stichwort(text):
    """Kurzer Hinweis für die schmale Spalte (Vorschlag M1, Patrick 07.11.2026): vom ersten Hinweis (bis zum
    Doppelpunkt) so viele ganze Wörter, wie in STICHWORT_MAX Zeichen passen, „+N“ für weitere Hinweise. Der ganze Text
    steht im Infofeld unter der 3D-Ansicht und im Tooltip."""
    teile = [t.strip() for t in str(text or "").split("; ") if t.strip()]
    if not teile:
        return ""
    woerter = (teile[0].split(":")[0].strip() or teile[0]).split()
    kurz = woerter[0][:STICHWORT_MAX]
    for w in woerter[1:]:
        if len(kurz) + 1 + len(w) > STICHWORT_MAX:
            break
        kurz += " " + w
    return kurz.rstrip(" ,(–-") + (f" +{len(teile) - 1}" if len(teile) > 1 else "")


_BUCHST = "a-zäöüß"
SATZ_WOERTER = re.compile(rf"(?<![{_BUCHST}])(satz|sätze|saetze)(?![{_BUCHST}])", re.I)
SCHWEISS_WOERTER = re.compile(r"schwei(ß|ss|s)|geschwei|(?<![a-z])(sbg|weld(ed|ment)?)(?![a-z])", re.I)


def satz_aus_namen(datei, pfade=()):
    """Satz oder Schweißbaugruppe am Namen erkennen (Patrick 03.11.2026): Dateiname und die Baugruppen-Ebenen der
    STEP-Struktur (pfad ohne das Teil selbst). Ergebnis ("schweiss" | "satz" | None, gefundenes Wort). „Satz“ nur als
    eigenes Wort (nicht Zusatz, Ansatz, Einsatz)."""
    texte = [Path(str(datei or "")).stem]
    for p in pfade or ():
        teile = [t for t in str(p or "").split("/") if t]
        texte += teile[:-1]
    for muster, art in ((SCHWEISS_WOERTER, "schweiss"), (SATZ_WOERTER, "satz")):
        for t in texte:
            treffer = muster.search(t.replace("_", " "))
            if treffer:         # ganzes Wort zeigen (geschweißt, Schweißbaugruppe …)
                a, e = treffer.start(), treffer.end()
                while a > 0 and t[a - 1].isalpha():
                    a -= 1
                while e < len(t) and t[e].isalpha():
                    e += 1
                return art, t[a:e]
    return None, None


def bearbeitung_text(m):
    """Tooltip-Zeile: Gewinde, Senkungen und Bearbeitung aus Formular bzw. Zeichnung mit Quelle (17.11.2026)."""
    if not m.get("_zeichnung_text"):
        return ""
    from . import zeichnung_hinweise as zh
    h = [zh.text(x) for x in zh.lesen(m["_zeichnung_text"])]
    return (f"\nBearbeitung ({m.get('_zeichnung_quelle') or 'Zeichnung'}): " + ", ".join(h)
            + " – Vorschlag, wird im Angebot geprüft") if h else ""


class SatzModell:
    """Anzahl, Sätze, Schweißbaugruppe und Unterbaugruppe je STEP-Datei (ohne Oberfläche).

    dateien = Dateinamen in Reihenfolge, mehrteilig = {Datei: (Körper, verschiedene)} wie step.mehrteilig.
    saetze[d] = Anzahl Sätze (0 = Einzelpositionen, die Vorgabe), anzahl[d] = Feld „Anzahl“ (Einzelpositionen:
    Stückzahl jedes Teils; Satz: Anzahl Sätze), baugruppe[d] = als Schweißbaugruppe, bg_ziel[d] = Datei, in deren
    Schweißbaugruppe d als Unterbaugruppe hängt (P8). Die Wörterbücher sind dieselben Objekte, die der Dialog unter
    gleichem Namen zeigt."""

    def __init__(self, messwerte, dateien, mehrteilig):
        self.dateien = list(dateien)
        self.mehrteilig = mehrteilig
        self.saetze = {d: 0 for d in self.dateien}
        for m in messwerte:
            if "_saetze" in m and m.get("datei") in self.mehrteilig:
                self.saetze[m["datei"]] = int(m["_saetze"] or 0)
        self.anzahl = {d: self.saetze[d] or 1 for d in self.dateien}
        self.baugruppe = {d: any(m.get("_baugruppe") for m in messwerte if m.get("datei") == d) for d in self.dateien}
        self.bg_ziel = {}

    def modus(self, datei):
        """Welcher Stückwert einer Zeile gilt: 'satz' (Stück je Satz) oder 'einzeln' (Stückzahl)."""
        return "satz" if self.saetze.get(datei) else "einzeln"

    def anzahl_setzen(self, datei, n):
        """Feld Anzahl. Ergebnis: neue Anzahl. Mit Satz ist sie die Anzahl Sätze (Aufrufer setzt dann saetze)."""
        if datei not in self.mehrteilig:
            raise KeyError(datei)
        n = max(1, int(n or 1))
        self.anzahl[datei] = n
        return n

    def saetze_setzen(self, datei, n):
        """Anzahl Sätze (0 = Einzelpositionen)."""
        if datei not in self.mehrteilig:
            raise KeyError(datei)
        self.saetze[datei] = int(n or 0)
        if n:
            self.anzahl[datei] = int(n)

    def ziel_setzen(self, datei, ziel):
        """Datei als Unterbaugruppe in die Schweißbaugruppe von ziel einhängen (None = eigene Baugruppe, P8). Die
        Zieldatei wird selbst Schweißbaugruppe. Nur eine Ebene: Hat datei selbst Unterbaugruppen oder hängt ziel schon
        in einer anderen, bleibt alles (Ergebnis False)."""
        if ziel:
            if ziel == datei or ziel in self.bg_ziel or datei in self.bg_ziel.values():
                return False
            self.bg_ziel[datei] = ziel
            self.baugruppe[ziel] = True
            if not self.saetze.get(ziel) and ziel in self.mehrteilig:
                self.saetze[ziel] = 1
        else:
            self.bg_ziel.pop(datei, None)
        return True

    def ziele(self, datei, dateien=None):
        """Mögliche Ziele für „in Baugruppe …“: andere mehrteilige Dateien (aus dateien, Vorgabe die beim Anlegen),
        die selbst nirgends hängen. Leer, wenn datei schon Unterbaugruppen hat (nur eine Ebene)."""
        if datei in self.bg_ziel.values():
            return []
        return [a for a in (self.dateien if dateien is None else dateien)
                if a != datei and a in self.mehrteilig and a not in self.bg_ziel]

    def kopfzeile(self, datei, satzname, grund=None):
        """Text der Kopfzeile einer Baugruppe in der Liste (grund = (Art, Wort) der Vorwahl am Namen)."""
        koerper, verschieden = self.mehrteilig[datei]
        n = self.saetze.get(datei) or 0
        return (f"Baugruppe „{satzname}“ – {koerper} Teile, {verschieden} verschieden – "
                + (f"{n} {'Satz' if n == 1 else 'Sätze'}" if n else "als Einzelteile")
                + (" als Schweißbaugruppe" if n and self.baugruppe.get(datei) else "")
                + (f" (vorgewählt: „{grund[1]}“ im Namen)" if n and grund else ""))


def werte_eintragen(m, *, uebernehmen, d3, anbau_weglassen, werkstoff, saetze, baugruppe, ziel, je_satz, einzeln,
                    blech=False, blech_artikel=None):
    """Die im Prüfdialog gewählten Werte eines Teils in seinen Messwert schreiben (step.uebernehmen liest sie):
    _uebernehmen, _d3, _anbau_weglassen, _werkstoff, _baugruppe, _in_baugruppe, bei einem Satz _saetze = _stueck =
    Sätze und _je_satz, sonst _saetze = 0 und _stueck = Stückzahl; Bleche/Vollmaterial _blech_artikel. Das Profil
    setzt der Aufrufer (step.profil_regel_verlassen, _profil), weil es von den Stammdaten abhängt.
    Ergebnis: True, wenn das Profil noch zu setzen ist (kein Blech)."""
    m["_uebernehmen"] = bool(uebernehmen)
    m["_d3"] = d3
    m["_anbau_weglassen"] = anbau_weglassen
    m["_werkstoff"] = werkstoff or None
    m["_baugruppe"] = bool(saetze and baugruppe)
    m["_in_baugruppe"] = ziel if m["_baugruppe"] else None
    if saetze:
        m["_saetze"], m["_stueck"] = saetze, saetze
        m["_je_satz"] = je_satz
    else:
        m["_saetze"] = 0           # leer = Einzelpositionen (auch ohne Rückfrage)
        m.pop("_je_satz", None)
        m["_stueck"] = einzeln or None
    if blech:
        m["_blech_artikel"] = blech_artikel
        return False
    return True


def fuss_zahlen(messwerte):
    """Zusammenfassung für den Fuß des Prüfdialogs (S6) aus den eingetragenen Werten (werte_eintragen):
    teile = übernommene Teile, gesamt = alle Teile (ohne Rohre, die in einem Knickrahmen aufgehen), saetze = Dateien
    als Satz, baugruppen = davon Schweißbaugruppen."""
    eigene = [m for m in messwerte if m.get("_knick_von") is None]
    saetze = {m.get("datei") for m in eigene if m.get("_uebernehmen") and (m.get("_saetze") or 0) > 0}
    bg = {m.get("datei") for m in eigene if m.get("_uebernehmen") and m.get("_baugruppe")}
    return dict(teile=sum(1 for m in eigene if m.get("_uebernehmen")), gesamt=len(eigene),
                saetze=len(saetze), baugruppen=len(bg & saetze))


def fuss_text(z):
    """„8 von 11 Teilen werden übernommen · 2 Sätze, davon 1 Schweißbaugruppe“."""
    t = f"{z['teile']} von {z['gesamt']} Teil{'en' if z['gesamt'] != 1 else ''} werden übernommen"
    if z["saetze"]:
        t += f" · {z['saetze']} Satz" if z["saetze"] == 1 else f" · {z['saetze']} Sätze"
        if z["baugruppen"]:
            t += f", davon {z['baugruppen']} Schweißbaugruppe{'n' if z['baugruppen'] != 1 else ''}"
    return t
