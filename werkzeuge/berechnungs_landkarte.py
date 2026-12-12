"""Berechnungslandkarte: welche Bedienung löst welche Rechnung aus, wie oft, wer ruft, was ist doppelt
(Entwicklungsauftrag C-2026-009 „Intelligente Berechnungssteuerung“, Phase 0, Patrick 11.12.2026).

Misst ohne Bildschirm auf dem Weg des Programms (Hauptfenster stumm, Angebotsseite, Zeitgeber und Hintergrund-Fäden
wie im Programm): Angebot öffnen, unverändert neu laden, Reiterwechsel, Zellen ändern (Bezeichnung, Stückzahl,
Länge), Kopf ändern (Aufschlag), Materialpreis in den Stammdaten ändern, Optimieren, Check nach Pause,
Maschinenvergleich, Staffeln, Angebots-/Werkstatt-/Kalkulations-PDF. Je Vorgang zählt das Werkzeug die Aufrufe der
Rechenstufen (Liste RECHENSTUFEN), mit
- Dauer (einschließlich der inneren Stufen) und Faden (Oberfläche oder Hintergrund),
- Aufrufer (äußere gemessene Stufe bzw. die Programmfunktion darüber),
- Prüfsumme der Eingaben (repr vor dem Aufruf, Objekte ohne Inhaltsdarstellung über ihre id): gleiche Prüfsumme im
  selben Vorgang = Rechnung mit identischem Inhalt (Doppelrechnung), über Vorgänge hinweg = Wiederholung.
Keine Kundendaten im Ergebnis: nur Funktionsnamen, Zähler, Zeiten und Prüfsummen.

Das Einhängen kostet selbst Zeit (repr der Eingaben): Zeiten aus diesem Lauf nur relativ lesen, die Messwerte ohne
Zähler liefert `--ohne-zaehler` (gleiche Vorgänge, nur Gesamtzeit je Vorgang).

Aufruf (PostgreSQL wie in CI, nicht als root):
  python werkzeuge/mit_pg.py -- python werkzeuge/berechnungs_landkarte.py ERGEBNIS.json [--groesse S|M|L|XL]
         [--step ORDNER] [--ohne-zaehler] [--wdh 3]
--step ORDNER: echtes Angebot aus den STEP-Dateien des Ordners (Import auf dem Weg des Programms) statt Testangebot.
"""
import argparse
import collections
import hashlib
import json
import os
import statistics
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

HIER = Path(__file__).resolve().parent
PROGRAMM = HIER.parent / "programm"
sys.path[:0] = [str(PROGRAMM), str(HIER.parent / "tests"), str(PROGRAMM / "step_messung")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# (Modul, Name) der gezählten Rechenstufen; Klassen als "Klasse.methode"
RECHENSTUFEN = [
    ("rechnen", "optimieren"), ("rechnen", "_optimieren_ganz"),
    ("rechnen", "kalkulation"), ("rechnen", "_kalkulation_dauer"), ("rechnen", "_kalkulation_messen"),
    ("rechnen", "_kalkulation"),
    ("rechnen", "position_werte"), ("rechnen", "_position_werte"),
    ("rechnen", "status"), ("rechnen", "schneiddaten"), ("rechnen", "_schneiddaten"),
    ("rechnen", "schneidzeit"), ("rechnen", "_schneidzeit_teile"), ("rechnen", "_schneidzeit_teile_rechnen"),
    ("rechnen", "stangen_werte"), ("rechnen", "_stangen_werte"), ("rechnen", "gruppen_bilden"),
    ("rechnen", "eingabe_kennung"), ("rechnen", "stamm_pruefsumme"), ("rechnen", "preisbasis_anwenden"),
    ("rechnen", "lieferstange_preis"), ("rechnen", "material_abmessungen"), ("rechnen", "meterpreis"),
    ("rechnen", "laengen_eingaben"),
    ("dynamik", "folge"), ("zeit_zusatz", "ende_abfall"), ("zeit_zusatz", "_lagen_rechnen"),
    ("maschinen_vergleich", "vergleich"), ("maschinen_vergleich", "gemerkt"), ("maschinen_vergleich", "rechnen_auf"),
    ("staffeln", "rechnen_alle"), ("staffeln", "stufe_rechnen"), ("staffeln", "stufe_lauf"),
    ("angebot_check", "punkte"),
    ("rohr3d", "netz"), ("stangen_abwicklung", "stange"),
    ("fertigbarkeit", "pruefen"), ("dfm", "pruefen"), ("dfm", "bericht"),
    ("wiederholteile", "suchen"), ("wiederholteile", "finden"),
    ("co2", "angebot"),
    ("datenbank", "Datenbank.kontext"), ("datenbank", "Datenbank.tabellen"), ("datenbank", "Datenbank.einstellungen"),
    ("datenbank", "Datenbank.positionen"), ("datenbank", "Datenbank.angebot"), ("datenbank", "Datenbank.staffeln"),
    ("datenbank", "Datenbank.netz"), ("datenbank", "Datenbank.einstellung_setzen"),
    ("datenbank", "Datenbank._einstellung_schreiben"), ("datenbank", "Datenbank._kontext_bauen"),
    ("datenbank", "Datenbank._tabellen_bauen"),
    ("angebot_fenster", "AngebotSeite.neu_laden"), ("angebot_fenster", "AngebotSeite._neu_laden"),
    ("angebot_fenster", "AngebotSeite._rechnung"), ("angebot_fenster", "AngebotSeite._rechnung_kurz"),
    ("angebot_fenster", "AngebotSeite.freigabe_punkte"), ("angebot_fenster", "AngebotSeite._check_jetzt"),
    ("angebot_fenster", "AngebotSeite._maschinen_punkt"), ("angebot_fenster", "AngebotSeite.auto_optimieren"),
    ("angebot_fenster", "AngebotSeite.optimieren"), ("angebot_fenster", "AngebotSeite.wiederholteile_anzeigen"),
    ("angebot_fenster", "AngebotSeite._ergebnisse_anzeigen"), ("angebot_fenster", "AngebotSeite._baugruppen_nachrechnen"),
    ("angebot_fenster", "AngebotSeite._konturen_einteilen"), ("angebot_fenster", "PositionenModell.rechnen"),
    ("angebot_fenster", "AngebotSeite.stand_optimierung"),
    ("angebot_ausgabe", "AusgabeMixin.angebot_pdf"), ("angebot_ausgabe", "AusgabeMixin.werkstatt_pdf"),
    ("angebot_ausgabe", "AusgabeMixin.kalkulation_pdf"),
]
# Stufen, deren Eingaben-Prüfsumme gebildet wird (Inhaltsgleichheit); bei den übrigen nur zählen
MIT_PRUEFSUMME = {"optimieren", "kalkulation", "_kalkulation_messen", "_kalkulation", "stangen_werte",
                  "_stangen_werte", "gruppen_bilden", "eingabe_kennung", "position_werte", "_position_werte",
                  "_schneidzeit_teile", "_schneidzeit_teile_rechnen", "folge", "ende_abfall", "vergleich",
                  "rechnen_alle", "stufe_rechnen", "stufe_lauf", "punkte", "stamm_pruefsumme", "preisbasis_anwenden",
                  "netz", "stange", "schneiddaten", "_schneiddaten", "status", "material_abmessungen", "meterpreis",
                  "laengen_eingaben", "_lagen_rechnen", "rechnen_auf", "lieferstange_preis"}


class Zaehler:
    def __init__(self):
        self.sperre = threading.Lock()
        self.vorgang = "Start"
        self.ereignisse = []
        self.lokal = threading.local()
        self.aus = False

    def einhaengen(self, module):
        for modname, name in RECHENSTUFEN:
            mod = module.get(modname)
            if mod is None:
                continue
            if "." in name:
                klasse, meth = name.split(".")
                ziel = getattr(mod, klasse, None)
                if ziel is None:
                    # Mixin: Klasse über die AngebotSeite suchen
                    ziel = next((c for c in getattr(module["angebot_fenster"], "AngebotSeite").__mro__
                                 if c.__name__ == klasse), None)
                if ziel is None or meth not in ziel.__dict__:
                    continue
                setattr(ziel, meth, self._huelle(ziel.__dict__[meth], name, meth, methode=True))
            else:
                f = getattr(mod, name, None)
                if f is None or not callable(f):
                    continue
                setattr(mod, name, self._huelle(f, f"{modname}.{name}", name))

    def _huelle(self, f, voll, kurz, methode=False):
        z = self
        summe = kurz in MIT_PRUEFSUMME

        def h(*a, **kw):
            if z.aus:
                return f(*a, **kw)
            stapel = getattr(z.lokal, "stapel", None)
            if stapel is None:
                stapel = z.lokal.stapel = []
            p = None
            if summe:
                try:
                    text = repr((a[1:] if methode else a, sorted(kw.items())))
                    p = hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()
                except Exception:       # noqa: BLE001 – ohne Darstellung keine Prüfsumme
                    p = None
            eltern = stapel[-1] if stapel else _aufrufer()
            if kurz in ("einstellung_setzen", "_einstellung_schreiben") and len(a) > 1:
                eltern = f"{eltern} [{a[1]}]"       # Name der Einstellung (kein Wert)
            stapel.append(voll)
            t = time.perf_counter()
            try:
                return f(*a, **kw)
            finally:
                d = time.perf_counter() - t
                stapel.pop()
                with z.sperre:
                    z.ereignisse.append(dict(vorgang=z.vorgang, stufe=voll, dauer=d, pruefsumme=p, eltern=eltern,
                                             faden="Oberfläche" if threading.current_thread() is threading.main_thread()
                                             else threading.current_thread().name))
        h.__wrapped__ = f
        h.__name__ = getattr(f, "__name__", kurz)
        return h


def _aufrufer():
    """Erste Programmfunktion außerhalb dieses Werkzeugs (Modul.Funktion), von innen nach außen, bis zu 3 Stufen."""
    out = []
    for fr in reversed(traceback.extract_stack(limit=14)[:-2]):
        if "rohrlaser" in fr.filename and "berechnungs_landkarte" not in fr.filename:
            out.append(f"{Path(fr.filename).stem}.{fr.name}")
            if len(out) == 3:
                break
    return " < ".join(out) or "(Werkzeug)"


def warten(app, z, ruhe_s=1.6, hoechstens_s=60.0):
    """Ereignisschleife laufen lassen, bis ruhe_s lang keine Rechenstufe mehr lief und kein gemeldeter Hintergrund-
    Faden mehr läuft (Zeitgeber wie Check nach Pause, Auto-Optimieren, Maschinenvergleich kommen so mit)."""
    from rohrlaser import hintergrund
    start = letzte = time.monotonic()
    n = len(z.ereignisse)
    while time.monotonic() - start < hoechstens_s:
        app.processEvents()
        time.sleep(0.02)
        if len(z.ereignisse) != n:
            n, letzte = len(z.ereignisse), time.monotonic()
        if any(seit is not None for _, seit in hintergrund.laufend()):     # nur gemeldete Rechenfäden
            letzte = time.monotonic()
        if time.monotonic() - letzte > ruhe_s:
            break


def angebot_aus_step(db, f, app, z, ordner):
    aid = db.angebot_neu(dict(kunde="Landkarte STEP", kundennr="K-STEP", maschine="T11", stange=6000))
    s = f.angebot_oeffnen(aid)
    warten(app, z)
    dateien = sorted(str(p) for p in Path(ordner).iterdir() if p.suffix.lower() in (".stp", ".step"))
    t = time.perf_counter()
    from rohrlaser import schnellimport
    s.step_importieren(dateien, stueck=10, modus=schnellimport.MODUS_VOLL)
    warten(app, z)
    return aid, time.perf_counter() - t


def spalte(s, name):
    m = s.pos_modell
    return next(i for i in range(m.columnCount()) if m.name(i) == name)


def zelle(s, app, z, zeile, name, wert):
    from PySide6.QtCore import Qt
    m = s.pos_modell
    m.setData(m.index(zeile, spalte(s, name)), wert, Qt.ItemDataRole.EditRole)


def vorgaenge(db, f, app, z, aid, s_neu):
    """[(Name, Funktion)] der gemessenen Bedienschritte; s_neu() = aktuelle Angebotsseite."""
    from rohrlaser import rechnen

    def s():
        return s_neu()

    def erste_rohrzeile():
        return next(i for i, p in enumerate(s().positionen) if p.get("profil_id") and p.get("laenge"))

    def preis_aendern():
        p = s().positionen[erste_rohrzeile()]
        z0 = next((r for r in db.zeilen("preise") if r.get("profil_id") == p.get("profil_id")
                   and r.get("werkstoff_id") == p.get("werkstoff_id")), None) \
            or next((r for r in db.zeilen("preise") if r.get("werkstoff_id") == p.get("werkstoff_id")), None)
        if z0 is None:
            return "kein Materialpreis gefunden"
        db.aendern("preise", z0["id"], "preis", round(rechnen._n(z0.get("preis")) * 1.01 + 0.01, 4))
        f.reiter.setCurrentWidget(f.angebote)
        warten(app, z, 0.5)
        f.reiter.setCurrentWidget(s())

    def reiter():
        for _ in range(3):
            f.reiter.setCurrentWidget(f.angebote)
            app.processEvents()
            f.reiter.setCurrentWidget(s())
            app.processEvents()

    def unterreiter():
        r = s().reiter
        for i in range(r.count()):
            r.setCurrentIndex(i)
            app.processEvents()
        r.setCurrentIndex(0)

    def aufschlag():
        from rohrlaser.angebot import KOPF
        feld = next((k for k in KOPF if k.name == "angebotsaufschlag"), None)
        if feld is None:
            return "kein Kopffeld Aufschlag"
        s()._kopf_speichern(feld, 12.5)

    return [
        ("Neu laden unverändert", lambda: s().neu_laden()),
        ("Reiterwechsel 3× (Hauptreiter)", reiter),
        ("Unterreiter durchklicken", unterreiter),
        ("Zelle Bezeichnung ändern", lambda: zelle(s(), app, z, erste_rohrzeile(), "bezeichnung", "Landkarte geändert")),
        ("Zelle Stückzahl ändern", lambda: zelle(s(), app, z, erste_rohrzeile(), "stueck",
                                                  str(int(rechnen._n(s().positionen[erste_rohrzeile()]["stueck"])) + 1))),
        ("Zelle Länge ändern", lambda: zelle(s(), app, z, erste_rohrzeile(), "laenge",
                                              str(rechnen._n(s().positionen[erste_rohrzeile()]["laenge"]) - 7))),
        ("Kopf Angebotsaufschlag ändern", aufschlag),
        ("Materialpreis (Stammdaten) ändern", preis_aendern),
        ("Optimieren (Knopf)", lambda: s().optimieren()),
        ("Maschinenvergleich (Knopf)", lambda: s().maschinen_vergleichen(waehlen=False)),
        ("Staffelpreise rechnen", lambda: s().staffelpreise_rechnen()),
        ("Angebots-PDF", lambda: s().angebot_pdf(oeffnen=False)),
        ("Angebots-PDF zweimal", lambda: s().angebot_pdf(oeffnen=False)),
        ("Werkstatt-PDF", lambda: s().werkstatt_pdf()),
        ("Kalkulation-PDF", lambda: s().kalkulation_pdf()),
        ("Neu laden unverändert (Ende)", lambda: s().neu_laden()),
    ]


def _stand(db, aid):
    """Prüfsummen je Kopffeld und je Positionsfeld (nur Namen und Prüfsummen, keine Werte)."""
    def ps(w):
        return hashlib.blake2b(repr(w).encode("utf-8", "surrogatepass"), digest_size=6).hexdigest()
    kopf = {n: ps(w) for n, w in (db.angebot(aid) or {}).items()}
    pos = {}
    for p in db.positionen(aid):
        for n, w in p.items():
            pos.setdefault(n, []).append(ps(w))
    einst = {n: ps(w) for n, w in (db.einstellungen() or {}).items()}
    einst["(Stammdaten-Stand)"] = ps(db.stammdaten_stand())
    return kopf, {n: ps(v) for n, v in pos.items()}, einst


def _unterschied(a, b):
    return dict(kopf=sorted(n for n in set(a[0]) | set(b[0]) if a[0].get(n) != b[0].get(n)),
                positionen=sorted(n for n in set(a[1]) | set(b[1]) if a[1].get(n) != b[1].get(n)),
                einstellungen=sorted(n for n in set(a[2]) | set(b[2]) if a[2].get(n) != b[2].get(n)))


def auswerten(ereignisse):
    """Je Vorgang: Stufe -> Anzahl, Summe s, doppelt (gleiche Prüfsumme im Vorgang), Aufrufer, Fäden."""
    out = collections.OrderedDict()
    for e in ereignisse:
        v = out.setdefault(e["vorgang"], collections.OrderedDict())
        st = v.setdefault(e["stufe"], dict(anzahl=0, dauer_s=0.0, doppelt=0, aufrufer=collections.Counter(),
                                           faeden=collections.Counter(), _summen=collections.Counter()))
        st["anzahl"] += 1
        st["dauer_s"] += e["dauer"]
        st["aufrufer"][e["eltern"]] += 1
        st["faeden"][e["faden"]] += 1
        if e["pruefsumme"]:
            if st["_summen"][e["pruefsumme"]]:
                st["doppelt"] += 1
            st["_summen"][e["pruefsumme"]] += 1
    for v in out.values():
        for st in v.values():
            st["max_gleich"] = max(st.pop("_summen").values(), default=0)
            st["aufrufer"] = dict(st["aufrufer"].most_common(6))
            st["faeden"] = dict(st["faeden"])
            st["dauer_s"] = round(st["dauer_s"], 4)
    return out


ECHTE_RECHNUNG = ("rechnen._kalkulation_messen", "rechnen._kalkulation", "maschinen_vergleich.rechnen_auf",
                  "rechnen._schneidzeit_teile_rechnen", "staffeln.stufe_lauf", "rechnen._stangen_werte",
                  "rechnen._position_werte", "rechnen.optimieren", "dynamik.folge", "rohr3d.netz")


def wiederholt(ereignisse):
    """Je echter Rechnung: wie oft lief sie mit Eingaben, die im Lauf schon einmal gerechnet wurden (auch in einem
    früheren Vorgang) – Kandidaten für Wiederverwendung über den Vorgang hinaus."""
    gesehen, out = {}, collections.OrderedDict()
    for e in ereignisse:
        if e["stufe"] not in ECHTE_RECHNUNG or not e["pruefsumme"]:
            continue
        o = out.setdefault(e["stufe"], dict(anzahl=0, schon_gerechnet=0, dauer_s=0.0, wo=collections.Counter()))
        o["anzahl"] += 1
        vorher = gesehen.get((e["stufe"], e["pruefsumme"]))
        if vorher is not None:
            o["schon_gerechnet"] += 1
            o["dauer_s"] += e["dauer"]
            o["wo"][f"{vorher} -> {e['vorgang']}"] += 1
        else:
            gesehen[(e["stufe"], e["pruefsumme"])] = e["vorgang"]
    for o in out.values():
        o["dauer_s"] = round(o["dauer_s"], 3)
        o["wo"] = dict(o["wo"].most_common(8))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("ergebnis")
    ap.add_argument("--groesse", default="M")
    ap.add_argument("--step")
    ap.add_argument("--ohne-zaehler", action="store_true")
    ap.add_argument("--wdh", type=int, default=1)
    args = ap.parse_args(argv)

    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    import importlib
    module = {}
    for modname in {m for m, _ in RECHENSTUFEN}:
        try:
            module[modname] = importlib.import_module(f"rohrlaser.{modname}")
        except Exception as e:      # noqa: BLE001 – Modul fehlt in diesem Stand
            print(f"Modul {modname} fehlt: {e}")
    z = Zaehler()
    if not args.ohne_zaehler:
        z.einhaengen(module)
    from rohrlaser import parallel
    from rohrlaser.angebot_fenster import AngebotSeite
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.fenster import Hauptfenster
    AngebotSeite.CHECK_SOFORT = False           # wie im Programm: Check nach Pause
    AngebotSeite.MASCHINEN_HINTERGRUND = True   # wie im Programm: Maschinenvergleich im Hintergrund
    tmp = Path(tempfile.mkdtemp(prefix="landkarte_"))
    db = Datenbank(tmp / "lk.db")
    f = Hauptfenster(db, tmp, stumm=True)
    f.show()
    zeiten = collections.OrderedDict()
    info = dict(stand=os.popen(f"git -C {HIER.parent} log -1 --format='%h %s' 2>/dev/null").read().strip())
    z.vorgang = "Angebot anlegen/Import"
    if args.step:
        aid, dt = angebot_aus_step(db, f, app, z, args.step)
        zeiten["STEP-Import bis Ruhe"] = [dt]
        info["angebot"] = f"STEP-Ordner, {len(db.positionen(aid))} Positionen"
    else:
        import testangebote_gross
        aid = testangebote_gross.anlegen(db, args.groesse)
        info["angebot"] = f"Testangebot {args.groesse}, {len(db.positionen(aid))} Positionen"
    warten(app, z)
    for w in range(args.wdh):
        # Angebot schließen und kalt öffnen (Merker der Seite weg; Programm-Merker bleiben = „warm“ ab Lauf 2)
        for seite in list(getattr(f, "offen", {}).values()):
            try:
                f.angebot_schliessen(seite) if hasattr(f, "angebot_schliessen") else None
            except Exception:       # noqa: BLE001
                pass
        if w == 0:
            from rohrlaser import rechenmerker, rechnen
            rechenmerker.alle_leeren()
            rechnen._KALK_MERK.leeren()
            parallel.beenden()
        z.vorgang = "Angebot öffnen"
        t = time.perf_counter()
        f.angebot_oeffnen(aid)
        app.processEvents()
        zeiten.setdefault("Angebot öffnen (bis bedienbar)", []).append(time.perf_counter() - t)
        warten(app, z)
        zeiten.setdefault("Angebot öffnen (bis Ruhe, mit Check/Auto)", []).append(time.perf_counter() - t)

        def seite():
            return f.offen[aid]
        st = getattr(seite(), "_st_seite", None)
        if st is not None:
            st.im_stummen = True        # wie im Programm: Staffeln nach Änderungen im Hintergrund neu rechnen
        for name, fn in vorgaenge(db, f, app, z, aid, seite):
            z.vorgang = name
            print(f"[{w + 1}] {name} …", flush=True)
            vorher = _stand(db, aid)
            t = time.perf_counter()
            try:
                r = fn()
                if isinstance(r, str):
                    info.setdefault("uebersprungen", {})[name] = r
            except Exception as e:      # noqa: BLE001 – Vorgang festhalten, weiter
                info.setdefault("fehler", {})[name] = f"{type(e).__name__}: {e}"
            app.processEvents()
            t_ui = time.perf_counter() - t
            warten(app, z)
            zeiten.setdefault(name + " (bis bedienbar)", []).append(t_ui)
            zeiten.setdefault(name + " (bis Ruhe)", []).append(time.perf_counter() - t)
            if w == 0:
                info.setdefault("geaenderte_felder", {})[name] = _unterschied(vorher, _stand(db, aid))
        if w == 0:
            erste = list(z.ereignisse)
    parallel.beenden()
    out = dict(info=info, zeiten={n: dict(median_s=round(statistics.median(v), 3), werte=[round(x, 3) for x in v])
                                  for n, v in zeiten.items()})
    if not args.ohne_zaehler:
        out["vorgaenge"] = auswerten(erste)
        out["wiederholt"] = wiederholt(erste)
        out["roh"] = len(erste)
    Path(args.ergebnis).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["zeiten"], ensure_ascii=False, indent=1))
    os._exit(0)


if __name__ == "__main__":
    main()
