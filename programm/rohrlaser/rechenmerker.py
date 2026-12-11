"""Gemeinsame Merker für reine Rechnungen (Stabilitäts-Auftrag Patrick 18.11.2026, „doppelte Berechnungen
konsequent vermeiden“).

Ein Merker gilt für eine Rechnung, deren Ergebnis nur von ihren Eingaben abhängt. Der Schlüssel enthält alle
Eingaben (Inhalt, nicht Zeitstempel); gleiche Eingaben ergeben also dasselbe Ergebnis wie neu gerechnet. Jeder Merker
ist begrenzt (älteste Einträge fallen heraus), sicher für mehrere Threads und zählt Treffer und Neuberechnungen –
diese Zahlen zeigt die Diagnose (diagnose.py): ein Treffer ist eine vermiedene Doppelrechnung.

Nur einmal gleichzeitig (C-2026-009 Phase 1, Patrick 11.12.2026): rechnet ein Faden gerade dieselben Eingaben (zum
Beispiel die Staffeln im Hintergrund, während das Angebots-PDF dieselbe Kalkulation braucht), wartet ein zweiter
Aufrufer auf dieses Ergebnis, statt es parallel ein zweites Mal zu rechnen. Ein Faden, der selbst gerade eine Rechnung
eines Merkers ausführt, wartet nie (rechnet selbst) – so kann kein gegenseitiges Warten entstehen. Nach WARTEN_S oder
wenn die erste Rechnung scheitert, rechnet der Wartende selbst. Das Ergebnis ist dasselbe Objekt wie bei einem Treffer.

Ohne Qt, ohne Datenbank.
"""
import collections
import threading
import time

_alle = {}
_alle_sperre = threading.Lock()
_FADEN = threading.local()      # eigen = Anzahl Rechnungen, die dieser Faden gerade für einen Merker ausführt
WARTEN_S = 120.0                # so lange wartet ein Aufrufer höchstens auf dieselbe Rechnung eines anderen Fadens


class _Lauf:
    """Eine laufende Rechnung: Wartende bekommen ihr Ergebnis."""
    __slots__ = ("fertig", "ok", "wert")

    def __init__(self):
        self.fertig = threading.Event()
        self.ok, self.wert = False, None


class Merker:
    """Begrenzter Merker (LRU) mit Zählern. holen(schluessel, rechne) liefert das gemerkte Ergebnis oder rechnet es
    einmal. Das Ergebnis wird nicht kopiert: Aufrufer, die es verändern könnten, kopieren selbst (oder legen
    Unveränderliches ab)."""

    def __init__(self, name, groesse, gilt_s=None):
        self.name, self.groesse = name, groesse
        self.gilt_s = gilt_s        # None = unbegrenzt; sonst gilt ein Eintrag so viele Sekunden
        self._werte = collections.OrderedDict()
        self._sperre = threading.Lock()
        self.treffer = self.neu = 0
        self.gewartet = 0           # Aufrufe, die auf dieselbe laufende Rechnung gewartet haben (vermiedene Doppelrechnung)
        self.dauer_s = 0.0          # Zeit der Neuberechnungen
        self._laufend = {}          # Schlüssel -> _Lauf
        with _alle_sperre:
            _alle[name] = self

    def holen(self, schluessel, rechne):
        try:
            hash(schluessel)
        except TypeError:           # Schlüssel nicht hashbar: rechnen wie ohne Merker
            return rechne()
        warten = getattr(_FADEN, "eigen", 0) == 0      # wer selbst gerade rechnet, wartet nie (kein Verklemmen)
        with self._sperre:
            if self._frisch(schluessel):
                self._werte.move_to_end(schluessel)
                self.treffer += 1
                return self._werte[schluessel][1]
            lauf = self._laufend.get(schluessel)
            if lauf is None:
                lauf = self._laufend[schluessel] = _Lauf()
                eigen = True
            else:
                eigen = False
        if not eigen and warten and lauf.fertig.wait(WARTEN_S) and lauf.ok:
            with self._sperre:
                self.gewartet += 1
            return lauf.wert
        if not eigen:               # nicht gewartet, zu lange gewartet oder erste Rechnung gescheitert: selbst rechnen
            return self._rechnen(schluessel, rechne, None)
        return self._rechnen(schluessel, rechne, lauf)

    def _rechnen(self, schluessel, rechne, lauf):
        _FADEN.eigen = getattr(_FADEN, "eigen", 0) + 1
        t = time.perf_counter()
        try:
            wert = rechne()
            with self._sperre:
                self.neu += 1
                self.dauer_s += time.perf_counter() - t
                self._werte[schluessel] = (time.monotonic(), wert)
                self._werte.move_to_end(schluessel)
                while len(self._werte) > self.groesse:
                    self._werte.popitem(last=False)
            if lauf is not None:
                lauf.ok, lauf.wert = True, wert
            return wert
        finally:
            _FADEN.eigen -= 1
            if lauf is not None:
                with self._sperre:
                    if self._laufend.get(schluessel) is lauf:
                        del self._laufend[schluessel]
                lauf.fertig.set()

    def nur_holen(self, schluessel):
        """Gemerktes Ergebnis oder None, ohne zu rechnen (zählt als Treffer, wenn vorhanden)."""
        try:
            with self._sperre:
                if self._frisch(schluessel):
                    self._werte.move_to_end(schluessel)
                    self.treffer += 1
                    return self._werte[schluessel][1]
        except TypeError:
            pass
        return None

    def _frisch(self, schluessel):
        """Eintrag vorhanden und noch gültig (unter der Sperre aufrufen); abgelaufene fallen heraus."""
        e = self._werte.get(schluessel)
        if e is None:
            return False
        if self.gilt_s is not None and time.monotonic() - e[0] > self.gilt_s:
            del self._werte[schluessel]
            return False
        return True

    def leeren(self):
        with self._sperre:
            self._werte.clear()

    def __len__(self):
        return len(self._werte)


def alle():
    """{Name: Merker} aller Merker des Programms."""
    with _alle_sperre:
        return dict(_alle)


def stand():
    """Zähler aller Merker: [dict(name, eintraege, groesse, treffer, neu, gewartet, dauer_s)] nach Name."""
    return [dict(name=m.name, eintraege=len(m), groesse=m.groesse, treffer=m.treffer, neu=m.neu,
                 gewartet=m.gewartet, dauer_s=round(m.dauer_s, 3)) for _, m in sorted(alle().items())]


def alle_leeren():
    for m in alle().values():
        m.leeren()
