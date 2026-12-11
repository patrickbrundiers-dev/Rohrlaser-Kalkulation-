"""Ausgabe des Rahmen- und Gestellgenerators 2.0 (Phase 4, ohne Qt): Stückliste und Zuschnittliste einer berechneten
Konstruktion, für das Fenster, den Bericht nach dem Anlegen und die Angebotsakte.

Stückliste: je gleichem Rohr (Teil aus konstruktion.berechnen) Name, Profil, Werkstoff, Länge, Anzahl je Satz, Enden
(gerade, Gehrung mit Winkel, Sattel, Gegenrohr mit Winkel) und die Rohre der Konstruktion (Körper).
Verbindungen: je Knoten Art und beteiligte Rohre. pdf(): alles als PDF im Stil der Angebotsakte mit Bild der
3D-Ansicht (interne Dokumentation).
Zuschnittliste: je Profil und Werkstoff die Längen aller Rohre und wie viele Stangen sie brauchen (Stangenlänge
Vorgabe 6000 mm, Schnittfuge je Schnitt, absteigend erste passende Stange); das ist eine Schätzung für die Planung,
die Kalkulation der Positionen rechnet wie bisher je Position."""
from .rechnen import zahl

FUGE = 3.0          # mm Verlust je Schnitt für die Zuschnittliste (Schätzung)


def ende_text(e):
    """Kurzer Text eines Endes: gerade, Gehrung 45°, Sattel Ø48,3, Gegenrohr 40×40 30° …"""
    e = e or {}
    if e.get("gegen"):
        g = e["gegen"]
        mass = f"Ø{zahl(g['d'], 1)}" if not g.get("t") else f"{zahl(g['d'], 1)}×{zahl(g['t'], 1)}"
        w = g.get("winkel")
        return f"auf Rohr {mass}" + (f" {zahl(abs(w), 1)}° schräg" if w else "")
    if e.get("sattel"):
        return f"Sattel Ø{zahl(e['sattel'], 1)}"
    if e.get("winkel"):
        return f"Gehrung {zahl(e['winkel'], 1)}°"
    return "gerade"


def bohrungen_text(eingaben):
    """„2 × Ø12“ usw. aus den Bohrungen der Konturen (leer = keine)."""
    from collections import Counter
    n = Counter()
    for x in (eingaben or {}).get("konturen") or ():
        if x.get("art") == "Bohrung":
            n[float(x.get("d") or 0)] += int(x.get("anzahl") or 1)
    return ", ".join(f"{c} × Ø{zahl(d, 1)}" for d, c in sorted(n.items()))


def verbindungen(k):
    """Zeilen (Knoten, Art, Rohre) je Verbindung."""
    out = []
    for v in k.get("verbindungen") or ():
        if v.get("art") == "gehrung":
            out.append((v.get("knoten"), "Gehrung", ", ".join(v.get("elemente") or ())))
        else:
            out.append((v.get("knoten"), "Stoß", f"{v.get('durchlauf')} durch; " +
                        ", ".join(v.get("anschluss") or ()) + " stoßen an"))
    return out


def stueckliste(k, erg, ergebnis_elemente=None):
    """Zeilen dict(pos, name, profil_id, werkstoff_id, laenge, anzahl, ende_a, ende_b, bohrungen, rohre) je Teil."""
    nr_zu_id = {}
    for eid, d in (ergebnis_elemente or {}).items():
        nr_zu_id[d["nr"]] = eid
    out = []
    for i, t in enumerate(erg.get("teile") or (), 1):
        out.append(dict(pos=i, name=t["name"], profil_id=t.get("profil_id") or k.get("profil_id"),
                        werkstoff_id=t.get("werkstoff_id") or k.get("werkstoff_id"), laenge=t["laenge"],
                        anzahl=len(t["lagen"]), ende_a=ende_text(t["eingaben"].get("a")),
                        ende_b=ende_text(t["eingaben"].get("b")), bohrungen=bohrungen_text(t["eingaben"]),
                        rohre=[nr_zu_id.get(n, str(n)) for n in t.get("koerper") or ()]))
    return out


def zuschnitt(zeilen, saetze=1, stange=6000.0, fuge=FUGE):
    """Je (Profil, Werkstoff): dict(profil_id, werkstoff_id, stueck, gesamt [mm], stangen, rest [mm], zu_lang).
    Rohre länger als die Stange zählen in zu_lang und nicht in den Stangen."""
    gruppen = {}
    for z in zeilen:
        gruppen.setdefault((z["profil_id"], z["werkstoff_id"]), []).extend([float(z["laenge"])] *
                                                                          (z["anzahl"] * int(saetze)))
    out = []
    for (pid, wst), laengen in gruppen.items():
        stangen, zu_lang = [], 0
        for lg in sorted(laengen, reverse=True):
            if lg > stange:
                zu_lang += 1
                continue
            for i, frei in enumerate(stangen):
                if lg + fuge <= frei + 1e-9:
                    stangen[i] = frei - lg - fuge
                    break
            else:
                stangen.append(stange - lg - fuge)
        out.append(dict(profil_id=pid, werkstoff_id=wst, stueck=len(laengen), gesamt=round(sum(laengen), 1),
                        stangen=len(stangen), rest=round(sum(stangen), 1), zu_lang=zu_lang))
    return out


def text(k, erg, ergebnis_elemente=None, saetze=1, stange=6000.0):
    """Zeilen für Bericht und Meldung: Stückliste je Satz, danach Zuschnitt für alle Sätze."""
    zeilen = stueckliste(k, erg, ergebnis_elemente)
    out = ["Stückliste je Satz:"]
    for z in zeilen:
        out.append(f"{z['pos']}. {z['anzahl']} × {z['name']} {z['profil_id']} {zahl(z['laenge'], 1)} mm "
                   f"({z['ende_a']} / {z['ende_b']}" + (f"; Bohrungen {z['bohrungen']}" if z["bohrungen"] else "")
                   + f"; Rohre {', '.join(z['rohre'])})")
    out.append(f"Zuschnitt für {saetze} Satz/Sätze (Stange {zahl(stange, 0)} mm, Schätzung):")
    for g in zuschnitt(zeilen, saetze, stange):
        out.append(f"{g['profil_id']} {g['werkstoff_id'] or ''}: {g['stueck']} Stück, {zahl(g['gesamt'], 0)} mm, "
                   f"{g['stangen']} Stangen" + (f", {g['zu_lang']} länger als die Stange" if g["zu_lang"] else ""))
    return out


def pdf(pfad, k, erg, ergebnis_elemente=None, saetze=1, name="Gestell", bild=None, befunde=(), stange=6000.0):
    """Stückliste als PDF (A4, Stil der Angebotsakte, intern): Kopf mit Name und Sätzen, 3D-Bild (PNG-Pfad),
    Stückliste, Zuschnitt, Verbindungen, Hinweise der Prüfung."""
    import datetime

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Spacer

    from . import akte_pdf as ap
    st = ap._stile()
    zeilen = stueckliste(k, erg, ergebnis_elemente)
    breite = A4[0] - 30 * mm
    teile = [ap._p(f"Stückliste {name}", st["titel_i"]),
             ap._p(f"{saetze} Satz/Sätze · {sum(z['anzahl'] for z in zeilen)} Rohre je Satz · erstellt "
                   f"{datetime.date.today():%d.%m.%Y} · Rahmen- und Gestellgenerator (3D)", st["unter"]),
             Spacer(1, 3 * mm)]
    if bild:
        with open(bild, "rb") as f:
            b = ap._bild(f.read(), breite, 95 * mm)
        if b is not None:
            teile += [b, Spacer(1, 2 * mm)]
    daten = [["Pos", "Anzahl", "Name", "Profil", "Länge mm", "Ende A", "Ende B", "Bohrungen", "Rohre"]]
    for z in zeilen:
        daten.append([str(z["pos"]), f"{z['anzahl']} × {saetze}", z["name"], z["profil_id"] or "",
                      zahl(z["laenge"], 1), z["ende_a"], z["ende_b"], z["bohrungen"], ", ".join(z["rohre"])])
    teile += ap._ueberschrift("Stückliste je Satz", st)
    teile.append(ap._tabelle(daten, [9 * mm, 15 * mm, 26 * mm, 22 * mm, 16 * mm, 24 * mm, 24 * mm, 20 * mm, None],
                             rechts=(0, 4), stil=st))
    zs = zuschnitt(zeilen, saetze, stange)
    teile += ap._ueberschrift(f"Zuschnitt für {saetze} Satz/Sätze", st, f"Stange {zahl(stange, 0)} mm, Schnittfuge "
                              f"{zahl(FUGE, 0)} mm je Schnitt, erste passende Stange (Schätzung für die Planung)")
    teile.append(ap._tabelle([["Profil", "Werkstoff", "Stück", "Summe mm", "Stangen", "Rest mm", "länger als Stange"]]
                             + [[g["profil_id"] or "", g["werkstoff_id"] or "", str(g["stueck"]),
                                 zahl(g["gesamt"], 0), str(g["stangen"]), zahl(g["rest"], 0), str(g["zu_lang"])]
                                for g in zs], [30 * mm, 30 * mm, 16 * mm, 22 * mm, 18 * mm, 20 * mm, None],
                             rechts=(2, 3, 4, 5, 6), stil=st))
    vb = verbindungen(k)
    if vb:
        teile += ap._ueberschrift("Verbindungen", st)
        teile.append(ap._tabelle([["Knoten", "Art", "Rohre"]] + [list(v) for v in vb],
                                 [20 * mm, 20 * mm, None], stil=st, klein=True))
    hinweise = [b["text"] for b in befunde or ()]
    if hinweise:
        teile += ap._ueberschrift("Hinweise der Prüfung", st)
        teile += [ap._p("• " + h, st["text"]) for h in hinweise]
    SimpleDocTemplate(str(pfad), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                      bottomMargin=14 * mm, title=f"Stückliste {name}").build(teile)
    return pfad
