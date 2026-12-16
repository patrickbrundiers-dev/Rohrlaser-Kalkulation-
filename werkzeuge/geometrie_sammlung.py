"""Geometrie-Katalog mit echten Dateien, Paket G6 (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“,
Patrick 15.12.2026).

Die Prüfteile des Katalogs sind künstlich (tests/step*). G6 misst zusätzlich eine lokale Sammlung echter STEP-Dateien
(Kunden-STEPs, NIE im Repository) genauso wie das Programm und ordnet jedes gemessene Rohr den Katalogeinträgen zu,
deren Treffer es erfüllt. So zeigt sich, welche Geometriearten in echten Dateien wirklich vorkommen (Plan E3:
Vieleck, Konus, Mehrkammer nur dann bauen), wie oft, und wo ein echtes Teil auffällt:

- 3D-Linie: angezeigte Konturlinie weicht mehr als grenzen.linie_mm von der Kante ab (seit G1 die genaue Linie)
- Bilanz: Schnittkanten der STEP und Konturen passen nicht zusammen, oder eine Schnittkante hat keine Kontur
- Ed (mit --editor): Rohr-Editor weicht nach der Übernahme mehr als step_gegenprobe.GRENZE von der STEP ab
- nicht lesbar: die Datei ließ sich nicht messen

Rohre, die keinem Eintrag mit eigenem Merkmal zufallen, werden nach Profil und Endformen gruppiert: das sind die
Kandidaten für neue Katalogeinträge. Teile, die nicht als Rohr/Profil erkannt wurden, stehen getrennt (z. B. Rohr als
Drehteil, Fund 14.12.).

Aufruf über werkzeuge/pruefsammlung.py katalog ORDNER [--editor]; Bericht und JSON bleiben in ORDNER/_ergebnisse.
Es geht nichts nach außen.
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

HIER = Path(__file__).resolve().parent
if str(HIER) not in sys.path:
    sys.path.insert(0, str(HIER))

import geometrie_katalog as gk  # noqa: E402

# Einträge, deren Treffer nur das Profil oder den Typ nennt, kennzeichnen außerhalb der Profilgruppe keine eigene
# Geometrie (z. B. B09 aufgebohrte Enden über "Rundrohr", G02 über "Profil"); sie zählen in echten Dateien nicht.
NUR_ALLGEMEIN = {"profil", "typ"}


def zaehlbar(eintrag):
    """Lässt sich der Eintrag an einem echten Teil allein aus der Messung erkennen?"""
    regel = eintrag.get("treffer")
    if not regel:
        return False
    if eintrag.get("gruppe") == "Profilarten":
        return True
    return bool(set(regel) - NUR_ALLGEMEIN)


def zeilen_des_katalogs(katalog):
    """[(Kennungen, Namen, Treffer)] – Einträge mit gleichem Treffer werden eine Zeile (z. B. alle „Ende komplex“)."""
    gruppen = {}
    for e in katalog["eintraege"]:
        if not zaehlbar(e):
            continue
        schluessel = repr(sorted(e["treffer"].items()))
        ids, namen, regel = gruppen.setdefault(schluessel, ([], [], e["treffer"]))
        ids.append(e["id"])
        namen.append(e["name"])
    return list(gruppen.values())


def auffaellig(t, grenzen, ed=None, ed_grenze=0.1):
    """Liste der Auffälligkeiten eines gemessenen Rohrs (teil_auszug)."""
    out = []
    linie = gk._linie_anzeige(t.get("kk") or {})
    if isinstance(linie, (int, float)) and linie > grenzen["linie_mm"]:
        out.append(f"3D-Linie {linie:.3f} mm")
    b = t.get("bilanz")
    if (b and not b.get("ok")) or (t.get("kk") or {}).get("schnitt_ohne_kontur") not in (0, None):
        out.append("Bilanz")
    if isinstance(ed, (int, float)) and ed > ed_grenze:
        out.append(f"Ed {ed:.2f} mm")
    return out


def signatur(t):
    """Kurzform eines Rohrs für die Gruppierung der nicht zugeordneten Teile."""
    enden = sorted(k.get("form") or "?" for k in t.get("konturen") or () if k.get("art") in gk.ENDEN)
    arten = sorted({k.get("art") for k in t.get("konturen") or () if k.get("art") not in gk.ENDEN})
    s = f"{t.get('profil') or '?'} · Enden {'/'.join(enden) or '–'}"
    return s + (f" · {', '.join(arten)}" if arten else "")


def nur_gerade(t):
    """Rohr mit zwei geraden Enden und sonst keiner Kontur."""
    ks = t.get("konturen") or ()
    return all(k.get("art") in gk.ENDEN and k.get("form") == "gerade" for k in ks)


def auswerten(katalog, messungen, editor=None, ed_grenze=0.1):
    """messungen {Datei: messen_eins-Ergebnis}, editor {Datei: [dict(artikel, profil, ed)]} oder None.
    Ergebnis-Dict mit zeilen (je Katalogzeile), ohne_eintrag, kein_rohr, unlesbar, auffaellig, anzahl."""
    grenzen = katalog["grenzen"]
    zeilen = [{"ids": ids, "namen": namen, "teile": 0, "dateien": set(), "auffaellig": 0, "beispiele": []}
              for ids, namen, _ in zeilen_des_katalogs(katalog)]
    regeln = [r for _, _, r in zeilen_des_katalogs(katalog)]
    profilzeilen = {i for i, (ids, _, _) in enumerate(zeilen_des_katalogs(katalog)) if ids[0].startswith("A")}
    ohne = defaultdict(list)
    kein_rohr = Counter()
    kein_rohr_dateien = defaultdict(list)
    unlesbar = []
    liste = []
    rohre = gerade = 0
    for datei in sorted(messungen):
        m = messungen[datei]
        if m.get("fehler"):
            unlesbar.append((datei, m["fehler"]))
            continue
        ed_z = [z for z in (editor or {}).get(datei) or () if isinstance(z.get("ed"), (int, float))]
        n_profile = sum(1 for t in m.get("teile") or () if t.get("typ") == "Profil")
        for t in m.get("teile") or ():
            # Ed je Teil (Codex-Befund): über die Körpernummer; nur bei einem einzigen Profil in der Datei das Maximum
            eigen = [z["ed"] for z in ed_z if z.get("koerper") not in (None, "") and t.get("koerper") is not None
                     and str(z["koerper"]) == str(t["koerper"])]
            ed = max(eigen) if eigen else (max((z["ed"] for z in ed_z), default=None) if n_profile == 1 else None)
            if t.get("typ") != "Profil":
                kein_rohr[t.get("typ") or "?"] += 1
                kein_rohr_dateien[t.get("typ") or "?"].append(datei)
                continue
            rohre += 1
            auff = auffaellig(t, grenzen, ed, ed_grenze)
            if auff:
                liste.append((datei, t.get("profil") or "?", "; ".join(auff)))
            eigene = False
            for i, regel in enumerate(regeln):
                if not gk.treffer(t, regel):
                    continue
                z = zeilen[i]
                z["teile"] += 1
                z["dateien"].add(datei)
                if auff:
                    z["auffaellig"] += 1
                    if len(z["beispiele"]) < 3 and datei not in z["beispiele"]:
                        z["beispiele"].append(datei)
                eigene = eigene or i not in profilzeilen
            if not eigene and nur_gerade(t):
                gerade += 1                   # gerades Rohr ohne Kontur: Grundfall, kein Kandidat
            elif not eigene:
                ohne[signatur(t)].append(datei)
    for z in zeilen:
        z["dateien"] = len(z["dateien"])
    return {"anzahl": {"dateien": len(messungen), "rohre": rohre, "kein_rohr": sum(kein_rohr.values()),
                       "unlesbar": len(unlesbar), "gerade_ohne_kontur": gerade},
            "zeilen": zeilen, "ohne_eintrag": dict(ohne), "kein_rohr": dict(kein_rohr),
            "kein_rohr_dateien": dict(kein_rohr_dateien), "unlesbar": unlesbar, "auffaellig": liste}


def markdown(ordnername, erg, editor=False, dauer=0.0):
    a = erg["anzahl"]
    z = [f"# Geometrie-Katalog mit echten Dateien – {ordnername}", "",
         f"{a['dateien']} Dateien, {a['rohre']} Rohre/Profile, {a['kein_rohr']} andere Teile, {a['unlesbar']} nicht "
         f"lesbar; Dauer {dauer:.0f} s." + ("" if editor else " Ohne Editor-Gegenprobe (--editor)."), "",
         f"Davon {a['gerade_ohne_kontur']} Rohre nur gerade abgelängt, ohne Kontur (Grundfall).", "",
         "## Vorkommen je Katalogeintrag", "",
         "| Eintrag | Geometrieart | Rohre | Dateien | auffällig | Beispiele |", "|---|---|---|---|---|---|"]
    for r in erg["zeilen"]:
        z.append(f"| {'/'.join(r['ids'])} | {gk._md_zelle(' / '.join(r['namen']))} | {r['teile']} | {r['dateien']} | "
                 f"{r['auffaellig']} | {gk._md_zelle(', '.join(Path(b).name for b in r['beispiele']))} |")
    z += ["", "## Rohre ohne eigenen Eintrag (Kandidaten für den Katalog)", "",
          "| Profil, Enden und Konturen | Rohre | Beispiel |", "|---|---|---|"]
    for sig, ds in sorted(erg["ohne_eintrag"].items(), key=lambda x: -len(x[1])):
        z.append(f"| {gk._md_zelle(sig)} | {len(ds)} | {gk._md_zelle(Path(ds[0]).name)} |")
    z += ["", "## Andere Teile (kein Rohr/Profil erkannt)", ""]
    for typ, n in sorted(erg["kein_rohr"].items(), key=lambda x: -x[1]):
        bsp = ", ".join(sorted({Path(d).name for d in erg["kein_rohr_dateien"][typ]})[:5])
        z.append(f"- {typ}: {n} (z. B. {bsp})")
    z += ["", "## Auffällige Rohre", ""]
    z += [f"- {Path(d).name} ({p}): {a_}" for d, p, a_ in erg["auffaellig"]] or ["- keine"]
    if erg["unlesbar"]:
        z += ["", "## Nicht lesbar", ""] + [f"- {Path(d).name}: {f}" for d, f in erg["unlesbar"]]
    return "\n".join(z) + "\n"
