"""Das Programm lernt (Plan „Programm soll lernen“, Patrick 08.11.2026, Freigabe „Alle Empfehlungen“ = F1a F2a F3a F4a).

Lernzentrale: alles, was das Programm gelernt hat, an einem Ort (uebersicht), jeder Eintrag lässt sich einzeln
vergessen (vergessen). Quellen:
- Zusatzarbeit-Vorschläge (neu, Tabelle 'gelernt', Art ZUSATZ): ✓ (übernommen) oder ✗ (abgelehnt) je Kunde und
  Zusatzarbeit. Gezählt wird je Angebot (20 Positionen auf einmal ablehnen zählt einmal). Nach SCHWELLE gleichen
  Entscheidungen in verschiedenen Angeboten hintereinander gilt sie als gelernt (F2a); eine andere Entscheidung fängt
  wieder bei 1 an. Gelerntes wendet der STEP-Import selbst an (F3a, angebot_automatik.nach_import): Vorschlag gleich
  übernehmen bzw. gleich ablehnen, mit Einblendung und Rückgängig im Automatik-Protokoll.
- Aus Nacharbeit (nacharbeit.py, Einstellung 'nacharbeit_gelernt'), Teileart und Profilzuordnung aus dem
  STEP-Prüfdialog (step.ART_GELERNT, step.PROFIL_GELERNT), Zukauf-/Fertigungsteil von Hand (zukaufteile.GELERNT,
  je Bauteilname + Geometrie, 21.11.2026), Kennwert-Vorschläge und -Freigaben (kennwerte.py).
Teilen (F1a): die Tabelle 'gelernt' geht wie Stammdaten über den gemeinsamen Ordner (teilen.GETEILT, je Zeile die
neueste Änderung); die Einstellungen EINSTELLUNGEN_GETEILT ebenso, beim Lesen je Eintrag gemischt (mischen), damit
Gelerntes der Kollegen das eigene nicht verdrängt. Vergessen schreibt bei diesen Einstellungen einen leeren Eintrag
(Grabstein), damit es auch bei den Kollegen weg ist.
trefferquote: beauftragte und abgelehnte Angebote eines Kunden als Hinweis neben dem Gewinn (F4: nur Hinweis, der
Gewinn ändert sich nie von allein). Ohne Qt."""
import datetime
import json

from .stammdaten import Feld, Tabelle
from . import db_verbindung
from . import protokoll
from .zahlen import jetzt_text as _jetzt  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

SCHWELLE = 3                    # F2a: nach 3 gleichen Entscheidungen (in verschiedenen Angeboten) gilt es als gelernt
ZUSATZ = "zusatz"
JA, NEIN = "ja", "nein"
AUS = "aus"                     # Status: nicht mehr lernen (gesperrt)
ARTEN = {ZUSATZ: "Zusatzarbeit-Vorschlag", "gewinde_bohrung": "Gewinde je Bohrung (Hinweis)"}   # gewinde_lernen.ART
TABELLE = "gelernt"
GELERNT = Tabelle(
    TABELLE, "Gelerntes",
    (Feld("art", "Art", breite=110),
     Feld("kundennr", "Kunde", breite=80),
     Feld("schluessel", "Schlüssel", breite=160),
     Feld("titel", "Titel", breite=200),
     Feld("wert", "Entscheidung", breite=70),             # ja | nein
     Feld("angebote", "Angebote", breite=120),            # JSON-Liste der Angebote der laufenden Folge
     Feld("ja", "Übernommen", "ganz", breite=60),
     Feld("nein", "Abgelehnt", "ganz", breite=60),
     Feld("status", "Status", breite=60),                 # leer | aus
     Feld("angewendet", "Angewendet", "ganz", breite=60),  # I10: so oft hat der Import es selbst angewendet
     Feld("zurueck", "Zurückgenommen", "ganz", breite=60),  # I10: so oft danach rückgängig gemacht
     Feld("kuerzel", "Wer", breite=50),
     Feld("geaendert", "Geändert", breite=130)),
    ("art", "kundennr", "schluessel"),
    "Was das Programm aus Entscheidungen gelernt hat (Lernzentrale, lernen.py).")
# gelernte Einstellungen, die über den gemeinsamen Ordner gehen (teilen.EINSTELLUNGEN_GETEILT, je Eintrag gemischt)
NACHARBEIT, STEP_ART, STEP_PROFIL = "nacharbeit_gelernt", "step_art_gelernt", "step_profil_gelernt"
MUSTER_AB = "muster_abgelehnt"          # muster.ABGELEHNT (I3/I4 nicht übernommen)
STEP_ZUKAUF = "step_zukauf_gelernt"     # zukaufteile.GELERNT: Zukauf-/Fertigungsteil je Name + Geometrie (N6)
KONSTRUKTION_VORLAGEN = "konstruktion_vorlagen"   # konstruktion_einfach: eigene Vorlagen des Rahmengenerators
EINSTELLUNGEN_GETEILT = (NACHARBEIT, STEP_ART, STEP_PROFIL, MUSTER_AB, STEP_ZUKAUF, KONSTRUKTION_VORLAGEN)
KENNWERT_AB = 0.05              # Startseite: Kennwert-Vorschlag erst ab 5 % Abweichung Ist ÷ Soll
TREFFER_AB = 3                  # Trefferquote erst ab 3 entschiedenen Angeboten des Kunden
VERLERNEN_AB = 2                # I10: nach so vielen Rücknahmen von selbst Angewendetem ist es verlernt


def _kuerzel(db):
    try:
        return str(db.einstellung("benutzer_kuerzel") or "")
    except Exception:
        return ""


def _liste(text):
    try:
        w = json.loads(text) if text else []
    except (TypeError, ValueError):
        w = []
    return w if isinstance(w, list) else []


def _zeile(db, art, kundennr, schluessel):
    r = db.con.execute("SELECT * FROM gelernt WHERE art=? AND COALESCE(kundennr, '')=? AND COALESCE(schluessel, '')=?",
                       (art, str(kundennr or ""), str(schluessel or ""))).fetchone()
    return dict(r) if r is not None else None


def gelernt(z):
    """Entscheidung der Zeile (JA/NEIN), wenn sie gelernt ist, sonst None."""
    if not z or z.get("status") == AUS or z.get("wert") not in (JA, NEIN):
        return None
    return z["wert"] if len(_liste(z.get("angebote"))) >= SCHWELLE else None


def entscheiden(db, art, kundennr, schluessel, ja, angebot_id=None, titel=None):
    """Eine Entscheidung (✓ = ja, ✗ = nein) zählen. Je Angebot zählt sie einmal; eine andere Entscheidung fängt die
    Folge neu an. Ergebnis: JA/NEIN, wenn die Sache gerade (mit dieser Entscheidung) gelernt ist, sonst None.
    Scheitert nie laut: Lernen darf keine Bedienung verhindern."""
    from . import funktionen
    if not kundennr or not schluessel or getattr(db, "nur_lesen", None) or not funktionen.an(funktionen.LERNEN, db):
        return None
    wert = JA if ja else NEIN
    try:
        z = _zeile(db, art, kundennr, schluessel)
        if z and z.get("status") == AUS:
            return None
        vorher = gelernt(z)
        angebote = _liste(z.get("angebote")) if z else []
        if z and z.get("wert") == wert:
            if angebot_id in angebote:
                return None             # dieses Angebot zählt schon
            angebote = (angebote + [angebot_id])[-20:]
        else:
            angebote = [angebot_id]
        werte = dict(art=art, kundennr=str(kundennr), schluessel=str(schluessel), titel=titel or str(schluessel),
                     wert=wert, angebote=json.dumps(angebote), ja=((z or {}).get("ja") or 0) + (1 if ja else 0),
                     nein=((z or {}).get("nein") or 0) + (0 if ja else 1), kuerzel=_kuerzel(db), geaendert=_jetzt())
        with db.con:
            if z is None:
                namen = ", ".join(werte)
                db.con.execute(f"INSERT INTO gelernt ({namen}) VALUES ({', '.join('?' * len(werte))})",
                               list(werte.values()))
            else:
                db.con.execute("UPDATE gelernt SET " + ", ".join(f'"{k}"=?' for k in werte) + " WHERE id=?",
                               [*werte.values(), z["id"]])
        neu = gelernt(dict(werte, status=""))
        return neu if neu and neu != vorher else None
    except Exception:
        return None


def wirksam(db, art, kundennr):
    """Gelernte Entscheidungen eines Kunden: {Schlüssel: JA/NEIN}; Funktion „Lernen“ aus: leer (bleibt gespeichert)."""
    from . import funktionen
    if not kundennr or not funktionen.an(funktionen.LERNEN, db):
        return {}
    try:
        zeilen = db.con.execute("SELECT * FROM gelernt WHERE art=? AND kundennr=?", (art, str(kundennr))).fetchall()
    except Exception:
        return {}
    out = {}
    for r in zeilen:
        w = gelernt(dict(r))
        if w:
            out[r["schluessel"]] = w
    return out


def angewendet(db, art, kundennr, schluessel_liste):
    """I10: der Import hat Gelerntes selbst angewendet – zählen (für die Lernzentrale). Scheitert nie laut."""
    try:
        with db.con:
            for s in schluessel_liste:
                db.con.execute("UPDATE gelernt SET angewendet=COALESCE(angewendet, 0) + 1 WHERE art=? AND kundennr=? "
                               "AND schluessel=?", (art, str(kundennr), str(s)))
    except Exception:
        protokoll.warnung("Lernen: Anwendung nicht gezählt")


def zurueckgenommen(db, art, kundennr, schluessel_liste):
    """I10 Selbstkorrektur: selbst Angewendetes wurde im Automatik-Protokoll zurückgenommen. Nach VERLERNEN_AB
    Rücknahmen ist der Eintrag verlernt (Zählung beginnt neu, er wird wieder nur beobachtet). Ergebnis: Titel der
    verlernten Einträge."""
    verlernt = []
    try:
        with db.con:
            for s in schluessel_liste:
                z = _zeile(db, art, kundennr, s)
                if not z or not gelernt(z):
                    continue
                n = (z.get("zurueck") or 0) + 1
                if n >= VERLERNEN_AB:
                    db.con.execute("UPDATE gelernt SET angebote='[]', zurueck=0, geaendert=?, kuerzel=? WHERE id=?",
                                   (_jetzt(), _kuerzel(db), z["id"]))
                    verlernt.append(z.get("titel") or str(s))
                else:
                    db.con.execute("UPDATE gelernt SET zurueck=?, geaendert=?, kuerzel=? WHERE id=?",
                                   (n, _jetzt(), _kuerzel(db), z["id"]))
    except Exception:
        protokoll.warnung("Lernen: Rücknahme nicht gespeichert")
    return verlernt


def text_gelernt(name, wert, kundennr):
    if wert == JA:
        return (f"Gelernt: „{name}“ haben Sie bei Kunde {kundennr} {SCHWELLE}-mal übernommen – beim nächsten "
                "STEP-Import übernimmt das Programm den Vorschlag gleich (KI → Lernzentrale …).")
    return (f"Gelernt: „{name}“ haben Sie bei Kunde {kundennr} {SCHWELLE}-mal abgelehnt – beim nächsten STEP-Import "
            "lehnt das Programm den Vorschlag gleich ab (KI → Lernzentrale …).")


# ---------------------------------------------------------------------- gelernte Einstellungen teilen (F1a)
def mischen(name, hier, dort):
    """Gelernte Einstellung name beim Abgleich: dort (neuer, von einem Kollegen) gewinnt je Eintrag, eigene Einträge,
    die er nicht hat, bleiben. hier/dort als JSON-Text. Ergebnis: JSON-Text."""
    try:
        a = json.loads(hier) if hier else {}
        b = json.loads(dort) if dort else {}
    except (TypeError, ValueError):
        return dort
    if not isinstance(a, dict) or not isinstance(b, dict):
        return dort
    out = dict(a)
    for k, v in b.items():
        if name == STEP_PROFIL and isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = {**out[k], **v}
        else:
            out.pop(k, None)
            out[k] = v
    if name in (STEP_ART, STEP_ZUKAUF):
        out = dict(list(out.items())[-5000:])
    return json.dumps(out, ensure_ascii=False)


# ---------------------------------------------------------------------- Lernzentrale
def _datum(text):
    return str(text or "")[:16].replace("T", " ")


def _kunden(db):
    try:
        return {str(z.get("kundennr")): z.get("name") or "" for z in db.zeilen("kunden")}
    except Exception:
        return {}


def _kunde(namen, nr):
    if not nr:
        return "alle Kunden"
    return f"{nr} {namen.get(str(nr), '')}".strip()


def uebersicht(db, mit_kennwerten=True):
    """Alles Gelernte: [dict(quelle, schluessel, bereich, kunde, was, stand, wann, vergessen (bool))], Gelerntes
    zuerst, darin nach Bereich."""
    namen = _kunden(db)
    out = []
    try:
        zeilen = [dict(r) for r in db.con.execute("SELECT * FROM gelernt ORDER BY id")]
    except Exception:
        zeilen = []
    from . import step_lernen
    for z in zeilen:
        if z.get("art") in step_lernen.ARTEN:        # STEP-Entscheidungen je Kunde (A-2026-007 P4)
            e, _, kat = str(z.get("wert") or "").partition("|")
            ziel = (f"{e} ({kat})" if kat else e) if z.get("art") == step_lernen.ZUKAUF else e
            gesperrt = z.get("status") == AUS
            out.append(dict(quelle=TABELLE, schluessel=z["id"], art=z.get("art"), bereich=step_lernen.ARTEN[z["art"]],
                            kunde="alle Kunden (freigegeben)" if z.get("kundennr") == step_lernen.ALLE else
                            _kunde(namen, z.get("kundennr")) if z.get("kundennr") else "ohne Kunde",
                            was=f"„{z.get('titel')}“ beim nächsten Import gleich als {ziel} ({z.get('ja') or 0}× so "
                                "entschieden" + (f"; {z['angewendet']}× selbst angewendet" if z.get("angewendet") else "")
                                + ")",
                            stand="gesperrt (lernt nicht mehr)" if gesperrt else "gelernt",
                            wann=_datum(z.get("geaendert")) + (f" ({z['kuerzel']})" if z.get("kuerzel") else ""),
                            gelernt=not gesperrt, vergessen=True))
            continue
        w = gelernt(z)
        n = len(_liste(z.get("angebote")))
        tat = "übernehmen" if z.get("wert") == JA else "ablehnen"
        if z.get("art") == "gewinde_bohrung" and z.get("status") != AUS:
            # G5: nur Hinweis beim nächsten Import, nie selbst angewendet
            w, stand = None, "Hinweis beim nächsten Import"
            was = f"„{z.get('titel')}“ zuletzt {'bestätigt' if z.get('wert') == JA else 'abgelehnt'}"
        elif z.get("status") == AUS:
            stand, was = "gesperrt (lernt nicht mehr)", f"„{z.get('titel')}“"
        elif w:
            stand, was = "gelernt", f"„{z.get('titel')}“ gleich {tat}"
        else:
            stand, was = f"beobachtet ({n} von {SCHWELLE})", f"„{z.get('titel')}“ {tat}?"
        out.append(dict(quelle=TABELLE, schluessel=z["id"], bereich=ARTEN.get(z.get("art"), z.get("art")),
                        kunde=_kunde(namen, z.get("kundennr")),
                        was=was + f" (bisher {z.get('ja') or 0}× übernommen, {z.get('nein') or 0}× abgelehnt"
                                  + (f"; {z['angewendet']}× selbst angewendet, {z.get('zurueck') or 0}× zurückgenommen"
                                     if z.get("angewendet") else "") + ")",
                        stand=stand, wann=_datum(z.get("geaendert")) + (f" ({z['kuerzel']})" if z.get("kuerzel") else ""),
                        gelernt=bool(w), vergessen=True))
    from . import nacharbeit
    for k, e in (_einstellung(db, NACHARBEIT) or {}).items():
        if not isinstance(e, dict) or e.get("status") == "vergessen" or k.count("|") < 2:
            continue
        kundennr, art, wert = k.split("|", 2)
        n = len(e.get("angebote") or ())
        st = e.get("status") or ""
        stand = {"gelernt": "gelernt (im Importprofil bzw. in den Kundenvorgaben)", "abgelehnt": "nicht übernehmen",
                 "gefragt": "gefragt"}.get(st, f"beobachtet ({n} von {nacharbeit.SCHWELLE})")
        w = f"{wert} mm" if art == "stange" else wert
        out.append(dict(quelle=NACHARBEIT, schluessel=k, bereich="Nacharbeit nach dem Import",
                        kunde=_kunde(namen, kundennr), was=f"{nacharbeit.ARTEN.get(art, art)} {w}", stand=stand,
                        wann="", gelernt=st == "gelernt", vergessen=True))
    gruppen = {}
    from .step import _gelernt_wert
    for k, v in (_einstellung(db, STEP_ART) or {}).items():
        g = _gelernt_wert(v)[0]     # seit L3 [Gruppe, Datum] (Liste, nicht hashbar: Lernzentrale stürzte ab, 20.11.)
        if g:
            gruppen[g] = gruppen.get(g, 0) + 1
    for g, n in sorted(gruppen.items()):
        out.append(dict(quelle=STEP_ART, schluessel=g, bereich="STEP: Teileart", kunde="alle Kunden (alt)",
                        was=f"{n} Teil{'e' if n != 1 else ''} beim nächsten Import gleich als „{g}“", stand="gelernt",
                        wann="", gelernt=True, vergessen=True))
    zk = {}
    for k, v in (_einstellung(db, STEP_ZUKAUF) or {}).items():
        if isinstance(v, (list, tuple)) and v and v[0]:
            e = (str(v[0]), str(v[1]) if len(v) > 1 and v[1] else "")
            zk[e] = zk.get(e, 0) + 1
    for (e, kat), n in sorted(zk.items()):
        out.append(dict(quelle=STEP_ZUKAUF, schluessel=[e, kat], bereich="STEP: Zukaufteil/Fertigungsteil",
                        kunde="alle Kunden (alt)", was=f"{n} Teil{'e' if n != 1 else ''} (gleicher Name, gleiche Geometrie) "
                                                f"beim nächsten Import gleich als {e}" + (f" ({kat})" if kat else ""),
                        stand="gelernt", wann="", gelernt=True, vergessen=True))
    for kundennr, regeln in (_einstellung(db, STEP_PROFIL) or {}).items():
        for gemessen, ziel in (regeln or {}).items() if isinstance(regeln, dict) else ():
            if ziel and ziel != gemessen:
                out.append(dict(quelle=STEP_PROFIL, schluessel=[kundennr, gemessen], bereich="STEP: Profil",
                                kunde=_kunde(namen, kundennr), was=f"gemessen {gemessen} → {ziel}", stand="gelernt",
                                wann="", gelernt=True, vergessen=True))
    if mit_kennwerten:
        from . import muster
        for v in muster_reif(db):
            out.append(dict(quelle="muster", schluessel=v, bereich="Vorschlag: " + (
                "Erkennungswort" if v["art"] == "wort" else "Arbeitsgang-Regel"), kunde="alle Kunden",
                was=muster.text(v), stand="wartet auf Übernehmen", wann="", gelernt=False, vergessen=True))
        from . import einsichten
        for v in einsichten.vorschlaege(db):            # I7 Kundenvorgabe, I11 Programmier-/Schneidzeit
            out.append(dict(quelle="einsicht", schluessel=v, bereich=v["bereich"], kunde=v["kunde"], was=v["text"],
                            stand="wartet auf Übernehmen" if einsichten.uebernehmbar(v) else "Hinweis", wann="",
                            gelernt=False, vergessen=True))
        d = durchlauf(db)
        if d:
            out.append(dict(quelle="durchlauf", schluessel=None, bereich="Lieferzeit", kunde="alle Kunden",
                            was=f"Freigabe bis Fertig gemeldet im Mittel {d['median']:.0f} Arbeitstage "
                                f"({d['n']} Aufträge)", stand="gelernt (Hinweis im Angebots-Check)", wann="",
                            gelernt=True, vergessen=False))
        for v in kennwerte_reif(db):
            out.append(dict(quelle="kennwerte", schluessel=None, bereich="Kennwert-Vorschlag", kunde="alle Kunden",
                            was=f"{v['titel']} {_schluessel_text(v['schluessel'])}: Ist ÷ Soll "
                                f"{v['faktor']:.2f} aus {v['n']} Aufträgen",
                            stand="wartet auf Freigabe", wann="", gelernt=False, vergessen=False))
        for h in _freigaben(db):
            out.append(dict(quelle="kennwerte_historie", schluessel=h["id"], bereich="Kennwert freigegeben",
                            kunde="alle Kunden", was=f"{h.get('quelle')} {_schluessel_text(h.get('schluessel'))}: "
                                                     f"Faktor {h.get('faktor') or 0:.3f}",
                            stand="gelernt", wann=_datum(h.get("datum")), gelernt=True, vergessen=True))
    out.sort(key=lambda e: (not e["gelernt"], e["bereich"], e["kunde"]))
    return out


def _schluessel_text(s):
    if isinstance(s, str):
        try:
            s = json.loads(s)
        except ValueError:
            return s
    return "(" + ", ".join(str(x) for x in s if x not in (None, "")) + ")" if isinstance(s, (list, tuple)) else ""


def _einstellung(db, name):
    try:
        w = db.einstellung(name)
    except Exception:
        return {}
    return w if isinstance(w, dict) else {}


def _freigaben(db):
    try:
        return [z for z in db.zeilen("kennwerte_historie") if not z.get("zurueck")]
    except Exception:
        return []


def vergessen(db, eintrag):
    """Eintrag der Übersicht vergessen. Ergebnis: Text für die Meldung."""
    from .datenbank import Lesemodus
    if db.nur_lesen:
        raise Lesemodus(f"Lesemodus – {db.nur_lesen}.")
    q, s = eintrag["quelle"], eintrag["schluessel"]
    if q == TABELLE:
        with db.con:
            db.con.execute("DELETE FROM gelernt WHERE id=?", (s,))
    elif q == NACHARBEIT:
        d = _einstellung(db, NACHARBEIT)
        d[s] = dict(angebote=[], status="vergessen")        # Grabstein für die Kollegen; merken fängt neu an
        db.einstellung_setzen(NACHARBEIT, d)
    elif q == STEP_ART:
        d = _einstellung(db, STEP_ART)
        from .step import _gelernt_wert
        db.einstellung_setzen(STEP_ART, {k: (None if _gelernt_wert(v)[0] == s else v) for k, v in d.items()})
    elif q == STEP_ZUKAUF:
        d = _einstellung(db, STEP_ZUKAUF)
        e, kat = s
        db.einstellung_setzen(STEP_ZUKAUF, {k: (None if isinstance(v, (list, tuple)) and v and v[0] == e and
                                                (str(v[1]) if len(v) > 1 and v[1] else "") == kat else v)
                                            for k, v in d.items()})
    elif q == STEP_PROFIL:
        d = _einstellung(db, STEP_PROFIL)
        kundennr, gemessen = s
        regeln = dict(d.get(kundennr) or {})
        regeln[gemessen] = None
        d[kundennr] = regeln
        db.einstellung_setzen(STEP_PROFIL, d)
    elif q == "muster":
        from . import muster
        return muster.ablehnen(db, s)
    elif q == "einsicht":
        from . import einsichten
        return einsichten.ablehnen(db, s)
    elif q == "kennwerte_historie":
        from . import kennwerte
        kennwerte.zuruecknehmen(db, s)
    else:
        raise ValueError("Dieser Eintrag lässt sich hier nicht vergessen.")
    return f"Vergessen: {eintrag['bereich']} – {eintrag['was']}"


def sperren(db, eintrag):
    """Eintrag der Tabelle sperren (Zusatzarbeit-Vorschlag, STEP-Entscheidung je Kunde): das Programm lernt dafür
    nichts mehr und wendet es nicht mehr an (bis Vergessen). Ergebnis: Text."""
    if eintrag["quelle"] != TABELLE:
        raise ValueError("Sperren geht nur für Zusatzarbeit-Vorschläge und STEP-Entscheidungen je Kunde.")
    with db.con:
        db.con.execute("UPDATE gelernt SET status=?, angebote='[]', geaendert=? WHERE id=?",
                       (AUS, _jetzt(), eintrag["schluessel"]))
    return f"Gesperrt: {eintrag['was']}"


# ---------------------------------------------------------------------- Kennwerte melden sich selbst
_REIF = {}


def kennwerte_reif(db, mindest_n=5):
    """Kennwert-Vorschläge mit genug Daten (status ok) und mindestens KENNWERT_AB Abweichung; gemerkt, bis sich die
    Datendatei ändert."""
    from . import funktionen, kennwerte
    try:
        if not funktionen.an("funktion_nachkalkulation", db) or not funktionen.an(funktionen.LERNEN, db):
            return []
        stand = (db.con.total_changes, db_verbindung.aenderungsstand(db.con))
    except Exception:
        return []
    alt = _REIF.get(id(db))
    if alt and alt[0] == stand:
        return alt[1]
    try:
        v = [x for x in kennwerte.vorschlaege(db, mindest_n) if x.get("status") == "ok"
             and isinstance(x.get("faktor"), (int, float)) and abs(x["faktor"] - 1) >= KENNWERT_AB]
    except Exception:
        v = []
    _REIF[id(db)] = (stand, v)
    return v


def _stand(db):
    return (db.con.total_changes, db_verbindung.aenderungsstand(db.con))


_MUSTER = {}


def muster_reif(db):
    """Vorschläge aus Handeinträgen (muster.vorschlaege, I3/I4), gemerkt, bis sich die Datendatei ändert."""
    from . import funktionen, muster
    if not funktionen.an(funktionen.REGELVORSCHLAEGE, db):
        return []
    try:
        stand = _stand(db)
        alt = _MUSTER.get(id(db))
        if alt and alt[0] == stand:
            return alt[1]
        v = muster.vorschlaege(db)
    except Exception:
        return []
    _MUSTER[id(db)] = (stand, v)
    return v


def muster_text(db):
    v = muster_reif(db)
    if not v:
        return None
    return (f"{len(v)} {'Vorschläge' if len(v) > 1 else 'Vorschlag'} aus Ihren Handeinträgen (Erkennungswort oder "
            "Arbeitsgang-Regel; Doppelklick: Lernzentrale)")


def kennwerte_text(db):
    v = kennwerte_reif(db)
    if not v:
        return None
    return (f"{len(v)} Kennwert-{'Vorschläge' if len(v) > 1 else 'Vorschlag'} aus der Nachkalkulation mit genug Daten "
            "(Doppelklick: Lernzentrale)")


# ---------------------------------------------------------------------- Trefferquote (Hinweis beim Gewinn)
def trefferquote(db, kundennr, ohne_id=None):
    """Beauftragte und abgelehnte Angebote des Kunden (auch die der Kollegen, ohne ersetzte Fassungen): dict(
    beauftragt, abgelehnt, quote, gewinn_ja, gewinn_nein (Ø Gewinn in %), preis_zu_hoch) oder None (unter
    TREFFER_AB entschiedenen Angeboten)."""
    from . import funktionen
    from .absage import letzte
    if not kundennr or not funktionen.an(funktionen.PREIS_HINWEISE, db):
        return None
    try:
        zeilen = db.con.execute("SELECT id, nummer, staffel_bezug, vorgang, gewinn, vk_gewinn, versand, vk_netto FROM "
                                "angebote WHERE kundennr=? AND COALESCE(ersetzt_durch, '') = '' AND id IS NOT ?",
                                (str(kundennr), ohne_id)).fetchall()
    except Exception:
        return None
    from .staffel_einzelangebot import ein_vorgang     # Hauptangebot + Stufen: ein Vorgang (C-2026-005 P6-G)
    zeilen = ein_vorgang([dict(r) for r in zeilen])
    ja, nein, zu_teuer, abstand = [], [], 0, []
    for r in zeilen:
        v = r["vorgang"] or "Entwurf"
        g = r["gewinn"] if isinstance(r["gewinn"], (int, float)) else r["vk_gewinn"]
        if v == "Beauftragt":
            ja.append(g)
        elif v == "Abgelehnt":
            nein.append(g)
            try:
                versand = json.loads(r["versand"]) if r["versand"] else []
            except ValueError:
                versand = []
            a = letzte(dict(versand=versand if isinstance(versand, list) else []))
            zu_teuer += bool(a and a.get("grund") == "Preis zu hoch")
            netto = r["vk_netto"]
            if a and isinstance(a.get("preis"), (int, float)) and a["preis"] > 0 and isinstance(netto, (int, float)) \
                    and netto > 0:
                abstand.append(netto / a["preis"] - 1)      # I5: um so viel teurer als der Wettbewerb
    n = len(ja) + len(nein)
    if n < TREFFER_AB:
        return None

    def mittel(werte):
        w = [x for x in werte if isinstance(x, (int, float))]
        return sum(w) / len(w) if w else None
    return dict(beauftragt=len(ja), abgelehnt=len(nein), quote=len(ja) / n, gewinn_ja=mittel(ja),
                gewinn_nein=mittel(nein), preis_zu_hoch=zu_teuer, abstand=mittel(abstand), n_abstand=len(abstand))


TREFFER_GEWINN_AB = 5           # Trefferquote je Gewinnhöhe erst ab 5 entschiedenen Angeboten der Gewinnklasse


def trefferquote_gewinn(db, ohne_id=None):
    """Lernen aus Annahme und Ablehnung (Master-Prompt 21.11.2026, Punkt 8): beauftragte und abgelehnte Angebote aller
    Kunden je Gewinnklasse (absage.GEWINN_KLASSEN, ohne ersetzte Fassungen): [dict(klasse, beauftragt, abgelehnt,
    quote)] in der Reihenfolge der Klassen, quote None unter TREFFER_GEWINN_AB. Nur Hinweis, ändert nichts."""
    from . import absage, funktionen
    if not funktionen.an(funktionen.PREIS_HINWEISE, db):
        return []
    try:
        zeilen = db.con.execute("SELECT id, nummer, staffel_bezug, vorgang, gewinn, vk_gewinn FROM angebote WHERE "
                                "COALESCE(ersetzt_durch, '') = '' AND id IS NOT ?", (ohne_id,)).fetchall()
    except Exception:
        return []
    from .staffel_einzelangebot import ein_vorgang     # Hauptangebot + Stufen: ein Vorgang (C-2026-005 P6-G)
    zeilen = [z for z in ein_vorgang([dict(r) for r in zeilen]) if z.get("vorgang") in ("Beauftragt", "Abgelehnt")]
    je = {t: [0, 0] for _, t in absage.GEWINN_KLASSEN}
    for r in zeilen:
        g = absage.gewinn_wert(dict(gewinn=r["gewinn"], vk_gewinn=r["vk_gewinn"]))
        if g is None:
            continue
        je[absage.gewinn_klasse(g)][0 if r["vorgang"] == "Beauftragt" else 1] += 1
    out = []
    for _, k in absage.GEWINN_KLASSEN:
        ja, nein = je[k]
        out.append(dict(klasse=k, beauftragt=ja, abgelehnt=nein,
                        quote=ja / (ja + nein) if ja + nein >= TREFFER_GEWINN_AB else None))
    return out


def gewinn_hinweis(klassen, gewinn):
    """Eine Zeile zur Trefferquote bei der Gewinnhöhe des Angebots (gewinn in %), '' ohne genug Daten."""
    from . import absage
    if gewinn is None or not klassen:
        return ""
    k = absage.gewinn_klasse(gewinn)
    hier = next((x for x in klassen if x["klasse"] == k), None)
    if not hier or hier["quote"] is None:
        return ""
    n = hier["beauftragt"] + hier["abgelehnt"]
    text = (f"Alle Kunden: bei {k} Gewinn {100 * hier['quote']:.0f} % beauftragt ({hier['beauftragt']} von {n} "
            "entschiedenen)")
    andere = [x for x in klassen if x["quote"] is not None and x["klasse"] != k]
    if andere:
        best = max(andere, key=lambda x: x["quote"])
        if best["quote"] > hier["quote"] + 0.10:
            text += f"; bei {best['klasse']}: {100 * best['quote']:.0f} %"
    return text


def treffer_text(t):
    """Eine Zeile für die Angebotsseite (nur Hinweis)."""
    if not t:
        return ""
    n = t["beauftragt"] + t["abgelehnt"]
    teile = [f"Dieser Kunde: {t['beauftragt']} von {n} entschiedenen Angeboten beauftragt "
             f"({100 * t['quote']:.0f} %)"]
    g = []
    if t["gewinn_ja"] is not None:
        g.append(f"beauftragt {t['gewinn_ja']:.1f} %".replace(".", ","))
    if t["gewinn_nein"] is not None:
        g.append(f"abgelehnt {t['gewinn_nein']:.1f} %".replace(".", ","))
    if g:
        teile.append("Ø Gewinn " + ", ".join(g))
    if t["preis_zu_hoch"]:
        teile.append(f"{t['preis_zu_hoch']}× Absage „Preis zu hoch“")
    if t.get("abstand") is not None:            # I5 Wettbewerbsabstand aus Absagen mit Wettbewerbspreis
        a = t["abstand"]
        teile.append((f"im Mittel {100 * a:.0f} % teurer" if a > 0 else f"im Mittel {-100 * a:.0f} % billiger")
                     + f" als der Wettbewerb ({t['n_abstand']} Absage{'n' if t['n_abstand'] > 1 else ''} mit Preis)")
    if t["quote"] >= 0.8 and n >= 5:
        teile.append("sehr hohe Trefferquote – der Gewinn könnte höher sein")
    elif t["quote"] <= 0.3 and t["preis_zu_hoch"] >= 2:
        teile.append("oft zu teuer – Gewinn prüfen")
    return " · ".join(teile)


# ---------------------------------------------------------------------- I6 Lieferzeit aus der Ist-Durchlaufzeit
DURCHLAUF_MIN = 3               # so viele fertig gemeldete Aufträge mindestens
DURCHLAUF_MAX = 20              # die letzten so vielen
_DURCHLAUF = {}


def durchlauf(db):
    """Ist-Durchlaufzeit Freigabe bis Fertig gemeldet (Fertigungsstatus, fertigung.py) der letzten DURCHLAUF_MAX
    fertigen Aufträge in Arbeitstagen: dict(median, n) oder None (zu wenige, Fertigung aus)."""
    import statistics
    from . import feiertage, fertigung, terminplan
    try:
        if not fertigung.aktiv(db):
            return None
        stand = _stand(db)
        alt = _DURCHLAUF.get(id(db))
        if alt and alt[0] == stand:
            return alt[1]
        land = db.einstellung("versand_bundesland") or feiertage.VORGABE
        liste = fertigung.status_liste(db)
        tage = []
        for aid in [r[0] for r in db.con.execute("SELECT DISTINCT angebot_id FROM auftrag_status ORDER BY "
                                                 "angebot_id DESC")]:
            v = fertigung.verlauf(db, aid)
            if not v or v[-1]["status"] != liste[-1]:
                continue
            start = next((x["am"] for x in v if x["status"] == liste[0]), v[0]["am"])
            von = datetime.date.fromisoformat(str(start)[:10])
            bis = datetime.date.fromisoformat(str(v[-1]["am"])[:10])
            tage.append(terminplan.arbeitstage_zwischen(von, bis, land))
            if len(tage) >= DURCHLAUF_MAX:
                break
        erg = dict(median=statistics.median(tage), n=len(tage)) if len(tage) >= DURCHLAUF_MIN else None
    except Exception:
        return None
    _DURCHLAUF[id(db)] = (stand, erg)
    return erg


def lieferzeit_hinweis(db, kopf, heute=None):
    """Angebots-Check: zugesagte Lieferzeit (Arbeitstage ab heute) kürzer als die gelernte Durchlaufzeit -> Text,
    sonst None. Nur Hinweis."""
    from . import auftrag, feiertage, funktionen, terminplan
    if not funktionen.an(funktionen.PREIS_HINWEISE, db):
        return None
    d = durchlauf(db)
    k = kopf or {}
    if not d or not (k.get("lieferzeit_wert") or k.get("liefertermin")):
        return None
    heute = heute or datetime.date.today()
    try:
        termin = auftrag.termin_vorschlag(k, heute)
        zugesagt = terminplan.arbeitstage_zwischen(heute, termin,
                                                   db.einstellung("versand_bundesland") or feiertage.VORGABE)
    except Exception:
        return None
    if zugesagt >= d["median"]:
        return None
    return (f"Lieferzeit: zugesagt {zugesagt} Arbeitstage, Ihre letzten {d['n']} Aufträge brauchten von der Freigabe "
            f"bis Fertig gemeldet im Mittel {d['median']:.0f} Arbeitstage (Termin prüfen)")


# ---------------------------------------------------------------------- I2 Auftragschance offener Angebote
CHANCE_GEWICHT = 3              # so viele Angebote zählt die Gesamtquote beim Glätten je Kunde/Preisklasse


CHANCE_GRUEN, CHANCE_GELB = 0.5, 0.25     # Ampel der Angebotsliste: ab 50 % grün, ab 25 % gelb, darunter rot


def chance_ampel(q):
    return "grün" if q >= CHANCE_GRUEN else "gelb" if q >= CHANCE_GELB else "rot"


def chancen(zeilen, heute=None):
    """Geschätzte Auftragschance je verschicktem Angebot {Angebots-ID: Anteil 0..1}: Trefferquote des Kunden und der
    Preisklasse (geglättet zur Gesamtquote, je CHANCE_GEWICHT Angebote), abnehmend mit dem Alter seit dem letzten
    Versand (ab 30 Tagen ×0,75, ab 60 ×0,5, ab 120 ×0,25). Ohne entschiedene Angebote: leer."""
    return {i: q for i, (q, _) in chancen_grund(zeilen, heute).items()}


def chancen_grund(zeilen, heute=None):
    """Wie chancen, mit Begründung: {Angebots-ID: (Anteil, Text)}. Der Text nennt, woraus die Zahl entsteht (Kunde,
    Preisklasse, Alter), für den Tooltip der Spalte Chance in der Angebotsliste (Plan Neuerungen B3)."""
    from .absage import preisklasse
    from .cockpit import _vorgang, verlauf
    heute = heute or datetime.date.today()
    from .staffel_einzelangebot import ein_vorgang
    eigene = [z for z in zeilen if not z.get("ersetzt_durch")]
    vorgaenge = ein_vorgang(eigene)         # Hauptangebot + Einzelangebote der Stufen: ein Vorgang (C-2026-005 P6-G)
    ja = [z for z in vorgaenge if _vorgang(z) == "Beauftragt"]
    nein = [z for z in vorgaenge if _vorgang(z) == "Abgelehnt"]
    if len(ja) + len(nein) < TREFFER_AB:
        return {}
    q0 = (len(ja) + 1) / (len(ja) + len(nein) + 2)

    def quote(schluessel, z):
        b = sum(1 for x in ja if schluessel(x) == schluessel(z))
        n = b + sum(1 for x in nein if schluessel(x) == schluessel(z))
        return (b + CHANCE_GEWICHT * q0) / (n + CHANCE_GEWICHT), b, n

    def kunde(x):
        return str(x.get("kundennr") or x.get("kunde") or "")

    out = {}
    for z in eigene:
        if _vorgang(z) != "Verschickt" or z.get("fremd"):
            continue
        qk, bk, nk = quote(kunde, z)
        qp, bp, np_ = quote(lambda x: preisklasse(x.get("vk_netto")), z)
        q = qk * qp / q0
        versandt = verlauf(z)[0]
        try:
            alter = (heute - (versandt or datetime.date.fromisoformat(str(z.get("datum"))[:10]))).days
        except ValueError:
            alter = 0
        f = 0.25 if alter >= 120 else 0.5 if alter >= 60 else 0.75 if alter >= 30 else 1.0
        q = max(0.01, min(0.99, q * f))
        text = (f"Geschätzte Auftragschance {100 * q:.0f} %\n"
                + (f"Kunde: {bk} von {nk} entschiedenen Angeboten beauftragt\n" if nk else
                   "Kunde: noch kein entschiedenes Angebot\n")
                + f"Preisklasse {preisklasse(z.get('vk_netto'))}: {bp} von {np_} beauftragt\n"
                + f"Alle Angebote: {len(ja)} von {len(ja) + len(nein)} beauftragt\n"
                + (f"Verschickt vor {alter} Tagen (Faktor {str(f).replace('.', ',')})" if f < 1 else
                   f"Verschickt vor {max(alter, 0)} Tagen"))
        out[z["id"]] = (q, text)
    return out


_CHANCEN = {}


def chancen_db(db, heute=None, zeilen=None):
    """chancen_grund über alle Angebote der Datendatei, gemerkt, bis sie sich ändert; leer, wenn die Funktion
    Auftragschance aus ist. zeilen: schon geladene vollständige Liste (db.angebote() ohne Suche und Zeitraum)."""
    from . import funktionen
    if not funktionen.an(funktionen.CHANCE, db):
        return {}
    heute = heute or datetime.date.today()
    stand = (_stand(db), heute)
    alt = _CHANCEN.get(id(db))
    if alt and alt[0] == stand:
        return alt[1]
    erg = chancen_grund(zeilen if zeilen is not None else db.angebote(), heute)
    _CHANCEN[id(db)] = (stand, erg)
    return erg
