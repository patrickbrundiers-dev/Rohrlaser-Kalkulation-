"""Hartes Testende nach „Alle Tests bestanden“ (Qt-Abbau beim Interpreter-Ende stürzt im Container manchmal ab).

os._exit überspringt alle Exit-Handler, auch das Speichern der coverage-Daten (tests/alle.py --coverage). Deshalb
werden sie hier vorher gesichert, wenn der Test unter coverage läuft.
"""
import os
import sys


def beenden(code=0):
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        import coverage
        c = coverage.Coverage.current()
        if c is not None:
            c.stop()
            c.save()
    except ImportError:
        pass
    os._exit(code)
