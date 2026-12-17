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

Dazu eine bitgleiche Beschleunigung (Supportpaket 17.12., Angebot 2026-00260, „Positionstabelle rechnen“ 13,9 s bei 6
Positionen ohne Rechenmerker): zeit_zusatz.ende_abfall baute das ganze 3D-Netz mit allen Innenkonturen, braucht aber
nur die Endlinien. Jetzt ohne Innenkonturen (Konturen mit Mündung am Ende bleiben): gleiche Linienzüge, Kalkulation
2026-00260 3,3 s -> 1,1 s, 2026-00241 3,4 s -> 1,7 s, Fingerabdrücke unverändert. Geprüft: Endabfall gleich wie mit
dem vollen Netz, Endlinien gleich.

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
# ------------------------------------------------------------------ Endabfall ohne Innenkonturen, bitgleich
import os  # noqa: E402
import tempfile  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser import rechnen, rohr3d, schneidfolge as sf, schneidweg as sw, zeit_zusatz  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
k = db.kontext()
rr = "RR 48,3x2,6"
pr = k.profile[rr]
m = rechnen.maschine(dict(maschine="T11"), k)
einst = dict(db.einstellungen() or {}, ende_abfall_ab=5.0)     # flache Sättel: auch Abfallschnitte


def abfall_voll(e, laenge):
    """Wie bis 0.9.764: Endlinien aus dem Netz mit allen Konturen."""
    rg = sf.mit_teil(sf.regel(einst, m), e)
    zz = sf.zuege(rohr3d.netz_rechnen(e, pr, laenge))
    n, mm, st = 0, 0.0, 0
    for mid, s_ in ((sf.ENDE_A, "a"), (sf.ENDE_B, "b")):
        if sf.ende_sonder(e.get(s_)) and zz.get(mid):
            ea = sf.ende_abfall(sf.ende_zug(zz[mid]), mid, rg, 3.0)
            if ea:
                n, mm, st = n + len(ea["schnitte"]), mm + ea["mm"], st + len(ea["stege"])
    return n, mm, st


faelle = mit_abfall = 0
for sattel in (60, 90, 140):
    for konturen in ([], [dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben"),
                          dict(art=sw.LANGLOCH, anzahl=1, l=30, b=10, x=300, seite="rechts"),
                          dict(art=sw.BOHRUNG, anzahl=2, d=8, x=520, seite="unten")]):
        e = dict(laenge=600, a=dict(sattel=sattel), b=dict(sattel=sattel, versatz=10), konturen=konturen)
        p = dict(technik=sw.speichern(e), profil_id=rr, laenge=600)
        neu = zeit_zusatz.ende_abfall(p, m, k, 3.0, einst)
        alt = abfall_voll(sw.lesen(p["technik"]), 600.0)
        assert repr(neu) == repr(alt), (sattel, len(konturen), neu, alt)
        ohne = dict(sw.lesen(p["technik"]), konturen=[])
        voll = sf.zuege(rohr3d.netz_rechnen(sw.lesen(p["technik"]), pr, 600.0))
        nur = sf.zuege(rohr3d.netz_rechnen(ohne, pr, 600.0))
        assert all(repr(voll.get(x)) == repr(nur.get(x)) for x in (sf.ENDE_A, sf.ENDE_B))
        faelle += 1
        mit_abfall += neu[0] > 0
assert faelle == 6 and mit_abfall >= 2, (faelle, mit_abfall)
ok("Endabfall ohne Innenkonturen gleich wie mit vollem Netz (Sattel 60/90/140 mm, mit und ohne Konturen)")
print("Alle Prüfungen bestanden.")
