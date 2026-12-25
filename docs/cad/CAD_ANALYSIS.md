# CAD-Analyse (M0)

Stand `main` 0.9.825. Grundlage: Code in `programm/step_messung/` und den CAD-Modulen in `programm/rohrlaser/`,
Berichte `CAD_IMPORTKERN_2411`, `CAD_KERN_3_2411`, `STEP_ENGINE_2_2411`, `IMPORTENGINE_2_2611`,
`ALGORITHMUS_AUDIT_2026`, `GEOMETRIE_KATALOG_1512`.

## 1. CAD-Engine

- **OpenCascade 8.0.1** über `cadquery-ocp` (Python-Bindung des C++-Kerns). Patrick hat am 24.11.2026 entschieden:
  „Open Cascade bleiben“, kein Wechsel zu Parasolid/HOOPS.
- Die rechenintensiven Teile laufen bereits **in C++** (OCCT) bzw. als Cython-Maschinencode (`step_geometrie`,
  `step_abwicklung` mit voller Optimierung). Booleans parallel (`SetRunParallel`).
- 29 Module nutzen OCP direkt, fast alle in `step_messung`; die Kalkulation lädt OCP nicht.

## 2. Prozessmodell

```
Desktop (Qt)                     STEP-Import.exe (je Datei ein Prozess)
  angebot_fenster._messen ──QProcess──▶ step_start → step_messen → step_geometrie …
      ▲  Fortschrittszeilen (stdout)          │
      └──── Ergebnisdatei JSON ◀──────────────┘   (+ Lese-Cache BinTools, Ergebnis-Cache SHA-256)
  Vorschau-Prozess neben der Messung (Sofort-3D), Netze für die 3D-Ansicht
```

Vorteile, die die Zielarchitektur behalten muss: Absturz in OCCT reißt die Oberfläche nicht mit; Speicher wird mit
Prozessende frei; parallele Messung mehrerer Dateien. Vorhanden: Zeitlimit je Körper (`--zeitlimit`, Einstellung `step_zeitlimit`, Vorgabe 600 s), Netzschutz im Messprozess
(`step_netz`, SYS-007 behoben), versioniertes Ergebnisformat (`step_ergebnis.SCHEMA_VERSION`). Schwächen: kein Zeitlimit
für die ganze Datei, keine Speichergrenze je Prozess, Prozessstart ≈ 1,2 s von 1,8 s Median je Datei.

## 3. Formate

| Format | Lesen | Schreiben | Modul |
|---|---|---|---|
| STEP AP203/AP214/AP242 (.step/.stp) | ja (STEPCAFControl, Namen/Farben) | ja | `step_geometrie`, `step_schreiben`, `step_export` |
| IGES (.igs/.iges) | ja | nein | `step_geometrie.lies_iges_info` |
| DXF | ja (Rohr-/Blechzeichnung, Ansichten) | ja | `dxf*`, `abwicklung` |
| TRUMPF LST | ja (Schneidweg, Lernen) | nein | `step_lst`, `lst_*` |
| TubeX (.tubx) | ja | nein | `step_tubx` |
| BLM ArTube (.artube/.bpf) | ja | nein | `step_blm`, `bpf_xml` |
| STL | nein | ja | `stl_export` |
| Outlook .msg mit Anhängen | ja (Anhänge werden zu Akten) | – | `mail` |

Inhalte werden am Inhalt erkannt, nicht nur an der Endung (IGES mit .stp wird mit dem IGES-Leser gelesen).

## 4. Erkennung (Überblick, Details `GEOMETRY_ENGINE.md`)

Profilarten (Rund, Quadrat, Rechteck, Oval, Flach, Winkel, U, T, Halfenschiene, Freiform, offene/aufgeschnittene Rohre,
Biegerohre, Kerbbiegen, Knickrahmen), Enden (gerade, Gehrung, Sattel, Endkonturen V/U/Stufe/Freiform), Konturen
(Bohrung, Langloch, Rechteck, Freiform, Gravur), Bohrbild (Gewinde, Senkung, Flowdrill, Einnietmutter), Bleche/Kantteile,
Dreh-/Frästeile (als Zukauf), Normteile, Baugruppen mit Nähten und Erreichbarkeit.

## 5. Qualität und Grenzen (belegt)

- 184/202 Prüf-STEPs, Drehprobe lageunabhängig, 100 % Kantenabdeckung (`step_kantenkatalog`), Status „Schneidweg
  geprüft“ nur mit Bilanz 0,01 mm.
- Bekannte Grenzen: Polygonrohre nur „Sonderprofil“, konische Rohre, U-Profil mit verschiedenen Wanddicken (L14),
  Heilungsgrenze an Kunden-STEPs ungemessen (E-2), Kunden-STEPs fehlen im Prüfsatz.
- Speicher: große Freiform-Baugruppen sind der größte Hebel (Einlesen in OCCT); Dauerlauf ohne Leck nachgewiesen
  (500 Runden flach 140 MB).

## 6. Grundregeln (unverändert)

Konturen immer 100 % wie die STEP (E-09); Originaldatei wird nie verändert (Messung liest nur, Heilung nur im Speicher);
Rohre mit Gravuren nie als Frästeil; Halfenschiene nie als Rechteckrohr; mehrere Teile nie automatisch Satz; sicher
erkannte Normteile nicht messen.
