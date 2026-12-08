"""Zeitgrenzen in Tests (Systemaudit A-2026-008, SYS-011).

Unter coverage (tests/alle.py --coverage setzt RL_COVERAGE=1, wöchentlicher Lauf „Pruefung/abdeckung“) laufen die
Tests zwei- bis dreimal langsamer. Dann werden nur die Zeitgrenzen nicht geprüft; jede fachliche Prüfung bleibt.
Im normalen Lauf (Pflicht-Check „tests“) gelten die Grenzen unverändert.

    from zeitgrenzen import unter
    assert unter(dauer, 1.0), dauer
"""
import os

AKTIV = not os.environ.get("RL_COVERAGE")


def unter(dauer, grenze):
    """True, wenn dauer unter grenze liegt oder Zeitgrenzen gerade nicht gelten (coverage)."""
    return not AKTIV or dauer < grenze
