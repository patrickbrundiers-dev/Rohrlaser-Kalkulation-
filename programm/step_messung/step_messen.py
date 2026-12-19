"""STEP-Messung für den STEP-Import des Programms (wird als STEP-Import.exe ausgeliefert).

Misst je Körper Profil, Länge, Schneidweg und Konturen (step_geometrie.py), dazu Importdaten (Einheit der Datei,
Körperart, Geometrieprüfung, Volumen, Oberfläche, Flächen-/Kantenzahl, Hüllquader, Meldungen des STEP-Lesers).
Flächenmodelle werden zu Volumen genäht; was nicht messbar ist, steht mit Hinweis als eigene Zeile drin.
und schreibt die Messwerte als Textdatei (UTF-8, Tabulator-getrennt, Dezimalpunkt).
"STEP importieren" im Programm startet diese Messung und übernimmt die Werte ins Angebot.

Aufruf:
    STEP-Import.exe --ausgabe MESSWERTE.txt [--json ERGEBNIS.json] [--netze ORDNER] [--flachstahl-bis MM]
                    (--liste DATEILISTE.txt | DATEI_ODER_ORDNER ...)

--json ERGEBNIS.json: alle Messwerte zusätzlich im versionierten JSON-Format (step_ergebnis.py, Schema-Version darin).

--flachstahl-bis MM: größte Breite eines Flachstahls (Vorgabe 150); breitere oder kurze flache Teile gelten als Blech.
  0 = ebene flache Teile immer als Blech (Vorgabe im Programm), Flachstahl steht dann in der Spalte "alternative".

--netze ORDNER: je Teil zusätzlich ein Dreiecksnetz für die 3D-Ansicht als JSON-Datei (Spalte "netz" = Dateiname);
  "lage" = Einbaulage in der Datei (Ende A, Rohrachse, X-Richtung), damit Baugruppen zusammengesetzt gezeigt werden;
  "lk" = Kontur je Linienzug (Nummer in der Spalte konturen_liste, -1 = keine; STEP-Viewer).
  --netze-fein: Analysestufe Experte, feineres Netz (nur Anzeige, Messwerte gleich).
  --netze-kanten: STEP-Viewer, jede Kante der Rohre mit Datensatz und Linienzug im Netz (Schlüssel "ka").

--abwicklungskern aus|vergleich|an: Rohrmessung mit dem Abwicklungskern (step_abwicklungskern.py): Profil-Lage aus den
  Flächen statt vieler Schnitte, Endlinien offener Rohre bereinigt; vergleich = beide rechnen, Ergebnis wie bisher,
  Unterschiede in <ausgabe>.abwicklungskern.json; an = neu, wo sicher möglich, sonst automatisch die bisherige Rechnung.
--enden datei|geometrie: welches Ende Ende A ist. datei (Vorgabe ohne Angabe) = das Ende mit der kleineren Koordinate in
  der Datei wie bisher; geometrie = das aufwändigere Ende (Ende B ist der Abschnittsschnitt), unabhängig von der Lage
  in der Datei, und beim Rundrohr ist jede ebene Schräge eine Gehrung (Auftrag STEP-Enden 29.11.2026).
--abwicklungskern-stichprobe N: im Modus an jedes N-te Teil zusätzlich bisher rechnen (Dauer-Vergleich, Vorgabe 20,
  0 = aus); bei Abweichung gilt die bisherige Rechnung, die Abweichung steht im Tempo-Protokoll.

--flach-laenge F, --gekantet-anteil A: Grenzwerte der Erkennung aus den Einstellungen (step_geometrie.einstellen).

--netze-linien: Schnellimport (24.11.2026): die Netze enthalten nur die Linienzüge der Schnittkonturen (für die
  Gegenprobe und die Lage), keine Dreiecke und keinen Flächenkatalog. Messwerte und Schneidweg sind dieselben.

--prozesse N: gleichzeitige Messprozesse (0 = automatisch, Kerne − 1). --zeitlimit S: Sekunden je Körper (0 = ohne);
  mit Zeitlimit misst jeder Prozess unter Aufsicht: braucht ein Körper länger (oder stürzt die Messung ab), wird der
  Prozess beendet, der Körper als "nicht gemessen" gemeldet und die Datei ohne ihn weiter gemessen.

--cache ORDNER [--cache-mb MB] [--kennung TEXT]: Zwischenspeicher. Schlüssel = SHA-256 der Datei + Kennung
  (Programmversion) + wirksame Einstellungen; gleiche Datei mit gleichen Einstellungen wird nicht neu gemessen.
  Älteste Einträge fallen weg, wenn der Ordner größer als MB wird.

Fortschritt auf stdout: "[n/m] Datei" je fertiger Datei und JSON-Zeilen {"datei": n, "dateien": m, "name": …,
  "koerper": k, "koerper_n": K} je Körper (mit Zeitlimit). Die Messwerte stehen schon während der Messung je fertiger
  Datei in der Ausgabe (Teilergebnis bei Abbruch); am Ende wird sie in der Reihenfolge der Dateien neu geschrieben.

STEP-Export (Plan 3D-Editor 3E-8): STEP-Import.exe --export BAUPLAN.json --step ZIEL.step --ergebnis ERGEBNIS.json
  baut Volumenkörper aus einem Bauplan des Programms (step_schreiben.py).

DATEILISTE.txt: ein Pfad je Zeile (UTF-8). Rückgabewert 0 = alle Dateien gelesen,
1 = mindestens eine Datei mit Fehler (steht in der Spalte "fehler"), 2 = Aufruf falsch.
"""
import argparse
import hashlib
import json
import os
import queue
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
if __name__ == "__main__" and "--vorschau" in sys.argv[1:]:
    # Sofortige 3D-Vorschau (01.12.2026): ohne die Messmodule laden (schneller da); dasselbe in main() für step_start
    import step_vorschau3d
    sys.exit(step_vorschau3d.main(sys.argv[1:]))
import step_ergebnis  # noqa: E402
import step_geometrie  # noqa: E402
import step_lesecache  # noqa: E402
from step_geometrie import FLACHSTAHL_BIS, analysiere_datei  # noqa: E402

TEILEN_AB = int(os.environ.get("STEP_MESSEN_TEILEN_AB", 4))    # Datei auf Prozesse verteilen ab so vielen Körpern
PROZESSE_MAX = 4      # ohne Zeitlimit: gleichzeitige Messprozesse bei vielen Dateien (jeder lädt OpenCascade einmal)
SPALTEN = ["datei", "artikel", "koerper", "profilform", "abm_a", "abm_b", "wandstaerke", "flaeche", "laenge",
           "schneidweg", "konturen", "ende_a", "ende_a_gerade", "ende_b", "ende_b_gerade", "innen",
           "innen_konturen", "gravur", "gravur_konturen", "bohrungen", "innen_liste", "profil_id_vorschlag",
           "hinweise", "einheit", "koerperart", "gueltig", "volumen", "oberflaeche", "n_flaechen", "n_kanten",
           "huelle", "meldungen", "innen_a", "innen_b", "wand_messungen", "sicherheit", "konturen_liste",
           "pruefstatus", "netz", "bauteiltyp", "blech", "stegdicke", "flanschdicke", "normprofil",
           "symmetrisch", "radius", "ende_a_huelle", "ende_b_huelle", "senkungen", "fliessloecher", "anbauteile",
           "trennung", "gravur_anbau", "kammern", "kontur_umfang", "verbund", "bauteil", "pfad", "knoten", "ersatz",
           "biegerohr", "knick_schenkel", "offene_seite", "drehfraes", "art_grund", "arten", "geschlossen", "alternative", "pruefung", "pruefung_datei", "kennung", "gewinde_merkmale", "fehler"]
# Spalten "pruefung" / "pruefung_datei" (STEP-Messung 1.31, step_qualitaet): Geometrieprüfung des Körpers bzw. Kennzahlen der
# Datei als JSON wie "geometriepruefung" / "genauigkeit" im JSON-Ergebnis; leer = nicht geprüft
# Spalte "alternative": Grenzfall Flachstahl/Blech bzw. Profil/Kantteil, das Teil in der anderen Art gemessen, bzw.
# bei abgetrennten Anbauteilen die Messung ohne Trennung, als JSON {Spalte: Wert} mit den Messwerten (ohne Datei, Artikel, Körper, Netz); leer = keine Alternative
OHNE_ALTERNATIVE = ("datei", "artikel", "koerper", "netz", "bauteil", "pfad", "knoten", "geschlossen", "alternative",
                    "fehler", "arten", "pruefung", "pruefung_datei", "kennung", "gewinde_merkmale")
# Spalte "gewinde_merkmale" (Gewindeerkennung G3, 18.12.2026): dargestellte Gewinde der Bohrungen als JSON-Liste
# [{d, nenn, laenge, anzahl, quelle}] (step_geometrie.gewinde_zuordnen); leer = keine
# Spalte "kennung" (STEP-Messung 1.32, A-2026-007 P4): Fingerabdruck v2 des Körpers (step_geometrie.kennung_v2), lage-
# und drehunabhängig, für das Lernen; leer = keiner (Flächenmodell, Messung vor 1.32)
# Spalte "geschlossen": offen gezeichnetes Quadrat-/Rechteckrohr (step_offenes_rohr), das Teil als Rohr mit Stegen
# gemessen, JSON {Spalte: Wert} wie "alternative"; leer = kein offenes Rohr
# Spalte "offene_seite": offen gezeichnetes Rohr als Rohr gemessen (in "geschlossen" bzw. nach dem Umschalten), JSON
# {seite, luecken, breite, laenge, vorher, steg, radius, ueberstand, normrohr, …}; leer = keins
# Spalte "drehfraes": Dreh- oder Frästeil (step_drehfraes, ab 0.9.249), JSON {art, Maße, merkmale, zusatz, text,
# nur_abmessung, volumen, fingerabdruck}; leer = keins (das Teil ist dann Rohr, Profil, Blech o. ä.)
# Spalte "art_grund": Grund der Art aus der zentralen Art-Entscheidung (step_arten.REGELN, ab 0.9.254), leer = wie
# gemessen. Spalte "arten": die übrigen Arten (Blech, Rohr/Profil, Dreh-/Frästeil), die weder das Teil noch
# "alternative" sind, als JSON {Gruppe: {Spalte: Wert}} wie "alternative"; nicht messbare Arten als
# {Gruppe: {"grund": Text}}; leer = keine
# Spalte "knick_schenkel": Knickrahmen aus einem Körper (step_knickrahmen), die geraden Rohrstücke in Reihenfolge als
# JSON-Liste [{Spalte: Wert, "lage": [Ende A, Achse, X-Richtung in der Datei]}] (ohne OHNE_ALTERNATIVE); leer = keiner


def _z(x):
    return repr(float(x))


def _text(s):
    return str(s).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _lesen(datei):
    """Datei lesen (step_geometrie.datei_lesen); Pfade mit Umlauten o. ä. über eine Kopie mit einfachem Namen, weil
    OpenCascade solche Pfade unter Windows nicht in jeder Version öffnet."""
    if str(datei).isascii() or not datei.is_file():
        return step_geometrie.datei_lesen(datei)
    ordner = None   # auch der Temp-Ordner kann Umlaute enthalten (Benutzername)
    if not tempfile.gettempdir().isascii():
        ordner = next((p for p in (os.environ.get("PUBLIC"), os.environ.get("SystemDrive", "C:") + "\\")
                       if p and p.isascii() and os.access(p, os.W_OK)), None)
    with tempfile.TemporaryDirectory(dir=ordner) as tmp:
        kopie = Path(tmp) / ("teil" + (datei.suffix.lower() or ".step"))     # IGES bleibt IGES
        shutil.copyfile(datei, kopie)
        return step_geometrie.datei_lesen(kopie, datei.stem)


def _schnappschuss_pfad(datei, einst, aufsicht=None):
    """Gelesene Datei für die anderen Messprozesse (verteilte Datei): eingelesene Körper als OpenCascade-Binärdatei,
    damit nicht jeder Prozess die STEP-Datei neu einliest (0003-400-001, 870 Körper: 7 Minuten je Einlesen, fast
    alles Ergänzen fehlender Flächenkurven, Patrick 06.11.2026). aufsicht: Prozess der Aufsicht (in den Messprozessen
    der Elternprozess); so stören sich zwei Messungen derselben Datei nicht."""
    try:
        st = Path(datei).stat()
    except OSError:
        return None
    k = hashlib.sha1(json.dumps([str(Path(datei).resolve()), st.st_size, st.st_mtime_ns, einst,
                                aufsicht or os.getppid()],
                                sort_keys=True, default=str).encode()).hexdigest()[:20]
    return Path(tempfile.gettempdir()) / f"rohrlaser_step_{k}.bin"


def _schnappschuss_schreiben(pfad, gel):
    """Nur Beschleunigung: misslingt es, liest jeder Prozess selbst (step_lesecache.formen_schreiben)."""
    step_lesecache.formen_schreiben(pfad, gel.koerper, (gel.name, gel.info, gel.gleich, gel.gedreht))


def _schnappschuss_laden(pfad):
    erg = step_lesecache.formen_laden(pfad) if pfad is not None else None
    if erg is None:
        return None
    koerper, (name, info, gleich, gedreht) = erg
    return step_geometrie.Gelesen(name, koerper, info, gleich, gedreht)


def _schnappschuss_weg(pfad):
    for p in (pfad, pfad.with_suffix(".pkl")) if pfad else ():
        try:
            p.unlink()
        except OSError:
            pass


def zeilen(datei, netze=None, nr=1, flach_bis=FLACHSTAHL_BIS):
    """Messwerte einer Datei als Zeilen (Liste von Feldern in der Reihenfolge SPALTEN). netze: Ordner für die
    Dreiecksnetze (None = keine), nr: laufende Nummer der Datei (Name der Netzdateien)."""
    return messen(datei, netze, nr, flach_bis)[0]


def messen(datei, netze=None, nr=1, flach_bis=FLACHSTAHL_BIS, einst=None, auslassen=None, melden=None, gel=None,
           vorgemessen=None):
    """Wie zeilen, dazu das Ergebnis im versionierten JSON-Format (step_ergebnis.datei). einst: Grenzwerte der
    Erkennung (step_geometrie.einstellen), auslassen/melden wie analysiere_datei. gel: schon gelesene Datei (_lesen);
    vorgemessen: {Körpernummer: Teil} aus anderen Prozessen, dann nur noch datei_abschliessen."""
    step_geometrie.einstellen(einst)
    try:
        gel = gel or _lesen(datei)
        if vorgemessen is not None:
            teile = step_geometrie.datei_abschliessen(gel, vorgemessen, netze is not None, flach_bis, auslassen,
                                                      melden)
        else:
            teile = analysiere_datei(datei, netze is not None, flach_bis, auslassen, melden, gel)
    except Exception as e:  # Datei defekt o. ä.: als Fehlerzeile melden
        return _fehler_ergebnis(datei, _text(e) or type(e).__name__)
    if not any(t.koerper for t in teile):
        # C-2026-008 (C8-05): keine Körper und keine Flächen (gültige Datei ohne Geometrie oder beschädigt) – vorher
        # Rückgabe 0 ohne Fehlertext, im Programm nur „0 Teile“ ohne Grund. Messung selbst unverändert.
        return _fehler_ergebnis(datei, KEINE_KOERPER)
    return _zeilen_der_teile(teile, datei, netze, nr), step_ergebnis.datei(datei.name, teile)


def koerper_nachmessen(datei, koerper, netze=None, flach_bis=FLACHSTAHL_BIS, einst=None):
    """A-2026-007 P1c (--koerper): nur den Körper Nr. koerper der Datei messen (Nachmessung aus dem Prüfdialog, z. B.
    ein Normteil laut Name, das doch Fertigungsteil ist: mit einst normteile_voll). Ohne die Auswertungen über die
    Baugruppe (Anbauteile, Nähte); Artikelnummer und Lage im Strukturbaum behält das Programm vom ersten Import.
    Ergebnis wie messen."""
    step_geometrie.einstellen(einst)
    try:
        gel = _lesen(datei)
        if not 1 <= koerper <= len(gel.koerper):
            raise ValueError(f"Körper {koerper} gibt es nicht (Datei hat {len(gel.koerper)})")
        t = step_geometrie.teil_uebergeben(step_geometrie.koerper_messen(gel, koerper, netze is not None, flach_bis))
        t.__dict__.pop("_rohr", None)
    except Exception as e:  # Datei defekt o. ä.: als Fehlerzeile melden
        return _fehler_ergebnis(datei, _text(e) or type(e).__name__)
    return _zeilen_der_teile([t], datei, netze, 1), step_ergebnis.datei(datei.name, [t])


def _zeilen_der_teile(teile, datei, netze, nr):
    """Zeilen (SPALTEN) der gemessenen Teile einer Datei; Netze als JSON nach netze."""
    out = []
    for t in teile:
        step_geometrie.nach_bezug_drehen(t)     # Netz und Lage wie das Modell des Programms (0° = +Y)
        artikel = t.datei if len(teile) == 1 else f"{t.datei}-K{t.koerper}"
        netz, q = "", t
        if not t.netz and t.alternative is not None and t.alternative.netz and \
                t.bauteiltyp in ("Blech", "Blech gekantet"):
            # Kantteil mit L/U/C als Auswahl: das Netz der Profilmessung (3D im Prüfdialog, Art umstellbar; das
            # Programm färbt es für Bleche blau, step.netz_der_art)
            q = t.alternative
            step_geometrie.nach_bezug_drehen(q)
        if netze is not None and q.netz:
            netz = f"{nr:05d}_{t.koerper}.json"
            if "lage" not in q.netz and q.ende_a_global and q.achse_global and q.x_global:   # Einbaulage (Baugruppe)
                q.netz["lage"] = [round(v, 6) for v in (*q.ende_a_global, *q.achse_global, *q.x_global)]
            kontur_kennung(q)
            (Path(netze) / netz).write_text(json.dumps(q.netz, separators=(",", ":")), encoding="utf-8")
        z = _zeile(t, datei.name, artikel, netz)
        if t.geschlossen is not None:
            zu = dict(zip(SPALTEN, _zeile(t.geschlossen, datei.name, artikel, netz)))
            z[SPALTEN.index("geschlossen")] = json.dumps({k: v for k, v in zu.items() if k not in OHNE_ALTERNATIVE},
                                                         ensure_ascii=False, separators=(",", ":"))
        if t.alternative is not None:
            alt = dict(zip(SPALTEN, _zeile(t.alternative, datei.name, artikel, netz)))
            z[SPALTEN.index("alternative")] = json.dumps({k: v for k, v in alt.items() if k not in OHNE_ALTERNATIVE},
                                                         ensure_ascii=False, separators=(",", ":"))
        arten = {gr: {k: v for k, v in zip(SPALTEN, _zeile(a, datei.name, artikel, netz)) if k not in OHNE_ALTERNATIVE}
                 for gr, a in (t.arten or {}).items()}
        arten.update({gr: {"grund": grund} for gr, grund in (t.arten_grund or {}).items()})
        if arten:
            z[SPALTEN.index("arten")] = json.dumps(arten, ensure_ascii=False, separators=(",", ":"))
        out.append(z)
    return out


def kontur_kennung(t):
    """netz['lk'] (Kontur je Linienzug, STEP-Viewer 24.11.2026) auf die fertige konturen_liste beziehen: beim Netz
    war es die Nummer in der damaligen Liste, danach können Gravurkörper Konturen einsortiert haben. Ohne Bezug fällt
    lk weg (lieber keine Zuordnung als eine falsche)."""
    netz = t.netz
    if not netz or "lk" not in netz:
        return
    alt = getattr(t, "_lk_liste", None)
    if alt is None:
        netz.pop("lk", None)
        return
    jetzt = {id(d): i for i, d in enumerate(t.konturen_liste or ())}
    netz["lk"] = {a: [jetzt.get(id(alt[n]), -1) if 0 <= n < len(alt) else -1 for n in nummern]
                  for a, nummern in netz["lk"].items()}


def _zeile(t, name, artikel, netz):
    """Messwerte eines Teils als Felder in der Reihenfolge SPALTEN (Spalten geschlossen und alternative leer)."""
    return ([name, artikel, str(t.koerper), t.profilform, _z(t.abm_a), _z(t.abm_b), _z(t.wandstaerke),
            _z(t.flaeche), _z(t.laenge), _z(t.schneidweg), str(t.konturen), _z(t.ende_a),
            "1" if t.ende_a_gerade else "0", _z(t.ende_b), "1" if t.ende_b_gerade else "0", _z(t.innen),
            str(t.innen_konturen), _z(t.gravur), str(t.gravur_konturen),
            "|".join(f"{_z(d)}:{n}" for d, n in t.bohrungen.items()),
            "|".join(f"{_z(g)}:{_z(l)}" for g, l in t.innen_liste),
            t.profil_id_vorschlag, _text("; ".join(t.hinweise)), t.einheit, t.koerperart,
            "" if t.gueltig is None else "1" if t.gueltig else "0", _z(t.volumen), _z(t.oberflaeche),
            str(t.n_flaechen), str(t.n_kanten), "|".join(_z(x) for x in t.huelle),
            _text("; ".join(t.meldungen)), _z(t.innen_a), _z(t.innen_b),
            "|".join(":".join([_z(z), _z(x), _z(y), _z(w), s]) for z, x, y, w, s in t.wand_messungen),
            ";".join(f"{k}={v}" for k, v in t.sicherheit.items()),
            json.dumps(t.konturen_liste, ensure_ascii=False, separators=(",", ":")), t.pruefstatus, netz,
            t.bauteiltyp, json.dumps(t.blech, ensure_ascii=False, separators=(",", ":")) if t.blech else "",
            _z(t.stegdicke), _z(t.flanschdicke), t.normprofil,
            "" if t.symmetrisch is None else "1" if t.symmetrisch else "0", _z(t.radius),
            _z(t.ende_a_huelle), _z(t.ende_b_huelle),
            "|".join(f"{_z(d)}/{_z(s_)}:{n}" for (d, s_), n in sorted(t.senkungen.items())),
            "|".join(f"{_z(d)}:{n}" for d, n in sorted(t.fliessloecher.items())),
            json.dumps(t.anbauteile, ensure_ascii=False, separators=(",", ":")) if t.anbauteile else "",
            json.dumps(t.trennung, ensure_ascii=False, separators=(",", ":")) if t.trennung else "",
            _z(t.gravur_anbau) if t.anbauteile else "",
            str(t.kammern) if t.kammern else "", _z(t.kontur_umfang) if t.kontur_umfang else "", _text(t.verbund),
            _text(t.bauteil), _text(t.pfad), t.knoten, "1" if t.ersatz else "",
            json.dumps(t.biegerohr, ensure_ascii=False, separators=(",", ":")) if t.biegerohr else "",
            _knick_schenkel(t),
            json.dumps(t.offene_seite, ensure_ascii=False, separators=(",", ":")) if t.offene_seite else "",
            json.dumps(t.drehfraes, ensure_ascii=False, separators=(",", ":")) if t.drehfraes else "",
            _text(t.art_grund), "", "", "",
            json.dumps(t.qualitaet, ensure_ascii=False, separators=(",", ":")) if t.qualitaet else "",
            json.dumps(t.pruefung_datei, ensure_ascii=False, separators=(",", ":")) if t.pruefung_datei else "",
            t.kennung or "",
            json.dumps(t.gewinde_merkmale, ensure_ascii=False, separators=(",", ":"))
            if getattr(t, "gewinde_merkmale", None) else "", ""])


def _knick_schenkel(t):
    if not t.knick_schenkel:
        return ""
    out = []
    for x in t.knick_schenkel:
        d = {k: v for k, v in zip(SPALTEN, _zeile(x, "", "", "")) if k not in OHNE_ALTERNATIVE + ("knick_schenkel",)}
        if getattr(x, "v_step", None):      # V-Hälften der STEP an den Ecken (step_knickrahmen._ecken_v)
            d["v_step"] = x.v_step
        if x.ende_a_global and x.achse_global and x.x_global:
            d["lage"] = [round(v, 6) for v in (*x.ende_a_global, *x.achse_global, *x.x_global)]
        out.append(d)
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))


def step_dateien(pfade):
    out = []
    for p in map(Path, pfade):
        if p.is_dir():
            out += sorted(x for x in p.iterdir() if x.suffix.lower() in (".step", ".stp", ".igs", ".iges", ".tubx", ".bpf",
                                                                    ".artube", ".lst"))
        else:
            out.append(p)
    return out


# ------------------------------------------------------------------ Zwischenspeicher
def begleitdateien(datei):
    """Dateien, die die Messung neben der Datei mitliest: LST neben einer TUBX (step_tubx misst aus ihr), BPF neben
    einer ARTUBE (exakter Querschnitt). Gehören in den Schlüssel des Zwischenspeichers (Importengine 2.0: eine
    geänderte LST neben unveränderter TUBX lieferte sonst das alte Ergebnis)."""
    p = Path(str(datei))
    e = p.suffix.lower()
    if e not in (".tubx", ".artube") and p.is_file():
        # Format am Inhalt: TUBX/ARTUBE unter fremder Endung liest step_geometrie.leser_art ebenso mit Begleitdatei
        from rohrlaser import dateiformat
        e = {dateiformat.TUBX: ".tubx", dateiformat.ARTUBE: ".artube"}.get(dateiformat.erkennen(p).art, e)
    if e == ".tubx":
        import step_lst
        q = step_lst.lst_daneben(p)
        return [q] if q is not None else []
    if e == ".artube":
        return [q for q in (p.with_suffix(".bpf"), p.with_suffix(".BPF")) if q.is_file()][:1]
    return []


def cache_schluessel(datei, kennung, einst):
    """SHA-256 über Inhalt der Datei (samt mitgelesener Begleitdateien), Kennung (Programmversion) und wirksame
    Einstellungen der Messung."""
    h = hashlib.sha256()
    with open(datei, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    for q in begleitdateien(datei):     # nur bei TUBX/ARTUBE mit Nachbardatei: STEP-Schlüssel bleiben unverändert
        h.update(b"\0begleit\0")
        with open(q, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
    h.update(json.dumps([kennung, step_ergebnis.SCHEMA_VERSION, einst], sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def cache_lesen(ordner, schluessel, netze, nr):
    """Ergebnis aus dem Zwischenspeicher (Zeilen, JSON) mit Netzen für die laufende Nummer nr, oder None."""
    eintrag = Path(ordner) / schluessel
    try:
        daten = json.loads((eintrag / "ergebnis.json").read_text(encoding="utf-8"))
        alt, neu = f"{int(daten['nr']):05d}_", f"{nr:05d}_"
        i = SPALTEN.index("netz")
        zeilen_ = daten["zeilen"]
        for z in zeilen_:
            if z[i].startswith(alt):
                if netze is None:
                    z[i] = ""
                    continue
                ziel = Path(netze) / (neu + z[i][len(alt):])
                shutil.copyfile(eintrag / z[i], ziel)
                z[i] = ziel.name
        os.utime(eintrag)           # zuletzt benutzt (Aufräumen nach Alter)
        return zeilen_, daten["json"]
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def cache_schreiben(ordner, schluessel, ergebnis, netze, nr, mb):
    """Messung einer Datei merken (nicht bei Fehlern oder ausgelassenen Körpern) und den Ordner auf mb MB
    begrenzen (älteste zuerst weg)."""
    zeilen_, js = ergebnis
    text = json.dumps(js, ensure_ascii=False)
    if any(z[-1] for z in zeilen_) or "nicht gemessen: " in text or "vereinfacht gemessen (Zeitlimit" in text:
        return
    eintrag = Path(ordner) / schluessel
    tmp = Path(ordner) / (schluessel + ".neu")
    try:
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        i = SPALTEN.index("netz")
        for z in zeilen_:
            if z[i] and netze is not None:
                shutil.copyfile(Path(netze) / z[i], tmp / z[i])
        (tmp / "ergebnis.json").write_text(json.dumps(dict(nr=nr, zeilen=zeilen_, json=js), ensure_ascii=False),
                                           encoding="utf-8")
        shutil.rmtree(eintrag, ignore_errors=True)
        tmp.rename(eintrag)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
        return
    cache_begrenzen(ordner, mb)


def cache_begrenzen(ordner, mb):
    eintraege = []
    for e in Path(ordner).iterdir():
        if e.is_dir() and not e.name.endswith(".neu"):
            try:
                eintraege.append((e.stat().st_mtime, sum(f.stat().st_size for f in e.iterdir()), e))
            except OSError:
                pass
    summe = sum(g for _, g, _ in eintraege)
    for _, g, e in sorted(eintraege, key=lambda x: x[0]):
        if summe <= mb * 1024 * 1024:
            break
        shutil.rmtree(e, ignore_errors=True)
        summe -= g


# ------------------------------------------------------------------ Messung unter Aufsicht (Zeitlimit)
def _ohne_ocp(x, pfad="", weg=None, gesehen=None):
    """x ohne OpenCascade-Objekte (TopoDS_* u. a. lassen sich nicht an einen anderen Prozess schicken): Objekte und
    Wörterbücher werden an Ort und Stelle bereinigt, Listen/Tupel nur bei Bedarf neu gebaut. weg: Fundstellen. Eine
    übersehene Form ließ die Nachricht still verschwinden und den Import der 0003-400-001 hängen (Patrick 06.11.2026)."""
    weg = [] if weg is None else weg
    gesehen = set() if gesehen is None else gesehen
    if type(x).__module__.startswith("OCP"):
        weg.append(pfad or "Wert")
        return None
    if isinstance(x, (str, bytes, int, float, bool, type(None))) or id(x) in gesehen:
        return x
    gesehen.add(id(x))
    if isinstance(x, dict):
        for k in list(x):
            v = _ohne_ocp(x[k], f"{pfad}[{k!r}]", weg, gesehen)
            if v is not x[k]:
                x[k] = v
    elif isinstance(x, (list, tuple)):
        neu = [_ohne_ocp(v, f"{pfad}[{i}]", weg, gesehen) for i, v in enumerate(x)]
        if any(a is not b for a, b in zip(neu, x)):
            if isinstance(x, list):
                x[:] = neu
            else:
                return type(x)(neu) if type(x) is tuple else type(x)(*neu)
    elif hasattr(x, "__dict__") and not isinstance(x, type):
        for k, v in list(vars(x).items()):
            n = _ohne_ocp(v, f"{pfad}.{k}", weg, gesehen)
            if n is not v:
                setattr(x, k, n)
    return x


def _senden(ereignisse, ev):
    """Nachricht an die Aufsicht. Eine nicht übertragbare Nachricht ginge im Hintergrund-Thread der Queue verloren
    (die Aufsicht wartete dann ewig): vorher prüfen, OpenCascade-Reste entfernen, sonst eine Fehlermeldung schicken."""
    import pickle
    try:
        pickle.dumps(ev)
    except Exception:
        weg = []
        ev = _ohne_ocp(ev, "", weg)
        if weg:
            print("STEP-Messung: nicht übertragbar entfernt: " + ", ".join(weg[:10]), file=sys.stderr, flush=True)
        try:
            pickle.dumps(ev)
        except Exception as e:
            ev = (*ev[:3], None, f"Ergebnis nicht übertragbar ({type(e).__name__})")
    ereignisse.put(ev)


def _arbeiter(auftraege, ereignisse, wid):
    """Messprozess: erledigt Aufträge (Schlüssel, Datei, netze, flach_bis, einst, auslassen, Zusatz) und meldet Körper
    und Ergebnis. Schlüssel ("datei", nr): ganze Datei messen; ist Zusatz = teilen_ab > 0 und hat die Datei
    mindestens so viele zu messende Körper, nur lesen und die Körper zurückmelden ("geteilt"). ("koerper", nr, k):
    einen Körper messen ("teil"). ("abschluss", nr): Zusatz = gemessene Teile, Datei fertig auswerten. Die zuletzt
    gelesene Datei bleibt im Speicher. Endet von selbst, wenn der aufsichtführende Prozess nicht mehr läuft (Abbruch
    im Programm beendet nur ihn)."""
    import multiprocessing as mp
    import threading

    def wache():
        eltern = mp.parent_process()
        while eltern is not None and eltern.is_alive():
            time.sleep(1)
        os._exit(3)
    threading.Thread(target=wache, daemon=True).start()
    gelesen = {}
    while True:
        a = auftraege.get()
        if a is None:
            return
        schluessel, datei, netze, flach_bis, einst, auslassen, zusatz = a
        datei = Path(datei)
        haengt = os.environ.get("STEP_MESSEN_TEST_HAENGT", "")      # nur für Tests: "Datei:Körper" hängt
        langsam = os.environ.get("STEP_MESSEN_TEST_LANGSAM", "")    # nur für Tests: "Datei:Körper:Sekunden"

        def melden(k, n, schluessel=schluessel, datei=datei):
            ereignisse.put(("koerper", wid, schluessel, k, n))
            if haengt == f"{datei.name}:{k}" and k not in auslassen:
                time.sleep(3600)
            if langsam.rsplit(":", 1)[0] == f"{datei.name}:{k}" and k not in auslassen:
                time.sleep(float(langsam.rsplit(":", 1)[1]))
        if schluessel[0] in ("datei", "datei_z"):
            gelesen.clear()
            try:
                step_geometrie.einstellen(einst)
                gel = _lesen(datei)
            except Exception as e:  # wie messen: Fehlerzeile
                ereignisse.put(("fertig", wid, schluessel, _fehler_ergebnis(datei, _text(e) or type(e).__name__)))
                continue
            gelesen[str(datei)] = gel
            n = len(gel.koerper)
            messbar = [k for k in range(1, n + 1) if k not in gel.gleich and k not in auslassen]
            if zusatz and len(messbar) >= zusatz:
                _schnappschuss_schreiben(_schnappschuss_pfad(datei, einst), gel)
                # gedrehte Kopien zuletzt: übernimmt ihr Vorbild die Messung (Blech, Dreh-/Frästeil), entfallen sie
                gedreht = {k: v for k, (v, _) in gel.gedreht.items() if k in messbar}
                messbar = [k for k in messbar if k not in gedreht] + [k for k in messbar if k in gedreht]
                ereignisse.put(("geteilt", wid, schluessel, messbar, n, gedreht, gel.info.get("phasen")))
                continue
            erg = messen(datei, netze, schluessel[1], flach_bis, einst, auslassen, melden, gel)
            _senden(ereignisse, ("phasen", wid, schluessel, gel.info.get("phasen")))     # Tempo-Protokoll
            _senden(ereignisse, ("fertig", wid, schluessel, erg))
            continue
        gel = gelesen.get(str(datei))
        if gel is None:
            gelesen.clear()
            step_geometrie.einstellen(einst)
            gel = gelesen[str(datei)] = _schnappschuss_laden(_schnappschuss_pfad(datei, einst)) or _lesen(datei)
        if schluessel[0] == "koerper":
            step_geometrie.einstellen(einst)
            k = schluessel[2]
            melden(k, len(gel.koerper))
            t = step_geometrie.koerper_messen(gel, k, netze is not None, flach_bis, auslassen)
            _senden(ereignisse, ("teil", wid, schluessel, step_geometrie.teil_uebergeben(t)))
        else:
            erg = messen(datei, netze, schluessel[1], flach_bis, einst, auslassen, melden, gel, zusatz)
            _senden(ereignisse, ("fertig", wid, schluessel, erg))


KEINE_KOERPER = "Die Datei enthält keine Körper und keine Flächen (leer oder beschädigt)."


def _fehler_ergebnis(datei, text):
    return ([[datei.name, datei.stem] + [""] * (len(SPALTEN) - 3) + [text]],
            step_ergebnis.datei(datei.name, fehler=text))


NOCH_IN_MESSUNG = "Messung läuft noch (langsames Teil, kommt nach)"


def _beaufsichtigt(auftraege, prozesse, zeitlimit, fertig, vorher=0, gesamt=None, teilen_ab=TEILEN_AB,
                   zwischen=0, zwischenstand=None):
    """Aufträge {nr: (datei, netze, flach_bis, einst)} in prozesse Messprozessen messen. Braucht ein Körper länger
    als zeitlimit Sekunden oder stirbt der Prozess, wird er beendet und die Datei ohne diesen Körper neu gemessen
    (der Körper steht als "nicht gemessen" im Ergebnis). Sind Prozesse frei, wird eine Datei mit mindestens
    teilen_ab zu messenden Körpern auf die Prozesse verteilt (je Körper ein Auftrag, danach ein Abschluss mit den
    Auswertungen über die Baugruppe); das Ergebnis ist dasselbe. fertig(nr, ergebnis) je fertiger Datei; Fortschritt
    je Körper als JSON-Zeile, je Datei als "[n/m] Datei".
    Vorschlag N4 (langsame Teile im Hintergrund): zwischen > 0 und es messen nur noch Körper, die schon länger als
    zwischen Sekunden laufen, wird jede noch offene Datei ohne sie abgeschlossen (Körper: NOCH_IN_MESSUNG, in
    zusätzlichen Prozessen) und zwischenstand({nr: Ergebnis}) gerufen (einmal); die langsamen Körper laufen weiter,
    das endgültige Ergebnis kommt wie immer über fertig."""
    import multiprocessing as mp
    ereignisse = mp.Queue()
    offen = [("datei", nr) for nr in sorted(auftraege)]
    auslassen = {nr: {} for nr in auftraege}
    geteilt = {}            # nr: {n, ausstehend (Körper), teile {k: Teil}}
    gesamt = gesamt or len(auftraege)
    stand = dict(erledigt=vorher)
    endgueltig, zw = {}, dict(gesendet=not (zwischen > 0 and zwischenstand), offen={}, erg={})

    def starten(wid):
        q = mp.Queue()
        p = mp.Process(target=_arbeiter, args=(q, ereignisse, wid), daemon=True)
        p.start()
        return dict(p=p, q=q, auftrag=None, koerper=None, seit=None)

    def abschliessen(nr, erg):
        if geteilt.pop(nr, None) is not None:
            _schnappschuss_weg(_schnappschuss_pfad(auftraege[nr][0], auftraege[nr][3], os.getpid()))
        stand["erledigt"] += 1
        endgueltig[nr] = erg
        fertig(nr, erg)
        print(f"[{stand['erledigt']}/{gesamt}] {Path(auftraege[nr][0]).name}", flush=True)

    def koerper_fertig(nr):
        g = geteilt[nr]
        if not g["ausstehend"]:
            offen.insert(0, ("abschluss", nr))

    def verarbeiten(ev):
        if ev[1] in zw["offen"]:        # Zwischenstand (N4): Datei ohne die langsamen Körper abgeschlossen
            if ev[0] == "fertig":
                w = zw["offen"].pop(ev[1])
                zw["erg"][ev[2][1]] = ev[3] if ev[3] is not None else _fehler_ergebnis(
                    Path(auftraege[ev[2][1]][0]), ev[4])
                w["q"].put(None)
                zwischen_fertig()
            return
        w = arbeiter[ev[1]]
        if w["auftrag"] != ev[2]:       # Meldung eines beendeten Auftrags
            return
        nr = ev[2][1]
        if ev[0] == "phasen":           # Schritte einer ganz in einem Prozess gemessenen Datei (Tempo-Protokoll)
            if ev[3]:
                phasen[Path(auftraege[nr][0]).name] = ev[3]
            return
        if ev[0] == "koerper":
            k, n = ev[3], ev[4]
            w.update(koerper=k or None, seit=time.monotonic() if k else None, n=n)
            if nr in geteilt:           # verteilt: Fortschritt = fertige Körper der Datei
                k = min(n, n - len(geteilt[nr]["ausstehend"]) + 1)
            d = dict(datei=stand["erledigt"] + 1, dateien=gesamt, name=Path(auftraege[nr][0]).name,
                     koerper=min(k, n), koerper_n=n, phase=phase_text(ev[3], n))
            if nr in geteilt and geteilt[nr].get("kopien"):
                d["kopien"] = geteilt[nr]["kopien"]
            print(json.dumps(d, ensure_ascii=False), flush=True)
            return
        if w.get("t_auftrag") is not None:     # Tempo-Protokoll: Dauer je Auftrag (Lesen, Körper, Abschluss)
            zeiten.append((ev[2][0], Path(auftraege[nr][0]).name, ev[2][2] if ev[2][0] == "koerper" else None,
                           time.monotonic() - w["t_auftrag"], ev[0]))
        w.update(auftrag=None, koerper=None, seit=None, t_auftrag=None)
        if ev[0] == "geteilt":
            geteilt[nr] = dict(n=ev[4], ausstehend=set(ev[3]), teile={}, gedreht=ev[5], kopien=ev[4] - len(ev[3]))
            if len(ev) > 6 and ev[6]:
                phasen[Path(auftraege[nr][0]).name] = ev[6]
            offen[0:0] = [("koerper", nr, k) for k in ev[3]]
        elif ev[0] == "teil":
            g = geteilt[nr]
            if ev[3] is not None:
                g["teile"][ev[2][2]] = ev[3]
            else:                       # nicht übertragbar: ohne diesen Körper weiter, wie ein Absturz
                auslassen[nr][ev[2][2]] = ev[4]
            g["ausstehend"].discard(ev[2][2])
            koerper_fertig(nr)
        elif ev[3] is None:
            abschliessen(nr, _fehler_ergebnis(Path(auftraege[nr][0]), ev[4]))
        else:
            abschliessen(nr, ev[3])

    def zwischen_fertig():
        if zw["offen"]:
            return
        zw["gesendet"] = True
        zwischenstand({nr: endgueltig.get(nr) or zw["erg"].get(nr) for nr in auftraege})

    def zwischen_pruefen():
        """Nur noch langsame Körper in Arbeit und nichts anderes zu tun: offene Dateien ohne sie abschließen."""
        jetzt = time.monotonic()
        busy = [w for w in arbeiter if w["auftrag"] is not None]
        langsam = [w for w in busy if w["koerper"] and w["seit"] is not None and jetzt - w["seit"] > zwischen
                   and w["koerper"] <= w.get("n", 0)]
        if not langsam or len(langsam) < len(busy):
            return
        for a in offen:                 # nur Kopien, die auf einen langsamen Körper warten, dürfen offen sein
            g = geteilt.get(a[1]) if a[0] == "koerper" else None
            if g is None or g["gedreht"].get(a[2]) not in g["ausstehend"]:
                return
        dateien = {}
        for w in langsam:
            dateien.setdefault(w["auftrag"][1], set()).add(w["koerper"])
        for nr, ks in dateien.items():
            if nr in geteilt:
                weg = set(geteilt[nr]["ausstehend"]) | ks
                auftrag, zusatz = ("abschluss_z", nr), dict(geteilt[nr]["teile"])
            else:
                weg, auftrag, zusatz = ks, ("datei_z", nr), 0
            aus = {**auslassen[nr], **{k: NOCH_IN_MESSUNG for k in weg}}
            wid = 1000 + nr
            w = starten(wid)
            zw["offen"][wid] = w
            w["q"].put((auftrag, *auftraege[nr], aus, zusatz))
        if not dateien:
            return
        print(f"Zwischenstand: {sum(len(k) for k in dateien.values())} langsame(r) Körper, Rest wird abgeschlossen",
              flush=True)
        zw["gesendet"] = None           # läuft

    def vergeben(w, auftrag):
        nr = auftrag[1]
        frei = prozesse - sum(1 for x in arbeiter if x["auftrag"] is not None) - 1
        dateien_offen = sum(1 for a in offen if a[0] == "datei")
        zusatz = None
        if auftrag[0] == "datei":       # verteilen nur, wenn sonst Prozesse ohne Arbeit blieben
            zusatz = teilen_ab if frei > dateien_offen and teilen_ab > 0 else 0
        elif auftrag[0] == "abschluss":
            zusatz = geteilt[nr]["teile"]
        w.update(auftrag=auftrag, koerper=None, seit=None, t_auftrag=time.monotonic())
        w["q"].put((auftrag, *auftraege[nr], dict(auslassen[nr]), zusatz))

    def naechster():
        """Nächster Auftrag aus offen. Eine gedrehte Kopie entfällt, wenn ihr Vorbild die Messung übernimmt
        (step_geometrie.uebertragbar: der Abschluss setzt sie ein), und wartet, solange das Vorbild noch gemessen wird."""
        i = 0
        while i < len(offen):
            a = offen[i]
            g = geteilt.get(a[1]) if a[0] == "koerper" else None
            v = g["gedreht"].get(a[2]) if g else None
            if v is None:
                return offen.pop(i)
            if v in g["teile"] and step_geometrie.uebertragbar(g["teile"][v]):
                offen.pop(i)
                g["ausstehend"].discard(a[2])
                koerper_fertig(a[1])
                i = 0       # der Abschluss steht jetzt vielleicht vorn
                continue
            if v in g["ausstehend"]:
                i += 1
                continue
            return offen.pop(i)
        return None

    def zuteilen(w):
        a = naechster()
        if a is None:
            return False
        vergeben(w, a)
        return True

    prozesse = max(1, prozesse)
    zeiten, phasen, t_start = [], {}, time.monotonic()
    arbeiter = [starten(wid) for wid in range(min(prozesse, len(offen)))]
    try:
        while stand["erledigt"] < gesamt:
            for w in arbeiter:
                if w["auftrag"] is None and offen:
                    zuteilen(w)
            while offen and len(arbeiter) < prozesse:      # verteilte Datei: weitere Prozesse starten
                w = starten(len(arbeiter))
                arbeiter.append(w)
                if not zuteilen(w):
                    break
            try:
                verarbeiten(ereignisse.get(timeout=0.5))
            except queue.Empty:
                pass
            if zw["gesendet"] is False:
                zwischen_pruefen()
            jetzt = time.monotonic()
            for wid, w in enumerate(arbeiter):
                if w["auftrag"] is None:
                    continue
                zu_lang = zeitlimit > 0 and w["seit"] is not None and jetzt - w["seit"] > zeitlimit
                if not w["p"].is_alive():       # gestorben: letzte Meldungen noch abholen
                    time.sleep(0.2)
                    while True:
                        try:
                            verarbeiten(ereignisse.get_nowait())
                        except queue.Empty:
                            break
                elif not zu_lang:
                    continue
                auftrag, k = w["auftrag"], w["koerper"]
                w["p"].kill()
                w["p"].join(5)
                arbeiter[wid] = starten(wid)
                if auftrag is None:             # doch noch fertig geworden
                    continue
                nr = auftrag[1]
                if k is None:                   # beim Lesen der Datei abgestürzt
                    abschliessen(nr, _fehler_ergebnis(Path(auftraege[nr][0]),
                                                      "Messung abgebrochen (Absturz beim Lesen der Datei – Datei vermutlich beschädigt, bitte neu exportieren)"))
                    continue
                auslassen[nr][k] = f"Zeitlimit {zeitlimit:g} s überschritten" if zu_lang else "Messung abgestürzt"
                if auftrag[0] == "koerper":     # verteilt: ohne diesen Körper weiter, er kommt in den Abschluss
                    geteilt[nr]["ausstehend"].discard(k)
                    koerper_fertig(nr)
                else:
                    offen.insert(0, auftrag)
    finally:
        _zeiten_melden(zeiten, time.monotonic() - t_start, prozesse, phasen)
        for w in arbeiter + list(zw["offen"].values()):
            try:
                w["q"].put(None)
            except (OSError, ValueError):
                pass
        for w in arbeiter + list(zw["offen"].values()):
            w["p"].join(2)
            if w["p"].is_alive():
                w["p"].kill()


ZEITEN_LANGSAMSTE = 5


def phase_text(k, n):
    """Schritt der Messung für die Fortschrittsanzeige (Master-Auftrag 21.11.2026): k = 0 gelesen, 1..n Körper,
    n + 1 Auswertungen über die Baugruppe (melden in analysiere_datei/datei_abschliessen)."""
    if not k:
        return "Datei gelesen, Körper werden verteilt"
    return "Baugruppe auswerten (Anbauteile, Verbund, Nähte)" if k > n else "Körper messen"


def _zeiten_melden(zeiten, gesamt_s, prozesse, phasen=None):
    """Tempo-Protokoll des STEP-Imports (Plan 10.11.2026): eine Zeile "ZEITEN {json}" auf stdout mit Gesamtdauer,
    Prozessen, je Datei Lesen (bzw. ganze Datei in einem Prozess) und Abschluss (Auswertungen über die Baugruppe) und
    den langsamsten Körpern, je verteilter Datei die Schritte beim Lesen (schritte: lesen_s, uebertragen_s, naehen_s,
    struktur_s, kopien_s und die Zahl der Kopien). Das Programm schreibt sie ins tempo.log (Support-Paket). zeiten:
    (Auftrag, Datei, Körper, Sekunden, Ereignis); phasen: {Datei: Schritte}."""
    dateien = {}
    for art, name, _, sek, ev in zeiten:
        d = dateien.setdefault(name, {})
        teil = "lesen" if art == "datei" and ev == "geteilt" else "ganz" if art in ("datei", "datei_z") \
            else "abschluss" if art.startswith("abschluss") else None
        if teil:
            d[teil] = round(d.get(teil, 0) + sek, 1)
    for name, ph in (phasen or {}).items():    # Schritte beim Lesen (lies_step_info, datei_lesen)
        dateien.setdefault(name, {})["schritte"] = {k: round(v, 2) if isinstance(v, float) else v
                                                    for k, v in ph.items()}
    koerper = sorted(((sek, name, k) for art, name, k, sek, _ in zeiten if art == "koerper"), reverse=True)
    erg = dict(gesamt_s=round(gesamt_s, 1), prozesse=prozesse, dateien=dateien,
               koerper_n=len(koerper), koerper_s=round(sum(z[0] for z in koerper), 1),
               langsamste=[[name, k, round(sek, 1)] for sek, name, k in koerper[:ZEITEN_LANGSAMSTE]])
    try:
        print("ZEITEN " + json.dumps(erg, ensure_ascii=False), flush=True)
    except (OSError, ValueError):
        pass


def _teil_schreiben(pfad, zs):
    with open(pfad, "a", encoding="utf-8", newline="\n") as f:      # je Datei in einem Stück (Abbruch)
        f.write("".join("\t".join(z) + "\n" for z in zs))


def _aufteilen(dateien, nr, ausgabe, punkte=None):
    """Vorschlag N3: Körper nr der ersten Datei trennen (step_aufteilen), die Teile als STEP-Dateien neben die Ausgabe
    schreiben, ihre Namen nach <ausgabe>.teile.json. Ergebnis: die Teildateien (leer: nichts zu trennen)."""
    import step_aufteilen
    with open(ausgabe, "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(SPALTEN) + "\n")
    namen = Path(str(ausgabe) + ".teile.json")
    namen.write_text("[]", encoding="utf-8")
    gel = _lesen(dateien[0])
    if not 1 <= nr <= len(gel.koerper):
        return []
    ordner = ausgabe.parent / "aufgeteilt"
    ordner.mkdir(parents=True, exist_ok=True)
    if punkte:          # Außenwand von Hand gewählt (Paket 5): Grund bei Misserfolg nach <ausgabe>.teile.json
        try:
            teile = step_aufteilen.an_flaechen_schreiben(gel.koerper[nr - 1][1], punkte, ordner, "teil", nr)
        except ValueError as f:
            namen.write_text(json.dumps({"fehler": str(f)}, ensure_ascii=False), encoding="utf-8")
            return []
    else:
        teile = step_aufteilen.aufteilen(gel.koerper[nr - 1][1], ordner, "teil", nr)
    namen.write_text(json.dumps([[p.name, name] for p, name in teile], ensure_ascii=False),
                                                   encoding="utf-8")
    return [p for p, _ in teile]


def main(argv=None):
    rest = list(sys.argv[1:] if argv is None else argv)
    if rest[:1] == ["--export"]:            # STEP-Export (3E-8): dieselbe .exe baut und schreibt Volumenkörper
        import step_schreiben
        return step_schreiben.main(rest)
    if "--vorschau" in rest:                # Sofortige 3D-Vorschau (01.12.2026): eigener Prozess, nur Darstellung
        import step_vorschau3d
        return step_vorschau3d.main(rest)
    ap = argparse.ArgumentParser(description="STEP-Dateien messen (für den STEP-Import der Angebotskalkulation)")
    ap.add_argument("--ausgabe", required=True, help="Textdatei für die Messwerte")
    ap.add_argument("--liste", help="Textdatei mit einem STEP-Pfad je Zeile")
    ap.add_argument("--netze", help="Ordner für die Dreiecksnetze der 3D-Ansicht (JSON je Teil)")
    ap.add_argument("--json", help="Ergebnis zusätzlich als JSON-Datei (versioniertes Format, siehe step_ergebnis.py)")
    ap.add_argument("--flachstahl-bis", type=float, default=FLACHSTAHL_BIS,
                    help="größte Breite [mm], bis zu der ein flaches, stabförmiges Teil als Flachstahl gilt (sonst Blech)")
    ap.add_argument("--flach-laenge", type=float, help="Flachstahl: Länge mindestens × Breite (Vorgabe 3)")
    ap.add_argument("--gekantet-anteil", type=float, help="Kantteil-Grenze Volumenanteil (Vorgabe 0,85)")
    ap.add_argument("--naht-spalt", type=float, help="Schweißstoß: Spalt bis [mm] noch Naht und Gravur (Vorgabe 3)")
    ap.add_argument("--null-aufmass", type=float, help="Schnitt genau in der Ebene einer Innenwand (auf 0): so viel "
                    "Aufmaß [mm] messen, 0 = nur Hinweis (Vorgabe 0,1)")
    ap.add_argument("--normteile-voll", action="store_true",
                    help="Normteile laut Bauteilname (DIN 933 …) wie jedes Teil voll messen (sonst nur als Zukaufteil)")
    ap.add_argument("--abwicklungskern", choices=("aus", "vergleich", "an"),
                    help="Abwicklungskern (step_abwicklungskern): aus = bisher, vergleich = beide rechnen und "
                         "protokollieren, an = neu mit automatischem Rückfall")
    ap.add_argument("--enden", choices=step_geometrie.ENDE_A_MODI,
                    help="Ende A/B: datei = Ende mit der kleineren Koordinate in der Datei (bisher), geometrie = das "
                         "aufwändigere Ende ist Ende A, unabhängig von der Lage in der Datei, umgekehrt = wie geometrie, "
                         "Ende A und B getauscht (im Editor von Hand gewählt)")
    ap.add_argument("--abwicklungskern-stichprobe", type=int,
                    help="Modus an: jedes N-te Teil zusätzlich bisher rechnen (Vorgabe 20, 0 = aus)")
    ap.add_argument("--netze-fein", action="store_true",
                    help="Analysestufe Experte: feineres Netz für die 3D-Ansicht (Messwerte gleich)")
    ap.add_argument("--netze-kanten", action="store_true",
                    help="STEP-Viewer: in den Netzen der Rohre zusätzlich jede Kante mit Datensatz und Linienzug "
                         "(Ebene „Alle Kanten“, step_kantenkatalog); die Messwerte sind dieselben")
    ap.add_argument("--netze-linien", action="store_true",
                    help="Schnellimport: in den Netzen nur die Linienzüge der Konturen (keine Dreiecke, kein "
                         "Flächenkatalog); die Messwerte sind dieselben")
    ap.add_argument("--prozesse", type=int, default=0, help="Messprozesse (0 = automatisch)")
    ap.add_argument("--zeitlimit", type=float, default=0, help="Sekunden je Körper (0 = ohne)")
    ap.add_argument("--cache", help="Ordner des Zwischenspeichers")
    ap.add_argument("--cache-mb", type=float, default=500, help="Größe des Zwischenspeichers höchstens [MB]")
    ap.add_argument("--stege", help="größeres Profil 'Form|A|B|Wand': Winkel/U daraus mit Stegen 2 mm an den Enden "
                    "als virtuelles Bauteil messen (step_schenkel)")
    ap.add_argument("--virtuell", help="Ordner: virtuelles Bauteil (Teil mit Stegen bzw. Ringen, so wird gelasert) je "
                    "Körper als STEP k<Nr>.step")
    ap.add_argument("--lesecache", action="store_true",
                    help="mit --cache: gelesene und geheilte Körper merken (step_lesecache, großes Wiedereinlesen schnell)")
    ap.add_argument("--kennung", default="", help="Programmversion (Teil des Schlüssels im Zwischenspeicher)")
    ap.add_argument("--zwischenstand", type=float, default=0,
                    help="Sekunden: messen nur noch Körper, die schon so lange laufen, Zwischenstand ohne sie nach "
                         "<ausgabe>.zwischen (und <json>.zwischen) schreiben und 'ZWISCHENSTAND' ausgeben (N4)")
    ap.add_argument("--aufteilen-an", help="mit --aufteilen: Punkte auf den von Hand gewählten Außenwänden "
                    "'x,y,z;x,y,z' (Koordinaten der Baugruppe); Rohr = Körper innerhalb dieser Wände")
    ap.add_argument("--aufteilen", type=int, help="Körper Nr. der (einen) Datei an Muttern/Kugeln trennen und die Teile "
                    "messen (step_aufteilen); Namen der Teile in <ausgabe>.teile.json")
    ap.add_argument("--koerper", type=int, help="nur diesen Körper (Nr.) der (einen) Datei messen, ohne Auswertungen "
                    "über die Baugruppe (Nachmessung aus dem Prüfdialog, A-2026-007 P1c)")
    ap.add_argument("pfade", nargs="*", help="STEP-Dateien oder Ordner")
    a = ap.parse_args(argv)
    pfade = list(a.pfade)
    if a.liste:
        pfade += [z.strip() for z in Path(a.liste).read_text(encoding="utf-8-sig").splitlines() if z.strip()]
    if not pfade:
        ap.error("keine STEP-Dateien angegeben")
    dateien = step_dateien(pfade)
    if a.aufteilen:
        punkte = [tuple(float(x) for x in t.split(",")) for t in (a.aufteilen_an or "").split(";") if t.strip()]
        dateien = _aufteilen(dateien, a.aufteilen, Path(a.ausgabe), punkte)
        if not dateien:         # nichts zu trennen: leere Liste in <ausgabe>.teile.json
            return 0
    if a.netze:
        Path(a.netze).mkdir(parents=True, exist_ok=True)
    einst = {k: v for k, v in (("flach_laenge", a.flach_laenge), ("gekantet_anteil", a.gekantet_anteil),
                               ("naht_spalt", a.naht_spalt), ("null_aufmass", a.null_aufmass),
                               ("stege", a.stege), ("virtuell", a.virtuell),
                               ("normteile_voll", a.normteile_voll or None),
                               ("netz_fein", a.netze_fein or None),
                               ("netz_kanten", a.netze_kanten or None),
                               ("abwicklungskern", a.abwicklungskern),
                               ("abwicklungskern_stichprobe", a.abwicklungskern_stichprobe),
                               ("ende_a", a.enden),
                               ("netz_linien", a.netze_linien or None)) if v is not None}
    if a.koerper:       # Nachmessung eines Körpers: ohne Zwischenspeicher und Aufsicht (ein Körper, im Vordergrund)
        zs, erg = koerper_nachmessen(dateien[0], a.koerper, a.netze, a.flachstahl_bis, einst)
        with open(a.ausgabe, "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(SPALTEN) + "\n" + "".join("\t".join(z) + "\n" for z in zs))
        if a.json:
            Path(a.json).write_text(json.dumps(step_ergebnis.gesamt([erg]), ensure_ascii=False, indent=1),
                                    encoding="utf-8")
        return 1 if any(z[-1] for z in zs) else 0
    ergebnis = [None] * len(dateien)
    with open(a.ausgabe, "w", encoding="utf-8", newline="\n") as f:      # Teilergebnis wächst je Datei
        f.write("\t".join(SPALTEN) + "\n")
    schluessel = {}
    if a.cache:
        Path(a.cache).mkdir(parents=True, exist_ok=True)
        if a.lesecache:     # Lese-Zwischenspeicher (CAD-Kern 3.0): gilt über die Umgebung auch in den Messprozessen
            os.environ[step_lesecache.UMGEBUNG] = str(Path(a.cache).resolve())
        wirksam = dict(einst, flachstahl_bis=a.flachstahl_bis, netze=bool(a.netze))
        for i, d in enumerate(dateien, start=1):
            try:
                schluessel[i] = cache_schluessel(d, a.kennung, wirksam)
            except OSError:
                continue
            erg = cache_lesen(a.cache, schluessel[i], a.netze, i)
            if erg is None and a.netze_linien and a.netze:
                # Schnellimport: eine Messung des Vollimports derselben Datei gilt auch (gleiche Messwerte, ihr Netz
                # hat zusätzlich die Dreiecke; das Programm übernimmt sie im Schnellimport nicht)
                try:
                    voll = cache_schluessel(d, a.kennung, dict({k: v for k, v in wirksam.items()
                                                                 if k != "netz_linien"}))
                    erg = cache_lesen(a.cache, voll, a.netze, i)
                except OSError:
                    erg = None
            if erg is not None:
                ergebnis[i - 1] = erg
                _teil_schreiben(a.ausgabe, erg[0])
    offen = [i for i in range(1, len(dateien) + 1) if ergebnis[i - 1] is None]
    n_fertig = len(dateien) - len(offen)
    zaehler = [n_fertig]
    if n_fertig:
        print(f"[{n_fertig}/{len(dateien)}] aus dem Zwischenspeicher", flush=True)

    def fertig(i, erg):
        ergebnis[i - 1] = erg
        _teil_schreiben(a.ausgabe, erg[0])
        if i in schluessel:
            cache_schreiben(a.cache, schluessel[i], erg, a.netze, i, a.cache_mb)
    prozesse = a.prozesse if a.prozesse > 0 else max(1, (os.cpu_count() or 1) - 1)
    def zwischenstand(erg):
        alle = [e if e is not None else erg.get(i) for i, e in enumerate(ergebnis, start=1)]
        if any(e is None for e in alle):
            return
        with open(str(a.ausgabe) + ".zwischen", "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(SPALTEN) + "\n")
            for zs, _ in alle:
                f.write("".join("\t".join(z) + "\n" for z in zs))
        if a.json:
            Path(str(a.json) + ".zwischen").write_text(json.dumps(step_ergebnis.gesamt([e[1] for e in alle]),
                                                                  ensure_ascii=False, indent=1), encoding="utf-8")
        print("ZWISCHENSTAND", flush=True)
    if (a.zeitlimit > 0 or a.zwischenstand > 0) and offen:
        _beaufsichtigt({i: (str(dateien[i - 1]), a.netze, a.flachstahl_bis, einst) for i in offen},
                       prozesse, a.zeitlimit, fertig, n_fertig, len(dateien), zwischen=a.zwischenstand,
                       zwischenstand=zwischenstand)
    else:
        n_proz = min(PROZESSE_MAX if a.prozesse <= 0 else a.prozesse, (os.cpu_count() or 1) - 1, len(offen) // 3)
        if n_proz >= 2:       # viele Dateien: auf mehrere Prozesse verteilen, Reihenfolge der Ausgabe bleibt
            from concurrent.futures import ProcessPoolExecutor, as_completed
            with ProcessPoolExecutor(n_proz) as pool:
                auftraege_ = {pool.submit(messen, dateien[i - 1], a.netze, i, a.flachstahl_bis, einst): i
                              for i in offen}
                for fertig_ in as_completed(auftraege_):
                    i = auftraege_[fertig_]
                    fertig(i, fertig_.result())
                    zaehler[0] += 1
                    print(f"[{zaehler[0]}/{len(dateien)}] {dateien[i - 1].name}", flush=True)
        else:
            for i in offen:
                zaehler[0] += 1
                print(f"[{zaehler[0]}/{len(dateien)}] {dateien[i - 1].name}", flush=True)
                fertig(i, messen(dateien[i - 1], a.netze, i, a.flachstahl_bis, einst))
    fehler = False
    if a.cache:
        cache_begrenzen(a.cache, a.cache_mb)       # auch die gemerkten Lesungen (step_lesecache)
    if a.json:
        Path(a.json).write_text(json.dumps(step_ergebnis.gesamt([e[1] for e in ergebnis]), ensure_ascii=False,
                                           indent=1), encoding="utf-8")
    with open(a.ausgabe, "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(SPALTEN) + "\n")
        for zs, _ in ergebnis:
            for z in zs:
                fehler = fehler or bool(z[-1])
                f.write("\t".join(z) + "\n")
    return 1 if fehler else 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()     # STEP-Import.exe: Unterprozesse der Messung
    sys.exit(main())
