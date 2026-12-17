"""Genauigkeitsklassen je Rechengröße (Algorithmus 3.0, Paket Q0; Auftrag „Algorithmus- und Berechnungskern 2.0“
Abschnitte 4.3 und 11.5, Patrick 16.12.2026 „Alle Empfehlungen umsetzen“).

Jede Größe eines gemessenen Teils bekommt eine Klasse, die sagt, wie genau sie im verwendeten Modell ist:

  A  analytisch exakt         aus analytischen Flächen und Kurven (Ebene, Zylinder, Gerade, Kreis), Formel exakt
  B  numerisch mit Toleranz   numerisch berechnet (Ellipse, B-Spline, Oval, Biegung), Toleranz im Grund
  C  aus STEP-Kanten          Lage und Länge aus der STEP-Geometrie übernommen (Hülle, Endpunkte)
  D  für Anzeige genähert     3D-Netz, Skizze, DXF-Vorschau: nie Grundlage einer Rechnung
  E  unsicher                 nicht vollständig prüfbar; der Grund steht dabei

Nur Information: keine Zahl der Messung, des Schneidwegs oder der Kalkulation ändert sich. Ohne Qt. Unsicherheit
verschwindet nie durch Rundung: eine einzige Größe mit E macht das Teil insgesamt E.
"""
import json

A, B, C, D, E = "A", "B", "C", "D", "E"
KLASSEN = {A: "analytisch exakt", B: "numerisch mit Toleranz", C: "aus STEP-Kanten", D: "für Anzeige genähert",
           E: "unsicher"}
RANG = {A: 0, C: 1, B: 2, E: 9}       # Gesamtklasse = schlechteste Rechengröße (D zählt nie zur Rechnung)

ANALYTISCH = ("Rundrohr", "Quadratrohr", "Rechteckrohr", "Flachstahl", "Rundstahl", "Vierkantstahl", "Winkel",
              "U-Profil", "C-Profil", "L-Profil", "T-Profil", "I-/H-Träger", "Z-Profil", "RP-Profil", "Blech",
              "Blech gekantet")
NUMERISCH = ("Flachoval", "Halbflachoval", "Elliptisch")
KURVEN_EXAKT = ("Gerade", "Kreis")       # Kantenkatalog: Länge geschlossen berechnet
ZUR_ANZEIGE = "3D-Netz, Skizze und DXF-Vorschau"

# Größen in Anzeigereihenfolge: (Schlüssel, Name)
GROESSEN = (("profil", "Profil"), ("wand", "Wandstärke"), ("laenge", "Länge"), ("schneidweg", "Schneidweg"),
            ("enden", "Enden"), ("anzeige", "Darstellung"))


def _json(x):
    if isinstance(x, dict):
        return x
    try:
        return json.loads(x) if x else {}
    except (TypeError, ValueError):
        return {}


def _sicherheit(m):
    out = {}
    for teil in (m.get("sicherheit") or "").split(";"):
        k, _, v = teil.partition("=")
        if k.strip():
            out[k.strip()] = v.strip()
    return out


def _g(groesse, klasse, grund=""):
    return dict(groesse=groesse, klasse=klasse, grund=grund)


def _mm(x):
    return f"{x:.6f}".rstrip("0").rstrip(".") if isinstance(x, (int, float)) else str(x)


def klassen(m):
    """Genauigkeitsklassen eines gemessenen Teils m (Zeile der STEP-Messung) als
    [dict(groesse, klasse, grund)] in der Reihenfolge von GROESSEN; [] ohne Messung."""
    if not m or m.get("fehler"):
        return []
    if not m.get("profilform"):     # z. B. Kegelrohr: keine Maße übernommen – nie still ohne Klasse
        return [_g("profil", E, "kein Profilquerschnitt gefunden"), _g("anzeige", D, ZUR_ANZEIGE)]
    si = _sicherheit(m)
    q = _json(m.get("pruefung"))
    form = m.get("profilform") or ""
    codes = {e.get("code") for e in (q.get("einschraenkungen") or ()) if isinstance(e, dict)}
    netz = "netzbegrenzt" in codes
    out = []

    # Profil und Querschnitt
    if netz:
        out.append(_g("profil", E, "nur Facetten/Netz in der STEP: Maße netzbegrenzt"))
    elif si.get("profil") in ("unsicher", "von Hand") or "Sonderprofil" in form:
        out.append(_g("profil", E, "Profil nicht sicher erkannt" if "Sonderprofil" not in form
                      else "Sonderprofil: kein Standardquerschnitt"))
    elif form in NUMERISCH:
        out.append(_g("profil", B, "Ovalform über Fläche und Umfang bestimmt"))
    elif si.get("profil") == "wahrscheinlich":
        out.append(_g("profil", B, "Profil wahrscheinlich erkannt"))
    elif form in ANALYTISCH:
        out.append(_g("profil", A, "aus analytischen Flächen"))
    else:
        out.append(_g("profil", B, f"{form}: Querschnitt numerisch bestimmt"))

    # Wandstärke (nur Hohlprofile und Profile mit Wand)
    w = si.get("wandstaerke")
    if w:
        if netz:
            out.append(_g("wand", E, "Maße netzbegrenzt"))
        elif w == "unsicher":
            out.append(_g("wand", E, "Wandstärke nicht einheitlich gemessen"))
        elif w == "sicher":
            out.append(_g("wand", A, "aus Innen- und Außenradius der Biegung" if m.get("biegerohr")
                          else "Wandstärke sicher bestimmt"))
        else:
            out.append(_g("wand", B, f"Wandstärke {w}: nicht überall eindeutig bestimmt"))

    # Länge
    if netz:
        out.append(_g("laenge", E, "Maße netzbegrenzt"))
    elif si.get("laenge") == "unsicher":
        out.append(_g("laenge", E, "Länge nicht sicher bestimmt"))
    elif m.get("biegerohr"):
        out.append(_g("laenge", B, "gestreckte Länge über Mittellinie und Faktor neutrale Faser"))
    else:
        out.append(_g("laenge", C, "aus der Lage der Enden in der STEP"))

    # Schneidweg (Konturen und Enden)
    k = si.get("konturen")
    kat = q.get("kantenkatalog") or {}
    kurven = kat.get("kurven") or {}
    if k in (None, "", "nicht ausgewertet"):
        out.append(_g("schneidweg", E, "Konturen nicht ausgewertet"))
    elif netz:
        out.append(_g("schneidweg", E, "nur Facetten/Netz: keine exakten Kurven"))
    elif k == "unsicher":
        out.append(_g("schneidweg", E, "Konturen unsicher erkannt"))
    elif not kurven:
        out.append(_g("schneidweg", C, "Kurvenlängen aus der STEP (ohne Kantenkatalog)"))
    else:
        anders = sorted(a for a in kurven if a not in KURVEN_EXAKT)
        tol = kat.get("max_tol_mm")
        if anders:
            out.append(_g("schneidweg", B, "numerisch für " + ", ".join(anders)
                          + (f", Kantentoleranz bis {_mm(tol)} mm" if tol else "")))
        else:
            out.append(_g("schneidweg", A, "nur Geraden und Kreise"))
    if q.get("pruefumfang") == "eingeschränkt" and out[-1]["klasse"] == A:
        out[-1] = _g("schneidweg", B, "Prüfung eingeschränkt: " + ", ".join(sorted(c for c in codes if c)))

    # Enden
    en = si.get("enden")
    if en == "unsicher":
        out.append(_g("enden", E, "Endkontur unsicher"))
    elif en:
        out.append(_g("enden", out[-1]["klasse"] if out[-1]["groesse"] == "schneidweg" else C,
                      "wie Schneidweg" if en == "sicher" else f"Endkontur {en}"))

    out.append(_g("anzeige", D, ZUR_ANZEIGE))
    return out


def gesamt(liste):
    """Gesamtklasse = schlechteste Rechengröße (ohne Darstellung); '' ohne Größen."""
    rechnung = [x["klasse"] for x in liste or () if x.get("klasse") in RANG]
    return max(rechnung, key=RANG.get) if rechnung else ""


def speicherform(m):
    """Für positionen.step_merkmale['genauigkeit']: {'gesamt': Klasse, 'groessen': [...]} oder None."""
    liste = klassen(m)
    return dict(gesamt=gesamt(liste), groessen=liste) if liste else None


def aus_position(p):
    """Gespeicherte Klassen einer Position ({'gesamt', 'groessen'}) oder None (von Hand angelegt, vor 0.9.740
    eingelesen)."""
    sm = _json((p or {}).get("step_merkmale"))
    g = sm.get("genauigkeit")
    return g if isinstance(g, dict) and g.get("groessen") else None


def text(liste, html_=False):
    """Eine Zeile: 'Genauigkeit B – Profil A, Länge C, Schneidweg B (numerisch für Ellipse) …'."""
    if not liste:
        return ""
    name = dict(GROESSEN)
    teile = []
    for x in liste:
        if x["groesse"] == "anzeige":
            continue
        t = f"{name.get(x['groesse'], x['groesse'])} {x['klasse']}"
        if x["klasse"] in (B, E) and x.get("grund"):
            t += f" ({x['grund']})"
        teile.append(t)
    gs = gesamt(liste)
    kopf = f"Genauigkeit {gs} {KLASSEN.get(gs, '')}"
    if html_:
        import html as h
        kopf = f"<b>{h.escape(kopf)}</b>"
        return kopf + " – " + h.escape("; ".join(teile))
    return kopf + " – " + "; ".join(teile)


def position_klasse(p):
    """Gesamtklasse einer Position (A/B/C/E) oder '' ohne gespeicherte Klassen (Plan 4.0 R4, Positionsliste)."""
    g = aus_position(p)
    return (g.get("gesamt") or "") if g else ""


def position_text(p):
    """Zeile wie text() ohne das Wort „Genauigkeit“ für Tooltip und internes Kalkulationsblatt, '' ohne Klassen."""
    g = aus_position(p)
    if not g:
        return ""
    t = text(g.get("groessen") or [])
    return t[len("Genauigkeit "):] if t.startswith("Genauigkeit ") else t


def unsicher(p):
    """True, wenn die Position insgesamt Klasse E hat (Angebots-Check: nur Hinweis, Plan 4.0 F-3)."""
    return position_klasse(p) == E

