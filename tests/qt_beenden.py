"""Testprozess mit Qt sicher beenden (Lückenplan 17.12.2026, L01).

PySide6 6.12 stürzt beim Aufräumen am Prozessende gelegentlich ab (Speicherbereinigung räumt Qt-Objekte in falscher
Reihenfolge ab, Rückgabe -11; zuletzt test_update_sperre im wöchentlichen Lauf 14.12.2026). Darum enden Qt-Tests nach
der letzten Prüfung mit os._exit. os._exit überspringt aber auch atexit, und damit schrieb coverage für diese Tests
keine Daten: Ihre Abdeckung fehlte im wöchentlichen Bericht. beenden() speichert die Messdaten vorher.

    from qt_beenden import beenden
    beenden()           # letzte Zeile des Tests, nach der letzten Ausgabe
"""
import os
import sys


def beenden(code=0):
    """Ausgaben leeren, laufende coverage-Messung speichern, Prozess ohne Qt-Abbau beenden."""
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        import coverage
        messung = coverage.Coverage.current()
        if messung is not None:
            messung.stop()
            messung.save()
    except Exception as e:      # noqa: BLE001 – Messdaten sind Beiwerk; der Test ist schon bestanden
        print(f"Hinweis: coverage-Daten nicht gespeichert: {e}", file=sys.stderr, flush=True)
    os._exit(code)
