# Algorithmus 2.0 – Paket 3a/3b: Schneidweg genau (11.12.2026)

Grundlage: `docs/system-audit/ALGORITHMUS_AUDIT_2026.md` Befunde AA-01 und AA-02, freigegeben von Patrick am 11.12.2026
(„Freigeben wie empfohlen“, E-5: beheben mit Vorher/Nachher-Liste).

| Datei | Inhalt |
|---|---|
| `step_benchmark_vergleich.md` | 184 Prüf-STEPs vor/nach (`werkzeuge/step_benchmark.py --wie-programm`): 179 gleich, 5 anders = genau die vom Audit vorhergesagten Ellipsen-Fälle |
| `endkontur_vergleich.md` | Schneidweg-Rechner: alle 12 Endkonturarten und ebene 3D-Enden je Profil vor/nach (AA-02) |
| `endkontur_liste.py` | erzeugt die Liste (einmal auf altem, einmal auf neuem Stand; `--vergleich`) |
| `rechen_benchmark_vergleich.md` | Kalkulation/Optimierung/Staffeln (synthetische Angebote ohne Endkonturen): alles gleich |

Prüfung gegen geschlossene Formeln: `tests/test_schnittweg_genau.py` (Ellipse ≤ 1e-6 mm, V-Kerbe ≤ 0,005 mm,
ebener Schnitt am Kastenrohr ≤ 0,01 mm). Bekannte Restgröße: U-Kerbe 0,016 mm unter der Formel (Stützstellen am
senkrechten Flankenübergang).

Nicht geändert (bewusst): Stützstellenzahl der Linienzüge (`_punkte_kanten`, `linien_parameter`) richtet sich weiter
nach der bisherigen Länge, damit Hüllmaß und 3D-Linien bitgleich bleiben. Beobachtet dabei (neuer Befund AA-16, für
Paket 3c): `_ende_huellmass` hängt bei Rundrohr-Gehrungen von der Punktverteilung ab (E04 RR 42,4 Gehrung 45°: 58,92
statt 59,96 mm, mit anderer Stützstellenzahl 55,95 mm), weil das kleinste Rechteck eines Kreises keine eindeutige Lage hat.
