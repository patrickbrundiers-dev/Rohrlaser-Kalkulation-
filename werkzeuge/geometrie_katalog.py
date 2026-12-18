"""Geometrie-Katalog: gemessener Stand je Geometrieart im Rohr (Plan „Jede Rohrgeometrie korrekt erkennen und
darstellen“, Patrick 15.12.2026, Paket G0; Plan https://claude.ai/artifact/J6Y6GE2a4XjN8qaWnYjv94).

Der Katalog (tests/daten/geometrie_katalog.json) nennt 54 Geometriearten mit ihren Prüfteilen und dem, was das
Programm daraus machen soll. Dieses Werkzeug misst die Prüfteile wie das Programm (step_geometrie.analysiere_datei)
und bewertet je Eintrag:

- E Erkennung: der Treffer des Eintrags (Profil, Kontur, Endform, Hinweis, Merkmal) ist in jedem Prüfteil da.
  Bei „erwartet: meldung“ muss die Meldung kommen (bewusste Grenze); bei „erwartet: luecke“ zeigt E, ob die Lücke
  noch besteht (Treffer fehlt) – dann steht dort, was das Programm heute daraus macht.
- L Lage/Abdeckung: jede Schnittkante der STEP gehört zu einer Kontur, keine fehlt, keine doppelt (Schneidweg-Bilanz
  und Kantenkatalog). Offene Profile haben keine Bilanz („–“).
- S Schnittlänge: gegen den unabhängig gerechneten Sollwert des Katalogs (Formel oder Integral, Grenze 0,05 mm bzw.
  0,1 %); ohne Sollwert: Länge der Schnittkanten = Länge der Konturen (Bilanz).
- 3D: größte Abweichung der angezeigten Konturlinie von der exakten Kante (Kantenkatalog, seit G1 die genaue
  Anzeige-Linie); bis 0,02 mm „ok“, bis 0,12 mm „nur Bild“. Zählt nur beim Darstellungseintrag (pruefe_3d).
- Ed (mit --editor, Paket G1b): Gegenprobe des Programms Editor gegen STEP (geometrie_katalog_editor).
- 2D (Abwicklung gegen die STEP im 2D-Schnitt) und X (Export gegen Mutter-STEP) folgen als eigene Pakete.

Es wird nichts am Programm geändert und kein Wert gespeichert. Kein zweites Erkennungssystem: es wird nur gelesen,
was die Messung liefert.

Aufruf:
  python werkzeuge/geometrie_katalog.py [--bericht DATEI.md] [--json DATEI] [--prozesse 4] [--nur A01,B07]
Ergebnis 0 = jede Abweichung ist im Katalog als Lücke oder Grenze erwartet, 1 = unerwartete Abweichung.
"""
import argparse
import json
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
TESTS = WURZEL / "tests"
KATALOG = TESTS / "daten" / "geometrie_katalog.json"

OK, TEIL, LUECKE, GRENZE = "erkannt und dargestellt", "teilweise", "Lücke", "Grenze, wird gemeldet"
ENDEN = ("Ende A", "Ende B")
ABSICHTLICH_DEFEKT = {"step_import/I05_defekt", "step_import/I06_leer"}     # Prüfdateien für die Fehlermeldung


def laden(pfad=KATALOG):
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


def dateien(katalog):
    """Alle Prüfteile des Katalogs (Namen ohne .step, relativ zu tests/); "*" = alle Prüf-STEPs."""
    namen = set()
    for e in katalog["eintraege"]:
        for p in e.get("pruefteile") or ():
            if p == "*":
                namen.update(alle_pruefteile())
            else:
                namen.add(p)
    return sorted(namen)


def alle_pruefteile():
    return sorted(str(p.relative_to(TESTS).with_suffix("")).replace("\\", "/") for p in TESTS.glob("step*/*.step"))


def teil_auszug(t):
    """Was die Bewertung von einem gemessenen Teil braucht (klein, als JSON speicherbar)."""
    q = getattr(t, "qualitaet", None) or {}
    kk = q.get("kantenkatalog") or {}
    return {
        "profil": t.profilform or "", "typ": t.bauteiltyp or "", "koerper": t.koerper, "hinweise": list(t.hinweise or ()),
        "bilanz": dict(t.bilanz) if t.bilanz else None, "gravur": bool(t.gravur), "biegerohr": bool(t.biegerohr),
        "sicherheit": dict(t.sicherheit or {}),
        "kk": {k: kk.get(k) for k in ("abdeckung", "schnitt_ohne_kontur", "max_abw_linie_mm",
                                     "max_abw_linie_genau_mm")},
        "konturen": [{k: d.get(k) for k in ("art", "form", "schnittlaenge") if d.get(k) is not None}
                     | ({"gegenrohr": True} if d.get("gegenrohr") else {})
                     | ({"endart": d["endart"]} if d.get("endart") else {})
                     | ({"vertrauen": d["pruefung"]["vertrauen"]} if (d.get("pruefung") or {}).get("vertrauen") else {})
                     for d in t.konturen_liste or ()],
    }


def datei(name):
    """Pfad eines Prüfteils (relativ zu tests/, ohne .step) oder einer echten Datei (absoluter Pfad, G6)."""
    p = Path(name)
    return p if p.is_absolute() else TESTS / f"{name}.step"


def messen_eins(name):
    for p in (WURZEL / "programm", WURZEL / "programm" / "step_messung"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from step_geometrie import analysiere_datei
    t0 = time.time()
    try:
        teile = analysiere_datei(str(datei(name)))
    except Exception as ex:   # noqa: BLE001 – ein Prüfteil, das nicht lesbar ist, ist ein Ergebnis, kein Abbruch
        return name, {"fehler": f"{type(ex).__name__}: {ex}", "teile": [], "s": round(time.time() - t0, 1)}
    return name, {"teile": [teil_auszug(t) for t in teile], "s": round(time.time() - t0, 1)}


def messen(namen, prozesse=4):
    if prozesse <= 1:
        return dict(messen_eins(n) for n in namen)
    from multiprocessing import get_context
    with get_context("spawn").Pool(prozesse) as pool:
        return dict(pool.map(messen_eins, namen, chunksize=1))


def _rohrteile(m):
    """Teile einer Messung, die Rohre/Profile sind (Anbauteile, Bleche usw. zählen nicht)."""
    return [t for t in m.get("teile") or () if t.get("typ") == "Profil"] or list(m.get("teile") or ())


def treffer(t, regel):
    """Erfüllt ein gemessenes Teil (teil_auszug) den Treffer eines Katalogeintrags?"""
    if not regel:
        return True
    if "profil" in regel and t.get("profil") not in regel["profil"]:
        return False
    if "typ" in regel and t.get("typ") not in regel["typ"]:
        return False
    if "hinweis" in regel and not any(regel["hinweis"].lower() in h.lower() for h in t.get("hinweise") or ()):
        return False
    if "attr" in regel and not t.get(regel["attr"]):
        return False
    ks = t.get("konturen") or ()
    if "kontur" in regel and not any(k.get("art") in regel["kontur"] for k in ks):
        return False
    if "ende_form" in regel and not any(k.get("art") in ENDEN and k.get("form") in regel["ende_form"] for k in ks):
        return False
    if "ende_art" in regel and not any(k.get("art") in ENDEN and k.get("endart") in regel["ende_art"] for k in ks):
        return False
    if regel.get("ende_sicher") and not any(k.get("art") in ENDEN and k.get("form") == "komplex"
                                            and k.get("vertrauen") == "sicher" for k in ks):
        return False        # komplexes Ende gegen die echte Schnittfläche bestätigt (AA-11, Phase 2 H3)
    if regel.get("ende_gegenrohr") and not any(k.get("art") in ENDEN and k.get("gegenrohr") for k in ks):
        return False
    return True


def beobachtet(t):
    """Kurzbeschreibung, was die Messung aus einem Teil macht (für Lücken)."""
    if not t:
        return "kein Teil gemessen"
    enden = ", ".join(f"{k['art'][-1]} {k.get('form') or '?'} {k.get('schnittlaenge', '?')}"
                      for k in t.get("konturen") or () if k.get("art") in ENDEN)
    andere = sorted({k.get("art") for k in t.get("konturen") or () if k.get("art") not in ENDEN})
    h = "; ".join(x[:60] for x in (t.get("hinweise") or ())[:2])
    teile = [t.get("profil") or t.get("typ") or "?"]
    if enden:
        teile.append(f"Enden {enden}")
    if andere:
        teile.append("Konturen " + ", ".join(andere))
    if h:
        teile.append(f"Hinweis: {h}")
    return " · ".join(teile)


def _schnitt_soll(teile, soll, grenzen):
    """(ok, Text) für den Sollwert der Schnittlänge eines Endes oder einer Kontur."""
    werte = []
    for t in teile:
        for k in t.get("konturen") or ():
            if k.get("art") == soll.get("ende") or k.get("art") == soll.get("kontur"):
                werte.append(k.get("schnittlaenge"))
    werte = [w for w in werte if isinstance(w, (int, float))]
    if not werte:
        return False, f"kein Wert für {soll.get('ende') or soll.get('kontur')}"
    w = min(werte, key=lambda x: abs(x - soll["laenge"]))
    d = abs(w - soll["laenge"])
    ok = d <= max(grenzen["schnitt_mm"], grenzen["schnitt_rel"] * soll["laenge"])
    return ok, f"{w:.2f} gegen Soll {soll['laenge']:.2f} mm ({d:.2f})"


def bewerten(eintrag, messungen, grenzen):
    """Bewertung eines Katalogeintrags aus den Messungen {Prüfteil: messen_eins-Ergebnis}. Ergebnis-Dict mit E, L, S,
    D3 (je "ok", "nein", "–" oder Text), beobachtet und dem gemessenen Status."""
    namen = eintrag.get("pruefteile") or []
    if namen == ["*"]:
        namen = sorted(messungen)
    r = {"id": eintrag["id"], "E": "–", "L": "–", "S": "–", "D3": "–", "beobachtet": "", "teile": len(namen)}
    if not namen:
        r["status"] = eintrag["plan_status"]
        r["beobachtet"] = f"extern: {eintrag.get('extern', 'kein Prüfteil')}"
        return r
    fehlt = [n for n in namen if n not in messungen]
    if fehlt:
        r["status"] = "nicht gemessen"
        r["beobachtet"] = "fehlt: " + ", ".join(fehlt)
        return r
    # ein Prüfteil, das sich nicht lesen ließ, ist nie „erwartet“, auch nicht bei einer Lücke (Codex #914); nur die
    # absichtlich defekten Prüfdateien (ABSICHTLICH_DEFEKT, über „*“ dabei) sind ausgenommen
    kaputt = [n for n in namen if messungen[n].get("fehler") and n not in ABSICHTLICH_DEFEKT]
    if kaputt:
        r["status"] = "nicht gemessen"
        r["beobachtet"] = "nicht lesbar: " + "; ".join(f"{n} ({messungen[n]['fehler']})" for n in kaputt)
        return r
    alle_teile = {n: _rohrteile(messungen[n]) for n in namen}
    regel = eintrag.get("treffer")
    e_ok = all(any(treffer(t, regel) for t in ts) for ts in alle_teile.values() if ts) and all(alle_teile.values())
    if eintrag["id"] == "G02":                   # Darstellung über alle Prüfteile: nur Rohre/Profile mit Katalog
        e_ok = True
    r["E"] = "ok" if e_ok else "nein"
    flach = [t for ts in alle_teile.values() for t in ts if t.get("typ") == "Profil"]
    bil = [t.get("bilanz") for t in flach if t.get("bilanz")]
    if bil:
        l_ok = all(b.get("ok") for b in bil) and all(
            (t.get("kk") or {}).get("schnitt_ohne_kontur") in (0, None) for t in flach)
        r["L"] = "ok" if l_ok else "nein"
    soll = eintrag.get("soll_schnitt")
    if soll:
        ok, text = _schnitt_soll(flach, soll, grenzen)
        r["S"] = ("ok " if ok else "nein ") + text
    elif bil:
        r["S"] = "ok (Bilanz)" if all(abs(b.get("laenge_kanten", 0) - b.get("laenge_konturen", 0)) <= grenzen["schnitt_mm"]
                                      for b in bil) else "nein (Bilanz)"
    linien = [_linie_anzeige(t.get("kk") or {}) for t in flach]
    linien = [x for x in linien if isinstance(x, (int, float))]
    if linien:
        m = max(linien)
        r["D3"] = "ok" if m <= grenzen["linie_mm"] else (f"nur Bild {m:.3f} mm" if m <= grenzen["linie_bild_mm"]
                                                        else f"nein {m:.3f} mm")
        if eintrag["id"] == "G02":
            r["D3_ueber"] = sum(1 for x in linien if x > grenzen["linie_mm"])
            r["D3_von"] = len(linien)
    erste = next((ts[0] for ts in alle_teile.values() if ts), None)
    r["beobachtet"] = beobachtet(erste)
    r["status"] = _status(eintrag, r)
    return r


def _linie_anzeige(kk):
    """Abweichung der angezeigten Konturlinie: die genaue Linie (netz["lg"], G1), bei älteren Messungen die Netz-Linie."""
    g = kk.get("max_abw_linie_genau_mm")
    return g if isinstance(g, (int, float)) else kk.get("max_abw_linie_mm")


def _status(eintrag, r):
    erwartet = eintrag.get("erwartet", "erkannt")
    gut = lambda x: x == "–" or str(x).startswith("ok")   # noqa: E731
    if erwartet == "meldung":
        return GRENZE if r["E"] == "ok" else LUECKE
    if erwartet == "luecke":
        if r["E"] == "ok" and gut(r["L"]) and gut(r["S"]):
            return TEIL                       # Lücke inzwischen erkannt; Darstellung/Editor noch offen
        return LUECKE
    if eintrag.get("pruefe_ed") and str(r.get("Ed", "")).startswith("nein"):
        return TEIL                           # Darstellungseintrag G04: hier zählt die Editor-Gegenprobe (G1b)
    if eintrag.get("pruefe_3d") and not gut(r["D3"]):
        return TEIL                           # Darstellungseintrag (G02): hier zählt die 3D-Linie (seit G1)
    if r["E"] == "ok" and gut(r["L"]) and gut(r["S"]):
        # die Konturlinie im 3D (Spalte 3D) ist Paket G1 und zählt hier nicht; was der Katalog nur teilweise führt
        # (z. B. Editor nicht gemessen), bleibt teilweise
        return OK if eintrag["plan_status"] == OK else TEIL
    return TEIL if r["E"] == "ok" else LUECKE


def unerwartet(eintrag, r):
    """Weicht das Ergebnis vom Katalog ab, ohne dass der Katalog es als Lücke/Grenze führt?"""
    if r["status"] == "nicht gemessen":
        return True
    if eintrag.get("erwartet", "erkannt") != "erkannt":
        return False
    return eintrag["plan_status"] == OK and r["status"] != OK


def auswerten(katalog, messungen, editor=None):
    """Bewertung aller Einträge; editor ({Prüfteil: Ergebnisse}, geometrie_katalog_editor.pruefen) ergänzt die Spalte
    Ed (Rohr-Editor 3D gegen STEP, Gegenprobe des Programms)."""
    g = katalog["grenzen"]
    out = [bewerten(e, messungen, g) for e in katalog["eintraege"]]
    if editor is not None:
        import geometrie_katalog_editor as gke
        for e, r in zip(katalog["eintraege"], out):
            namen = e.get("pruefteile") or []
            if namen == ["*"]:
                namen = sorted(editor)
            r.update(gke.bewerten([t for n in namen for t in editor.get(n) or ()]))
            if e.get("pruefe_ed") and namen and r.get("status") != "nicht gemessen":
                r["status"] = _status(e, r)       # Status neu, weil Ed erst jetzt bekannt ist
    return out


def _md_zelle(x):
    return str(x).replace("|", "/").replace("\n", " ")


def markdown(katalog, ergebnisse, messungen, dauer):
    ein = {e["id"]: e for e in katalog["eintraege"]}
    zahl = {s: sum(1 for r in ergebnisse if r["status"] == s) for s in katalog["status"]}
    z = ["# Geometrie-Katalog: gemessener Stand", "",
         f"Stand {katalog['stand']}, {len(messungen)} Prüf-STEPs gemessen in {dauer:.0f} s, "
         f"{len(ergebnisse)} Geometriearten. Erzeugt mit `python werkzeuge/geometrie_katalog.py --bericht …`.", "",
         "Gemessen: " + ", ".join(f"{v} {k}" for k, v in zahl.items()) + ". Spalten: E Erkennung, L Lage/Abdeckung "
         "der Schnittkanten, S Schnittlänge, 3D angezeigte Konturlinie gegen exakte Kante (Ziel 0,02 mm, seit G1 die "
         "genaue Anzeige-Linie, zählt nicht in den Status).", ""]
    gruppe = None
    mit_ed = any("Ed" in r for r in ergebnisse)
    if mit_ed:
        z += ["Ed: Gegenprobe des Programms beim Übernehmen, Linien des Rohr-Editors (3D) gegen die STEP in beide "
              "Richtungen (step_gegenprobe, ok bis 0,1 mm, höchstens 3 mm gesucht; Paket G1b, zählt nicht in den "
              "Status).", ""]
    for r in ergebnisse:
        e = ein[r["id"]]
        if e["gruppe"] != gruppe:
            gruppe = e["gruppe"]
            kopf = ["Nr.", "Geometrie", "Plan", "gemessen", "E", "L", "S", "3D"] + (["Ed"] if mit_ed else []) \
                + ["Beobachtet / Notiz"]
            z += ["", f"## {gruppe}", "", "| " + " | ".join(kopf) + " |", "|" + " --- |" * len(kopf)]
        d3 = r["D3"] + (f" ({r['D3_ueber']} von {r['D3_von']} über 0,02)" if "D3_ueber" in r else "")
        notiz = r["beobachtet"] + (f" – {e['notiz']}" if e.get("notiz") else "")
        werte = [r["id"], e["name"], e["plan_status"], r["status"], r["E"], r["L"], r["S"], d3] + \
            ([r.get("Ed", "–")] if mit_ed else []) + [notiz]
        z.append("| " + " | ".join(_md_zelle(x) for x in werte) + " |")
    return "\n".join(z) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bericht", help="Markdown-Bericht schreiben")
    ap.add_argument("--json", help="Ergebnisse als JSON schreiben")
    ap.add_argument("--prozesse", type=int, default=4)
    ap.add_argument("--nur", help="nur diese Einträge, z. B. A01,B07")
    ap.add_argument("--editor", action="store_true",
                    help="zusätzlich Rohr-Editor (3D) gegen die STEP (braucht werkzeuge/mit_pg.py)")
    a = ap.parse_args(argv)
    katalog = laden()
    if a.nur:
        ids = set(a.nur.split(","))
        katalog["eintraege"] = [e for e in katalog["eintraege"] if e["id"] in ids]
    t0 = time.time()
    messungen = messen(dateien(katalog), a.prozesse)
    editor = None
    if a.editor:
        import geometrie_katalog_editor as gke
        editor = gke.pruefen([n for n in dateien(katalog) if not (messungen.get(n) or {}).get("fehler")])
    ergebnisse = auswerten(katalog, messungen, editor)
    dauer = time.time() - t0
    text = markdown(katalog, ergebnisse, messungen, dauer)
    if a.bericht:
        Path(a.bericht).write_text(text, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps({"ergebnisse": ergebnisse, "messungen": messungen, "editor": editor},
                                           ensure_ascii=False,
                                           indent=1, default=str), encoding="utf-8")
    if not a.bericht:
        print(text)
    ein = {e["id"]: e for e in katalog["eintraege"]}
    schlecht = [r["id"] for r in ergebnisse if unerwartet(ein[r["id"]], r)]
    if schlecht:
        print("Unerwartet:", ", ".join(schlecht), file=sys.stderr)
    return 1 if schlecht else 0


if __name__ == "__main__":
    sys.exit(main())
