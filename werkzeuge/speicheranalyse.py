"""Speicheranalyse von der Befehlszeile (Arbeitsauftrag Datenhaltung, Phase A, 14.12.2026). NUR LESEND.

Die Auswertung steckt seit Phase C (M1) im Programm (programm/rohrlaser/speicheranalyse.py, Fenster Hauptadmin →
„Speicher und Sicherungen …“). Dieses Werkzeug ruft sie aus dem Quellstand auf; Aufruf und Schalter sind unverändert:
    py werkzeuge\\speicheranalyse.py --auto [--csv] [--anonym]
    py werkzeuge\\speicheranalyse.py --vergleich ALT\\ergebnis.json NEU\\ergebnis.json
Alle Schalter: py werkzeuge\\speicheranalyse.py --help
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser.speicheranalyse import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
