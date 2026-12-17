"""Performance-Plan P2 (17.12.2026): Messpunkte für Blockaden, die sich im Testsystem nicht nachstellen lassen.

Supportpakete 16.12.2026 (PC 0.9.728, bis 2,4 GB Arbeitsspeicher): „STEP: Teile übernehmen“ 7,9 s bei 11 Positionen
und 17 s bei 294 Teilen, „Angebot: Positionen gruppieren“ 12 s; im Testsystem rechnet step.uebernehmen dieselben 82
Kunden-Teile in 0,2 s. Ohne Funktionsnamen (übersetztes Programm) bleibt offen, ob die Rechnung, die Datenbank oder
Pythons Speicherbereinigung die Zeit braucht. Darum:
- der Zeitwächter zählt jede Speicherbereinigung (gc.callbacks) und nennt sie im Eintrag und in den Zeilen
  „Messung Hintergrund …“,
- „STEP: Teile übernehmen“ hat Teilschritte (Positionen bilden, Profile anlegen, Zukaufartikel anlegen),
- „Lieferlängen und Auswertung“ beim Optimieren hat Teilschritte (Lieferlängen vergleichen, wenige Belegungen,
  Vergleich von Hand/ohne Drehung/Wenden; PC: 7,7 s bei 30 Teilen).
Nur Zeitmessung: Rechenprobe 2026-00241 mit denselben Fingerabdrücken (Optimieren 84e6ff773f85d07c).

Aufruf: python tests/test_performance_p2_1712.py
"""
import gc
import sys
import threading
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import tempo  # noqa: E402

QUELLE = HIER.parent / "programm" / "rohrlaser"


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ Speicherbereinigung zählen
gc.callbacks.append(tempo._gc_melden)
try:
    tempo.gc_abholen()
    gc.collect()
    gc.collect()
    n, s, m = tempo.gc_abholen()
    assert n >= 2 and s >= 0 and 0 <= m <= s + 1e-12, (n, s, m)
    assert tempo.gc_abholen() == (0, 0.0, 0.0)
finally:
    gc.callbacks.remove(tempo._gc_melden)
assert tempo.gc_text(3, 0.1, 0.05) == ""                    # unter ABSCHNITT_MIN_S: nicht im Eintrag
assert tempo.gc_text(3, 2.14, 1.21) == "Speicherbereinigung: 3× 2.1 s (längste 1.2 s)"
ok(f"Speicherbereinigung gezählt ({n}× {s * 1000:.1f} ms), Text ab {tempo.ABSCHNITT_MIN_S} s")

zeilen = []
w = tempo.Waechter(None, schreiben=zeilen.append)
text = w.eintragen(5.0, abschnitte=[("Angebot: Positionen gruppieren", 4.5)], bereinigung=(2, 3.9, 2.5))
assert "Abschnitte: Angebot: Positionen gruppieren 4.5 s | Speicherbereinigung: 2× 3.9 s (längste 2.5 s)" in text, text
assert "Speicherbereinigung" not in w.eintragen(1.0, bereinigung=(1, 0.01, 0.01))
assert zeilen and zeilen[0] == text
ok("Eintrag nennt die Speicherbereinigung nach den Abschnitten")

# Takt holt die Bereinigung ab (auch ohne Blockade, damit sie nicht in den nächsten Eintrag rutscht)
tempo._gc.update(n=4, s=1.5, max=0.9)
w2 = tempo.Waechter(None, schreiben=zeilen.append, grenze_s=0.5)
w2._zuletzt -= 1.0
vorher = len(zeilen)
w2.takt()
assert len(zeilen) == vorher + 1 and "Speicherbereinigung: 4× 1.5 s (längste 0.9 s)" in zeilen[-1], zeilen[-1]
assert tempo.gc_abholen() == (0, 0.0, 0.0)
ok("Takt übernimmt die Bereinigung in den Eintrag und setzt sie zurück")

# Hintergrund-Ablauf: Unterschied der Gesamtsummen
geschrieben = []
alt_messung = tempo.messung
tempo.messung = lambda art, d, details="": geschrieben.append((art, details))
alt_min = tempo.HINTERGRUND_MIN_S
tempo.HINTERGRUND_MIN_S = 0.0
try:
    def lauf():
        with tempo.abschnitt("Optimieren"):
            tempo._gc["n_ges"] += 3
            tempo._gc["s_ges"] += 2.5
    t = threading.Thread(target=lauf)
    t.start()
    t.join()
finally:
    tempo.messung = alt_messung
    tempo.HINTERGRUND_MIN_S = alt_min
assert geschrieben and geschrieben[0][0] == "Hintergrund Optimieren", geschrieben
assert "Speicherbereinigung: 3× 2.5 s" in geschrieben[0][1] and "längste" not in geschrieben[0][1], geschrieben
ok("Zeile „Messung Hintergrund …“ nennt die Bereinigung während des Ablaufs")

# ------------------------------------------------------------------ Teilschritte im Quelltext
af = (QUELLE / "angebot_fenster.py").read_text(encoding="utf-8")
for name in ("STEP: Übernehmen: Positionen bilden", "STEP: Übernehmen: Profile anlegen",
             "STEP: Übernehmen: Zukaufartikel anlegen"):
    assert f'"{name}"' in af, name
re_ = (QUELLE / "rechnen.py").read_text(encoding="utf-8")
for name in ("Optimieren: Lieferlängen vergleichen", "Optimieren: wenige Belegungen",
             "Optimieren: Vergleich von Hand, ohne Drehung, Wenden"):
    assert f'"{name}"' in re_, name
ok("Teilschritte für Übernehmen und Lieferlängen sind markiert")
print("Alle Prüfungen bestanden.")
