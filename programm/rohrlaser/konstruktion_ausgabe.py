"""Ausgabe des Rahmen- und Gestellgenerators 2.0 (Phase 4, ohne Qt): Stückliste und Zuschnittliste einer berechneten
Konstruktion, für das Fenster, den Bericht nach dem Anlegen und die Angebotsakte.

Stückliste: je gleichem Rohr (Teil aus konstruktion.berechnen) Name, Profil, Werkstoff, Länge, Anzahl je Satz, Enden
(gerade, Gehrung mit Winkel, Sattel, Gegenrohr mit Winkel) und die Rohre der Konstruktion (Körper).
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


def stueckliste(k, erg, ergebnis_elemente=None):
    """Zeilen dict(pos, name, profil_id, werkstoff_id, laenge, anzahl, ende_a, ende_b, rohre) je Teil."""
    nr_zu_id = {}
    for eid, d in (ergebnis_elemente or {}).items():
        nr_zu_id[d["nr"]] = eid
    out = []
    for i, t in enumerate(erg.get("teile") or (), 1):
        out.append(dict(pos=i, name=t["name"], profil_id=t.get("profil_id") or k.get("profil_id"),
                        werkstoff_id=t.get("werkstoff_id") or k.get("werkstoff_id"), laenge=t["laenge"],
                        anzahl=len(t["lagen"]), ende_a=ende_text(t["eingaben"].get("a")),
                        ende_b=ende_text(t["eingaben"].get("b")),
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
                   f"({z['ende_a']} / {z['ende_b']}; Rohre {', '.join(z['rohre'])})")
    out.append(f"Zuschnitt für {saetze} Satz/Sätze (Stange {zahl(stange, 0)} mm, Schätzung):")
    for g in zuschnitt(zeilen, saetze, stange):
        out.append(f"{g['profil_id']} {g['werkstoff_id'] or ''}: {g['stueck']} Stück, {zahl(g['gesamt'], 0)} mm, "
                   f"{g['stangen']} Stangen" + (f", {g['zu_lang']} länger als die Stange" if g["zu_lang"] else ""))
    return out
