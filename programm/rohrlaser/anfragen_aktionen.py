"""Aktionsregister der Anfrageverwaltung (A-2026-004 Paket 3, Designkonzept Abschnitt 3, Freigabe Patrick 03.12.2026).

Jede Aktion an einer Anfrage hat hier eine feste Kennung, ihren Text, den Ort in der neuen Aktionsleiste je Zustand
(Hauptaktion, sichtbar, Menü „Weitere Aktionen“, Band „Nächster Schritt“) und die Methode der AnfragenSeite, die sie
ausführt. Keine Fachlogik: Sichtbarkeit und Freigabe kommen 1:1 aus den vorhandenen Regeln in
AnfragenSeite._knoepfe (Lesemodus, „eigen“, Admin, Virus-Sperre), die die alten Knöpfe setzen. Solange die alten
Knopfzeilen parallel stehen (Paket 3), liest das Register ihren Zustand; Paket 6 baut die neue Leiste daraus und
prüft alt = neu je Status × Rolle × Lesemodus.

Benutzung (auch Testschnittstelle): seite.aktion("kalkulieren") -> Zustand mit .sichtbar, .frei, .grund und
.ausfuehren(*werte).
"""
from collections import namedtuple

from . import anfragen_akten as ak

# knopf = Attribut der alten Bedienung auf der Seite (Knopf oder Auswahl); methode = Methode der AnfragenSeite
Aktion = namedtuple("Aktion", "id text knopf methode gefaehrlich")

AKTIONEN = (
    Aktion("uebernehmen", "Übernehmen", "k_uebernehmen", "uebernehmen", False),
    Aktion("zuweisen", "Zuweisen …", "k_zuweisen", "zuweisen", False),
    Aktion("bearbeiter", "Bearbeiter ändern", "k_bearbeiter", "bearbeiter_aendern", False),
    Aktion("kalkulieren", "Kalkulieren", "k_kalkulieren", "kalkulieren", False),
    Aktion("letztes", "Aus letztem Angebot", "k_letztes", "aus_letztem_angebot", False),
    Aktion("notiz", "Notiz …", "k_notiz", "notiz", False),
    Aktion("stand", "Bearbeitungsstand …", "k_stand", "bearbeitungsstand", False),
    Aktion("prioritaet", "Priorität", "wahl_prio", "prioritaet", False),
    Aktion("zurueckgeben", "Zurückgeben", "k_zurueck", "zurueckgeben", False),
    Aktion("erledigen", "Als erledigt markieren", "k_erledigt", "erledigen", False),
    Aktion("wieder", "Wieder öffnen", "k_wieder", "wieder_oeffnen", False),
    Aktion("keine", "Keine Anfrage …", "k_keine", "aussortieren", False),
    Aktion("rueckfrage", "Rückfrage …", "k_rueckfrage", "rueckfrage", False),
    Aktion("warten", "Wartet …", "k_warten", "warten_dialog", False),
    Aktion("abwesenheit", "Abwesenheit …", "k_abwesend", "abwesenheit_dialog", False),
    Aktion("loeschen", "Löschen …", "k_loeschen", "loeschen", True),
    Aktion("wiederherstellen", "Wiederherstellen", "k_herstellen", "wiederherstellen", False),
)
AKTION = {a.id: a for a in AKTIONEN}

# Zustände der Aktionsleiste (Designkonzept Abschnitt 2, Tabelle „Aktionsleiste“)
NEU, BEARBEITUNG, ERLEDIGT, GELOESCHT = "neu", "bearbeitung", "erledigt", "geloescht"

# Ort je Zustand: (Hauptaktion, sichtbar, Menü „Weitere Aktionen“). Rückfrage/Wartet sitzen im Band „Nächster
# Schritt“ (BAND); Abwesenheit im Seitenmenü „⋯“ (SEITE).
ORT = {
    NEU: ("uebernehmen", ("kalkulieren", "keine"),
          ("zuweisen", "letztes", "notiz", "stand", "prioritaet", "loeschen")),
    BEARBEITUNG: ("kalkulieren", ("bearbeiter", "erledigen"),
                  ("letztes", "notiz", "stand", "prioritaet", "zurueckgeben", "loeschen")),
    ERLEDIGT: ("wieder", (), ("notiz", "loeschen")),
    GELOESCHT: ("wiederherstellen", (), ()),
}
BAND = ("rueckfrage", "warten")
SEITE = ("abwesenheit",)

# Aktionen, die nur der Bearbeiter oder ein Admin ausführen darf (für den Grund bei gesperrter Aktion)
NUR_EIGEN = ("bearbeiter", "zurueckgeben", "erledigen", "wieder")


def zustand_von(a):
    """Zustand der Aktionsleiste für eine Akte (None ohne Auswahl). Keine Anfrage zählt wie Erledigt."""
    if a is None:
        return None
    if a.geloescht:
        return GELOESCHT
    if a.status == ak.NEU:
        return NEU
    if a.status == ak.BEARBEITUNG:
        return BEARBEITUNG
    return ERLEDIGT


def hauptaktion(a):
    """Kennung der Hauptaktion für die Akte (None ohne Auswahl)."""
    z = zustand_von(a)
    return ORT[z][0] if z else None


class Zustand:
    """Zustand einer Aktion an der gewählten Anfrage der Seite: sichtbar, frei, grund, ausfuehren(*werte)."""

    def __init__(self, seite, aktion):
        self.seite, self.aktion = seite, aktion
        self.id, self.text = aktion.id, aktion.text
        w = getattr(seite, aktion.knopf, None)
        self.sichtbar = bool(w is not None and not w.isHidden())
        self.frei = bool(self.sichtbar and w.isEnabled())
        self.grund = "" if self.frei or not self.sichtbar else self._grund(w)

    def _grund(self, w):
        a = self.seite.akte()
        if a is None:
            return "Keine Anfrage gewählt"
        if getattr(self.seite.db, "nur_lesen", False):
            return "Lesemodus: nur ansehen"
        if self.id in ("kalkulieren", "letztes") and a.virus():
            return "Gesperrt: der Virenschutz hat in dieser Anfrage einen Virus gefunden"
        if self.id in NUR_EIGEN:
            return f"Nur der Bearbeiter ({a.bearbeiter})" + " oder ein Admin" if a.bearbeiter else \
                "Nur der Bearbeiter oder ein Admin"
        return w.toolTip() or "Zurzeit nicht möglich"

    def ausfuehren(self, *werte):
        """Führt die Aktion aus, wenn sie sichtbar und frei ist; sonst None (nie still eine gesperrte Aktion)."""
        if not (self.sichtbar and self.frei):
            return None
        return getattr(self.seite, self.aktion.methode)(*werte)

    def __repr__(self):
        return f"<Aktion {self.id} sichtbar={self.sichtbar} frei={self.frei}{' ' + self.grund if self.grund else ''}>"


def zustand(seite, kennung):
    """Zustand der Aktion `kennung` an der gewählten Anfrage. Unbekannte Kennung: KeyError (Tippfehler im Test)."""
    return Zustand(seite, AKTION[kennung])


def alle(seite):
    """{Kennung: Zustand} für alle Aktionen (Vergleich alt = neu in Paket 6)."""
    return {a.id: Zustand(seite, a) for a in AKTIONEN}
