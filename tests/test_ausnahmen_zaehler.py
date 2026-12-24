"""C-2026-008 Paket 11 (C8-10): verschluckte Ausnahmen dürfen nicht mehr werden.

`except Exception: pass` und `contextlib.suppress(Exception)` machen Fehler unsichtbar (Diagnose unmöglich). Neue
Stellen sollen mindestens protokollieren (protokoll.warnung: WARNING mit Stacktrace, Verhalten bleibt). Dieser
Wächter zählt beide Muster im Programm und schlägt fehl, wenn es mehr werden als die Grenze; sinkt die Zahl, wird die
Grenze im selben PR gesenkt (Zähler sinkt je Paket, Abnahme Maßnahmenplan).
Stand 09.12.2026: 61 → 57 `except Exception: pass` (vier Hinweis-Stellen im Angebotsfenster protokollieren jetzt);
24.12.2026 (Update-Plan Paket 4): 57 → 43 (Anfragen, Auftrag starten, Versand, Vorschläge, Dynamik u. a.),
54 `suppress(Exception)`.

Aufruf: python tests/test_ausnahmen_zaehler.py
"""
import re
from pathlib import Path

PROGRAMM = Path(__file__).resolve().parent.parent / "programm"
GRENZE_PASS = 43
GRENZE_SUPPRESS = 54

PASS = re.compile(r"except Exception(?: as \w+)?:[^\n]*\n\s*pass\b")
SUPPRESS = re.compile(r"suppress\(Exception\)")

stellen_pass, stellen_suppress = [], []
for p in sorted(PROGRAMM.rglob("*.py")):
    text = p.read_text(encoding="utf-8", errors="replace")
    for m in PASS.finditer(text):
        stellen_pass.append(f"{p.relative_to(PROGRAMM)}:{text.count(chr(10), 0, m.start()) + 1}")
    for m in SUPPRESS.finditer(text):
        stellen_suppress.append(f"{p.relative_to(PROGRAMM)}:{text.count(chr(10), 0, m.start()) + 1}")

assert len(stellen_pass) <= GRENZE_PASS, (
    f"{len(stellen_pass)} × 'except Exception: pass' (Grenze {GRENZE_PASS}): neue Stellen bitte mit "
    f"protokoll.warnung(...) statt pass. Stellen: {stellen_pass}")
assert len(stellen_suppress) <= GRENZE_SUPPRESS, (
    f"{len(stellen_suppress)} × 'suppress(Exception)' (Grenze {GRENZE_SUPPRESS}): neue Stellen bitte mit "
    f"try/except und protokoll.warnung(...). Stellen: {stellen_suppress}")
if len(stellen_pass) < GRENZE_PASS or len(stellen_suppress) < GRENZE_SUPPRESS:
    print(f"Hinweis: weniger Stellen als die Grenze ({len(stellen_pass)}/{len(stellen_suppress)}) – bitte "
          "GRENZE_PASS/GRENZE_SUPPRESS senken.")
print(f"OK     verschluckte Ausnahmen: {len(stellen_pass)} × except Exception: pass (≤ {GRENZE_PASS}), "
      f"{len(stellen_suppress)} × suppress(Exception) (≤ {GRENZE_SUPPRESS})")
print("\nAlle Prüfungen bestanden.")
