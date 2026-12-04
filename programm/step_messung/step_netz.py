"""Netzschutz für STEP-Import.exe (Patrick 01.12.2026, Audit SYS-007): zuerst beim Start, auch in den Unterprozessen
der Messung; der Prozess verbindet sich nur mit diesem PC und dem Firmennetz. Eigenes Modul, damit step_start.py
winzig bleibt und kein eigener Code als Bytecode im Startskript liegt (wird mit Cython übersetzt)."""
import os
import sys


def aktivieren():
    """Netzschutz einschalten. Entwicklerstart: rohrlaser liegt eine Ebene höher."""
    if not getattr(sys, "frozen", False):
        sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from rohrlaser import netzschutz
    netzschutz.aktivieren()
