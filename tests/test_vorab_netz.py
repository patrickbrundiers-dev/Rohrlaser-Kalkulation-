"""Vorab-Netz eingehender STEP-Dateien (Plan „STEP sofort beim Klick anzeigen“, Patrick 17.12.2026, Paket V4).

Geprüft:
- vorab_netz.rechnen legt grobes und feines Vorschaunetz in den Speicher; danach liest das Programm sie ohne Prozess
  (vorschau_netz.speicher_direkt); zweiter Aufruf rechnet nichts; zu große Dateien und andere Formate bleiben liegen
- einreihen + Hintergrund-Faden; pause() verschiebt den nächsten Durchgang (Klick geht vor)
- Anfrage-Vormessung rechnet die Vorschaunetze mit; sie wandern mit in die Akte (_messung) und zu anderen Plätzen
- Austauschordner reiht neue STEP-Dateien ein (nicht ältere als VORAB_TAGE, keine Ordner, keine anderen Formate)
- Messwerte der Vormessung gleich mit und ohne Vorab-Netz

Aufruf: python tests/test_vorab_netz.py   (QT_QPA_PLATFORM=offscreen)
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import anfrage_vorab, anfragen, sofort3d, step, vorab_netz, vorschau_netz  # noqa: E402
from rohrlaser import austausch_dateien as ad  # noqa: E402
from rohrlaser import austausch_seite  # noqa: E402

app = QApplication.instance() or QApplication([])
BEFEHL = step.messprogramm(HIER.parent / "programm")
assert BEFEHL, "STEP-Messung fehlt"
K07 = HIER / "step_konturen" / "K07_U80x40x4_Lage.step"
K01 = HIER / "step_konturen" / "K01_RE60x40x3_Konturen.step"
TMP = Path(tempfile.mkdtemp(prefix="test_vorab_netz_"))


def treffer(cache, pfad, stufen=("grob", "fein")):
    return all(vorschau_netz.speicher_direkt(cache, pfad, s, BEFEHL[0]) is not None for s in stufen)


def warten(s=120):
    ende = time.monotonic() + s
    while vorab_netz.laeuft() and time.monotonic() < ende:
        time.sleep(0.05)
    assert not vorab_netz.laeuft(), "Hintergrund nicht fertig"


try:
    assert vorab_netz.ENDUNGEN == sofort3d.ENDUNGEN
    assert anfrage_vorab.VORSCHAU_VORSILBE == vorschau_netz.VORSILBE

    # ------------------------------------------------ rechnen
    cache = TMP / "cache"
    txt = TMP / "liesmich.txt"
    txt.write_text("kein STEP", encoding="utf-8")
    assert vorab_netz.rechnen(BEFEHL, cache, [K07, txt]) == 1
    assert treffer(cache, K07), "grob + fein ohne Prozess lesbar"
    assert vorab_netz.rechnen(BEFEHL, cache, [K07]) == 0, "schon da"
    assert vorab_netz.rechnen(BEFEHL, None, [K01]) == 0, "ohne Speicher nichts"
    alt = vorab_netz.GROESSE_MB
    vorab_netz.GROESSE_MB = 0.001
    assert vorab_netz.rechnen(BEFEHL, cache, [K01]) == 0, "zu groß"
    vorab_netz.GROESSE_MB = alt
    print("OK: rechnen (grob + fein im Speicher, keine Doppelarbeit, Format/Größe)")

    # ------------------------------------------------ einreihen + pause
    k01 = TMP / "neu" / K01.name
    k01.parent.mkdir()
    shutil.copy(K01, k01)
    n = vorab_netz.stand["durchgaenge"]
    vorab_netz.pause(2.0)
    assert vorab_netz.einreihen(BEFEHL, cache, [k01, txt]) == 1
    time.sleep(1.0)
    assert vorab_netz.stand["durchgaenge"] == n and not treffer(cache, k01), "während der Pause kein Durchgang"
    warten()
    assert vorab_netz.stand["durchgaenge"] == n + 1 and treffer(cache, k01)
    assert vorab_netz.einreihen(BEFEHL, cache, [k01]) == 0, "bekannt: nicht noch einmal"
    print("OK: einreihen im Hintergrund, pause() verschiebt den Durchgang")

    # ------------------------------------------------ Anfrage-Vormessung
    c2, akte, c3 = TMP / "c2", TMP / "akte" / anfrage_vorab.MESSUNG, TMP / "c3"
    a = anfragen.Anfrage("Test", None, [K07])
    mit = anfrage_vorab.messen(dict(befehl=BEFEHL, args=["--cache", str(c2)], vorab_netz=True, ablage=str(akte)), a)
    assert mit and treffer(c2, K07), "Vormessung rechnet die Vorschaunetze mit"
    vorschau_akte = [e for e in akte.iterdir() if e.name.startswith(vorschau_netz.VORSILBE)]
    assert len(vorschau_akte) == 2, [e.name for e in akte.iterdir()]
    assert anfrage_vorab.messung_uebernehmen(akte, c3) >= 3
    assert len([e for e in c3.iterdir() if e.name.startswith(vorschau_netz.VORSILBE)]) == 2
    ohne = anfrage_vorab.messen(dict(befehl=BEFEHL, args=["--cache", str(TMP / "c4")]), a)
    assert not list((TMP / "c4").glob(vorschau_netz.VORSILBE + "*")), "ohne Schalter kein Vorab-Netz"
    assert [sorted(w.items()) for w in mit] == [sorted(w.items()) for w in ohne], "Messwerte gleich"
    print("OK: Anfrage-Vormessung mit Vorab-Netz, Akte und anderer Platz, Messwerte gleich")

    # ------------------------------------------------ Austauschordner
    wurzel = TMP / "austausch"
    (wurzel / "neu").mkdir(parents=True)
    neu_step, alt_step = wurzel / "neu" / "B1.step", wurzel / "neu" / "B0.stp"
    shutil.copy(K07, neu_step)
    shutil.copy(K01, alt_step)
    jetzt = time.time()
    os.utime(alt_step, (jetzt - 40 * 86400, jetzt - 40 * 86400))
    eintraege = [ad.Eintrag(ad.DATEIEN, "neu/B1.step", "B1.step", False, 1, jetzt),
                 ad.Eintrag(ad.DATEIEN, "neu/B0.stp", "B0.stp", False, 1, jetzt - 40 * 86400),
                 ad.Eintrag(ad.DATEIEN, "neu/x.pdf", "x.pdf", False, 1, jetzt),
                 ad.Eintrag(ad.DATEIEN, "neu", "neu", True, 0, jetzt)]
    eingereiht = []
    alt_einreihen, alt_args = vorab_netz.einreihen, anfrage_vorab.vorschau_argumente
    vorab_netz.einreihen = lambda b, c, d: eingereiht.extend(d) or len(d)
    anfrage_vorab.vorschau_argumente = lambda db, kundennr=None: ["--cache", str(TMP / "c5")]
    try:
        seite = SimpleNamespace(db=SimpleNamespace(einstellung=lambda k: None),
                                f=SimpleNamespace(programmordner=HIER.parent / "programm"),
                                w={ad.DATEIEN: wurzel}, alle_eintraege=lambda: eintraege,
                                VORAB_TAGE=austausch_seite.AustauschSeite.VORAB_TAGE)
        assert austausch_seite.AustauschSeite.vorab_netz(seite) == 1
        assert [Path(p) for p in eingereiht] == [neu_step], eingereiht
        seite.db = SimpleNamespace(einstellung=lambda k: "nein" if k == sofort3d.EINSTELLUNG else None)
        assert austausch_seite.AustauschSeite.vorab_netz(seite) == 0, "3D-Vorschau aus: kein Vorab-Netz"
    finally:
        vorab_netz.einreihen, anfrage_vorab.vorschau_argumente = alt_einreihen, alt_args
    print("OK: Austauschordner reiht nur neue STEP-Dateien ein")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print("ALLE TESTS BESTANDEN")
