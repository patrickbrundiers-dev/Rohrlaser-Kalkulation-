"""Startdatei für PyInstaller (STEP-Import.exe): Die Messung selbst steckt übersetzt in step_messen (kompilieren.py),
hier steht nur der Aufruf, damit kein eigener Code als Bytecode im Startskript der .exe liegt."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()     # STEP-Import.exe: Unterprozesse der Messung
    if "--vorschau" in sys.argv[1:]:     # sofortige 3D-Vorschau (01.12.2026): ohne die Messmodule, schneller da
        import step_vorschau3d
        sys.exit(step_vorschau3d.main(sys.argv[1:]))
    import step_messen
    sys.exit(step_messen.main())
