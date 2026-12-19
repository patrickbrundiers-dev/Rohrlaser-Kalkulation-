"""Versioniertes Ergebnisformat der STEP-Messung (JSON).

Je STEP-Datei: Dateiname, Importstatus, Einheit, Meldungen des STEP-Lesers und je Körper Profiltyp, Außen- und
Innenmaße, Wandstärke mit Einzelmessungen, Länge, Längsachse, Konturen mit Lage, Schnittwinkel der Enden, Prüfstatus,
Warnungen und Erkennungssicherheit je Merkmal. Alle Längen in mm, Winkel in Grad.

Regeln: Was nicht gemessen wurde, ist null (nie 0 oder ein Ersatzwert); der Grund steht in "warnungen".
"pruefstatus" = "plausibel" heißt nur, dass die Messung in sich stimmig ist. Es ist keine Fertigungsfreigabe.

Versionen von SCHEMA_VERSION:
- 1.0 (19.10.2026): erste Fassung.
- 1.1 (20.10.2026): "bauteiltyp" (Profil, Blech, Blech gekantet) und je Blech der Block "blech" (Länge, Breite, Dicke,
  Flächen, Volumen, Kontur, Innenkonturen, Bohrungen, Fingerabdruck). Bei Blechen sind Profilwerte (Querschnitt,
  Wandstärke, Innenmaße) null. Je Profil "normprofil" (z. B. IPE 200, nur bei passenden Maßen) und bei I-/H-Trägern
  und T-Profilen der Block "traeger" (Steg-, Flanschdicke, symmetrisch, Ausrundung). Felder aus 1.0 unverändert.
- 1.2 (20.10.2026): Grenzfälle Flachstahl/Blech und Profil/Kantteil: "alternative" = derselbe Körper in der anderen
  Art (gleicher Aufbau wie ein Körper, ohne "nr"), sonst null. "ersatzwerte" = true, wenn die Werte nicht gemessen,
  sondern aus der anderen Messung abgeleitet sind (Prüfstatus dann "prüfen"). Felder aus 1.1 unverändert.
- 1.3 (22.10.2026): Konturarten "Senkung" (durchmesser = gelaserte Bohrung, senk_durchmesser) und "Fließloch"
  (Flowdrill mit Kragen: durchmesser = Kernloch, kragen_durchmesser, schnittlaenge 0, nicht im Schneidweg); je Körper
  "senkungen" und "fliessloecher" als Liste mit Anzahl. Felder aus 1.2 unverändert.
- 1.4 (22.10.2026): Anbauteile (aufgeschweißte Bolzen, Laschen, Bleche, Muttern, Kopfplatten). Alle Maße, Konturen und
  der Schneidweg gelten für die Rohrlaser-Geometrie OHNE Anbauteile. Je Körper "anbauteile" (Liste: nr, art, quelle
  "verschmolzen" oder "Körper n", z ab Ende A, winkel, u, seite, aufstand {form, umfang, flaeche, durchmesser bzw.
  laenge/breite}, hoehe, volumen, bearbeitung Umriss/Positionsmarke/keine, gravur_laenge, vertrauen sicher/prüfen,
  hinweis), "trennung" (regelanteil, laengsanbau, ohne_trennung {profil_id, laenge, schneidweg, pruefstatus}) oder
  null, im Block "schneidweg" zusätzlich "gravur_anbau" (in "gravur" enthalten); "alternative" ist bei abgetrennten
  Anbauteilen die Messung ohne Trennung. Felder aus 1.3 unverändert.
- 1.5 (22.10.2026): 3D-Schnittbearbeitung: schräge Bohrungen (ab 0,5° gegen die Wandnormale) tragen "neigung_l"
  (längs, + Richtung Ende B) und "neigung_q" (quer, + Richtung steigender Umfangswinkel) in Grad. Felder aus 1.4
  unverändert.
- 1.6 (22.10.2026): im Block "blech" (ebene Bleche) "konturen_lage": je Innenkontur art (Bohrung, Langloch, Rechteck,
  Polygon), x/y = Mitte im Zuschnitt (x längs ab der linken, y quer ab der unteren Kante des Hüllrechtecks),
  durchmesser bzw. laenge/breite und quer (Längsrichtung quer zum Zuschnitt), bei Polygon punkte um die Mitte,
  schnittlaenge; "aussen_punkte" = Eckpunkte der freien Außenkontur im Zuschnitt, sonst null. Offene Profile (U, C,
  L, Flachstahl, I-/H-Träger, T): je Kontur "querlage" {x, y} = Mitte im Querschnitt um die Mitte des Hüllrechtecks
  (von Ende A gesehen), beim Ende A "querschnitt" = Umriss als Punkte [x, y] im selben System. Felder aus 1.5
  unverändert.
- 1.7 (22.10.2026): RP-Profile (Rohre mit Anschlag aus doppeltem Blech) und Mehrkammerprofile: Profilform "RP-Profil"
  mit "normprofil" = Profil-ID der RP-Bibliothek (z. B. RP 0106-35); je Hohlprofil "kammern" (Zahl der
  Innenkonturen) und "kontur_umfang" (Länge der Außenkontur), "verbund" = Text, wenn ein Körper als Kern in der
  Kammer eines anderen liegt (Verbundprofil, nur gemeldet; der Kern hat die Profilform "Verbundkern"), sonst null.
  Felder aus 1.6 unverändert.
- 1.8 (22.10.2026): Fasen an den Enden: das Ende trägt "fase": true und "hinweis"; die Fase wird nicht gelasert,
  Schnittlänge = Außenkontur an der längsten Stelle (bei gerader Außenkante "form" = "gerade"), Länge = längste Länge.
  Felder aus 1.7 unverändert.
- 1.9 (22.10.2026): 3D-Enden (Form "komplex" aus Ebenen und Zylindern quer zur Rohrachse) bekommen in der
  Konturliste "flaechen" und "huelle": Ebene ["E", gx, gy, c] mit z = c + gx·x + gy·y, Zylinder ["Z", ux, uy, ax, ay,
  az, r, vz]; x, y im Querschnitt um die Mitte, gedreht wie die Schnittwinkel (y = 0°-Richtung), z ab dem Ende;
  "huelle" = "min" oder "max" (Schnittfläche über einem Punkt). Damit rechnet das Programm das Ende für ein anderes
  Profil neu. Andere komplexe Enden ohne diese Felder. Felder aus 1.8 unverändert.
- 1.10 (23.10.2026): "schwenk" je Ende (außer Fasen) und je Innenkontur außer Bohrungen: größter Winkel [Grad]
  zwischen Schnittfläche und Senkrechter zur Rohroberfläche entlang der Schnittkante. Ab 0,5° ist der Schnitt eine
  3D-Bearbeitung (Kopf geschwenkt), darunter 2D, auch bei einer Gehrung. Felder aus 1.9 unverändert.
- 1.11 (23.10.2026): Bohrungen und Senkungen im Rundrohr, die senkrecht zur Oberfläche stehen (schraeg < 0,5°):
  "schnittlaenge" ist die Kontur beim 2D-Schnitt (Strahl zur Rohrmitte, innen Ø der Konstruktion, außen breiter;
  dreid.bohrung_2d_rundrohr) statt der Außenkante der Konstruktion; "innen"/"schneidweg" entsprechend. Hüllmaß
  bleibt der Ø. Felder sonst unverändert.
- 1.12 (23.10.2026): Konturen von Hohlprofilen (Innenkonturen, Gravuren, komplexe Enden) tragen "umriss" = Punkte
  [u, z] der abgewickelten Kontur (u = Umfangsposition wie "u", über die 0°-Naht fortlaufend, z ab Ende A); bei
  Quadrat-/Rechteckrohren "waende" = berührte Seiten. Neue Konturart "Sonderkontur" (über mehrere Wände oder keine
  Grundform; laenge/breite = Hüllrechteck der Abwicklung) statt "Ausschnitt" bei Hohlprofilen; Gravuren und
  Sackbohrungen mit "tiefe" [mm], flache runde Vertiefungen bis 0,5 mm sind Gravur (mit durchmesser), keine
  Sackbohrung. Gekantete Bleche: im Block "blech" Schneidweg (umfang_aussen/innen), Innenkonturen, konturen_lage,
  aussen_punkte der Abwicklung und "abwicklung" {laenge, breite (Zuschnitt), kantlaenge, schenkel [{laenge
  (Außenmaß), winkel (+ zur Außenseite), radius (Innenradius, null = scharfkantig, Blechdicke angenommen)}] bei
  einer Kette paralleler Kanten, sonst null, biegelinien [{punkte, winkel, radius, scharf, ba, von, bis}], kantungen,
  mehrachsig, scharf, k_faktor}; scharfkantig gezeichnete Kantteile werden erkannt (Grenzfall Profil/Kantteil).
  Felder aus 1.11 unverändert.
- 1.13 (23.10.2026): Baugruppenstruktur aus der STEP-Datei (Produktstruktur, Namen). Je Datei "struktur" = null
  (keine Baugruppe) oder {"knoten": [{id, name, eltern (id|null), menge (Instanzen je übergeordnetem Knoten)}],
  "teile": [{teil_index (= Körper "nr", erster Körper des Bauteils), knoten, anzahl (je Knoten)}]}; weitere
  Instanzen einer Unterbaugruppe stehen nicht noch einmal in "teile". Je Körper "bauteil" (Produktname, null =
  keiner), "pfad" ("Gestell/Rahmenseite[2]/Strebe", Instanznummer ab 2) und "knoten" (id oder null). Felder aus
  1.12 unverändert.
- 1.14 (23.10.2026): Je Datei "nahtkandidaten" = Liste möglicher Schweißnähte zwischen sich berührenden Körpern
  {teile [a, b] (Körper "nr"), knoten (gemeinsamer Knoten der Struktur oder null), laenge_mm (Umfang der
  Berührung), stossart (Kehlnaht/Stumpfnaht/Ecknaht), dicke_mm (dünnere Wand bzw. Blechdicke), status "prüfen"};
  nur ein Vorschlag, erst nach Bestätigung übernehmen. Leer bei Einzelteilen. Felder aus 1.13 unverändert.
- 1.15 (23.10.2026): Biegerohre (Rundrohr bzw. Rundstahl aus Geraden und Bögen): "laenge" = Länge der Mittellinie
  (gestreckte Länge mit neutraler Faser in Rohrmitte), Konturen mit "z" = Lage auf der Mittellinie ab Ende A, "winkel"
  um die Rohrachse (0° = Innenseite der ersten Biegung, ohne Verdrehung mitgeführt), "s_von"/"s_bis" (Bereich auf der
  Mittellinie) und "biegezone": true, wenn die Kontur in einem Bogen liegt. Je Körper "biegerohr" = null oder
  {mittellinie, aussen_d, elemente [{art gerade/bogen, s0, s1, laenge, radius, winkel}], lra [{gerade (vor der
  Biegung), drehung (Biegeebene gegen die vorige, Grad), winkel, radius}; letzte Zeile = Gerade nach der letzten
  Biegung], xyz [[x, y, z] Eckpunkte des Tangentenzugs ab Ende A, z = Richtung der ersten Geraden]}. Prüfstatus
  immer "prüfen". Felder aus 1.14 unverändert.
- 1.16 (24.10.2026): Je Nahtkandidat "linien" = Nahtverlauf für die 3D-Ansicht der Baugruppe: Liste von Linienzügen
  [x, y, z, x, y, z, …] in Dateilage (mm, 0,1 mm gerundet), je Kante des längsten Berührungszugs einer, Stützpunkte
  etwa alle 5 mm. Felder aus 1.15 unverändert.
- 1.17 (24.10.2026): Knickrahmen aus einem Körper (Quadrat- oder Rechteckrohr, Ecken mit Gehrung ohne Spalt): Je
  Körper "knick_schenkel" = null oder Liste der geraden Rohrstücke zwischen den Ecken (an den Winkelhalbierenden
  geteilt) in Reihenfolge, je Stück gleicher Aufbau wie ein Körper (ohne "nr", mit Längsachse und Enden); "laenge" des
  Körpers = Summe der Schenkel außen, Prüfstatus immer "prüfen". Felder aus 1.16 unverändert.
- 1.18 (24.10.2026): Je Nahtkandidat (Kehlnaht, genau ein Rohrende sitzt auf einem anderen Rohr) "stoss" = {stecker,
  ende ("a"/"b"), aufnahme (Körper "nr"), z (Mitte des Kontakts auf der Aufnahme ab Ende A), seite ("0°", "90°", …
  wie Anbauteile, Quadrat-/Rechteckrohr) bzw. winkel (Umfangswinkel, Rundrohr), achswinkel (Winkel der Achsen, 90 =
  senkrecht)} für Steckverbindungen; sonst fehlt das Feld. Felder aus 1.17 unverändert.
- 1.19 (25.10.2026): Offen gezeichnete Quadrat-/Rechteckrohre (U offen, C mit Längsschlitz, Kantteil mit einer
  Lasche; eine Seite über die ganze Länge offen): je Körper "geschlossen" = das Teil als Rohr gemessen, gefertigt aus
  dem Rohr mit je einem Steg (2 mm) an Ende A und B über der offenen Seite, dazwischen ein Fenster (Innenkontur); ein
  Spalt bis 2 mm ganz geschlossen. Aufbau wie ein Körper ohne "nr", mit "offene_seite" = {seite (links/rechts/unten/
  oben im Querschnitt), luecken [[von, bis]] (ab der Ecke der Hülle, mm), breite (Summe der Lücken), laenge, vorher
  (Profilform der offenen Messung), steg (mm, null = Spalt geschlossen)}, "erkennungssicherheit" mit "offene_seite":
  "stege" bzw. "ergänzt", Prüfstatus "prüfen"; sonst null. Im Netz der offenen Messung sind die Stege bzw. der
  geschlossene Spalt Art "EO". Felder aus 1.18 unverändert.
- 1.20 (26.10.2026): Schweißstoß mit Spalt (bis Einstellung step_naht_spalt, Vorgabe 3 mm): Nahtkandidaten auch
  zwischen Körpern mit Spalt, dann mit "spalt_mm" (sonst fehlt das Feld); Anbauteile mit Spalt zum Rohr mit "spalt"
  (mm) und Vertrauen "prüfen", Gravur genau unter dem Anbauteil auf der Rohrwand. Je Datei "ohne_naht" = Körper
  "nr" einer Baugruppe ohne Nahtkandidat ([] bei Einzelteilen, null = nicht bestimmt). Rohr durch ein Blech gesteckt:
  Nahtkandidat mit "beidseitig": true und laenge_mm = Außenumfang des Rohrs (je Seite). Felder aus 1.19 unverändert.
- 1.21 (28.10.2026): Je Nahtkandidat (Plan Schweißbaugruppen 28.10., Schritt 4) "zugang" = gut, eingeschränkt,
  schlecht oder nicht erreichbar (Brenner: an 6 Punkten des Nahtverlaufs je 48 Strahlen bis 150 mm gegen alle Körper),
  "erreichbar" = Anteil der Punkte mit freier Richtung (0..1) und "seiten" = je freiem Punkt die Lagen ("+Z", "-Z",
  "+X", "-X", "+Y", "-Y": diese Achse der Datei zeigt nach oben), in denen der Brenner von oben oder seitlich
  hinkommt. Die Felder fehlen, wenn die Zeit für die Prüfung abgelaufen ist. Felder aus 1.20 unverändert.
- 1.22 (28.10.2026): Je Nahtkandidat "dicke_max_mm" = dickere Wand der beiden Teile (dicke_mm bleibt die dünnere),
  für das Mindest-a √t − 0,5 (Plan Schweißbaugruppen, Schritt 5); fehlt, wenn nur eine Dicke bekannt ist. Felder aus
  1.21 unverändert.
- 1.23 (29.10.2026): Offene Profile (U, C, L, Flachstahl, Träger): Ausschnitte und komplexe Enden tragen "zuege" =
  Kanten der Kontur als geordnete Züge [[x, y, z], …] (x, y im System von "querlage", z ab Ende A; beide Seiten der
  Wand), daraus legt das Programm den echten Umriss auf die Flächen der Skizze. Senkungen auch ohne Bohrung (Kegel
  durch die ganze Wand: "durchmesser" = kleinster Ø an der Innenseite) und als Zylindersenkung; bei Blechen
  "senkungen" im Block "blech" ([[Ø, Senk-Ø, Anzahl]]) und je Innenkontur "senk_durchmesser". Ausmodellierte
  Gewinde sind "Bohrung" mit "durchmesser" = Kern-Ø, "gewinde" (z. B. "M8") und "gewinde_aussen". Felder aus 1.22
  unverändert.
- 1.24 (30.10.2026): Rohranschluss: ein komplexes Ende, dessen Schnittflächen alle auf einem Zylinder liegen, der das
  Rohr quer ganz umfasst (Sattel-/Fischmaulschnitt auf ein rundes Gegenrohr), trägt "gegenrohr" = {d (Ø), richtung
  (Umfangswinkel der Gegenrohrachse, zu dem hin das Teil länger ist), winkel (Neigung gegen rechtwinklig, ≥ 0),
  versatz (Achse quer zur Rohrachse, in Richtung richtung + 90°)}. Felder aus 1.23 unverändert.
- 1.25 (31.10.2026): Stutzen: eine "Bohrung" (Zylinderwand) eines geschlossenen Rohrs, deren Achse quer durch die Wand
  geht, trägt "stutzen" = {d, richtung (Umfangswinkel der Achse nach außen), winkel (Neigung gegen rechtwinklig zur
  Rohrachse, + = außen zu Ende B), versatz (Achse quer zur Rohrachse, in Richtung richtung + 90°), x (Kreuzung der
  Achsen längs ab Ende A)} – der Import macht daraus einen Durchbruch. Felder aus 1.24 unverändert.
- 1.26 (03.11.2026): Nahtkandidaten genauer: zwei parallele Rohre (auch Flachstahl/Lasche längs) = nur die
  Längsnähte ohne die kurzen Stirnseiten, Kastenrohr quer auf schmalerem Kastenrohr = 2 × Breite des schmaleren
  Rohrs; neu "aufteilung" (Text, wie sich die Länge zusammensetzt) und "stichnaht_moeglich" (gerade Längsnähte ab
  300 mm). Felder aus 1.25 unverändert.
- 1.27 (03.11.2026): Dreh- und Frästeile: "bauteiltyp" und "profiltyp" = "Drehteil" bzw. "Frästeil", Block
  "drehfraes" = {art, durchmesser/innen/laenge (Drehteil) bzw. laenge/breite/hoehe (Frästeil), merkmale, zusatz, text,
  nur_abmessung (nur nach den Maßen verdächtig: prüfen), volumen, fingerabdruck, kennwerte}; die Messung als
  Rohr/Profil steht in "alternative". "kennwerte" (Richtpreis/Machbarkeit, drehfraes_preis): Drehteil aussen/innen
  [{d, l, z}], einstiche, fasen, radien, stirn, Flächen [cm²], querbohrungen, wand_min, anbau_d; Frästeil ebenen,
  bohrungen [{d, l, z}], innenradien, innenradius_min, taschentiefe, richtungen, stufen, Flächen [cm²]. Felder aus
  1.26 unverändert.
- 1.28 (04.11.2026): Zentrale Art-Entscheidung (step_arten): "art_grund" = Grund der gewählten Art (Regelliste),
  "arten" = die übrigen Arten {"Blech" | "Rohr/Profil" | "Dreh-/Frästeil": Körper wie "alternative" bzw. {"grund":
  Text}, wenn die Art nicht messbar ist}; ein Kantteil mit Biegeradien wird nie Dreh-/Frästeil.
- 1.29 (16.11.2026): Gravuren genauer: ebenes Blech: nicht durchgehende Konturen der Hauptfläche und der Gegenseite
  (auch der Rand von Inseln einer Ringgravur) sind Gravur statt Innenkontur, Block "blech" mit "gravur" (Länge),
  "gravur_konturen" und je Gravur in "konturen_lage" {art "Gravur", gravur true, x, y, schnittlaenge, tiefe, seite
  "oben"/"unten", linien [[[dx, dy], …]] um die Mitte}; Rohr: umlaufende Gravur hat einen Umriss über den ganzen
  Umfang (vorher keiner); ein dünnwandiges Rundrohr mit umlaufender Gravur ist kein Drehteil mehr.
- 1.30 (19.11.2026): Flächenkatalog im 3D-Netz (Messplan M3): "fk" = je STEP-Fläche {a: Ebene/Zylinder/Kegel/Kugel/
  Torus/Freiform, f: Fläche [mm²], r, r2, w}, "tf" = je Art und Dreieck die Nummer in "fk". Lageunabhängig; das
  Programm misst damit Ø, Radien und Flächen von STEP-Teilen exakt. Felder aus 1.29 unverändert.
- 1.31 (24.11.2026): Geometrieprüfung (step_qualitaet, Master-Auftrag CAD-Importkern): je Körper "geometriepruefung"
  {status korrekt/unsicher/reparierbar/fehlerhaft, toleranz {max, mittel, punkte, kanten, flaechen, stufe
  fein/normal/grob/kritisch}, offene_kanten, falsch_orientiert, freiform_flaechen, flaechen, fehler {Code: Anzahl},
  hinweise, reparatur {klasse 1/2/3, text, vorher, nachher, abweichung, genauigkeit_mm, max_toleranz_mm} oder null,
  eingelesen, cad_referenz {status bestätigt/prüfen/abweichung, volumen_rel, flaeche_rel, schwerpunkt_mm, quelle},
  doppelt_zu, gemessen_mit_reparatur}; je Datei "genauigkeit" {schema, system, einheit, faktor_mm, unsicherheit_mm,
  cad_pruefwerte, status {Status: Anzahl}, toleranz_max, toleranz_stufe, reparaturen {Klasse: Anzahl}, cad_abgleich,
  doppelte_koerper}. Messwerte unverändert (die Messung rechnet mit dem Körper wie gelesen); nur ein Körper, dessen
  Messung scheitert und dessen Reparatur Klasse 1 ist, wird an der reparierten Kopie gemessen (Hinweis, Status prüfen).
  Felder aus 1.30 unverändert.
  Ergänzung 25.11.2026 (zusätzliche Felder, Version bleibt): ein Ende mit "fase" trägt "fase_tiefe" (Außenkante vom
  Ende längs der Achse [mm]), "fase_hoehe" (wie tief die Fase am Ende in die Wand reicht [mm]), "fase_winkel" (Neigung
  gegen die Senkrechte zur Oberfläche [°]) und "fase_ganze_wand" (keine Stirnfläche bleibt stehen); nur bei einer
  ebenen Außenkante um das Ende. Eine durchgehende Kontur mit "schwenk" ab 0,5° trägt "umriss_innen" (Rand auf der
  Innenwand [[u, z]], u über den Winkel um die Achse auf die Außenkontur bezogen wie "umriss").
  Ergänzung 29.11.2026 (zusätzliche Felder, Version bleibt; Auftrag STEP-Enden): je Ende in "enden" "pruefung"
  {klasse gerade/eben schräg/komplex, einfach (Abschnittsschnitt ohne Sonderkontur), tiefe (Ausdehnung der
  Schnittkanten längs der Achse [mm]), abweichung_ebene (größter Abstand der Schnittkanten von ihrer Ausgleichsebene
  [mm]), vertrauen sicher/wahrscheinlich/unsicher, gruende [Text]} und in "erkennungssicherheit" "enden" (schlechteres
  der beiden Enden). Mit --enden geometrie ist Ende A das aufwändigere Ende (sonst wie bisher nach der Lage in der
  Datei).
  Ergänzung 30.11.2026 (zusätzliche Felder, Version bleibt; NexTube-Recherche STEP-Import, Paket K1): je Rohr in
  "geometriepruefung" "kantenkatalog" (step_kantenkatalog.zusammenfassung: kanten, mit_datensatz, abdeckung, ausnahmen,
  kurven {Kurvenart: Anzahl}, rollen {Rolle: Anzahl}, freiform, naehte, entartet, schnitt_ohne_kontur,
  ohne_flaechenkurve, max_tol_mm, max_abw_2d3d_mm, max_abw_linie_mm/-kante/-kurve, pruefung_2d3d); je Datei in
  "genauigkeit" "kantenzahl" {datei (EDGE_CURVE im STEP-Text), gelesen (Kanten je Geometrie einmal), hinweis}. Mit
  --netze-kanten zusätzlich im Netz "ka" = je Kante der Datensatz mit Linienzug "z" (STEP-Viewer).
  Paket K3: je Datei in "genauigkeit" "geometrie" (step_qualitaet.geometrie_art: art B-Rep/facettiert/Netz/
  Flächenmodell/Draht/gemischt/keine Geometrie, arten, kurven, flaechen, verweise, netzbegrenzt, hinweis); ein Körper
  nur aus Dreiecken (tesselliert) ist nicht messbar (Hinweis „nur Netz …“, Prüfstatus fehlerhaft).
  Ergänzung 03.12.2026 (zusätzliche Felder, Version bleibt; C-2026-002 Paket 1 Prüftransparenz): je Körper in
  "geometriepruefung" "pruefumfang" (vollständig/eingeschränkt) und "einschraenkungen" [{code, ebene
  Einschränkung/Hinweis, text, wert}] (step_qualitaet.pruefumfang; der Status bleibt unverändert); je Datei in
  "genauigkeit" "pruefumfang" {vollständig: n, eingeschränkt: n} und "pruefprofil" (nur STEP, step_geometrie.leseprofil:
  leser STEPCAFControl/STEPControl, rueckfall, dateigroesse_mb, shapefix vollständig/beschleunigt/unbekannt – aus dem
  Leser zurückgelesen –, ausgelassen, grund, parameter). Im Netz "ka" trägt eine nicht geprüfte Kante (über
  MAX_KANTEN_2D3D) "pruefung_2d3d": false.
  Ergänzung 03.12.2026 (zusätzliche Felder, Version bleibt; Vorschub nach der echten Wanddicke): weicht die
  Materialdicke im Querschnitt von der Wandstärke ab (Träger, Halfenschiene, UPN …), trägt jedes Ende "dicken"
  {Dicke [mm] als Text: Anteil am Außenumriss} und jede Kontur am Mantel "dicke" [mm] an ihrer Stelle; Teile mit
  gleichmäßiger Wand ohne diese Felder.
  Ergänzung 03.12.2026 (zusätzliche Felder, Version bleibt; C-2026-002 Paket 2/2b Heilungsprotokoll): je Körper in
  "geometriepruefung" "herkunft" (step_qualitaet.herkunft: datei_genauigkeit_mm, leser, shapefix, nachgelesen,
  toleranz_gelesen_mm, heilung_lesen {warnungen, fehler, texte, bezug Körper/Datei}, naehen {toleranz, flaechen,
  schalen, koerper, offen, natuerliche_grenze_entfernt}, reparatur {klasse, schritte, ersetzt, lokal}, gemessen_mit,
  vorgaben, protokoll_umfang); in "reparatur" zusätzlich "schritte", "ersetzt" und "lokal" {max_mm, kanten, entfernt,
  bestimmt}: Klasse 1 nur bei bestimmter Kantenverschiebung bis SICHER_LOKAL.
  Ergänzung 03.12.2026 (zusätzliche Felder, Version bleibt; C-2026-002 Paket 3/3b exakte Kurvenprüfung): je Kante im
  Netz "ka" "nachweis" (exakt/stichprobe/fehlgeschlagen/keine); "abw_2d3d" exakt gesucht (BRepLib_ValidateEdge),
  "abw_linie" mit Maximumsuche je Abschnitt (beide können größer sein als vorher, Messwerte und Netz bleiben gleich);
  im "kantenkatalog" "nachweis_2d3d" {Nachweis: Anzahl}, "stichprobe_schnitt", "stichprobe_modell",
  "ungeprueft_2d3d". Über MAX_KANTEN_2D3D Kanten werden die Schnittkanten (alle Rollen außer Modellkante) trotzdem
  exakt geprüft, nur Modellkanten tragen "pruefung_2d3d": false.
  Ergänzung 03.12.2026 (C-2026-002 Paket 4): Kanten in "ka", deren Linienzug "z" über MAX_PUNKTE_ANZEIGE (400) Punkte
  hätte, tragen "punkte_original", "abw_anzeige" (gemessene Abweichung des Zugs von der exakten Kurve samt Rundung),
  "abw_ziel" und "reduziert" (über MAX_PUNKTE_HART 2.000 gleichmäßig reduziert). "z" bis 400 Punkte und "l" unverändert.
- 1.32 (03.12.2026): je Körper "fingerabdruck_v2" (step_geometrie.kennung_v2, A-2026-007 P4): Text
  "2|r1|r2|r3|Volumen/10|Oberfläche/10|Flächen|Kanten|Händigkeit" mit den Trägheitsradien um die Hauptachsen [mm,
  aufsteigend] und der Händigkeit +/-/0/? (Spiegelbild; 0 = mit dem Spiegelbild deckungsgleich, ? = nicht bestimmt);
  lage- und drehunabhängig, null ohne Volumen. Je Körper "klassifizierung" (A-2026-007 P3b): {klasse (Blech,
  Rohr/Profil, Dreh-/Frästeil), regel (Art-Regel, z. B. "Messung", "Klotz → Frästeil", "Vierkant mit Bohrung →
  Frästeil", "Normteil"), grund, kandidaten [{klasse, gemessen true/false, grund (warum nicht gemessen)}]} – Kandidaten
  aus dem Pool der Arten. Neue Regel „Vierkant mit Bohrung → Frästeil“ (innen rund statt Rohrinnenkontur, B12).
  Felder aus 1.31 unverändert.
  Ergänzung 16.12.2026 (zusätzliche Felder, Version bleibt; Plan „Jede Rohrgeometrie“ G2b): ein komplexes Ende, das
  auf zwei runden Gegenrohren zugleich sitzt (Y-/K-Knoten), trägt statt "gegenrohr" die Liste "gegenrohre"
  [{d, richtung, winkel, versatz} wie "gegenrohr"], nach d sortiert; ohne zwei Gegenrohre fehlt das Feld.
  Ergänzung 16.12.2026 (zusätzliche Felder, Version bleibt; G4a): eine "Senkung" als Kegel durch die ganze Wand
  ohne Bohrung trägt "schweissfase": true und "hinweis" (Schweißfase: Laser schneidet Ø innen, Fase ist Nacharbeit).
  Ergänzung 16.12.2026 (zusätzliche Felder, Version bleibt; Phase 2 H3, AA-11): bei einem komplexen Ende trägt
  "pruefung" zusätzlich "schnittflaeche" {strahlen, treffer, max_abw [mm], ok} aus der Strahlprüfung gegen die echte
  Schnittfläche (step_geometrie.ende_schnittflaeche); ok = true macht das Ende "sicher" statt "wahrscheinlich". Ein
  Ende mit "gegenrohre" trägt "endart": "Knoten" (nur Anzeige, Preis unverändert).
  Ergänzung 18.12.2026 (zusätzliche Felder, Version bleibt; Gewindeerkennung G3): je Körper "gewinde_merkmale"
  [{d (Bohrungs-Ø), nenn (Ø der Gewindedarstellung), laenge (Gewindelänge), anzahl, quelle}] aus den
  Gewindedarstellungen (Zylinderfläche ohne Volumen) auf der Achse einer Bohrung; null = keine.
"""
from datetime import datetime

SCHEMA = "rohrlaser-step-messung"
SCHEMA_VERSION = "1.32"
HOHL = ("Rundrohr", "Quadratrohr", "Rechteckrohr", "Flachoval", "Halbflachoval", "Elliptisch", "Sonderprofil",
        "Vieleckrohr")
VOLL = ("Flachstahl", "Vierkantstahl", "Rundstahl")
BLECH = ("Blech", "Blech gekantet")


def _blech(b):
    """Blechblock fürs JSON (nur Bleche)."""
    if not b:
        return None
    out = {k: _r(b.get(k), 2) for k in ("laenge", "breite", "hoehe", "dicke", "flaeche_aussen", "flaeche_netto",
                                         "abwicklung_flaeche", "volumen", "umfang_aussen", "umfang_innen")
           if b.get(k) is not None}
    out.update(kontur=b.get("kontur"), innenkonturen=b.get("innen", 0),
               bohrungen=[dict(durchmesser=_r(d), anzahl=n) for d, n in (b.get("bohrungen") or {}).items()],
               fingerabdruck=b.get("fingerabdruck"), konturen_lage=b.get("konturen_lage") or [],
               aussen_punkte=b.get("aussen_punkte"), abwicklung=b.get("abwicklung"))
    return out


def _r(x, n=3):
    return None if x is None else round(float(x), n) + 0.0     # + 0.0: keine -0.0



def _klassifizierung(t):
    """Klasse, Regel und Kandidaten (Pool der Arten) eines Körpers (A-2026-007 P3b); None ohne Messung."""
    try:
        import step_arten as sa
    except ImportError:         # nur JSON lesen ohne Messprogramm
        return None
    kl = sa.gruppe(t) if t.bauteiltyp else None
    if not kl:
        return None
    gemessen = {kl} | ({sa.gruppe(t.alternative)} if t.alternative is not None else set()) | set(t.arten or {})
    return dict(klasse=kl, regel=t.art_regel or None, grund=t.art_grund or None,
                kandidaten=[dict(klasse=gr, gemessen=gr in gemessen, grund=(t.arten_grund or {}).get(gr) or None)
                            for gr in sa.GRUPPEN])

def koerper(t):
    """Ergebnis eines Körpers (step_geometrie.Teil) als dict."""
    gemessen = bool(t.profilform) and t.laenge > 0
    hohl = t.profilform in HOHL and t.innen_a > 0
    konturen = [k for k in t.konturen_liste if not k["art"].startswith("Ende ")]
    enden = {k["art"]: k for k in t.konturen_liste if k["art"].startswith("Ende ")}
    blech = t.profilform in BLECH
    if blech:
        aussen = dict(laenge=_r(t.blech.get("laenge")), breite=_r(t.blech.get("breite")),
                      dicke=_r(t.blech.get("dicke")))
    elif t.profilform in ("Rundrohr", "Rundstahl", "Drehteil"):
        aussen = dict(durchmesser=_r(t.abm_a))
    elif t.profilform in ("Quadratrohr", "Vierkantstahl"):
        aussen = dict(a=_r(t.abm_a), b=_r(t.abm_a))
    else:
        aussen = dict(a=_r(t.abm_a), b=_r(t.abm_b))
    if gemessen and hohl:
        innen = dict(durchmesser=_r(t.innen_a)) if t.profilform == "Rundrohr" else dict(a=_r(t.innen_a),
                                                                                         b=_r(t.innen_b))
    else:
        innen = None
    if gemessen and t.profilform not in VOLL + ("Drehteil", "Frästeil") and not blech:
        wand = dict(wert=_r(t.wandstaerke), minimum=_r(min([m[3] for m in t.wand_messungen] + [t.wandstaerke])),
                    maximum=_r(max([m[3] for m in t.wand_messungen] + [t.wandstaerke])),
                    einzelmessungen=[dict(z=_r(z), x=_r(x), y=_r(y), wert=_r(w), seite=s)
                                     for z, x, y, w, s in t.wand_messungen])
    else:
        wand = None
    konturen_ausgewertet = gemessen and t.sicherheit.get("konturen") not in (None, "nicht ausgewertet")
    return {
        "nr": t.koerper,
        "artikel_vorschlag": t.datei,
        "koerperart": t.koerperart or None,
        "geometrie_gueltig": t.gueltig,
        "volumen_mm3": _r(t.volumen, 1) if t.koerperart != "Flächenmodell offen" else None,
        "oberflaeche_mm2": _r(t.oberflaeche, 1),
        "anzahl_flaechen": t.n_flaechen,
        "anzahl_kanten": t.n_kanten,
        "huellquader_datei": list(map(_r, t.huelle)) if t.huelle else None,
        "fingerabdruck_v2": getattr(t, "kennung", "") or None,
        "bauteiltyp": t.bauteiltyp or None,
        "profiltyp": t.profilform or None,
        "profil_id_vorschlag": t.profil_id_vorschlag or None,
        "aussenmasse": aussen if gemessen else None,
        "innenmasse": innen,
        "querschnittsflaeche_mm2": _r(t.flaeche, 2) if gemessen and not blech else None,
        "wandstaerke": wand,
        "laenge": _r(t.laenge) if gemessen else None,
        "laengsachse": dict(richtung=list(map(lambda x: _r(x, 6), t.achse_global)),
                            ende_a=list(map(_r, t.ende_a_global))) if gemessen and t.achse_global else None,
        "schnittwinkel": {name: dict(form=e.get("form"), gesamt=e.get("gehrung"), um_x=e.get("um_x"),
                                     um_y=e.get("um_y"), richtung=e.get("richtung")) for name, e in enden.items()} if konturen_ausgewertet else None,
        "schneidweg": dict(gesamt=_r(t.schneidweg, 2), ende_a=_r(t.ende_a, 2), ende_b=_r(t.ende_b, 2),
                           innen=_r(t.innen, 2), gravur=_r(t.gravur, 2), gravur_anbau=_r(t.gravur_anbau, 2),
                           einstiche=t.konturen)
        if konturen_ausgewertet else None,
        "konturen": [dict(d) for d in konturen] if konturen_ausgewertet else None,
        "senkungen": [dict(durchmesser=_r(d), senk_durchmesser=_r(s_), anzahl=n)
                      for (d, s_), n in sorted(t.senkungen.items())] if konturen_ausgewertet else None,
        "fliessloecher": [dict(durchmesser=_r(d), anzahl=n) for d, n in sorted(t.fliessloecher.items())]
        if konturen_ausgewertet else None,
        "gewinde_merkmale": [dict(e) for e in getattr(t, "gewinde_merkmale", None) or ()] or None,
        "enden": list(enden.values()) if konturen_ausgewertet else None,
        "blech": _blech(t.blech) if blech else None,
        "normprofil": t.normprofil or None,
        "kammern": t.kammern or None,
        "kontur_umfang": _r(t.kontur_umfang, 2) if t.kontur_umfang else None,
        "verbund": t.verbund or None,
        "biegerohr": t.biegerohr if gemessen and t.biegerohr else None,
        "bauteil": t.bauteil or None,
        "pfad": t.pfad or None,
        "knoten": t.knoten or None,
        "traeger": dict(stegdicke=_r(t.stegdicke), flanschdicke=_r(t.flanschdicke), symmetrisch=t.symmetrisch,
                        ausrundung=_r(t.radius, 1) if t.radius else None)
        if gemessen and t.profilform in ("I-/H-Träger", "T-Profil") else None,
        "pruefstatus": t.pruefstatus,
        "warnungen": list(t.hinweise),
        "erkennungssicherheit": dict(t.sicherheit),
        "ersatzwerte": bool(t.ersatz),
        "anbauteile": [dict(a) for a in t.anbauteile],
        "trennung": dict(t.trennung) if t.trennung else None,
        "alternative": {k: v for k, v in koerper(t.alternative).items() if k != "nr"} if t.alternative else None,
        "knick_schenkel": [{k: v for k, v in koerper(x).items() if k != "nr"} for x in t.knick_schenkel]
        if t.knick_schenkel else None,
        "offene_seite": dict(t.offene_seite) if t.offene_seite else None,
        "geschlossen": {k: v for k, v in koerper(t.geschlossen).items() if k != "nr"} if t.geschlossen else None,
        "drehfraes": dict(t.drehfraes) if t.drehfraes else None,
        "art_grund": t.art_grund or None,
        "klassifizierung": _klassifizierung(t),
        "arten": ({gr: {k: v for k, v in koerper(a).items() if k != "nr"} for gr, a in (t.arten or {}).items()}
                  | {gr: {"grund": gd} for gr, gd in (t.arten_grund or {}).items()}) or None,
        "geometriepruefung": t.qualitaet,
    }


def datei(name, teile=None, fehler=None):
    """Ergebnis einer STEP-Datei. teile: Liste step_geometrie.Teil; fehler: Text, wenn die Datei nicht lesbar war."""
    if fehler is not None or not teile:
        return {"datei": name, "importstatus": "nicht lesbar", "fehler": fehler, "einheit_datei": None,
                "einheit_ausgabe": "mm", "meldungen": [], "warnungen": [], "baugruppe": None, "struktur": None, "nahtkandidaten": [],
                "ohne_naht": [],
                "anzahl_koerper": 0, "genauigkeit": None, "koerper": []}
    meldungen = teile[0].meldungen
    leer = [h for t in teile if not t.koerper for h in t.hinweise]     # z. B. "Kein Körper … in der Datei"
    return {
        "datei": name,
        "importstatus": "gelesen mit Meldungen" if meldungen else "gelesen",
        "fehler": None,
        "einheit_datei": teile[0].einheit or None,
        "einheit_ausgabe": "mm",
        "meldungen": list(meldungen),
        "warnungen": leer,
        "baugruppe": len(teile) > 1,
        "struktur": teile[0].struktur,
        "nahtkandidaten": list(teile[0].naehte or []),
        "ohne_naht": list(teile[0].ohne_naht) if teile[0].ohne_naht is not None else None,
        "anzahl_koerper": len([t for t in teile if t.koerper]),
        "genauigkeit": teile[0].pruefung_datei,
        "koerper": [koerper(t) for t in teile if t.koerper],
    }


def gesamt(dateien):
    """Gesamtergebnis einer Messung mehrerer Dateien."""
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "erzeugt": datetime.now().isoformat(timespec="seconds"),
            "hinweis": "Messergebnis aus der Geometrie, keine Fertigungsfreigabe.", "dateien": dateien}
