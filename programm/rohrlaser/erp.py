"""Anzeigename des ERP-Systems (Patrick 30.11.2026): Im Programm heißt es allgemein „ERP“; in den Einstellungen
(Ablage und Teilen → ERP-Ablage → „ERP-System: Name“) lässt sich ein eigener Name eintragen, z. B. „PPEASE“. Dann
heißen Spalte, Rechtsklick, Dokumentenablage, Meldungen und Austausch so.

Im Quelltext steht in Anzeigetexten weiter das Wort „PPEASE“ als Platzhalter; t() ersetzt es beim Anzeigen durch den
eingestellten Namen. Interne Namen (Einstellungen ppease_*, Zusatzdaten 'ppease', Module ppease_*) bleiben, damit
vorhandene Daten und der Abgleich zwischen den Plätzen unverändert gelten.
"""
EINSTELLUNG = "erp_name"
VORGABE = "ERP"
PLATZHALTER = "PPEASE"
_db = None


def db_setzen(db):
    """Datenbank für Anzeigetexte ohne eigenen Zugriff (Hauptfenster beim Start)."""
    global _db
    _db = db


def name(db=None):
    """Eingestellter Name des ERP-Systems, sonst „ERP“."""
    d = db if db is not None else _db
    try:
        n = str(d.einstellung(EINSTELLUNG) or "").strip() if d is not None else ""
    except Exception:       # noqa: BLE001 – Anzeigetext darf nie scheitern
        n = ""
    return n[:30] or VORGABE


def t(text, db=None):
    """Anzeigetext mit dem eingestellten ERP-Namen statt des Platzhalters."""
    if not isinstance(text, str) or PLATZHALTER not in text:
        return text
    return text.replace(PLATZHALTER, name(db))
