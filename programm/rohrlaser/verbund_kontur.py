"""Im Satz und in der Baugruppe direkt bearbeiten (Plan „Jede Kontur im Editor bearbeitbar machen“, Stufe 2, S8,
Patrick 16.12.2026, E6): Griffe am Teil im 3D von „Satz in 3D“ und im Editor der Schweißbaugruppe, ohne den
Rohr-Editor zu öffnen.

- Knopf „Konturen bearbeiten“ in der 3D-Leiste: Klick auf ein Rohr wählt es (blau), Klick auf eine Kontur oder nahe
  an ein Ende wählt diese; die Griffe des Rohr-Editors (editor_griffe, Maße, Lage, Drehung, Eckpunkte, Gehrung,
  Endkontur) sitzen am Teil in seiner Einbaulage. Gerechnet und gespeichert wird wie im Rohr-Editor: im Hintergrund
  steht ein Schneidweg-Rechner der Position (nicht sichtbar), die Eingaben gehen mit OK über den Schneidweg-Rechner
  in die Position (AngebotSeite._konturen_anwenden). Ein Zug = ein Rückgängig-Schritt des Fensters.
- Nur das gewählte Teil ändert sich (alle Körper derselben Position gehen mit, es ist eine Position); Nachbarteile
  werden nie nachgezogen. Passt eine Durchdringung danach nicht mehr zum Nachbarn, wird der Nachbar rot (Art GK)
  und der Hinweis nennt ihn: eine geänderte Kontur, deren Mitte vorher an einem anderen Rohr lag (dessen Achse auf
  höchstens halbe Profilgröße), bzw. ein geändertes Ende, das vorher an einem anderen Rohr lag.

Mixin für Satz3dDialog und BaugruppeDialog; erwartet self.teile (dict(_id, _q)), self.ansicht3d (BaugruppenAnsicht),
self.positionen, self.profile, self._rohr_eingaben(), self._rohr_modelle(), self.zeigen_neu() und
self.teil_waehlen_3d(pid). self.editor_fabrik(position) -> SchneidwegDialog setzt die Angebotsseite; ohne sie
bleibt der Knopf aus.
"""
import math

from PySide6.QtCore import Qt

from . import editor_griffe, schneidweg as sw, skizze as sk, steckverbindung as stv
from .baugruppe_ansicht import in_lage

KONFLIKT = "GK"             # Art der Dreiecke eines Nachbarn, zu dem eine Durchdringung nicht mehr passt
TITEL = "Konturen bearbeiten"
TIPP = ("Rohr anklicken, dann eine Kontur oder ein Ende: Griffe wie im Rohr-Editor (Lage, Maße, Gehrung) am Teil in "
        "seiner Einbaulage. Nur das gewählte Teil ändert sich; passt eine Durchdringung danach nicht mehr zum "
        "Nachbarteil, wird der Nachbar rot. Gespeichert wird mit OK.")
ENDE_MM = 15.0              # Klick so nah an einem Ende (längs) wählt das Ende
NAH_MM = 1.0                # Zugabe zur halben Profilgröße für „lag am Nachbarn“


def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def abstand_strecke(p, a, b):
    """Abstand des Punkts p von der Strecke a–b (3D)."""
    ab, ap = _sub(b, a), _sub(p, a)
    lg2 = _dot(ab, ab)
    t = 0.0 if lg2 < 1e-12 else max(0.0, min(1.0, _dot(ap, ab) / lg2))
    return math.dist(p, [a[i] + ab[i] * t for i in range(3)])


def aus_lage(p, lage):
    """Punkt der Dateilage -> Rohrsystem (Umkehr von baugruppe_ansicht.in_lage, Achsen orthonormal)."""
    o, z, x = lage[0:3], lage[3:6], lage[6:9]
    y = (z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0])
    d = _sub(p, o)
    return _dot(d, x), _dot(d, y), _dot(d, z)


def halbe_groesse(profil):
    """Halbe Profilgröße (größere Seite bzw. Außen-Ø) [mm]."""
    p = profil or {}
    return max(sw._z(p.get("a")), sw._z(p.get("b"))) / 2


def eingaben(q, profil):
    """Eingaben einer Position wie im Rohr-Editor (schneidweg.aus_position), {} wenn es nicht geht."""
    try:
        return sw.aus_position(sw.lesen(q.get("technik")), q, profil or {})[0]
    except (ValueError, TypeError, KeyError):
        return {}


def nasen_versatz(e):
    """Nasen an Ende A ragen über 0 hinaus: so weit liegt das Rohr im Satz-Netz verschoben (rohr_netz)."""
    nb = stv.nasen((e or {}).get("a"))
    return float(nb.get("laenge_plus") or 0) if nb else 0.0


class VerbundWerkzeug(editor_griffe.Werkzeug):
    """Griffe des Rohr-Editors (rahmen = Editor des Schneidweg-Rechners im Hintergrund) an einem Körper im Satz-
    bzw. Baugruppen-3D: Rohrsystem -> Einbaulage über lage (und den Versatz der Nasen an Ende A)."""

    def __init__(self, rahmen, ansicht, lage, versatz=0.0):
        super().__init__(rahmen)
        self.a, self.lage, self.versatz = ansicht, lage, versatz

    def aktiv(self):
        return self.rohr and self.a is not None and self.a.modell is not None and self.lage is not None

    def _welt(self, x, u, v):
        q = editor_griffe._xyz(x, u, v)
        return in_lage((q[0], q[1], q[2] - self.versatz), self.lage)

    def hinweis(self):
        h = super().hinweis()
        if self.zeile() is None and self.ende() is None:
            return "Kontur oder Ende des blauen Rohrs anklicken · Klick auf ein anderes Rohr wählt dieses"
        return h


def konflikte(e_alt, e_neu, qs, laenge, lagen_teil, versatz, nachbarn):
    """Nachbarn, zu denen eine Durchdringung nach der Änderung nicht mehr passt. e_alt/e_neu: Eingaben vorher/jetzt,
    qs: Querschnitt, lagen_teil: Einbaulagen des Teils, nachbarn: [(Nummer, Achse von, Achse bis, halbe Größe)].
    Ergebnis: {Nummer: Text}."""
    out = {}
    alt_k, neu_k = e_alt.get("konturen") or [], e_neu.get("konturen") or []
    geaendert = [r for r in range(len(alt_k)) if r >= len(neu_k) or alt_k[r] != neu_k[r]]
    orte = []
    if geaendert:
        for d0 in sk.lagen(alt_k, laenge, qs):
            if d0["zeile"] not in geaendert:
                continue
            try:
                (u, v), _, _ = editor_griffe.mitte_uv(qs, d0["eingabe"])
            except (ValueError, TypeError, ZeroDivisionError, AttributeError):
                continue
            orte.append((f"Kontur {d0['zeile'] + 1}", (d0["x"], u, v), 0.0))
    h_teil = max(getattr(qs, "B", 0) or 0, getattr(qs, "H", 0) or 0) / 2
    for s, x in (("a", 0.0), ("b", laenge)):
        if (e_alt.get(s) or {}) != (e_neu.get(s) or {}):
            orte.append((f"Ende {s.upper()}", (x, 0.0, 0.0), h_teil))
    for text, (x, u, v), plus in orte:
        q = editor_griffe._xyz(x, u, v)
        for lage in lagen_teil:
            p = in_lage((q[0], q[1], q[2] - versatz), lage)
            for nr, a, b, h in nachbarn:
                if nr not in out and abstand_strecke(p, a, b) <= h + plus + NAH_MM:
                    out[nr] = text
    return out


def rot_faerben(netz, bereiche, nummern):
    """Dreiecke der Körper nummern (Nummern in bereiche) in die Art KONFLIKT."""
    raeume = [(von, bis) for nr, von, bis, _ in bereiche if nr in nummern]
    if not raeume or not netz or not netz.get("t"):
        return
    rot = []
    for art in list(netz["t"]):
        idx, bleibt = netz["t"][art], []
        for i in range(0, len(idx) - 2, 3):
            (rot if any(von <= idx[i] < bis for von, bis in raeume) else bleibt).extend(idx[i:i + 3])
        netz["t"][art] = bleibt
    netz["t"][KONFLIKT] = rot
    netz.pop("fk", None)            # Flächenkatalog passt nicht mehr zu den Arten
    netz.pop("tf", None)


class VerbundKonturen:
    """Mixin (siehe Modultext)."""
    AKTUALISIEREN_ZEIGT = False     # aktualisieren() zeichnet das 3D schon neu (Satz in 3D)

    def _verlauf_setzen(self, st):
        """Rückgängig/Wiederholen (bg_verlauf): danach auch das 3D neu (Konflikte, Teil im Hintergrund)."""
        super()._verlauf_setzen(st)
        if not self.AKTUALISIEREN_ZEIGT and hasattr(self, "_kb_alt"):
            self.zeigen_neu()

    def kontur_knopf_anlegen(self, nur_lesen=False):
        self._kb = None
        self._kb_qs = {}            # Positions-ID -> Querschnitt (für die Konflikte bereits bearbeiteter Teile)
        self._kb_start = {}         # Positions-ID -> Eingaben beim ersten Bearbeiten (gespeichert wie die Position)
        self._kb_alt = {t["_id"]: t["_q"] for t in self.teile}       # Positionen beim Öffnen
        self.kontur_knopf = self.ansicht3d.knopf(TITEL, TIPP, True, self._kb_modus)
        self.kontur_knopf.setEnabled(not nur_lesen)
        return self.kontur_knopf

    # ------------------------------------------------------------------ Modus und Auswahl
    def _kb_modus(self, an):
        if an:
            if getattr(self, "laengsnaht_aus", None):
                self.laengsnaht_aus()
            self.ansicht3d.messen_aus()
            self.ansicht3d.ansicht.messen_setzen(False)
            self.ansicht3d.mass.setText("Rohr anklicken, dann Kontur oder Ende")
            self.ansicht3d.ansicht.setCursor(Qt.PointingHandCursor)     # Teil wählen (Griffe setzen ihren eigenen)
        else:
            self._kb_beenden()
            self.ansicht3d.mass.setText("")
            self.ansicht3d.ansicht.setCursor(Qt.ArrowCursor)

    def _kb_beenden(self):
        kb, self._kb = getattr(self, "_kb", None), None
        if kb is not None:
            self.ansicht3d.ansicht.werkzeug_setzen(None)
            kb["d"].hide()
            kb["d"].deleteLater()

    def kb_an(self):
        k = getattr(self, "kontur_knopf", None)
        return k is not None and k.isChecked()

    def _kb_teil(self, pid):
        return next((t for t in self.teile if t["_id"] == pid), None)

    def _kb_starten(self, pid, lage):
        """Schneidweg-Rechner der Position im Hintergrund, Griffe am Körper in Lage lage. None, wenn das Teil kein
        Rohr aus den Eingaben ist (Biegerohr, Knickrahmen, Anbauteile) oder die Angebotsseite keinen Rechner liefert."""
        fabrik = getattr(self, "editor_fabrik", None)
        t = self._kb_teil(pid)
        if fabrik is None or t is None or pid not in (self._rohr_modelle() or {}):
            return None
        self._kb_beenden()
        d = fabrik(t["_q"])
        if d is None or getattr(d, "editor", None) is None or getattr(d, "qs", None) is None:
            return None
        ed = d.editor
        ed._modell_zeigen = self._kb_modell        # statt des eigenen 3D: Satz/Baugruppe neu zeichnen
        e_satz = (self._rohr_eingaben()[0].get(pid) or [{}])[0]
        w = VerbundWerkzeug(ed, self.ansicht3d.ansicht, lage, nasen_versatz(e_satz))
        self._kb = dict(pid=pid, lage=lage, d=d, ed=ed, w=w, e=d.eingaben(), q=t["_q"])
        self._kb_qs[pid] = (d.qs, sw._z(t["_q"].get("laenge")))
        self._kb_start.setdefault(pid, sw.speichern(d.eingaben()))     # Vergleich für die Konflikte
        self.ansicht3d.ansicht.werkzeug_setzen(w)
        return self._kb

    def kb_klick(self, pid, lage, treffer):
        """Klick im 3D bei „Konturen bearbeiten“: Teil wählen bzw. Kontur/Ende des gewählten Teils. -> True, wenn
        der Klick verarbeitet ist."""
        if not self.kb_an():
            return False
        kb = self._kb
        if kb is None or kb["pid"] != pid or kb["lage"] != lage:
            kb = self._kb_starten(pid, lage)
            self.teil_waehlen_3d(pid)
            if kb is None:
                self.ansicht3d.mass.setText("Dieses Teil hat kein Rohr aus den Eingaben (Biegerohr, Knickrahmen, "
                                            "Anbauteile oder kein Rohr): im Editor bearbeiten.")
                return True
        punkt = (treffer or {}).get("punkt")
        if punkt is None:
            return True
        self._kb_merkmal(kb, punkt)
        self.ansicht3d.ansicht.update()
        return True

    def _kb_merkmal(self, kb, punkt):
        """Kontur bzw. Ende unter dem Punkt (Dateilage) im Editor im Hintergrund wählen."""
        X, Y, Z = aus_lage(punkt, kb["lage"])
        x, u, v = Z + kb["w"].versatz, -X, Y
        d, ed = kb["d"], kb["ed"]
        L = ed.teil_laenge()
        beste = None
        for d0 in sk.lagen(d.eingaben().get("konturen") or [], L, d.qs):
            try:
                (mu, mv), _, _ = editor_griffe.mitte_uv(d.qs, d0["eingabe"])
            except (ValueError, TypeError, ZeroDivisionError, AttributeError):
                continue
            ab = math.dist((x, u, v), (d0["x"], mu, mv))
            if beste is None or ab < beste[0]:
                beste = (ab, d0["zeile"])
        if beste is not None and beste[0] <= max(20.0, halbe_groesse(self._kb_profil(kb["pid"]))):
            ed.waehlen(f"kontur:{beste[1]}")
        elif x <= ENDE_MM or x >= L - ENDE_MM:
            ed.waehlen("ende:a" if x <= L / 2 else "ende:b")
        else:
            ed.waehlen("")

    def _kb_profil(self, pid):
        t = self._kb_teil(pid)
        return (self.profile or {}).get((t or {}).get("_q", {}).get("profil_id")) if t else None

    # ------------------------------------------------------------------ Änderung
    def _kb_modell(self, e=None):
        """Der Editor im Hintergrund hat geändert (statt seines eigenen 3D): Eingaben in die Position des Fensters,
        beim Ziehen nur neu zeichnen, sonst ein Schritt mit aktualisieren (Rückgängig)."""
        kb = self._kb
        if kb is None:
            return
        e = kb["d"].eingaben() if e is None else e
        t = self._kb_teil(kb["pid"])
        if t is None:
            return
        neu = kb["q"] if e == kb["e"] else dict(kb["q"], technik=sw.speichern(e))
        if (neu.get("technik") or None) != (t["_q"].get("technik") or None):
            t["_q"] = kb["jetzt"] = neu
            if kb["ed"]._still:         # beim Ziehen: nur zeichnen
                self.zeigen_neu()
                return
        if kb["ed"]._still or t["_q"] is kb.get("fest", kb["q"]):
            return
        kb["fest"] = t["_q"]            # losgelassen bzw. Eingabe: ein Schritt (Rückgängig des Fensters)
        self.aktualisieren()
        if not self.AKTUALISIEREN_ZEIGT:
            self.zeigen_neu()

    def _kb_abgleichen(self):
        """Nach Rückgängig/Zurücksetzen im Fenster: Editor im Hintergrund auf den Stand der Position bringen."""
        kb = self._kb
        if kb is None:
            return
        t = self._kb_teil(kb["pid"])
        if t is None:
            self._kb_beenden()
            return
        if t["_q"] is not kb.get("jetzt", kb["q"]) and t["_q"] is not kb.get("fest", kb["q"]):
            gewaehlt = kb["ed"].gewaehlt
            self._kb_starten(kb["pid"], kb["lage"])
            if self._kb is not None and gewaehlt:
                self._kb["ed"].waehlen(gewaehlt)

    def technik_geaendert(self):
        """{Positions-ID: technik} der im 3D bearbeiteten Teile (für OK)."""
        out = {}
        for t in self.teile:
            alt = self._kb_alt.get(t["_id"]) if hasattr(self, "_kb_alt") else None
            if alt is not None and (t["_q"].get("technik") or None) != (alt.get("technik") or None):
                out[t["_id"]] = t["_q"].get("technik")
        return out

    # ------------------------------------------------------------------ Anzeige
    def kb_einsetzen(self, netz, bereiche, koerper):
        """Vor dem Zeigen: Linien des bearbeiteten Teils und Nachbarn rot, zu denen eine Durchdringung nicht mehr
        passt. koerper: [(Positions-ID, Lage, Modell)] je Nummer im Netz. Ergebnis: Text für die Infozeile."""
        if not hasattr(self, "_kb_alt") or not netz:
            return ""
        self._kb_abgleichen()
        texte, rot = [], {}
        geaendert = self.technik_geaendert()
        for pid in geaendert:
            t = self._kb_teil(pid)
            if t is None or pid not in self._kb_qs or pid not in self._kb_start:
                continue
            qs, L = self._kb_qs[pid]
            e_alt, e_neu = sw.lesen(self._kb_start[pid]), sw.lesen(t["_q"].get("technik"))
            e_satz = (self._rohr_eingaben()[0].get(pid) or [{}])[0]
            lagen = [lg for p_, lg, _ in koerper if p_ == pid and lg]
            nachbarn = []
            for nr, (p2, lg2, _) in enumerate(koerper):
                if p2 == pid or not lg2 or len(lg2) != 9:
                    continue
                t2 = self._kb_teil(p2)
                L2 = sw._z((t2 or {}).get("_q", {}).get("laenge"))
                if not L2:
                    continue
                nachbarn.append((nr, in_lage((0.0, 0.0, 0.0), lg2), in_lage((0.0, 0.0, L2), lg2),
                                 halbe_groesse(self._kb_profil(p2))))
            for nr, was in konflikte(e_alt, e_neu, qs, L, lagen, nasen_versatz(e_satz), nachbarn).items():
                rot[nr] = (pid, was)
        if rot:
            rot_faerben(netz, bereiche, set(rot))
            for nr, (pid, was) in sorted(rot.items()):
                texte.append(f"{self._kb_pos(pid)} {was} passt nicht mehr zu {self._kb_pos(koerper[nr][0])}")
        kb = self._kb
        if kb is not None:          # Linien des bearbeiteten Körpers (das Satz-Netz zeigt sonst keine)
            modell = (self._rohr_modelle() or {}).get(kb["pid"])
            for art, zuege in ((modell or {}).get("l") or {}).items():
                ziel = netz.setdefault("l", {}).setdefault(art, [])
                for z in zuege:
                    ziel.append([c for i in range(0, len(z) - 2, 3)
                                 for c in in_lage(tuple(z[i:i + 3]), kb["lage"])])
        info = ""
        if geaendert:
            info += f" Konturen im 3D geändert: {len(geaendert)} Teil{'e' if len(geaendert) != 1 else ''} (mit OK)."
        if texte:
            info += " Rot = Durchdringung passt nicht mehr: " + "; ".join(dict.fromkeys(texte)) + \
                " (Nachbarteil im Editor anpassen, es wird nicht nachgezogen)."
        self._kb_text = info
        return info

    def _kb_pos(self, pid):
        t = self._kb_teil(pid)
        return f"Pos. {((t or {}).get('_q') or {}).get('pos') or '?'}"

