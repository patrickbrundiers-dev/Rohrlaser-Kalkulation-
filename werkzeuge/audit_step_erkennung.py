"""A-2026-007 P0: Fehlerbeweise zur STEP-Bauteilerkennung, Artwahl und Normteilerkennung (nur Analyse, ändert nichts).

Jeder Fall baut sein Teil selbst (Geometrie mit OpenCascade wie tests/formen_baukasten.py bzw. Messwerte als dict wie
im Prüfdialog) und ruft die vorhandenen Funktionen des Programms auf. Ausgegeben wird je Fall, ob der Befund mit dem
aktuellen Stand nachweisbar ist („bestätigt“) und was das Programm tatsächlich liefert. Ein Fall, der nicht mehr
auftritt, steht als „nicht (mehr) nachweisbar“ da: dann ist er behoben und gehört als Regressionstest in tests/.

Bericht: docs/entwicklung/KI_BERICHTE/ANALYSEN/A-2026-007_Phase0_Audit_STEP_Erkennung.md (Kapitel 4).

Aufruf: python werkzeuge/audit_step_erkennung.py [--markdown DATEI]
"""
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"),
                str(HIER.parent / "tests")]

FAELLE = []


def fall(nr, gruppe, titel):
    def deko(fn):
        FAELLE.append((nr, gruppe, titel, fn))
        return fn
    return deko


def _messen(solid, name=""):
    """Körper wie im Messprogramm messen (step_geometrie.koerper_messen) mit Bauteilname name."""
    import step_geometrie as g
    info = dict(einheit="mm", meldungen=[], bauteile={1: (name, "", "")}, struktur=None)
    return g.koerper_messen(g.Gelesen("Audit", [("Volumenkörper", solid)], info, {}), 1, netz=False)


def _zeile(t):
    """Messwerte eines Teils als dict wie im Programm (step_messen.SPALTEN)."""
    import step_messen
    return dict(zip(step_messen.SPALTEN, step_messen._zeile(t, "Audit", t.bauteil or "", "")))


def _rohr(name, **mehr):
    """Messwerte eines geschlossenen Rundrohrs 42,4 × 2 × 500 mit Bauteilname name."""
    return dict(dict(datei="Audit", koerper="1", bauteil=name, artikel=name, bauteiltyp="Profil", profilform="Rundrohr",
                     abm_a="42.4", abm_b="0", wandstaerke="2", laenge="500", huelle="500|42.4|42.4",
                     volumen="127000", n_flaechen="4", n_kanten="6"), **mehr)


VORGABE = dict(step_normteile="ISO; DIN; Schraube; Mutter; Scheibe; Stift; Niet; Normteil",
               step_zukauf_begriffe="ja")     # Vorgaben aus stammdaten.py (Einstellungen STEP-Import)


# ---------------------------------------------------------------- Normteile
@fall("B01", "Normteil", "Halbzeugnorm in der Schreibweise „DIN EN 10219“ macht ein Rohr zum Normteil")
def b01():
    from rohrlaser import importprofil, zukaufteile
    out, ja = [], 0
    for name in ("RR 42,4x2 DIN EN 10219", "Rohr 40x2 DIN EN 10305-3", "Flach 40x5 DIN EN 10058", "Rohr EN 10219"):
        m = _rohr(name)
        importprofil.anwenden([m], einstellungen=VORGABE)
        info = m.get("_zukaufteil") or {}
        normteil = bool(m.get("_normteil"))
        ja += normteil
        out.append(f"„{name}“: halbzeug_norm={zukaufteile.halbzeug_norm(name)}, _normteil={m.get('_normteil')!r}, "
                   f"Einordnung {info.get('vertrauen') or '-'}")
    return ja >= 3, out


@fall("B02", "Normteil", "Zeichnungs-/Toleranznormen im Namen (ISO 2768, DIN EN ISO 9013, ISO 13920) machen ein "
                         "Fertigungsteil zum Normteil")
def b02():
    from rohrlaser import importprofil
    out, ja = [], 0
    for name in ("Halter ISO 2768-mK", "Konsole DIN EN ISO 9013", "Rahmen ISO 13920-BF"):
        m = _rohr(name, bauteiltyp="Blech", profilform="Blech", abm_a="300", abm_b="200", wandstaerke="5",
                  huelle="300|200|5")
        importprofil.anwenden([m], einstellungen=VORGABE)
        ja += bool(m.get("_normteil"))
        out.append(f"„{name}“ (Blech 300 × 200 × 5): _normteil={m.get('_normteil')!r}, "
                   f"Grund {(m.get('_zukaufteil') or {}).get('grund')!r}")
    return ja == 3, out


def _platte_din933():
    from formen_baukasten import quader
    return _messen(quader(100, 50, 5), "DIN 933 M8x20")


@fall("B03", "Normteil", "Name „DIN 933 M8x20“ an einer Platte 100 × 50 × 5: nicht gemessen, Hüllquader-Frästeil "
                         "ohne Kennzeichnung „von Hand gewählt“, kein Abgleich Name ↔ Geometrie")
def b03():
    import step_drehfraes as df
    t = _platte_din933()
    d = t.drehfraes or {}
    out = [f"bauteiltyp={t.bauteiltyp}, art_regel={t.art_regel!r}, art_grund={t.art_grund!r}",
           f"Merkmale {d.get('merkmale')}, Kennzeichen „{df.VON_HAND}“ fehlt: {df.VON_HAND not in (d.get('merkmale') or [])}",
           f"Messung als Blech/Profil vorhanden: {bool(t.alternative or t.arten)} (Pool {sorted((t.arten or {}))})"]
    return t.art_regel == "Normteil" and t.bauteiltyp != "Blech" and df.VON_HAND not in (d.get("merkmale") or []), out


@fall("B04", "Normteil", "Nur namenbasiert erkanntes Normteil lässt sich im Prüfdialog nicht wieder zum "
                         "Fertigungsteil machen; Grund im Artmenü ist irreführend")
def b04():
    # seit P1c misst das Messprogramm die Platte voll (Form passt nicht, B03); der Fall braucht ein Teil, das nur
    # laut Name gemessen ist (Zylinder „DIN 933“) und dessen STEP-Datei bekannt ist (Prüfdialog mit Nachmessung)
    from formen_baukasten import zyl
    from rohrlaser import step, zukaufteile
    m = _zeile(_messen(zyl(4, 20), "DIN 933 M8x20"))
    m.update(arten="", _pfad="Audit.step")
    zukaufteile.anwenden(m)
    kann = zukaufteile.kann_fertigung(m, nachmessen=True)
    weg = step.art_weg(m, step.ART_BLECH)
    out = [f"nur als Zukaufteil gemessen: {zukaufteile.nur_als_zukauf_gemessen(m)}, kann_fertigung (mit Nachmessung)="
           f"{kann}", f"Artmenü Blech: Weg {weg!r} (Grund {step.arten(m)[step.ART_BLECH]['grund']!r})"]
    return not kann or weg != step.WEG_NACHMESSEN, out


@fall("B05", "Normteil", "3D-Ansicht: „Rohr“ für ein Normteil laut Name meldet „nicht geändert“, verändert aber den "
                         "Zustand; beim nächsten Anwenden ist es wieder Normteil")
def b05():
    from rohrlaser import step_viewer, zukaufteile
    m = _zeile(_platte_din933())
    m["arten"] = ""
    zukaufteile.anwenden(m)
    ergebnis = step_viewer.art_setzen(m, step_viewer.ROHR)
    zwischen = (m.get("_normteil"), m.get("_fertigung_hand"))
    zukaufteile.anwenden(m)
    out = [f"art_setzen(ROHR) -> {ergebnis}; danach _normteil={zwischen[0]!r}, _fertigung_hand={zwischen[1]!r}",
           f"nach zukaufteile.anwenden(): _normteil={m.get('_normteil')!r}"]
    return ergebnis is False and zwischen[0] is None and bool(m.get("_normteil")), out


def _sechskant(sw, h, bohrung):
    import math
    from formen_baukasten import ohne, prisma, zyl
    r = sw / math.sqrt(3)
    pkt = [(r * math.cos(math.radians(30 + 60 * i)), r * math.sin(math.radians(30 + 60 * i))) for i in range(6)]
    return ohne(prisma(pkt, h), zyl(bohrung / 2, h + 2, z=-1))


@fall("B06", "Normteil", "Nur Formähnlichkeit gilt als „sicher“: Sechskant-Distanzstück SW 17 × 20 mit Bohrung Ø6,6 "
                         "wird ohne Norm und Größe automatisch Normteil „Mutter“")
def b06():
    from rohrlaser import zukaufteile
    t = _messen(_sechskant(17, 20, 6.6), "Distanzstück")
    m = _zeile(t)
    zukaufteile.anwenden(m)
    info = m.get("_zukaufteil") or {}
    out = [f"Messung: {t.bauteiltyp}, Normteil an der Form {((t.drehfraes or {}).get('normteil'))!r}",
           f"Einordnung: {info.get('kategorie')} / Norm {info.get('norm')!r} / {info.get('vertrauen')} "
           f"({info.get('grund')}); _normteil={m.get('_normteil')!r}"]
    return info.get("vertrauen") == zukaufteile.SICHER and not info.get("norm") and bool(m.get("_normteil")), out


# ---------------------------------------------------------------- Lernen
@fall("B07", "Lernen", "Geometrieschlüssel kollidiert: gleiche Platte mit Bohrung an anderer Stelle bzw. gespiegelt")
def b07():
    from formen_baukasten import ohne, plus, quader, zyl
    from rohrlaser import step, zukaufteile
    a = _zeile(_messen(ohne(quader(200, 100, 5), zyl(5, 20, x=30, y=30, z=-5)), "Body1"))
    b = _zeile(_messen(ohne(quader(200, 100, 5), zyl(5, 20, x=150, y=70, z=-5)), "Body1"))
    c = _zeile(_messen(ohne(quader(200, 100, 5), zyl(5, 20, x=170, y=30, z=-5)), "Body1"))   # gespiegelt zu a
    # c ist mit a deckungsgleich (um 180° gewendet), also dasselbe Teil; echtes Spiegelteil: Winkel mit Lasche
    w = _zeile(_messen(plus(quader(100, 40, 5), quader(5, 40, 60), quader(5, 10, 30, x=95, y=0, z=5)), "Body1"))
    s = _zeile(_messen(plus(quader(100, 40, 5), quader(5, 40, 60), quader(5, 10, 30, x=95, y=30, z=5)), "Body1"))
    sa, sb, sc = (step.art_schluessel(x) for x in (a, b, c))
    la, lb, lc, lw, ls = (step.lern_kennung(x) for x in (a, b, c, w, s))
    out = [f"art_schluessel (alt): {sa} | {sb} | {sc}",
           f"lern_kennung (v2): {la} | {lb} | {lc}; Winkel/Spiegelbild: {lw} | {ls}",
           f"zukaufteile.lern_schluessel gleich: {zukaufteile.lern_schluessel(a) == zukaufteile.lern_schluessel(b)}"]
    return (la == lb or lw == ls) and bool(la), out


@fall("B08", "Lernen", "Gelernte Art und Zukauf-Entscheidung gelten global für alle Kunden, ohne Benutzer, "
                       "Häufigkeit oder Quelle")
def b08():
    from rohrlaser import angebot_fenster, step_viewer
    import inspect
    quellen = inspect.getsource(angebot_fenster) + inspect.getsource(step_viewer)
    global_schreiben = [n for n in ("arten_gelernt_merken(", "zukaufteile.merken(") if n in quellen]
    out = [f"globale Einstellungen werden noch beschrieben: {global_schreiben or 'nein'} "
           "(seit A-2026-007 P4 je Kunde in der Tabelle gelernt, step_lernen)"]
    return bool(global_schreiben), out


# ---------------------------------------------------------------- Manuelle Artwahl
def _pool_teil():
    """Teil gemessen als Rohr/Profil mit Blech im Pool (Spalte arten) und Eingaben des Prüfdialogs."""
    blech = dict(bauteiltyp="Blech", profilform="Blech", abm_a="300", abm_b="40", wandstaerke="5", laenge="300")
    return _rohr("Lasche", bauteiltyp="Profil", profilform="Flachstahl", abm_a="40", abm_b="5",
                 arten=json.dumps({"Blech": blech, "Dreh-/Frästeil": {"grund": "als Dreh-/Frästeil nicht messbar"}}),
                 _werkstoff="1.4301", _profil="FL 40x5", _uebernehmen=True, _stueck=12)


@fall("B09", "Artwahl", "Artwechsel hin und zurück verliert Werkstoff, Profil und Übernahme-Haken")
def b09():
    from rohrlaser import step
    m = _pool_teil()
    step.art_setzen(m, step.ART_BLECH)
    step.art_setzen(m, step.ART_PROFIL)
    weg = [k for k in ("_werkstoff", "_profil", "_uebernehmen") if k not in m]
    out = [f"nach Blech → Rohr/Profil: fehlende Eingaben {weg}, Stückzahl bleibt ({m.get('_stueck')})",
           f"_art_gemessen={m.get('_art_gemessen')!r}, Verlauf {len(m.get('_art_verlauf') or [])} Einträge"]
    return bool(weg), out


@fall("B10", "Artwahl", "Art ohne Messung (Dreh-/Frästeil nicht messbar) lässt sich nicht wählen, es gibt keinen "
                        "Nachmess- oder Näherungspfad")
def b10():
    from rohrlaser import step
    m = dict(_pool_teil(), huelle="300|40|5")
    weg = step.art_weg(m, step.ART_DREHFRAES)
    ok = weg == step.WEG_NAEHERUNG and step.art_naeherung(m) and step.art_setzen(m, step.ART_DREHFRAES)
    out = [f"Weg {weg!r}; Näherung + art_setzen(Dreh-/Frästeil) -> {ok}; Zustand "
           f"{step.klassifizierung(m)['zustand']!r}"]
    return not ok, out


@fall("B11", "Artwahl", "Nachregel „Klotz → Frästeil“ löscht das Kennzeichen der Hüllquader-Näherung")
def b11():
    import step_arten as sa
    import step_drehfraes as df
    import step_geometrie as g
    t = g.Teil(datei="Audit", koerper=1)
    t.bauteiltyp, t.profilform, t.abm_a, t.abm_b, t.laenge = "Profil", "Quadratrohr", 60.0, 60.0, 40.0
    t.sicherheit = dict(wandstaerke="unsicher", profil="sicher")
    n = g.Teil(datei="Audit", koerper=1)
    n.bauteiltyp = n.profilform = df.FRAESTEIL
    n.drehfraes = dict(art=df.FRAESTEIL, merkmale=[df.VON_HAND], zusatz=[], text=f"Frästeil ({df.VON_HAND})")
    t.arten = {sa.DREHFRAES: n}
    r = sa._nachregeln(t)
    d = r.drehfraes or {}
    out = [f"gewählt: {r.bauteiltyp} durch Regel {r.art_regel!r}", f"Merkmale danach {d.get('merkmale')}, Text "
                                                                    f"{d.get('text')!r}"]
    kennzeichen = {df.VON_HAND, getattr(df, "NAEHERUNG", df.VON_HAND)}
    return r is n and not kennzeichen & set(d.get("merkmale", [])), out


# ---------------------------------------------------------------- Erkennung je Bauteilgruppe
@fall("B12", "Erkennung", "Vierkant 40 × 40 × 60 mit Bohrung Ø20 wird „Quadratrohr 40 × 10“ (Klotz-Regel greift nur "
                          "bei Länge < Breite)")
def b12():
    from formen_baukasten import ohne, quader, zyl
    t = _messen(ohne(quader(40, 40, 60), zyl(10, 62, x=20, y=20, z=-1)), "Part1")
    out = [f"{t.bauteiltyp}/{t.profilform} {t.abm_a:g} × {t.wandstaerke:g}, L {t.laenge:g}, Regel {t.art_regel!r}, "
           f"Sicherheit {t.sicherheit}"]
    return t.profilform == "Quadratrohr", out


def _stichproben():
    """Typische Teile je Gruppe (Konzept Kapitel 5): Name -> Form. Ergebnis nur als Tabelle, ohne Bewertung."""
    import math
    from formen_baukasten import ohne, plus, quader, zyl

    def lochkreis(r, d, n, h):
        return [zyl(d / 2, h + 2, z=-1, x=r * math.cos(2 * math.pi * i / n), y=r * math.sin(2 * math.pi * i / n))
                for i in range(n)]
    return {
        "Flansch Ø120 × 15, Bohrung Ø42, 4 × Ø11 auf LK 90": ohne(zyl(60, 15), zyl(21, 17, z=-1), *lochkreis(45, 11, 4, 15)),
        "Bundbuchse Bund Ø30 × 5, Schaft Ø20 × 25, Bohrung Ø12": ohne(plus(zyl(15, 5), zyl(10, 25, z=5)), zyl(6, 32, z=-1)),
        "Stufenwelle Ø30/Ø20/Ø15": plus(zyl(15, 40), zyl(10, 60, z=40), zyl(7.5, 30, z=100)),
        "Welle Ø25 × 80 mit Drehbund Ø50 × 10": plus(zyl(12.5, 80), zyl(25, 10, z=35)),
        "Ring Ø80/Ø60 × 10": ohne(zyl(40, 10), zyl(30, 12, z=-1)),
        "Distanzhülse Ø20/Ø10,5 × 30": ohne(zyl(10, 30), zyl(5.25, 32, z=-1)),
        "Welle Ø20 × 100 mit Querbohrung Ø6": ohne(zyl(10, 100), zyl(3, 22, x=-11, z=50, d=(1, 0, 0))),
        "Fräsblock 80 × 60 × 40 mit Tasche": ohne(quader(80, 60, 40), quader(40, 30, 16, x=20, y=15, z=25)),
        "Platte 100 × 100 × 30, Bohrungen oben und seitlich": ohne(quader(100, 100, 30), zyl(5, 32, x=50, y=50, z=-1),
                                                                    zyl(4, 102, x=-1, y=50, z=15, d=(1, 0, 0))),
        "Winkelblock massiv 60 × 60 × 40, Wand 20": ohne(quader(60, 60, 40), quader(41, 41, 42, x=20, y=20, z=-1)),
        "Rundrohr Ø60 × 3 × 400 mit Kopfplatte 100 × 100 × 10": plus(ohne(zyl(30, 400), zyl(27, 402, z=-1)),
                                                                      quader(100, 100, 10, x=-50, y=-50, z=400)),
        "Flachstahl 40 × 10 × 300 mit 2 Bohrungen": ohne(quader(300, 40, 10), zyl(4.5, 12, x=50, y=20, z=-1),
                                                         zyl(4.5, 12, x=250, y=20, z=-1)),
    }


def stichproben():
    zeilen = []
    for name, form in _stichproben().items():
        try:
            t = _messen(form, "Part1")
            d = t.drehfraes or {}
            pool = [x for x in ([t.alternative] if t.alternative else []) + list((t.arten or {}).values())]
            zeilen.append((name, f"{t.bauteiltyp}/{t.profilform}", d.get("text") or t.art_grund or "",
                           ", ".join(f"{x.bauteiltyp}/{x.profilform}" for x in pool) or "-"))
        except Exception as e:  # eine Stichprobe darf die anderen nie verhindern
            zeilen.append((name, "Fehler", f"{type(e).__name__}: {e}", "-"))
    return zeilen


# ---------------------------------------------------------------- Ausgabe
def ausfuehren():
    zeilen = []
    for nr, gruppe, titel, fn in FAELLE:
        try:
            ok, details = fn()
            status = "bestätigt" if ok else "nicht (mehr) nachweisbar"
        except Exception as e:  # ein Fall darf die anderen nie verhindern
            status, details = "Fehler im Fall", [f"{type(e).__name__}: {e}"]
        zeilen.append((nr, gruppe, titel, status, details))
    return zeilen


def markdown(zeilen):
    out = ["| Nr. | Bereich | Befund | Ergebnis | Nachweis |", "|---|---|---|---|---|"]
    for nr, gruppe, titel, status, details in zeilen:
        out.append(f"| {nr} | {gruppe} | {titel} | **{status}** | " + "<br>".join(d.replace("|", "\\|") for d in details)
                   + " |")
    return "\n".join(out) + "\n"


def main(argv):
    zeilen = ausfuehren()
    for nr, gruppe, titel, status, details in zeilen:
        print(f"{nr} [{gruppe}] {status}: {titel}")
        for d in details:
            print(f"      {d}")
    proben = stichproben()
    print("\nStichproben (Erkennung heute, ohne Bewertung):")
    for name, art, grund, pool in proben:
        print(f"  {name}: {art} – {grund} | andere Arten: {pool}")
    if "--markdown" in argv:
        text = markdown(zeilen) + "\n| Stichprobe | erkannt als | Grund | andere Arten im Pool |\n|---|---|---|---|\n" + \
            "".join(f"| {n} | {a} | {g} | {p} |\n" for n, a, g, p in proben)
        Path(argv[argv.index("--markdown") + 1]).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
