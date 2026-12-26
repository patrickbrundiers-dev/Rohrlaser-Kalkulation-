# Toleranzregister

Automatisch erzeugt aus dem Quelltext (`python werkzeuge/toleranzregister.py --schreiben`), nicht von Hand
bearbeiten. Erfasst sind Konstanten auf Modulebene, deren Name eine Toleranz bezeichnet (TOL, TOLERANZ, FUZZY,
EPS). Einheit und Bedeutung stehen im Kommentar der Quellzeile. Eine Toleranz zu ändern ist eine fachliche
Änderung: nur mit Begründung im PR und, wenn sich Ergebnisse ändern, mit Vorher/Nachher und Patricks Freigabe
(`docs/calculation/VALIDATION_STRATEGY.md`).

171 Toleranzen in 92 Modulen, davon 29 ohne Kommentar.

| Modul | Name | Wert | Kommentar im Code |
|---|---|---:|---|
| `rohrlaser/aehnliche_teile.py` | `MASS_TOL` | 0.25 | Außenmaß bis 25 % anders: Profil-Anteil fällt linear auf 0 |
| `rohrlaser/angebot_mehr.py` | `EPS` | 1e-09 |  |
| `rohrlaser/auftrag_qs.py` | `EPS` | 1e-09 |  |
| `rohrlaser/ausschnitt.py` | `EPS` | 1e-06 |  |
| `rohrlaser/baugruppe_dialog.py` | `NAHT_TOLERANZ` | 1.0 | mm: gezeichneter Nahtpunkt gilt als am Teil, wenn er so nah an dessen Oberfläche liegt |
| `rohrlaser/bearbeitung.py` | `TOL` | 0.005 | s: kleinere Abweichungen sind Rundung und erscheinen nicht als Abgleich |
| `rohrlaser/bestellung.py` | `TOL_PREIS` | 0.005 | 0,5 % Abweichung im Preis je Stück gilt als gleich (Rundung) |
| `rohrlaser/bohrbild.py` | `NENN_TOL` | 0.15 | mm: Ø der Darstellung so nah am Nenn-Ø des Gewindes |
| `rohrlaser/bohrbild.py` | `TOL_D1` | 0.02 |  |
| `rohrlaser/bohrbild.py` | `TOL_DOPPEL` | 0.03 | mm: so nah an einem Durchgangsloch gilt ein Kernloch als doppeldeutig (F1a) |
| `rohrlaser/bohrbild.py` | `TOL_KERNLOCH` | 0.05 | mm: Bohrung gilt als Kernloch eines Gewindes (Einstellung step_tol_kernloch) |
| `rohrlaser/bpf_xml.py` | `KREIS_TOL` | 0.005 | Schneidweg bzw. Netzpunkte gelten als Kreis bis zu dieser Abweichung [mm] |
| `rohrlaser/dokumente_sicherung.py` | `ZEIT_TOLERANZ_NS` | 2000000000 | Netzlaufwerke und FAT speichern Zeiten auf 2 s genau |
| `rohrlaser/dxf.py` | `BOGEN_TOLERANZ` | 0.01 | mm: jeder Punkt des Linienzugs liegt so genau auf dem Ersatzbogen |
| `rohrlaser/dxf_ansichten.py` | `ISO_TOL` | 4.0 | so genau [°] |
| `rohrlaser/dxf_ansichten.py` | `MASS_TOL` | 0.02 | Seiten gelten als gleich lang bei 2 % Abweichung (mindestens 0,2 mm) |
| `rohrlaser/dxf_import.py` | `FORM_TOL` | 0.01 | mm: so genau muss eine Kontur Kreis, Langloch oder Rechteck sein |
| `rohrlaser/dxf_import.py` | `TOL` | 0.05 | mm: Lücke, die beim Verketten noch als geschlossen gilt |
| `rohrlaser/dxf_rohr.py` | `EBEN_TOL` | 0.02 | Endkante gerade, wenn alle Proben so nah an der Geraden liegen (Anteil der Höhe) |
| `rohrlaser/dynamik.py` | `EPS` | 1e-09 |  |
| `rohrlaser/empfindlichkeit.py` | `LINEAR_TOLERANZ` | 0.02 | \|Δ+ + Δ−\| bis 2 % von max(\|Δ+\|, \|Δ−\|) gilt als linear |
| `rohrlaser/ende_kern.py` | `FREI_TOL` | 0.005 | In Freiform-Ende umwandeln: so genau bleibt der Verlauf [mm] |
| `rohrlaser/endkontur.py` | `EPS` | 1e-09 |  |
| `rohrlaser/endkontur.py` | `ERKENNUNG_TOL` | 0.1 | mm: so genau muss die erkannte Kontur den gemessenen Umriss überall treffen (wie Gehrung) |
| `rohrlaser/fertigbarkeit.py` | `NM_LOCH_TOL` | 0.3 |  |
| `rohrlaser/form_erkennung.py` | `ERKENNUNG_TOL` | 0.1 | mm |
| `rohrlaser/form_erkennung.py` | `FREI_LAGE_TOL` | 0.3 | mm: Lage des Freimachungs-Mittelpunkts zur Ecke (mittig) bzw. um r längs einer Seite |
| `rohrlaser/form_erkennung.py` | `ZERLEGEN_TOL` | 0.03 | mm: Geraden/Bögen beim Zerlegen enger als die Erkennung (sonst frisst ein Bogen das |
| `rohrlaser/fracht.py` | `EPS` | 1e-09 |  |
| `rohrlaser/freigabe.py` | `TOLERANZ` | 0.005 | 0,5 % |
| `rohrlaser/kalk_mehr.py` | `EPS` | 1e-09 |  |
| `rohrlaser/ki_auslesen.py` | `LAENGE_TOL` | 1.0 | mm, mindestens; sonst 0,5 % |
| `rohrlaser/ki_auslesen.py` | `MASS_TOL` | 0.15 | mm für Außenmaße und Wand |
| `rohrlaser/ki_befehle.py` | `TOL` | 0.15 | mm: Ø im Befehl gegen gemessenen Ø |
| `rohrlaser/ki_orchestrator.py` | `FAKTEN_TOLERANZ` | 0.006 |  |
| `rohrlaser/knickverbindung.py` | `TOL_PROFIL` | 0.15 | mm |
| `rohrlaser/knickverbindung.py` | `TOL_V` | 0.03 | Anteil: Schnittlänge eines V-Ausschnitts gegen die Formel |
| `rohrlaser/knickverbindung.py` | `TOL_WINKEL` | 1.5 | Grad: Achsenwinkel gegen Summe der Gehrungen |
| `rohrlaser/konstruktion.py` | `TOL_FUGE` | 0.05 | mm: Fuge offen bzw. Rohre ineinander |
| `rohrlaser/konstruktion.py` | `TOL_RECHT` | 1e-06 | Kosinus: rechtwinklig |
| `rohrlaser/konstruktion_einfach.py` | `TOL` | 0.05 |  |
| `rohrlaser/konstruktion_geometrie.py` | `TOL` | 1e-09 |  |
| `rohrlaser/konstruktion_pruefung.py` | `TOL_KOLLISION` | 0.05 | mm: so weit dürfen sich Rohre ohne Verbindung berühren |
| `rohrlaser/konstruktion_pruefung.py` | `TOL_PUNKT` | 0.01 | mm: Knoten gleich bzw. Punkt auf der Achse |
| `rohrlaser/lager.py` | `EPS` | 1e-06 |  |
| `rohrlaser/lizenz.py` | `UHR_TOLERANZ_TAGE` | 2 | Uhr darf so weit hinter dem spätesten gesehenen Datum liegen |
| `rohrlaser/lst_vergleich.py` | `LAENGE_TOL` | 0.5 | mm |
| `rohrlaser/lst_vergleich.py` | `MASS_TOL` | 0.3 | mm Profilmaße |
| `rohrlaser/lst_vergleich.py` | `WEG_TOL` | 0.02 | Schneidweg ± 2 % |
| `rohrlaser/material_import.py` | `GEWICHT_TOL` | 0.05 | Gewicht aus dem ERP weicht mehr als 5 % vom berechneten kg/m ab: Hinweis |
| `rohrlaser/material_pruefung.py` | `EPS` | 1e-09 |  |
| `rohrlaser/materialplattform.py` | `EPS` | 1e-09 |  |
| `rohrlaser/mess_kern.py` | `TOL` | 1e-06 |  |
| `rohrlaser/mess_teil.py` | `DOPPELT_TOL` | 0.02 | mm: zwei Konturen gleich, wenn Mitte und Länge so genau übereinstimmen |
| `rohrlaser/naht.py` | `ECKE_TOL` | 2.0 | Grad: so nah an einer Ecke ist die Seite nicht eindeutig |
| `rohrlaser/nesting.py` | `EPS` | 1e-06 |  |
| `rohrlaser/nesting_abwicklung.py` | `NETZ_TOLERANZ` | 1.0 | mm: so weit darf die Länge des STEP-Netzes von der Teillänge abweichen (+0,5 %) |
| `rohrlaser/nesting_machbarkeit.py` | `EPS` | 1e-06 |  |
| `rohrlaser/neu_einlesen.py` | `LAGE_TOL` | 0.5 | mm: gleiche Lage längs und quer |
| `rohrlaser/neu_einlesen.py` | `MASS_TOL` | 0.05 | mm: gleiche Maße |
| `rohrlaser/normprofile.py` | `TOL_A` | 0.03 | Anteil |
| `rohrlaser/normprofile.py` | `TOL_HALFEN` | 1.0 | mm je Maß (Breite, Höhe, Schlitz) |
| `rohrlaser/normprofile.py` | `TOL_HB` | 0.5 | mm |
| `rohrlaser/normprofile.py` | `TOL_T` | 0.3 | mm |
| `rohrlaser/normprofile.py` | `TOL_T_GENEIGT` | 0.6 | mm (IPN, UPN, T: Flanschdicke an der Messstelle weicht vom Normwert etwas ab) |
| `rohrlaser/optimierung.py` | `EPS` | 1e-06 |  |
| `rohrlaser/optimierungsvorschlaege.py` | `EPS` | 0.005 |  |
| `rohrlaser/packkern.py` | `EPS` | 1e-06 |  |
| `rohrlaser/packmittel_tausch.py` | `EPS` | 1e-09 |  |
| `rohrlaser/packplan.py` | `EPS` | 1e-06 |  |
| `rohrlaser/paletten.py` | `EPS` | 1e-09 |  |
| `rohrlaser/pdf_vektor.py` | `BOGEN_TOL` | 0.02 | Bézier als Kreisbogen, wenn Abweichung höchstens so viel × Radius |
| `rohrlaser/produktion_genauigkeit.py` | `WAND_TOL` | 0.5 | mm |
| `rohrlaser/rechnen.py` | `KONTUR_TOL` | 0.5 | mm, STEP-Teilwerte sind je auf 0,1 mm gerundet |
| `rohrlaser/rohrzug.py` | `TOL_EBENE` | 0.05 | mm: Abstand von der Ebene des Zugs (Quadrat- und Rechteckrohr) |
| `rohrlaser/rohrzug.py` | `TOL_GERADE` | 0.05 | Grad: kein Knick, die Punkte liegen auf einer Geraden (Punkt fällt weg) |
| `rohrlaser/rohrzug.py` | `TOL_PUNKT` | 0.01 | mm: gleiche Punkte (doppelt eingegeben, geschlossener Zug) |
| `rohrlaser/rp_profile.py` | `TOL_ANTEIL` | 0.015 | Fläche und Konturlänge beim Erkennen |
| `rohrlaser/rp_profile.py` | `TOL_MASS` | 0.3 | mm, Breite/Höhe beim Erkennen (Fingerabdruck) |
| `rohrlaser/schnittflaeche.py` | `TOL` | 0.05 | Grad: so viel über der Grenze zählt noch nicht als begrenzt |
| `rohrlaser/stangenende.py` | `EPS` | 1e-06 |  |
| `rohrlaser/stangenende.py` | `GANZ_TOL` | 1.0 | [mm] Teil darf so viel von der Lieferlänge abweichen und gilt als ganze Stange |
| `rohrlaser/step.py` | `AUSFLUG_TOL` | 0.2 | mm hinter der äußersten Kante: ab da läuft der Schnitt ins Teil (Ausflug) |
| `rohrlaser/step.py` | `FASE_FLAECHE_TOL` | 0.0005 | Querschnitt mit Fasen: Fläche so genau (relativ), mit Radien mindestens 3 × ungenauer |
| `rohrlaser/step.py` | `GEGEN_TOL` | 0.1 | mm: so genau muss das Gegenrohr den gemessenen Umriss treffen (wie GEHRUNG_2D_TOL) |
| `rohrlaser/step.py` | `GEHRUNG_2D_TOL` | 0.1 | mm: so genau muss ein komplexes Ende einer Gehrung folgen (Messung ±0,08), damit es als Gehrung gilt |
| `rohrlaser/step.py` | `GRUNDFORM_TOL` | 0.05 | mm: so weit darf der gemessene Umriss von Langloch/Rechteck/Bohrung abweichen |
| `rohrlaser/step.py` | `SATTEL_TOL` | 0.03 | mm: Sattel aus dem Umriss allein (sattel_aus_umriss, Punkte auf 0,01 mm gerundet) |
| `rohrlaser/step.py` | `TOL_GLEICH` | 0.2 | mm: Körper einer Baugruppe gelten als gleiches Teil, wenn alle Maße so nah beieinander liegen |
| `rohrlaser/step.py` | `TOL_MASS` | 0.15 | mm: Profil aus den Stammdaten passt zur Messung (Einstellung step_tol_profil) |
| `rohrlaser/step_export.py` | `EBEN_TOL` | 0.001 | Ende gilt als eben bis zu dieser Abweichung [mm] |
| `rohrlaser/step_gegenprobe.py` | `SCHRANKE_TOL` | 1e-06 | mm: Rundungsreserve der unteren Schranke in _Raster.abstand (sicher größer als Rundung) |
| `rohrlaser/step_plausibel.py` | `TOL_INNEN` | 0.2 | mm: Innenmaß = Außenmaß − 2 × Wand |
| `rohrlaser/step_plausibel.py` | `TOL_MASS` | 0.15 | mm: Außenmaß gleich (wie step.TOL_MASS) |
| `rohrlaser/step_plausibel.py` | `TOL_NAME` | 0.5 | mm: Maß im Datei-/Bauteilnamen gilt als dasselbe wie gemessen |
| `rohrlaser/step_plausibel.py` | `TOL_WAND` | 0.06 | mm: so nah muss eine gemessene Wand an einer Norm- bzw. Stammdatenwand liegen |
| `rohrlaser/step_viewer.py` | `GEGENPROBE_TOL` | 0.02 | Linie im 3D darf so viel (relativ) von der Schnittlänge abweichen … |
| `rohrlaser/step_viewer.py` | `WARN_TOL` | 0.01 | mm: Kantentoleranz darüber = gröber als die Messgenauigkeit |
| `rohrlaser/systempruefung.py` | `RAM_TOLERANZ` | 0.9 | „8 GB“-Rechner melden etwas weniger (Grafik reserviert) |
| `rohrlaser/texte_pruefen.py` | `TOL` | 2 | Pixel Spielraum (Kantenglättung, Rundung) |
| `rohrlaser/unterarten.py` | `TOL` | 0.1 | mm: gleiche Durchmesser |
| `rohrlaser/verbindungselemente.py` | `TOLERANZ` | 0.1 | mm um den Katalogwert |
| `rohrlaser/vollmaterial.py` | `TOL_ABM` | 0.05 | mm, Ø bzw. Kante gleicher Artikel |
| `rohrlaser/vollmaterial.py` | `TOL_LAENGE` | 0.5 | mm, Länge gleicher Artikel |
| `rohrlaser/wand_dialog.py` | `TOL` | 0.05 | mm: gleiches Außenmaß |
| `rohrlaser/wiederholteile.py` | `LAENGE_TOL` | 0.5 | mm |
| `rohrlaser/wiederholteile.py` | `SCHNEIDWEG_TOL` | 0.01 | 1 % |
| `rohrlaser/zeichnung_hinweise.py` | `PASSUNG_TOL` | 0.3 | Bohrung im STEP bis 0,3 mm neben dem Nennmaß der Passung |
| `rohrlaser/zeit_zusatz.py` | `EPS` | 1e-06 |  |
| `rohrlaser/zusatz_erkennung.py` | `SECHSKANT_TOL` | 0.15 | Seitenlängen höchstens ±15 % vom Mittel, Winkel 120° ± 12° |
| `rohrlaser/zusatz_mehr.py` | `EPS` | 1e-09 |  |
| `step_messung/step_abwicklung.py` | `HAUT_TOL` | 0.005 | mm: Gegenfläche der Haut im Abstand Dicke ± so viel (die Dicke ist auf 0,001 mm gerundet) |
| `step_messung/step_abwicklung.py` | `TOL` | 0.02 | mm: Lage von Ebenen und Radien |
| `step_messung/step_abwicklungskern.py` | `FREIFORM_TOL` | 0.0001 | mm: Freiform-Fläche (B-Spline) gilt als Ebene/Zylinder, wenn sie so genau passt (N6) |
| `step_messung/step_abwicklungskern.py` | `TOL_MM` | 0.01 | mm: Maße und Schneidwege (Fertigungstoleranz weit darunter) |
| `step_messung/step_abwicklungskern.py` | `TOL_PROBE` | 0.01 | mm: Gegenprobe Maße (wie TOL_MM) |
| `step_messung/step_abwicklungskern.py` | `TOL_REL` | 1e-05 | relativ: Flächen und lange Schneidwege |
| `step_messung/step_abwicklungskern.py` | `TOL_VOLUMEN` | 1e-06 | relativ: Volumen höchstens Querschnitt × Länge (Merkmale nehmen nur weg) |
| `step_messung/step_biegerohr.py` | `TOL_KETTE` | 0.5 | mm: Endpunkte zweier Elemente gelten als verbunden |
| `step_messung/step_biegerohr.py` | `TOL_R` | 0.02 | mm: gleicher Radius |
| `step_messung/step_blm.py` | `EBEN_TOL` | 0.01 | Ende gilt als gerade bis zu dieser Abweichung [mm] |
| `step_messung/step_blm.py` | `KREIS_TOL` | 0.005 | Schneidweg bzw. Netzpunkte gelten als Kreis bis zu dieser Abweichung [mm] |
| `step_messung/step_drehfraes.py` | `ACHS_TOL` | 0.05 | mm: Achse liegt auf der Hauptachse |
| `step_messung/step_drehfraes.py` | `BODEN_TOL` | 0.05 | Boden einer Sackbohrung: Kreisscheibe mit dieser Flächentoleranz |
| `step_messung/step_drehfraes.py` | `GEWINDE_AUSSEN_TOL` | 0.5 | mm: Außengewinde, wenn die Flanken bis an den größten Radius des Körpers reichen |
| `step_messung/step_drehfraes.py` | `GEWINDE_BAND_TOL` | 0.05 | mm: Zylinder so nah am Gewindeband gehören zum Gewinde |
| `step_messung/step_drehfraes.py` | `SECHSKANT_TOL` | 0.02 | Flächen und Abstände eines Sechskants gleich auf 2 % |
| `step_messung/step_drehfraes.py` | `SICKE_WAND_TOL` | 0.15 | mm: Wand im Wulst wie im Rohr (umgeformt, nicht gedreht) |
| `step_messung/step_drehfraes.py` | `WINKEL_TOL` | 0.5 | Grad: Achsen gelten als gleich |
| `step_messung/step_geometrie.py` | `BERUEHR_TOL` | 0.001 | mm: Achsabstand zweier Bohrungen gleichen Ø ab Ø − Toleranz gilt als „berühren sich“ |
| `step_messung/step_geometrie.py` | `BILANZ_TOL` | 0.01 | mm: so weit darf die Summe der Konturkanten von der Summe aller Schnittkanten abweichen |
| `step_messung/step_geometrie.py` | `BLECH_FORM_TOL` | 0.05 | mm: so weit darf der Umriss von Kreis/Langloch/Rechteck abweichen |
| `step_messung/step_geometrie.py` | `BLECH_POLYGON_TOL` | 0.02 | mm: freie Innenkonturen von Blechen als Polygon so genau (vorher 0,05) |
| `step_messung/step_geometrie.py` | `ENDE_A_TOL` | 0.05 | mm: Fläche berührt das Ende |
| `step_messung/step_geometrie.py` | `ENDE_EBEN_TOL` | 0.05 | mm: Kantenpunkte eines ebenen Endes liegen höchstens so weit neben der Ausgleichsebene |
| `step_messung/step_geometrie.py` | `ENDE_STRAHL_TOL` | 0.02 | mm: so nah muss jeder erste Treffer an der gemessenen Endkontur liegen |
| `step_messung/step_geometrie.py` | `FUZZY` | 0.001 | mm, Toleranz der Booleschen Operationen (die Hülle liegt genau auf dem Außenmantel) |
| `step_messung/step_geometrie.py` | `GEWINDE_ACHSE_TOL` | 0.05 | mm: Achse der Gewindedarstellung so nah an der Achse der Bohrung |
| `step_messung/step_geometrie.py` | `MIN_RECHTECK_TOL` | 0.08 | Anteil: so viel größer darf das umschreibende Rechteck einer kantenparallelen Lage sein |
| `step_messung/step_geometrie.py` | `ROHR_GANZ_TOL` | 0.02 | mm: Außenmaß gilt als ganze Zahl (Rohrmaß 30, nicht 30,8) |
| `step_messung/step_geometrie.py` | `SCHARF_VOLUMEN_TOL` | 0.2 | scharfkantig gezeichnetes Kantteil: Häute tragen das Volumen auf 20 % (0003: Wanne 16 %) |
| `step_messung/step_geometrie.py` | `TOL_BLECH_VOLUMEN` | 0.03 | Volumen = Hauptfläche × Dicke auf 3 % |
| `step_messung/step_geometrie.py` | `TOL_EBENE` | 0.01 | mm: Flächen in derselben Ebene |
| `step_messung/step_geometrie.py` | `TOL_OVAL` | 0.005 | relativ: Fläche und Umfang der Außenkontur passen so genau zur Ovalform |
| `step_messung/step_geometrie.py` | `TOL_PARALLEL` | 0.001 |  |
| `step_messung/step_geometrie.py` | `TOL_WAND` | 0.05 | mm, Abstand eines Punkts zur Profilkontur |
| `step_messung/step_geometrie.py` | `TOL_WAND_GLEICH` | 0.05 | mm: Einzelmessungen der Wandstärke, die weiter auseinanderliegen, gelten als widersprüchlich |
| `step_messung/step_geometrie.py` | `UMFANG_RECHTECK_TOL` | 0.5 | mm: Zuschnitt gilt nur als Rechteck, wenn der Umfang so genau 2 (L + B) ist |
| `step_messung/step_geometrie.py` | `UMFORM_FLAECHE_TOL` | 0.25 | Querschnitt am Übergang: Wandfläche des Rohrs ± 25 % |
| `step_messung/step_geometrie.py` | `VIELECK_FLAECHE_TOL` | 0.01 | Querschnitt der Messung ↔ Formel (Innenkontur parallel um die Wand), relativ |
| `step_messung/step_gravurkoerper.py` | `TOL_AUF` | 0.05 | mm: Spielraum an den Rohrenden |
| `step_messung/step_kantenkatalog.py` | `LAENGE_TOL_ELLIPSE` | 1e-09 | Toleranz der Längenintegration für Ellipsen (AA-01, Algorithmus-Audit 11.12.2026) |
| `step_messung/step_kerbbiegen.py` | `ACHSE_TOL` | 0.05 | mm: gleiche Biegeachse |
| `step_messung/step_kerbbiegen.py` | `EPS` | 0.01 | mm: Rand des Biegestreifens etwas tiefer, damit nichts übrig bleibt |
| `step_messung/step_knickrahmen.py` | `TOL` | 0.15 | mm: gleiche Wand, gleiches Maß |
| `step_messung/step_knickrahmen.py` | `TOL_WINKEL` | 1.5 | Grad: gleiche Knickwinkel |
| `step_messung/step_normersatz.py` | `ERSATZ_TOL` | 0.01 | mm: Eckpunkte dürfen so weit außerhalb des Radius liegen |
| `step_messung/step_normrohre.py` | `TOL` | 0.3 | mm, so viel darf das Teil größer sein als das Normrohr (Zeichengenauigkeit) |
| `step_messung/step_offenes_rohr.py` | `ENDE_TOL` | 0.05 | mm, Endfläche erreicht zmin bzw. zmax |
| `step_messung/step_offenes_rohr.py` | `GERADE_TOL` | 1e-06 | mm: Stützpunkte eines Endes, die so genau auf einer Geraden liegen, fallen weg (_gerade_raus) |
| `step_messung/step_offenes_rohr.py` | `SPALT_TOL` | 0.05 | mm, Messtoleranz auf SPALT_MAX |
| `step_messung/step_offenes_rohr.py` | `TOL_HUELLE` | 0.2 | mm, Hüllrechteck an allen Lagen gleich |
| `step_messung/step_offenes_rohr.py` | `TOL_WAND` | 0.15 | mm, Wandstärke des geschlossenen Rohrs gegen die Blechdicke |
| `step_messung/step_qualitaet.py` | `REPARATUR_MAX_TOL` | 0.01 | mm: größte Toleranz, die eine Reparatur setzen darf (nicht mehr als die Messgenauigkeit) |
| `step_messung/step_qualitaet.py` | `TOL_FEIN` | 0.001 | mm: größte Toleranz bis hier = „fein“ (deutlich unter der Messgenauigkeit 0,01 mm) |
| `step_messung/step_qualitaet.py` | `TOL_GROB` | 0.1 | mm: bis hier „grob“ (Konturen evtl. ungenau), darüber „kritisch“ |
| `step_messung/step_qualitaet.py` | `TOL_NORMAL` | 0.01 | mm: bis hier „normal“ (= Messgenauigkeit der Referenztests, TOL_MASS) |
| `step_messung/step_schenkel.py` | `TOL` | 0.3 | mm, Maße gleich |
| `step_messung/step_schreiben.py` | `NAEHEN_TOL` | 0.0001 | Toleranz beim Nähen der Dreiecksnetze [mm] |
| `step_messung/step_tubx.py` | `NAEH_TOL` | 0.001 | Nähen der Dreiecke [mm] |
| `step_messung/step_vollrohr.py` | `TOL_WINKEL` | 1e-06 |  |
