"""Offene Entscheidungen zu Zusatzarbeiten und Bohrungen, einheitlich gezählt (Plan „Zusatzarbeiten, Bohrungen prüfen
und Vorschläge zusammenführen“, Patrick 16.12.2026, Paket Z1). Ohne Qt.

Bis 0.9.738 zählte jede Stelle anders: der gelbe Knopf Vorschläge und offene Bohrungen aus STEP, der einfache Modus
nur die Vorschläge, das Fenster „Arbeitsgänge je Position“ Gewinde als „zu prüfen“ ohne Senkungen. Außerdem standen
zu einer offenen Senkung aus STEP zwei Fragen da: „Senkung ?“ (bestätigen = Zusatzarbeit Senken) und
„＋ Einnietmuttern setzen ?“ (aus derselben Senkung erkannt, zusatz_erkennung.geometrie). Wer beide übernahm, bekam
beide gerechnet. Jetzt ist das eine Entscheidung mit drei Möglichkeiten (F6a): Senken (Senkung bestätigen,
Einnietmuttern ablehnen), stattdessen Einnietmuttern (Vorschlag übernehmen, Senkung als nur gelasert ablehnen) oder
beides ablehnen. Jede Möglichkeit ruft dieselben Funktionen wie bisher; gerechnet wird nichts anders.

Eingaben sind die Listen, die die Positionsliste ohnehin hat: Vorschläge je Zeile (pos_modell.vorschlaege) und offene
Bohrungen je Gruppe (AngebotSeite.bohr_vorschlaege: {(Ausführung kurz, Gewinde): [(Zeile, Index im Bohrbild)]})."""
from . import bohrbild, zusatz_erkennung as ze

SENKUNG = bohrbild.KURZ[bohrbild.SENKEN]


def ist_niet_statt_senkung(p, v):
    """True, wenn der Vorschlag v (Einnietmuttern) nur aus Senkungen der Position p erkannt ist (keine Sechskantlöcher)."""
    if not str(v.get("herkunft") or "").startswith(ze.ERKANNT + "Geometrie"):
        return False
    if "nietmutter" not in str(v.get("name") or "").lower().replace("-", ""):
        return False
    n6, ns = ze.geometrie(p)
    return n6 == 0 and ns > 0


def paare(positionen, vorschlaege, bohr):
    """Positionen mit offener Senkung aus STEP UND Einnietmuttern-Vorschlag aus genau diesen Senkungen:
    {Zeile: (Name der Zusatzarbeit, [(Gruppe, Index im Bohrbild)])}."""
    senk = {}
    for g, ix in (bohr or {}).items():
        if g[0] == SENKUNG:
            for r, i in ix:
                senk.setdefault(r, []).append((g, i))
    out = {}
    for r, vs in enumerate(vorschlaege or ()):
        if r not in senk or r >= len(positionen):
            continue
        v = next((x for x in vs or () if ist_niet_statt_senkung(positionen[r], x)), None)
        if v is not None:
            out[r] = (v["name"], senk[r])
    return out


def anzahl(vorschlaege, bohr, paare_=None):
    """Zahl der offenen Entscheidungen: Vorschläge je Position und offene Bohrungszeilen; eine Senkung mit
    Einnietmuttern-Vorschlag zählt einmal."""
    return (sum(len(v or ()) for v in vorschlaege or ()) + sum(len(ix) for ix in (bohr or {}).values())
            - len(paare_ or {}))


def text(n):
    """Beschriftung des gelben Knopfs."""
    return "1 Vorschlag" if n == 1 else f"{n} Vorschläge" if n else "Vorschläge"
