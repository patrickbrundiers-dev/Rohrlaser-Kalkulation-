"""Startdatei für PyInstaller (STEP-Import.exe): Die Messung selbst steckt übersetzt in step_messen (kompilieren.py),
hier steht nur der Aufruf, damit kein eigener Code als Bytecode im Startskript der .exe liegt."""
import multiprocessing
import sys



def _netzschutz():
    """Netzschutz zuerst, auch in den Unterprozessen der Messung (Patrick 01.12.2026, Audit SYS-007): dieser Prozess
    verbindet sich nur mit diesem PC und dem Firmennetz. Entwicklerstart: rohrlaser liegt eine Ebene höher."""
    if not getattr(sys, "frozen", False):
        import os
        sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from rohrlaser import netzschutz
    netzschutz.aktivieren()


if __name__ == "__main__":
    _netzschutz()
    multiprocessing.freeze_support()     # STEP-Import.exe: Unterprozesse der Messung
    if "--vorschau" in sys.argv[1:]:     # sofortige 3D-Vorschau (01.12.2026): ohne die Messmodule, schneller da
        import step_vorschau3d
        sys.exit(step_vorschau3d.main(sys.argv[1:]))
    import step_messen
    sys.exit(step_messen.main())
