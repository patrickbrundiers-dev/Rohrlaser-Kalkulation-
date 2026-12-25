"""Weiterleitung: die gemeinsamen Zahlen-Hilfen stehen in nextube.gemeinsam.zahlen (Desktop Next
Generation M1.1, Entscheidung E-15; erster Umzug als Muster). Bestehende Aufrufer (from .zahlen import …) bleiben
unverändert; dieselben Funktionsobjekte, Ergebnisse bitgleich. Das Modul entfällt erst, wenn kein Aufrufer mehr übrig
ist (dann Eintrag in update.FRUEHERE_MODULE).
Ohne Qt."""
from nextube.gemeinsam.zahlen import float_oder_0, float_oder_none, ist_zahl, jetzt_text

__all__ = ["float_oder_0", "float_oder_none", "ist_zahl", "jetzt_text"]
