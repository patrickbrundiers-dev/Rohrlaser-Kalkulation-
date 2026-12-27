"""Ausgaben der Angebotsseite (Technik V6, 31.10.2026: aus angebot_fenster.py herausgelöst, damit die große Datei
kleiner wird und parallele Änderungen seltener aneinanderstoßen): Angebots-PDF, Angebot per E-Mail,
Auftragsbestätigung, Werkstattpapiere, Etiketten, Kalkulation, CSV-Export, Material je Abmessung, Materialanfrage.

AusgabeMixin wird von angebot_fenster.AngebotSeite geerbt; die Methoden nutzen deren Attribute (db, kopf, positionen,
ergebnis, k, tabellen, einst, f …). Verhalten unverändert."""
import datetime
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from . import (abmessung, angebot_check, angebot_mail, ausgabe, baugruppe, englisch, export, funktionen, kundenschutz,
               materialanfrage, pdf, plausibel, rechnen, teilen)
from .klartext import fehler_text
from . import nummern as angebotsnummern
from .angebot import aktiv as position_aktiv, kein_laserteil
from . import ek_anzeige
from . import protokoll
from . import diagnose
from . import bausteine


def preis_aenderung(vorher, nachher):
    from .angebot_fenster import preis_aenderung as p     # angebot_fenster lädt dieses Modul
    return p(vorher, nachher)



def ausweich_pfad(pfad, bis=20):
    """Nächster freier Name neben pfad: „X (2).pdf“, „X (3).pdf“ … (None, wenn bis dahin alle belegt sind)."""
    p = Path(pfad)
    for n in range(2, bis + 1):
        neu = p.with_name(f"{p.stem} ({n}){p.suffix}")
        if not neu.exists():
            return neu
    return None

class SchutzAbbruch(Exception):
    """Schutzprüfung des Kunden-PDFs hat Funde, der Benutzer hat nicht freigegeben: nichts gespeichert."""


class AusgabeMixin:
    schutz_frage = None     # Tests: schutz_frage(funde) -> (ok, begruendung) statt der Rückfrage

    def _geschuetzt(self, art, schreiben, ang, zeilen=None, summen=None):
        """Schreibfunktion für ein Kunden-PDF mit Schutzprüfung (PDF-Prüfung 11.12.2026, Paket 4, kundenschutz):
        erst in eine Zwischendatei schreiben und prüfen; mit Funden nur nach Freigabe mit Begründung ablegen, sonst
        SchutzAbbruch. Ergebnis: (schreiben, zustand); zustand['freigabe'] = Vermerk, wenn freigegeben."""
        import shutil
        import tempfile
        zustand = {}

        def neu(pfad):
            zw = Path(tempfile.mkdtemp()) / Path(pfad).name
            try:
                schreiben(zw)
                funde = kundenschutz.pruefen(zw, ang, self.einst, zeilen or (), summen)
                zustand["funde"] = funde
                if funde and "freigabe" not in zustand:
                    ok, grund = self._schutz_freigabe(art, funde)
                    if not ok:
                        raise SchutzAbbruch()
                    zustand["freigabe"] = kundenschutz.eintrag(funde, grund)
                    protokoll.warnung(f"{art}: Schutzprüfung mit {len(funde)} Fund(en) freigegeben – {grund}")
                shutil.copyfile(zw, pfad)
            finally:
                shutil.rmtree(zw.parent, ignore_errors=True)
        return neu, zustand

    def _schutz_freigabe(self, art, funde):
        """Funde der Schutzprüfung zeigen; speichern nur mit Begründung. Ohne Fenster (stumm): nicht freigeben.
        Ergebnis: (ok, begruendung)."""
        if self.schutz_frage is not None:
            return self.schutz_frage(funde)
        liste = kundenschutz.text_kurz(funde)
        if self.f.stumm or QApplication.platformName() == "offscreen":
            self.f.meldung(f"{art}: interne Angaben im Kunden-PDF, nicht gespeichert ({liste.splitlines()[0]})",
                           fehler=True)
            return False, ""
        from PySide6.QtWidgets import QInputDialog, QLineEdit
        while True:
            grund, ok = QInputDialog.getText(
                self, f"{art}: Schutzprüfung",
                f"Im Kunden-PDF stehen Angaben, die nach interner Kalkulation aussehen:\n\n{liste}\n\n"
                "Ohne Freigabe wird nichts gespeichert. Trotzdem speichern? Dann bitte kurz begründen "
                "(z. B. „Kunde hat Aufschlüsselung angefordert“):", QLineEdit.Normal, "")
            if not ok:
                return False, ""
            if grund.strip():
                return True, grund.strip()


    # -------------------------------------------------------------- Ausgabe (PDF, CSV)
    def _vor_ausgabe(self, pruefen=False, weiter="Weiter"):
        """Vor einer Ausgabe (Plan W7, eine Sammelrückfrage): veralteten Schnittplan ohne Rückfrage neu optimieren
        (ein Schnittplan, der nicht zum Angebot passt, ergäbe falschen Materialbedarf, B-10), dann höchstens eine
        Rückfrage. pruefen = ganzer Angebots-Check (Angebots-PDF, Verschickt), sonst nur die Fracht. Ergebnis: True =
        weiter; die Begründung beim Übergehen eines FEHLERS steht danach in self.check_uebergangen."""
        self.check_uebergangen = None
        self._check_punkte = []
        if self.stand_optimierung() != "aktuell":
            if not self.optimieren(automatisch=self.f.stumm):
                return False
        punkte = self.freigabe_punkte()
        self._check_punkte = list(punkte)       # Kalkulations-PDF: Hinweise oben nach Dringlichkeit (Paket 2)
        if not pruefen:
            punkte = [p for p in punkte if p.ziel == "fracht"]
        if not angebot_check.offen(punkte):
            return True
        if self.f.stumm:                        # Tests: Punkte melden, nicht fragen
            self.f.meldung("Angebots-Check: " + "; ".join(p.text for p in angebot_check.offen(punkte)), fehler=True)
            self.check_uebergangen = angebot_check.versand_eintrag(punkte, "")
            return True
        ok, begruendung = self.check_zeigen(weiter, punkte)
        if ok:
            self.check_uebergangen = angebot_check.versand_eintrag(punkte, begruendung)
        return ok

    def _ziel(self, zusatz, endung, mit_kunde=False):
        try:
            return self.f.angebot_ordner(self.kopf) / (ausgabe.dateiname(self.kopf, zusatz, mit_kunde) + endung)
        except OSError as e:
            text = f"Der Ordner des Angebots lässt sich nicht anlegen:\n{fehler_text(e)}"
            if self.f.stumm:                    # ohne Bediener (Tests, Systemcheck): melden statt auf einen Klick warten
                self.f.meldung(text.replace("\n", " "), fehler=True)
            else:
                bausteine.warnen(self, "Ablage", text)
            return None

    def _schreiben(self, art, pfad, schreiben, oeffnen=True, vorschau=False):
        """Datei schreiben und öffnen (oeffnen=False: nur schreiben). vorschau: Kundendokument erst in der Vorschau
        zeigen (pdf_vorschau, F4 12.11.2026), Abbrechen = nichts gespeichert. Ergebnis: Pfad oder None."""
        if pfad is None:
            return None
        # ohne Bildschirm (offscreen, Tests/CI) kein Fenster, das auf einen Klick wartet
        if (vorschau and oeffnen and not self.f.stumm and self.db.einstellung("pdf_vorschau") != "nein"
                and QApplication.platformName() != "offscreen"):
            return self._mit_vorschau(art, pfad, schreiben)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        gesperrt = None
        try:
            try:
                schreiben(pfad)
            except SchutzAbbruch:
                QApplication.restoreOverrideCursor()
                self.f.meldung(f"{art}: Schutzprüfung nicht freigegeben, nichts gespeichert.", fehler=True)
                return None
            except PermissionError:
                # Funktionstest 29.11.2026: Werkstattpapiere noch im PDF-Betrachter offen -> Beauftragen brach ab.
                # Jetzt unter dem nächsten freien Namen „… (2).pdf“ speichern und das sagen.
                gesperrt, pfad = pfad, ausweich_pfad(pfad)
                if pfad is None:
                    raise
                schreiben(pfad)
        except PermissionError:
            QApplication.restoreOverrideCursor()
            bausteine.warnen(self, art, f"Die Datei konnte nicht gespeichert werden:\n{gesperrt}\n\n"
                             "Ist sie noch in einem anderen Programm geöffnet?")
            return None
        QApplication.restoreOverrideCursor()
        self.f.meldung(f"{art} gespeichert: {pfad}" + (
            f" (die bisherige Datei {Path(gesperrt).name} ist noch in einem anderen Programm geöffnet)"
            if gesperrt else ""))
        if oeffnen:
            self.f.datei_oeffnen(pfad)
        return pfad

    def _mit_vorschau(self, art, pfad, schreiben, dialog=None):
        """PDF in eine Zwischendatei schreiben, Vorschau zeigen; Speichern bzw. Drucken legt es unter pfad ab.
        dialog(d) bedient das Vorschaufenster statt exec (Tests). Ergebnis: Pfad oder None."""
        import shutil
        import tempfile
        from . import pdf_vorschau
        zwischen = Path(tempfile.mkdtemp()) / Path(pfad).name
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            schreiben(zwischen)
            d = pdf_vorschau.PdfVorschau(self, zwischen, f"{art} {Path(pfad).stem}")
        except SchutzAbbruch:
            shutil.rmtree(zwischen.parent, ignore_errors=True)
            self.f.meldung(f"{art}: Schutzprüfung nicht freigegeben, nichts gespeichert.", fehler=True)
            return None
        finally:
            QApplication.restoreOverrideCursor()
        (dialog(d) if dialog else d.exec())
        if d.nicht_mehr.isChecked() and not self.db.nur_lesen:
            self.db.einstellung_setzen("pdf_vorschau", "nein")
        try:
            if d.ergebnis == pdf_vorschau.ABBRECHEN:
                self.f.meldung(f"{art}: Vorschau abgebrochen, nichts gespeichert.")
                return None
            gesperrt = None
            try:
                try:
                    shutil.copyfile(zwischen, pfad)
                except PermissionError:         # noch geöffnet: unter dem nächsten freien Namen speichern
                    gesperrt, pfad = pfad, ausweich_pfad(pfad)
                    if pfad is None:
                        raise
                    shutil.copyfile(zwischen, pfad)
            except PermissionError:
                bausteine.warnen(self, art, f"Die Datei konnte nicht gespeichert werden:\n{gesperrt}\n\n"
                                 "Ist sie noch in einem anderen Programm geöffnet?")
                return None
            self.f.meldung(f"{art} gespeichert: {pfad}" + (
                f" (die bisherige Datei {Path(gesperrt).name} ist noch in einem anderen Programm geöffnet)"
                if gesperrt else ""))
            if d.ergebnis == pdf_vorschau.DRUCKEN:
                pdf_vorschau.drucken(self, pfad, Path(pfad).stem)
            return pfad
        finally:
            shutil.rmtree(zwischen.parent, ignore_errors=True)

    def angebot_daten(self, staffeln=True, zeilen=None, alternativen=True):
        """Inhalt des Angebots mit aktuellen Staffelpreisen (None = abgebrochen); staffeln=False: ohne. zeilen =
        Kalkulationszeilen einer schon gerechneten Kalkulation (Angebotsakte: eine Rechnung für alle Seiten).
        alternativen: Alternativpositionen (offen, ausgewählt) unter ihren Hauptpositionen, nie in der Summe
        (C-2026-007 P5); die Auftragsbestätigung nimmt sie nicht."""
        sp = self.staffelpreise_aktuell() if staffeln else ()
        if sp is None:
            return None
        if zeilen is None:
            zeilen, _ = self._rechnung()
        ang = ausgabe.angebot(self.kopf, self.positionen, zeilen, self.k, self.einst, sp, ergebnis=self.ergebnis)
        ang["anschrift"] = ausgabe.anschrift(self.db.kunde(self.kopf.get("kundennr")), self.kopf.get("kunde_ansprech"))
        # Kundenverwaltung: abweichende Lieferadresse des Angebots (Stand beim Wählen) im Briefkopf
        ang["lieferadresse"] = [z for z in str(self.kopf.get("lieferadresse") or "").splitlines() if z.strip()]
        if ang.get("lieferzeit"):       # frei Haus bzw. ab Werk hinter die Lieferzeit (frachtzeit.py, F4a)
            from . import frachtzeit
            from .angebot import lieferzeit_text
            ang["lieferzeit"] = lieferzeit_text(self.kopf, frachtzeit.art(frachtzeit.fuer_angebot(self.db, self.kopf)))
        t, preise = self.termine_preise()          # OFFER-016: drei Liefertermine mit Preis (Einstellungen)
        if t and ang.get("lieferzeit"):
            from . import angebot_mehr
            ang["lieferzeit"] += " " + angebot_mehr.termine_text(t, preise)
        ang["ansprechpartner"] = teilen.mitarbeiter(self.db, self.kopf["bearbeiter"]) if self.kopf.get("bearbeiter") else {}
        if alternativen:
            self._alternativen_einfuegen(ang)
        return ang

    def _alternativen_einfuegen(self, ang):
        """Alternativen mit aktuellem Preis in die Angebotsdaten; im Entwurf werden veraltete neu gerechnet und
        gespeichert, sonst nur im Speicher (verschickte Fassung bleibt bitgleich)."""
        from . import alternativen as alt, funktionen
        if not getattr(self, "alt_kennungen", None) or not funktionen.an("funktion_alternativen", self.db):
            return 0
        speichern = not (self.fremd() or self.db.nur_lesen
                         or (self.db.vorgang(self.id) or "Entwurf") in alt.VERSCHICKT)
        eintraege = alt.fuer_pdf(self.db, self.id, self.k, self.tabellen, self.einst, speichern=speichern)
        return alt.pdf_einfuegen(ang, eintraege, self.positionen, self.k, self.kopf, self.einst)

    def _pdf_sprache(self, ang):
        """OFFER-015: mit Haken „Angebot auf Englisch“ die Daten des PDFs englisch (englisch.angebot)."""
        return englisch.angebot(ang, self.einst) if englisch.aktiv(self.kopf) else ang

    @diagnose.bedienschritt("Angebots-PDF")    # C-2026-009 Phase 7: Rechnungen je Bedienschritt
    def angebot_pdf(self, oeffnen=True, daten=None, hinweis=True):
        """Angebots-PDF schreiben (oeffnen=False: nicht anzeigen), im Versandverlauf als „erstellt“ merken (kein
        Versand). daten = {} bekommt 'netto'. hinweis: Hinweisleiste „Als verschickt markieren“ (nicht beim Mailweg,
        dort zählt die Bestätigung). Ergebnis: Pfad oder None."""
        if not self.nummer_endgueltig("Angebots-PDF"):
            return None
        if not any(position_aktiv(p) for p in self.positionen):
            self.f.meldung("Das Angebot hat keine Positionen.", fehler=True)
            return None
        # Angebots-Check (Plan A2/W7): eine Sammelrückfrage, nur wenn FEHLER oder WARNUNG offen sind
        if not self._vor_ausgabe(pruefen=not self.fremd(), weiter="Angebot erstellen"):
            return None
        if not self._freigabe_vor_pdf():        # Vier-Augen-Freigabe (Vorschlag H2), Vorgabe aus
            return None
        uebergangen = self.check_uebergangen
        ang = self.angebot_daten()
        if ang is None:
            return None
        if ang.get("alternativen_fehlen"):     # C-2026-007 P5: nie still weglassen
            self.f.meldung(f"Alternative {', '.join(ang['alternativen_fehlen'])} ohne Preis (Fehler im Rechenlauf): "
                           "nicht im Angebot. Rechtsklick › Alternativen zeigt den Grund.", fehler=True)
        ang_pdf = self._pdf_sprache(ang)
        k_zeilen, k_summen = self._rechnung()       # schon gerechnet (angebot_daten), nur für die Schutzprüfung
        schreiben, schutz = self._geschuetzt("Angebot", lambda p: pdf.angebot_pdf(p, self.kopf, ang_pdf, self.einst),
                                             ang_pdf, k_zeilen, k_summen)
        pfad = self._schreiben("Angebot", self._ziel("Angebot", ".pdf"), schreiben, oeffnen, vorschau=True)
        if daten is not None:
            daten["netto"] = ang.get("netto")
        if pfad is not None and not self.fremd():     # Angebot eines Kollegen: nur ansehen, nichts festschreiben
            self.preise_festschreiben()
            # PDF und Versand getrennt (Patrick 11.12.2026): Eintrag „Dokument erstellt“ (art pdf), kein Versand,
            # der Vorgang bleibt; verschickt wird mit „Als verschickt markieren“, bestätigter Mail oder Fertigstellen
            eintrag = dict(art=angebot_mail.PDF_ART, datum=datetime.date.today().isoformat(), netto=ang["netto"],
                           datei=Path(pfad).name, zeit=datetime.datetime.now().isoformat(timespec="minutes"))
            zeilen, _ = self._rechnung()        # Preis je kg je Position für die Plausibilität späterer Angebote
            eintrag["kennwerte"] = plausibel.kennwerte(self.positionen, zeilen, self.k)
            if uebergangen:
                eintrag["check"] = uebergangen
            if schutz.get("freigabe"):
                eintrag["schutz"] = schutz["freigabe"]
            self.db.versand_merken(self.id, eintrag)
            # self.kopf bleibt wie bisher unverändert: der Versandverlauf rechnet nicht mit, ein geänderter Kopf würde
            # nur den Merker der Kalkulation verwerfen (nächstes PDF rechnete neu, Messung 11.12.2026)
            self.akte_automatisch()     # Angebotsakte 18.11.2026: Kunden- und internes Dokument mit erneuern
            if hinweis and (self.db.angebot(self.id) or {}).get("vorgang") in (None, "", "Entwurf"):
                self.f.meldung(f"Angebot {self.kopf.get('nummer') or ''} als PDF erstellt, noch nicht verschickt.",
                               aktion=("Als verschickt markieren", self.als_verschickt_markieren))
        return pfad

    def als_verschickt_markieren(self, datei=None):
        """Hinweisleiste nach dem PDF bzw. Menü: Angebot ist verschickt (Post, ERP, eigene Mail). Vorgang Entwurf ->
        Verschickt, Eintrag ohne art mit markiert, Zeit, Kürzel und dem zuletzt erstellten PDF (Netto); zählt als
        Versand. Schon verschickt, beauftragt oder abgelehnt: nichts (keine doppelte Buchung). Ergebnis: True."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Als verschickt markieren nur für eigene Angebote.", fehler=True)
            return False
        a = self.db.angebot(self.id) or {}
        if a.get("vorgang") not in (None, "", "Entwurf"):
            self.f.meldung(f"Angebot {a.get('nummer') or ''} ist schon {a.get('vorgang')}.")
            return False
        pdfs = [v for v in a.get("versand") or () if isinstance(v, dict) and v.get("art") == angebot_mail.PDF_ART]
        letzte = pdfs[-1] if pdfs else {}
        jetzt = datetime.datetime.now()
        self.db.versand_merken(self.id, dict(datum=jetzt.date().isoformat(), zeit=jetzt.isoformat(timespec="minutes"),
                                             netto=letzte.get("netto"), datei=datei or letzte.get("datei"),
                                             markiert=True, wer=self._wer_kuerzel()))
        angebot_mail.vorgang_verschickt(self.db, self.id)
        self.kopf["versand"] = (self.db.angebot(self.id) or {}).get("versand") or []
        self.kopf["vorgang"] = "Verschickt"
        self.f.angebote.neu_laden()
        self._versand_anzeigen()
        self.f.meldung(f"Angebot {a.get('nummer') or ''}: als verschickt markiert.")
        return True

    def angebot_mail(self, dialog=None, ausfuehren=None):
        """Angebot per E-Mail (Vorschlag V1, 31.10.2026): Angebots-PDF erstellen, dann Fenster mit Empfänger, Betreff
        und Text; „In Outlook öffnen“ (als Antwort auf die Anfrage-Mail, wenn sie als .msg im Angebotsordner liegt)
        oder E-Mail-Datei. Vermerk im Versandverlauf (art 'mail'). dialog(d) bedient das Fenster statt exec,
        ausfuehren ersetzt den Outlook-Aufruf (Tests)."""
        from . import angebot_mail
        from . import mail as mail_
        from .angebot_mail_dialog import AngebotMailDialog
        if self.fremd():
            self.f.meldung("Angebot per E-Mail nur für eigene Angebote.", fehler=True)
            return None
        daten = {}
        pfad = self.angebot_pdf(oeffnen=False, daten=daten, hinweis=False)
        if pfad is None:
            return None
        try:
            ordner = self.f.angebot_ordner(self.kopf)
        except OSError:
            ordner = Path(pfad).parent
        anfrage = None
        from . import anfragen_akten
        for p in angebot_mail.anfrage_mails(ordner) + [anfragen_akten.anfrage_mail(self.db, self.id)]:
            m = mail_.lesen(p) if p else None      # Paket 5: sonst die Original-Mail aus der Anfrage
            if m is not None:                       # intern weitergeleitet: neue Mail an den Kunden (19.11.2026)
                try:
                    from . import anfragen as _anf
                    m = angebot_mail.anfrage_sicher(m, _anf.eigene_domains(self.db),
                                                    self.db.einstellung("briefkopf_1") or "")
                except Exception as fehler:           # noqa: BLE001
                    protokoll.warnung(f"Angebot: Anfrage-Mail nicht geprüft ({type(fehler).__name__}: {fehler})")
                anfrage = (p, m)
                break
        from . import ausgabe as _ausgabe        # OFFER-018: Gültigkeit nach Werkstoff-Kategorie wie im PDF
        einst = dict(self.einst, gueltigkeit=_ausgabe.gueltigkeit_tage(self.einst, self.positionen, self.k))
        d = AngebotMailDialog(self, self.kopf, self.db.kunde(self.kopf.get("kundennr")), einst, pfad, anfrage,
                              self._ziel("Angebot E-Mail", ".eml"), self.f.datei_oeffnen, ausfuehren,
                              netto=daten.get("netto"))
        (dialog(d) if dialog else d.exec())
        if d.eintrag:
            self.db.versand_merken(self.id, d.eintrag)
            self.kopf["versand"] = (self.db.angebot(self.id) or {}).get("versand") or []
            # Versandstatus (02.12.2026): nur vorbereitet, die Anfrage bleibt offen bis zur Bestätigung
            offen = anfragen_akten.angebot_vorbereitet(self.db, self.id, self.kopf.get("nummer") or "",
                                                       d.eintrag.get("an", ""), d.eintrag.get("status", ""),
                                                       d.eintrag.get("kennung", ""))
            if offen:
                d.meldung = (d.meldung + " " if d.meldung else "") + \
                    f"Anfrage {', '.join(offen)} wird nach dem bestätigten Versand erledigt."
            self._versand_anzeigen()
        if d.meldung:
            self.f.meldung(d.meldung)
        return d

    def _versand_anzeigen(self):
        """Hinweis „Versand bestätigen“ im Kopfband und Anfragen-Seite nach einer Änderung des Versandstatus."""
        band = getattr(self, "kopfband", None)
        if band is not None and hasattr(band, "versand_setzen"):
            band.versand_setzen(self.kopf.get("versand"))
        s = getattr(self.f, "anfragen_seite", None)
        if s is not None:
            s.neu_laden()

    def versand_bestaetigen(self, gesendet=True, kennung=None, frage=None):
        """Versand der vorbereiteten Angebots-Mail bestätigen (gesendet) oder als nicht gesendet markieren. kennung:
        Mail-Eintrag (Vorgabe: der neueste offene). frage(eintrag) -> True/False/None ersetzt die Rückfrage (Tests);
        ohne frage und ohne kennung fragt das Programm. Ergebnis: der geänderte Eintrag oder None."""
        from . import angebot_mail
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Versand bestätigen nur für eigene Angebote.", fehler=True)
            return None
        offen = angebot_mail.offene((self.db.angebot(self.id) or {}).get("versand"))
        if not offen:
            self.f.meldung("Keine Angebots-Mail mit offenem Versandstatus.")
            return None
        v = next((x for x in offen if x.get("kennung") == kennung), None) if kennung else offen[-1]
        if v is None:
            return None
        if frage is not None:
            gesendet = frage(v)
        elif kennung is None and not self.f.stumm:
            gesendet = self._versand_frage(v)
        if gesendet is None:
            return None
        neu = angebot_mail.bestaetigen(self.db, self.id, v["kennung"], bool(gesendet), wer=self._wer_kuerzel())
        if neu is None:
            return None
        self.kopf["versand"] = (self.db.angebot(self.id) or {}).get("versand") or []
        t = ("Versand bestätigt: " if gesendet else "Als nicht gesendet markiert: ") + angebot_mail.verlauf_text(neu)
        if gesendet and neu.get("anfragen"):
            t += f" Anfrage {', '.join(neu['anfragen'])} ist damit erledigt."
        if gesendet:                    # Einzelangebot einer Stufe: Anfrage des Hauptangebots bleibt offen (E11)
            from .staffel_einzelangebot import anfrage_hinweis
            h = anfrage_hinweis(self.kopf)
            if h:
                t += " " + h
        self.f.meldung(t)
        self._versand_anzeigen()
        return neu

    def _versand_frage(self, v):
        from . import angebot_mail
        box = QMessageBox(self)
        box.setWindowTitle("Versand bestätigen")
        box.setText(f"Wurde diese E-Mail in Outlook gesendet?\n\n{angebot_mail.verlauf_text(v)}"
                    + (f"\nBetreff: {v['betreff']}" if v.get("betreff") else ""))
        box.setInformativeText("Das Programm sendet nie selbst. Erst nach der Bestätigung zählt das Angebot als per "
                               "E-Mail verschickt und die Anfrage wird erledigt.")
        ja = box.addButton("Ja, gesendet", QMessageBox.AcceptRole)
        nein = box.addButton("Nicht gesendet", QMessageBox.DestructiveRole)
        box.addButton("Abbrechen", QMessageBox.RejectRole)
        box.exec()
        return True if box.clickedButton() is ja else False if box.clickedButton() is nein else None

    def _wer_kuerzel(self):
        try:
            from . import anfragen_akten
            return anfragen_akten.kuerzel(self.db)
        except Exception:       # noqa: BLE001
            return ""

    def auftragsbestaetigung_pdf(self, abweichung_ok=None):
        """Auftragsbestätigung als PDF (Plan 29.10.2026 1c): Layout und Preise des Angebots (festgeschrieben),
        bestellte Mengen ohne Staffelpreise, Bestellnummer und Liefertermin aus „Beauftragt“. Noch nicht beauftragt:
        Rückfrage, dann Vorgang Beauftragt. Weicht die Summe vom zuletzt verschickten Angebot ab, fragt das Programm
        nach (abweichung_ok: Antwort ohne Fenster). Vermerk im Versandverlauf (art 'ab') mit der AB-Nummer."""
        if self.fremd():
            self.f.meldung("Auftragsbestätigungen nur für eigene Angebote.", fehler=True)
            return None
        if not self.nummer_endgueltig("Auftragsbestätigung"):
            return None
        if not any(position_aktiv(p) for p in self.positionen):
            self.f.meldung("Das Angebot hat keine Positionen.", fehler=True)
            return None
        kopf = self.db.angebot(self.id) or {}
        if kopf.get("vorgang") != "Beauftragt":
            if self.f.stumm:
                self.f.meldung("Auftragsbestätigung: das Angebot ist noch nicht beauftragt.", fehler=True)
                return None
            if not bausteine.entscheiden(self, "Auftragsbestätigung", "Das Angebot ist noch nicht beauftragt.\n\nJetzt "
                                         "als beauftragt markieren (Bestellnummer und Liefertermin) und die "
                                         "Auftragsbestätigung erstellen?", ja="Erstellen", nein="Abbrechen"):
                return None
            if not self.f.angebote.vorgang_setzen("Beauftragt", angebot_id=self.id):
                return None
            kopf = self.db.angebot(self.id) or {}
        if not self._vor_ausgabe(weiter="Auftragsbestätigung erstellen"):
            return None
        ang = self.angebot_daten(staffeln=False, alternativen=False)
        if ang is None:
            return None
        verschickt = [e for e in kopf.get("versand") or () if angebot_mail.angebots_pdf(e)
                      and e.get("netto") is not None]
        if verschickt and abs(verschickt[-1]["netto"] - ang["netto"]) > 0.005:
            frage = (f"Die Summe weicht vom zuletzt verschickten Angebot ab:\n\nAngebot "
                     f"{ausgabe.datum_text(verschickt[-1].get('datum'))}: {ausgabe.euro_text(verschickt[-1]['netto'])} € "
                     f"netto\nAuftragsbestätigung: {ausgabe.euro_text(ang['netto'])} € netto\n\nTrotzdem erstellen?")
            if abweichung_ok is None:
                abweichung_ok = not self.f.stumm and bausteine.entscheiden(
                    self, "Auftragsbestätigung", frage, ja="Erstellen",
                                                                                   nein="Abbrechen")
            if not abweichung_ok:
                return None
        try:
            nr = angebotsnummern.ab_nummer(self.db, kopf)
        except OSError as e:
            bausteine.warnen(self, "Auftragsbestätigung", f"Keine AB-Nummer: {fehler_text(e)}")
            return None
        # Liefertermin passend zur Lieferbedingung (F4a): frei Haus = Ankunft beim Kunden, sonst ab Werk
        from . import frachtzeit
        lz = frachtzeit.fuer_angebot(self.db, kopf)
        aw, fh = frachtzeit.termine(self.db, kopf, lz)
        termin = (fh if lz.frei_haus else aw) or aw
        ab = dict(nummer=nr, datum=datetime.date.today().isoformat(), bestellung=kopf.get("auftragsnr"),
                  liefertermin=termin.isoformat() if termin else None, lieferart=frachtzeit.art(lz),
                  text=self.einst.get("ab_text") or "")
        if englisch.aktiv(self.kopf):           # OFFER-015: englischer AB-Text, leer = der deutsche
            ab["text"] = str(self.einst.get("ab_text_en") or "").strip() or ab["text"]
        ang_pdf = self._pdf_sprache(ang)
        k_zeilen, k_summen = self._rechnung()       # schon gerechnet (angebot_daten), nur für die Schutzprüfung
        schreiben, schutz = self._geschuetzt(
            "Auftragsbestätigung", lambda p: pdf.auftragsbestaetigung_pdf(p, self.kopf, ang_pdf, self.einst, ab),
            dict(ang_pdf, ab_text=ab.get("text")), k_zeilen, k_summen)
        pfad = self._schreiben("Auftragsbestätigung", self._ziel("Auftragsbestätigung", ".pdf"), schreiben,
                               vorschau=True)
        if pfad is not None:
            self.db.versand_merken(self.id, dict(art="ab", datum=ab["datum"], nummer=nr, netto=ang["netto"],
                                                 datei=Path(pfad).name,
                                                 **({"schutz": schutz["freigabe"]} if schutz.get("freigabe") else {})))
            self.kopf["versand"] = (self.db.angebot(self.id) or {}).get("versand")
            self.f.meldung(f"Auftragsbestätigung {nr} erstellt.")
        return pfad

    def reklamation_erfassen(self, dialog=None):
        """Reklamation zu diesem Auftrag (reklamation_dialog.erfassen); die Nachkalkulation zeigt die Kosten gleich
        mit und speichert sie, wenn schon Ist-Werte erfasst sind. Ergebnis: id oder None."""
        from . import reklamation_dialog
        i = reklamation_dialog.erfassen(self.f, self.id, self, dialog)
        if i is not None:
            self._nachkalk.neu_laden()
            if self.kopf.get("nachkalkulation") and not self.db.nur_lesen:
                self._nachkalk._speichern()
        return i

    def etiketten_pdf(self, dialog=None, schritt=""):
        """Etiketten mit QR-Code je Position (etiketten_dialog.drucken). Ergebnis: Pfad oder None."""
        if not self.nummer_endgueltig("Etiketten"):
            return None
        from . import etiketten_dialog
        return etiketten_dialog.drucken(self.f, self.id, self, dialog, schritt=schritt)

    def preise_festschreiben(self):
        """Materialpreise und Schneiddaten, mit denen das Angebot gerade rechnet, im Angebot speichern (nach dem
        Angebots-PDF). Schon festgeschriebene Werte bleiben, neue Profile, Werkstoffe und Oberflächen kommen dazu."""
        pb = rechnen.preisbasis_aus(self.kopf, self.positionen, self.k, self.tabellen)
        # Nettosumme und Datum des verschickten Angebots: spätere Änderungen zeigt die Übersicht als Abweichung
        verkauf = self._verkauf()
        pb["verschickt"] = dict(netto=round(verkauf, 2), datum=pb["datum"]) if verkauf is not None else None
        alt = self.kopf.get("preisbasis")
        if isinstance(alt, dict) and rechnen.preisbasis_gleich(alt, pb) and alt.get("verschickt") == pb["verschickt"]:
            return
        self.db.preisbasis_speichern(self.id, pb)
        self.neu_laden()

    def preise_aktualisieren(self):
        """Festgeschriebene Preise auf die aktuellen Stammdaten setzen: ohne Rückfrage, mit „Rückgängig“ und der
        Liste der Abweichungen im Bericht (Plan Bedienung B2)."""
        abw = rechnen.preisbasis_abweichung(self.kopf, self.k_aktuell, self.tabellen_aktuell)
        vorher = self._verkauf()
        self.db.preisbasis_speichern(self.id, None)
        self.neu_laden()
        self.rueckgaengig_anbieten(
            f"Aktuelle Materialpreise und Schneiddaten übernommen. {preis_aenderung(vorher, self._verkauf())}",
            bericht=("Aktuelle Preise übernehmen", "Geänderte Preisgrundlagen:\n" + "\n".join(abw) + "\n\nEin bereits "
                     "verschicktes Angebots-PDF bleibt unverändert; erst das nächste Angebots-PDF schreibt die neuen "
                     "Preise wieder fest."))
        return True

    @diagnose.bedienschritt("Werkstatt-PDF")    # C-2026-009 Phase 7: Rechnungen je Bedienschritt
    def werkstatt_pdf(self, gruppe=None):
        """Werkstattpapiere als PDF; gruppe = Abmessung aus dem Material-Fenster (rechnen.material_abmessungen): nur
        deren Stangen, Datei '<Nr> Werkstattpapiere <Profil>'."""
        if not self._vor_ausgabe():
            return None
        nur_bg = not (self.ergebnis and self.ergebnis["stangen"]) and baugruppe.baugruppen(self.positionen) and \
            not any(not kein_laserteil(p) for p in self.positionen)        # nur Baugruppen und Zukaufteile
        if not nur_bg and (not self.ergebnis or not self.ergebnis["stangen"]):
            self.f.meldung("Der Schnittplan ist leer. Bitte zuerst optimieren.", fehler=True)
            return None
        erg = self.ergebnis if self.ergebnis else rechnen.optimieren(self.kopf, self.positionen, self.k, self.tabellen,
                                                                     self.einst)
        name = "Werkstattpapiere"
        if gruppe is not None:
            erg = dict(erg, stangen=[s for s in erg["stangen"] if abmessung.gruppe_der_stange(s) == gruppe["gruppe"]])
            name += f" {gruppe['profil']}"
        wp = ausgabe.werkstatt(self.kopf, self.positionen, erg, self.k, self.tabellen)
        liege = rechnen._n(self.db.einstellung("liegezeit_tage"))
        if liege > 0:                   # CALC-009: Arbeitsplan der Positionen mit Zusatzarbeiten
            from . import angebot_mehr
            plan = []
            for i, p in enumerate(self.positionen):
                schritte, tage = angebot_mehr.arbeitsplan(p, self.tabellen, liege)
                if len(schritte) > 1 and rechnen._n(p.get("stueck")) > 0:
                    plan.append(dict(werkstoff=f"Pos. {p.get('pos')} {p.get('artikel') or ''}".strip(),
                                     text="Arbeitsplan: " + angebot_mehr.arbeitsplan_text(schritte, tage), zeilen=[i]))
            wp = dict(wp, hinweise=list(wp.get("hinweise") or []) + plan)
        if gruppe is not None:          # nur der Schnittplan dieser Abmessung: ohne Zukaufteile und Schweißpläne
            wp = dict(wp, zukaufteile=[], schweissplan=[])
        elif self.kopf.get("vorgang") == "Beauftragt" and self.f.versand_an() and \
                self.db.einstellung("palettenschein_werkstatt") == "ja":
            from . import palettenschein        # Palettenscheine hinten anhängen (Plan Palettenbegleitschein F8a)
            z = palettenschein.zusammenstellen(self.db, self.id)
            wp = dict(wp, palettenscheine=palettenschein.seiten(z["kopf"], z["schein"], z["packliste"], z["gruppen"]))
        if gruppe is None:              # Montageblätter der Sätze und Baugruppen mit Steckverbindungen (A7)
            wp = dict(wp, montage=self.montageblaetter())
        wp = dict(wp, freigabe=self.freigabe_stand())
        from . import kundenhinweis     # Plan PROfirst G1: Kundenhinweis oben, wenn am Kunden gewünscht
        wp["kundenhinweis"] = kundenhinweis.fuer_werkstatt(self.db, self.kopf)
        aktuell = self.stand_optimierung() == "aktuell"
        return self._schreiben("Werkstattpapiere", self._ziel(name, ".pdf"),
                               lambda p: pdf.werkstatt_pdf(p, self.kopf, wp, aktuell, self.einst))

    def freigabe_stand(self):
        """Freigegebener Auftragsstand für die Werkstattpapiere (fertigung.stand_text) mit Positionen und stabilen IDs;
        None ohne Freigabe."""
        from . import fertigung
        if not self.f.fertigung_an():
            return None
        text, warnung = fertigung.stand_text(self.db, self.id, self.db.angebot(self.id), self.db.positionen(self.id))
        if not text:
            return None
        return dict(text=text, warnung=warnung, positionen=[
            dict(id=p["id"], pos=p.get("pos"), artikel=p.get("artikel"), bezeichnung=p.get("bezeichnung"),
                 stueck=p.get("stueck")) for p in self.positionen])

    def montageblaetter(self):
        """Montageblätter der Werkstattpapiere (A7): je Schweißbaugruppe und je Satz mit Steckverbindungen und Stößen
        aus der STEP-Datei die Montagefolge (steck_montage.montage_folge) mit Titel."""
        from . import satz3d, steck_montage as sm
        from .ansicht3d import entpacken
        roh = self.db.netze(self.id)
        netze = {}

        def netz(pid):
            if pid not in netze:
                netze[pid] = entpacken(roh.get(pid)) or {}
            return netze[pid]
        out = []

        def blatt(titel, idx, daten, stoesse):
            verb = satz3d.verbindungen_laden(daten, self.positionen, idx)
            if not verb or not stoesse:
                return
            pos = {self.positionen[i]["id"]: self.positionen[i] for i in idx}
            f = sm.montage_folge(pos, verb, stoesse, {pid: netz(pid) for pid in pos if pid in roh})
            if f:
                out.append(dict(f, titel=titel))
        for bg_id, (i, bg) in baugruppe.baugruppen(self.positionen).items():
            p = self.positionen[i]
            blatt(f"Schweißbaugruppe Pos. {p.get('pos') or ''} {baugruppe.name(p, bg)}",
                  baugruppe.teile(self.positionen, bg_id), bg, bg.get("stoesse"))
        satz_daten = self.db.satz_daten(self.id)
        for satz in satz3d.saetze(self.positionen):
            daten = satz_daten.get(satz) or {}
            blatt(f"Satz {satz}", satz3d.satz_teile(self.positionen, satz), daten, daten.get("stoesse"))
        return out

    @diagnose.bedienschritt("Kalkulations-PDF")    # C-2026-009 Phase 7: Rechnungen je Bedienschritt
    def kalkulation_pdf(self):
        if not self._vor_ausgabe():
            return None
        zeilen, summen = self._rechnung()
        aktuell = self.stand_optimierung() == "aktuell"
        material = rechnen.material_abmessungen(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen)
        muster = ausgabe.werkstatt(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen)["muster"] \
            if self.ergebnis and self.ergebnis.get("stangen") else None
        # Kalkulations-PDF 30.10.2026: gespeicherte Staffeln (nicht neu rechnen), Warnungen der Preis-Gegenprobe,
        # Maschine für den Rechenweg des ermittelten Stundensatzes
        staffel = (self.kopf.get("staffelpreise") or {}).get("zeilen") if self.stufen else None
        plausi = plausibel.punkte(self.positionen, zeilen, summen, self.k, self._preis_vergleich(),
                                  getattr(self, "_preis_fein_cache", None))
        maschine = self.k.maschinen.get(self.kopf.get("maschine"))
        from . import co2, funktionen
        bilanz = co2.angebot(self.kopf, self.positionen, zeilen, self.k, self.einst) \
            if funktionen.an("funktion_co2", self.db) else None
        from . import bearbeitung       # Plan X1: jede Bearbeitung mit Zeit und Kosten
        bearb = []
        with rechnen.merker():      # Kopf je Liste einmal darstellen (C-2026-009 B-05)
            for p, z in zip(self.positionen, zeilen):
                try:
                    bearb.append((p.get("pos"), bearbeitung.fuer_position(p, z, self.kopf, self.k, self.tabellen)))
                except Exception:       # nie am PDF scheitern: die Position fehlt dann in der Liste
                    protokoll.warnung("Kalkulations-PDF: Bearbeitungsliste einer Position übersprungen")
        # Vertrauensstatus der Fracht wie im Angebot: mit Positionen (Gewicht, Maße, Packplan), C-2026-004 P2
        from . import fracht_angebot
        from .angebot import aktiv as position_aktiv
        werte = [rechnen.position_werte(p, self.kopf, self.k, self.tabellen) if position_aktiv(p) else None
                 for p in self.positionen]
        summen = dict(summen, fracht_status=fracht_angebot.vertrauen(self.kopf, self.positionen, werte))
        return self._schreiben("Kalkulation", self._ziel("Kalkulation", ".pdf"),
                               lambda p: pdf.kalkulation_pdf(p, self.kopf, zeilen, summen, self.einst, aktuell,
                                                             material, muster, self.k.profile,
                                                             rechnen.laser_hinweise(self.positionen, self.k),
                                                             positionen=self.positionen, staffel=staffel,
                                                             plausi=plausi, maschine=maschine, co2=bilanz,
                                                             bearbeitungen=bearb,
                                                             punkte=getattr(self, "_check_punkte", None),
                                                             ek=ek_anzeige.sichtbar(self.db)))

    def pruefplan_pdf(self, erstmuster=None):
        """Prüfplan / Messprotokoll (Vorschlag S1): je Rohrlaserteil die Sollmaße aus der STEP bzw. dem Schneidweg-
        Rechner mit Toleranz und leerer Ist-Spalte. erstmuster: True = Zusatzarbeit „Erstmusterprüfung“ an die erste
        Position hängen, False = nicht, None = fragen (wenn ein Preis eingestellt ist)."""
        from . import pruefplan
        teile = pruefplan.positionen(self.positionen)
        if not teile:
            self.f.meldung("Prüfplan: keine Rohrlaserteile mit Länge im Angebot.", fehler=True)
            return None
        preis = rechnen._n(self.db.einstellung("erstmuster_preis"))
        schon = any(z.get("name") == pruefplan.ZUSATZ for p in self.positionen for z in rechnen.zusatz_liste(p))
        def eintragen():
            vorher = self._verkauf()
            pruefplan.zusatz_eintragen(self.db, teile[0], preis)
            self.neu_laden()
            self.f.meldung("Erstmusterprüfung eingetragen. "
                           + (preis_aenderung(vorher, self._verkauf()) if vorher is not None else ""))
        if erstmuster and preis > 0 and not schon:
            eintragen()
        pfad = self._schreiben("Prüfplan", self._ziel("Pruefplan", ".pdf"),
                               lambda p: pruefplan.pdf(p, self.kopf, self.positionen, self.einst
                                                       | {"pruef_toleranz": self.db.einstellung("pruef_toleranz")},
                                                       self.k.profile))
        # R11 (Patrick 07.11.2026): keine Rückfrage mehr, Hinweis mit Knopf „Übernehmen“
        if pfad and erstmuster is None and preis > 0 and not schon and not self.fremd() and not self.db.nur_lesen:
            self.f.meldung(f"Prüfplan erstellt. Erstmusterprüfung ({rechnen.zahl(preis, 2)} € je Angebot) ist noch "
                           "nicht im Angebot; „Übernehmen“ hängt sie als Zusatzarbeit an die erste Position.",
                           aktion=("Übernehmen", eintragen))
        return pfad

    def fuellteile(self):
        """Plan PROfirst H3: Füllteile für freie Stangenenden vorschlagen (nie einplanen). Ergebnis: Vorschläge."""
        from . import fuellteile
        liste = fuellteile.liste_lesen(self.db.einstellung(fuellteile.EINSTELLUNG))
        if not liste:
            self.f.meldung("Füllteile: keine eingetragen (Einstellungen → Lager → Füllteile).", fehler=True)
            return []
        if not self.ergebnis or not self.ergebnis.get("stangen"):
            self.f.meldung("Der Schnittplan ist leer. Bitte zuerst optimieren.", fehler=True)
            return []
        m = rechnen.maschine(self.kopf, self.k) or {}
        v = fuellteile.vorschlaege(self.ergebnis, liste, rechnen._n(m.get("schnittverlust")))
        self.f.meldung(fuellteile.text(v))
        return v

    def abwicklung_drucken(self, zeile=None, pfad=None):
        """Plan PROfirst I4: Abwicklung der markierten Rohrposition 1:1 auf A4 mit Passmarken und Koordinatenliste.
        Ergebnis: Pfad oder None."""
        from . import abwicklung_druck, stangen_abwicklung
        if zeile is None:
            zeilen = self._markierte_zeilen() if hasattr(self, "_markierte_zeilen") else []
            zeile = zeilen[0] if zeilen else None
        if zeile is None or not 0 <= zeile < len(self.positionen):
            self.f.meldung("Abwicklung 1:1: bitte eine Rohrposition markieren.", fehler=True)
            return None
        p = self.positionen[zeile]
        profil = stangen_abwicklung.profil_funktion(self.kopf, self.k)(p)
        name = f"Abwicklung Pos {p.get('pos') or ''} {p.get('artikel') or ''}".strip()
        ziel = Path(pfad) if pfad else self._ziel(name, ".pdf")
        try:
            return self._schreiben("Abwicklung 1:1", ziel, lambda q: abwicklung_druck.schreiben(
                q, p, profil, f"Pos. {p.get('pos') or ''} {p.get('artikel') or ''}".strip()), oeffnen=not pfad)
        except ValueError as e:
            self.f.meldung(str(e), fehler=True)
            return None

    def teilebilder(self, ordner=None):
        """Plan PROfirst G4: PNG der 3D-Ansicht je Position im Angebotsordner (teilebilder.py). Ergebnis: Ordner oder
        None (keine Position mit 3D-Ansicht)."""
        from . import ausgabe as _ausgabe, teilebilder
        try:
            ziel = Path(ordner) if ordner else self.f.angebot_ordner(self.kopf) / _ausgabe.dateiname(self.kopf,
                                                                                                   "Teilebilder")
            bericht = teilebilder.schreiben(ziel, self.positionen, self.db.netze(self.id))
        except OSError as e:
            bausteine.warnen(self, "Teilebilder", f"Der Ordner lässt sich nicht schreiben:\n{fehler_text(e)}")
            return None
        self.f.meldung(teilebilder.text(bericht), fehler=not bericht["dateien"])
        return ziel if bericht["dateien"] else None

    def cam_paket(self, ordner=None):
        """Übergabe an CAM (Vorschlag S4, cam_paket.py): Ordner neben den Angebotsdateien mit STEP je Position,
        Stückliste (CSV) und Schnittplan. ordner = Zielordner (Tests). Ergebnis: Ordner oder None."""
        from . import cam_paket
        if not self._vor_ausgabe():
            return None
        try:
            ziel = Path(ordner) if ordner else self.f.angebot_ordner(self.kopf) / cam_paket.ordnername(self.kopf)
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                from .step_export import programmordner_von
                bericht = cam_paket.schreiben(ziel, self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen,
                                              self.einst, self.db.netze(self.id),
                                              programmordner=programmordner_von(self))
            finally:
                QApplication.restoreOverrideCursor()
        except OSError as e:
            bausteine.warnen(self, "Übergabe an CAM", f"Der Ordner lässt sich nicht schreiben:\n{fehler_text(e)}")
            return None
        self.f.meldung(cam_paket.text(bericht))
        if not self.f.stumm and not ordner:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ziel)))
        return ziel

    CSV_ARTEN = {"kopf": "Angebotskopf", "positionen": "Angebotspositionen", "baugruppen": "Schweissbaugruppen",
                 "stueckliste": "Stueckliste"}

    def csv_export(self, art="alle", ordner=None):
        """CSV-Export als einzelne Dateien ('<Nr> Angebotskopf.csv', '<Nr> Angebotspositionen.csv', mit Baugruppen
        '<Nr> Schweissbaugruppen.csv'); art 'alle', 'kopf' oder 'positionen'. Den Ordner wählt der Bediener (Start:
        zuletzt gewählter Ordner, sonst Ordner des Angebots); ordner setzt ihn ohne Dialog, ohne Rückfragen (stumm)
        gilt der Ordner des Angebots. Der Export wird im Versandverlauf vermerkt (Schritt „Verschickt“ erst danach
        grün). Ergebnis: Liste der Pfade (art 'alle') bzw. Pfad, None bei Abbruch oder Fehler."""
        def fehler(text):
            QApplication.restoreOverrideCursor()
            if self.f.stumm:
                self.f.meldung("CSV-Export: " + text.replace("\n", " "), fehler=True)
            else:
                bausteine.warnen(self, "CSV-Export", text)
            return None

        if not self._vor_ausgabe():
            return None
        if not any(position_aktiv(p) for p in self.positionen):
            return fehler("Das Angebot hat keine Positionen.")
        try:
            angebot_ordner = self.f.angebot_ordner(self.kopf)
        except OSError as e:
            return fehler(f"Der Ordner des Angebots lässt sich nicht anlegen:\n{e}")
        if ordner is None and not self.f.stumm:
            zuletzt = self.db.einstellung("csv_ordner")
            start = zuletzt if zuletzt and Path(zuletzt).is_dir() else str(angebot_ordner)
            ordner = QFileDialog.getExistingDirectory(self, "CSV-Export: Ordner wählen", start)
            if not ordner:
                return None
            self.db.einstellung_setzen("csv_ordner", ordner)
        ziel = Path(ordner) if ordner else angebot_ordner
        QApplication.setOverrideCursor(Qt.WaitCursor)
        geschrieben = []
        try:
            zeilen, summen = self._rechnung()
            bearbeiter = self.kopf.get("bearbeiter")
            pf = export.format_von(self.db.einstellung(export.CSV_FORMAT)) == export.PROFIRST
            kopfzeile, pos_zeilen = export.daten(
                self.kopf, self.positionen, self.ergebnis, zeilen, summen, self.k, self.tabellen, self.einst,
                kunde=self.db.kunde(self.kopf.get("kundennr")),
                ersteller=teilen.mitarbeiter(self.db, bearbeiter).get("name") if bearbeiter else None,
                als_satz=pf and self.db.einstellung(export.CSV_SATZ_ZEILE) != "nein")
            arten = ["kopf", "positionen"] if art == "alle" else [art]
            bg_zeilen = export.baugruppen_zeilen(self.positionen, zeilen) if art == "alle" else None
            if bg_zeilen:
                arten.append("baugruppen")
            if pf:          # wie PROfirst (Patrick 20.11.2026): <Nr>.CSV und <Nr>_HEADER.CSV, Windows-1252
                pf_kopf, pf_pos = export.profirst(self.kopf, kopfzeile, pos_zeilen,
                                                  self.db.kunde(self.kopf.get("kundennr")))
                pos_name, kopf_name = export.profirst_dateinamen(self.kopf)
            for a in arten:
                pfad = ziel / (ausgabe.dateiname(self.kopf, self.CSV_ARTEN[a]) + ".csv")
                if pf and a == "kopf":
                    pfad = ziel / kopf_name
                    export._sicher_schreiben(pfad, export.profirst_bytes(export.KOPF_SPALTEN, [pf_kopf]))
                elif pf and a == "positionen":
                    pfad = ziel / pos_name
                    export._sicher_schreiben(pfad, export.profirst_bytes(export.POSITION_SPALTEN, pf_pos))
                elif a == "kopf":
                    export.kopf_csv(pfad, kopfzeile)
                elif a == "positionen":
                    export.positionen_csv(pfad, pos_zeilen)
                elif a == "stueckliste":        # ASM-003: Stückliste je Satz/Schweißbaugruppe
                    export.stueckliste_csv(pfad, export.stueckliste_zeilen(self.kopf, self.positionen, self.k,
                                                                           self.tabellen))
                else:
                    export.baugruppen_csv(pfad, bg_zeilen)
                geschrieben.append(pfad)
        except PermissionError:
            return fehler(f"Die Datei konnte nicht gespeichert werden:\n{pfad}\n\n"
                          "Ist sie noch in einem anderen Programm geöffnet?")
        except (OSError, ValueError) as e:
            return fehler(f"Der Export ist nicht gelungen:\n{ziel}\n\n{e}")
        QApplication.restoreOverrideCursor()
        if not self.db.nur_lesen and not self.fremd():      # Vermerk für die Schrittanzeige (Patrick 24.10.2026)
            self.db.versand_merken(self.id, dict(art="csv", datum=datetime.date.today().isoformat(),
                                                 datei=", ".join(p.name for p in geschrieben), ordner=str(ziel)))
            self.kopf["versand"] = (self.db.angebot(self.id) or {}).get("versand") or []
            self._schritte_setzen()
        self.f.meldung(f"CSV-Export gespeichert in {ziel}: " + ", ".join(p.name for p in geschrieben)
                       + f" ({len(pos_zeilen)} Positionen)")    # Einblendung (L14)
        return geschrieben if art == "alle" else geschrieben[0]

    def csv_kopf(self, ordner=None):
        return self.csv_export("kopf", ordner)

    def csv_positionen(self, ordner=None):
        return self.csv_export("positionen", ordner)

    def csv_stueckliste(self, ordner=None):
        return self.csv_export("stueckliste", ordner)

    # -------------------------------------------------------------- Material je Abmessung
    def material_einstellen(self, dialog=None):
        """Fenster 'Material …': Materialeinsatz und Materialwerte je Abmessung (Werkstoff, Oberfläche, Lieferlänge, Eigen-/
        Kundenmaterial, Meterpreis) und Handling Kundenmaterial; Änderungen werden an allen Positionen der Abmessung
        gespeichert und gehen so in die Kalkulation ein. Doppelklick und Kontextmenü öffnen die Zusatzfenster
        (abmessung_fenster.py); Schritte, die das Fenster schließen (zur Position, Positionen markieren, neu
        optimieren, 12-m-Vergleich, Materialanfrage), laufen danach (d.nachher, _material_nachher). dialog(d) bedient
        das Fenster statt exec (Tests). Ergebnis: Anzahl geänderter Abmessungen bzw. Werte oder None (nichts zu
        zeigen)."""
        from . import tempo
        from .meterpreis_dialog import MeterpreisDialog
        # Abschnitte für den Zeitwächter (Supportpaket 01.12.2026: einmal 51 s bis das Fenster stand, ohne Hinweis wo)
        with tempo.abschnitt("Material: Abmessungen rechnen"):
            gruppen = rechnen.material_abmessungen(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen)
        if not gruppen:
            self.f.meldung("Material: keine Position mit Profil und Werkstoff im Angebot.", fehler=True)
            return None
        ohne_plan = not self.ergebnis or not self.ergebnis.get("stangen")

        def laengen(g):
            with tempo.abschnitt("Material: Lieferlängen"):
                return [z["laenge"] for z in rechnen.lieferlaengen(g["profil"], g["werkstoff"], self.k, self.tabellen,
                                                                   auto=False) if rechnen._n(z.get("laenge")) > 0]
        with tempo.abschnitt("Material: Stand der Optimierung"):
            veraltet = not ohne_plan and self.stand_optimierung() != "aktuell"
        with tempo.abschnitt("Material: Fenster aufbauen"):
            d = MeterpreisDialog(self, gruppen, self.k, self.kopf, laengen, self.einst, veraltet=veraltet,
                                 ohne_plan=ohne_plan, seite=self)
        if not (dialog(d) if dialog else d.exec() == QDialog.Accepted):
            return 0
        n = len(d.aenderungen) + len(d.kopf_aenderungen) + (d.vorgaben is not None)
        if n:
            self._material_speichern(d)
        if d.nachher:
            self._material_nachher(*d.nachher)
        return n

    def _material_speichern(self, d):
        n = len(d.aenderungen) + len(d.kopf_aenderungen) + (d.vorgaben is not None)
        vorher = self._verkauf()
        if d.vorgaben is not None:      # von Hand vorgegebene Stangen (Patrick 26.10.2026)
            self.db.stangen_vorgabe_speichern(self.id, d.vorgaben)
        for g, felder in d.aenderungen:
            for pid in g["ids"]:
                for feld, wert in felder.items():
                    self.db.position_aendern(pid, feld, wert)
        for feld, wert in d.kopf_aenderungen.items():
            if feld == "rohrarten":         # Rohrart je Abmessung (JSON wie radien, Plan 6a)
                self.db.rohrarten_speichern(self.id, wert)
                self.kopf["rohrarten"] = wert or None
                continue
            self.db.angebot_aendern(self.id, feld, wert)
        self.neu_laden()
        plan = any(set(f) & {"werkstoff_id", "oberflaeche", "stange", "material_herkunft"} for _, f in d.aenderungen) \
            or "rohrarten" in d.kopf_aenderungen
        self.f.meldung(f"Material: {n} Änderung(en) gespeichert. {preis_aenderung(vorher, self._verkauf())}"
                       + (" Werkstoff, Lieferlänge, Oberfläche, Material oder Rohrart geändert: bitte neu optimieren." if plan else
                          " Vorgegebene Stangen geändert: bitte neu optimieren." if d.vorgaben is not None else ""))

    def _material_nachher(self, aktion, wert=None):
        """Schritt aus dem Material-Fenster, nachdem es geschlossen ist: 'position' (wert = Bezug ref), 'markieren'
        (wert = Abmessung: alle ihre Positionen markieren), 'optimieren', 'laengen' (wert = Indizes im Vergleich der
        Lieferlängen), 'anfrage' (wert = Abmessung). Ergebnis wie die aufgerufene Methode."""
        if aktion == "position":
            return self.zur_position(ref=wert)
        if aktion == "markieren":
            zeilen = [r for r, p in enumerate(self.positionen) if p.get("id") in set(wert["ids"])]
            if not zeilen:
                return None
            self.zur_position(zeile=zeilen[0])
            auswahl = self.pos_ansicht.selectionModel()
            for r in zeilen[1:]:
                auswahl.select(self.pos_modell.index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
            self.f.meldung(f"{wert['profil']}: {len(zeilen)} Position(en) markiert.")
            return zeilen
        if aktion == "datenbank":           # Bereich der Materialdatenbank (Seite Material) zeigen
            return self.material_bereich(wert)
        if aktion == "zuweisen":            # Materialübersicht mit dem Material dieser Abmessung, Ziel = dieses Angebot
            if not hasattr(self.f, "material_zeigen"):
                return None
            self._material_nachher("markieren", wert)
            return self.f.material_zeigen(dict(profil_id=wert["profil"], werkstoff_id=wert["werkstoff"]), self)
        if aktion == "optimieren":         # danach das Material-Fenster mit dem neuen Schnittplan wieder zeigen
            ok = self.optimieren()
            if ok and not self.f.stumm:
                self.material_einstellen()
            return ok
        if aktion in ("laengen", "anfrage") and self.stand_optimierung() != "aktuell":
            # z. B. gerade Werkstoff oder Lieferlänge geändert: Vergleich und Bedarf kämen aus dem alten Schnittplan
            self.f.meldung("Der Schnittplan passt nicht mehr zum Angebot: bitte zuerst neu optimieren.", fehler=True)
            return None
        if aktion == "laengen":
            return self.laengen_zeigen(wert)
        if aktion == "anfrage":
            return self.material_anfragen(gruppe=wert, lieferant=(wert or {}).get("lieferant"))
        if aktion == "wand":
            return self.wand_aendern(ids=wert["ids"])
        return None

    # -------------------------------------------------------------- Materialanfrage
    def material_bestellen(self, dialog=None, ausfuehren=None):
        """Materialbestellung beim gewählten Lieferanten (Automationen 03.11.2026, 8a): wie die Materialanfrage, aber
        mit der Vorlage „Materialbestellung“ und je Zeile dem Preis der übernommenen Lieferantenantwort. Nach „In
        Outlook öffnen“ bzw. der E-Mail-Datei merkt das Programm „bestellt“ und den erwarteten Wareneingang."""
        return self.material_anfragen(dialog, ausfuehren, bestellung=True)

    def _anfrage_staffeln(self, zeilen):
        """Staffelmengen für die Materialanfrage (Patrick 18.11.2026): sind Staffel-Stufen angelegt, die gerechneten
        Staffelpreise (veraltete Stufen vorher neu gerechnet, wie vor dem Angebots-PDF) und je Rohrzeile der Bedarf
        jeder Stufe (materialanfrage.staffeln_eintragen). Ergebnis: Zeilen der Staffelpreise ([] ohne Stufen)."""
        if not getattr(self, "stufen", None) or not hasattr(self, "st_seite"):
            return []
        try:
            st = self.staffelpreise_aktuell() or []
        except Exception:
            protokoll.warnung("Materialanfrage: Staffelmengen übersprungen")
            return []
        if materialanfrage.staffeln_eintragen(zeilen, st):
            return st
        return []

    def material_anfragen(self, dialog=None, ausfuehren=None, gruppe=None, bestellung=False, lieferant=None):
        """Materialanfrage an den Lieferanten (Dialog): Bedarf aus der Optimierung, Lieferant und Text prüfen, dann 'In Outlook öffnen' (gesendet wird nur in Outlook) oder 'Als E-Mail-Datei speichern'.
        dialog(d) bedient den Dialog statt exec, ausfuehren ersetzt den Outlook-Aufruf (Tests). gruppe = nur diese
        Abmessung (Material-Fenster, rechnen.material_abmessungen). lieferant = Anfrage an diesen Lieferanten (aus dem
        Lieferantenvergleich, Materialplan 3.2): die Rohrzeilen stehen dann bei ihm, sonst gelten alle Regeln gleich."""
        from .materialanfrage_dialog import AnfrageDialog
        from . import materialanfragen
        if not self.nummer_endgueltig("Materialanfrage"):
            return None
        # Blech-, Zukauf- und Dreh-/Frästeile je Teil (Materialanfragen über Outlook, F1a; nicht bei der Bestellung
        # und nicht im Material-Fenster einer Abmessung)
        zukauf_zeilen = [] if (bestellung or gruppe is not None) else materialanfragen.zukauf_bedarf(
            self.positionen, {z["id"]: z for z in self.db.zeilen("zukauf_artikel")} if funktionen.zukauf_stamm(self.db) else None)
        if (not self.ergebnis or not self.ergebnis.get("stangen")) and not zukauf_zeilen:
            self.f.meldung("Materialanfrage: bitte zuerst optimieren (der Stangenbedarf kommt aus der Optimierung).",
                           fehler=True)
            return None
        erg = self.ergebnis or dict(stangen=[])
        werte = rechnen.stangen_werte(erg, self.kopf, self.positionen, self.k, self.tabellen) \
            if erg.get("stangen") else []
        if gruppe is not None:
            paare = abmessung.lieferstangen(erg, gruppe["gruppe"], werte)
            erg, werte = dict(erg, stangen=[s for s, _ in paare]), [w for _, w in paare]
        from . import lager
        aus_lager = lager.aus_lager(self.db, self.id, self.ergebnis) if self.f.lager_an() and self.ergebnis else set()
        if aus_lager:               # Stangen aus dem Lager (reserviert) nicht anfragen
            paare = [(s, w) for s, w in zip(erg["stangen"], werte) if s["nr"] not in aus_lager]
            erg, werte = dict(erg, stangen=[s for s, _ in paare]), [w for _, w in paare]
            self.f.meldung(f"Materialanfrage: {len(aus_lager)} Stange(n) kommen aus dem Lager und werden nicht "
                           "angefragt.")
        zeilen = materialanfrage.bedarf(self.positionen, erg, self.k, self.tabellen, werte, self.kopf) \
            if erg.get("stangen") else []
        if zeilen:                  # Patrick 30.11.2026: EK-Artikelnummer der Rohrabmessung statt Kundenartikel
            from . import erp_preise
            materialanfrage.ek_eintragen(zeilen, erp_preise.ek_artikelnummern(self.db, self.k))
        if zeilen and self.f.lager_an():            # Plan PROfirst H2: fehlende Stangen zum Meldebestand vorschlagen
            try:
                lager.nachkauf(self.db, zeilen)
            except Exception:
                protokoll.warnung("Materialanfrage: Nachkauf-Vorschlag übersprungen")
        if zeilen and lieferant and not bestellung:     # aus dem Lieferantenvergleich: dieser Lieferant vorne
            for z in zeilen:
                z["lieferant"] = lieferant
        staffel_zeilen = self._anfrage_staffeln(zeilen) if zeilen and not bestellung and gruppe is None else []
        zeilen += zukauf_zeilen
        if not zeilen:
            self.f.meldung("Materialanfrage: kein Eigenmaterial im Angebot (Kundenmaterial wird nicht angefragt).",
                           fehler=True)
            return None
        vorher = self.kopf.get("naht_stangen")
        preise = None
        if bestellung:
            from . import lieferantenangebote
            preise = lieferantenangebote.gewaehlte(self.db, self.id)
        ziel = self._ziel("Materialanfrage", ".eml")
        einst = self.einst

        def pdf_schreiben(pfad, lieferant, zeilen_, extra):
            from . import pdf
            pdf.materialanfrage_pdf(pfad, self.kopf, lieferant, zeilen_, self.k, einst, extra)
            return pfad
        d = AnfrageDialog(self, self.kopf, zeilen, self.k, self.einst,
                          materialanfrage.lieferanten(self.db.zeilen("zukauf_lieferanten")),
                          ziel, self.f.datei_oeffnen, ausfuehren,
                          lambda profil, werkstoff, seite: self.naht_stange_setzen({(profil, werkstoff)}, seite,
                                                                                   laden=False), preise,
                          db=self.db, angebot_id=self.id, wer=self.db.einstellung("benutzer_kuerzel") or "",
                          ordner=ziel.parent if ziel is not None else None, pdf_schreiben=pdf_schreiben,
                          rueckfrage=getattr(self, "anfrage_rueckfrage", None),
                          laengen=lambda z: [x["laenge"] for x in rechnen.lieferlaengen(z["profil"], z["werkstoff"], self.k,
                                                                                       self.tabellen, self.einst)
                                             if rechnen._n(x.get("laenge")) > 0],
                          neu_planen=lambda z, laenge: materialanfrage.neu_planen(
                              z, laenge, self.positionen, self.kopf, self.k, self.tabellen, self.einst, staffel_zeilen),
                          menge_als=self.db.einstellung(materialanfrage.MENGE_ALS_EINSTELLUNG))
        (dialog(d) if dialog else d.exec())
        if d.ergebnis and not self.db.nur_lesen and \
                d.als() != self.db.einstellung(materialanfrage.MENGE_ALS_EINSTELLUNG):
            self.db.einstellung_setzen(materialanfrage.MENGE_ALS_EINSTELLUNG, d.als())     # letzte Wahl merken
        if bestellung and d.ergebnis and not self.db.nur_lesen:
            from . import automatik, lieferantenangebote
            lief = d.lieferant.currentText()
            n = lieferantenangebote.bestellt_merken(self.db, self.id, None if lief == materialanfrage.OHNE_LIEFERANT
                                                    else lief)
            materialanfragen.abschliessen(self.db, self.id, None if lief == materialanfrage.OHNE_LIEFERANT else lief,
                                          self.db.einstellung("benutzer_kuerzel") or "")
            self.db.versand_merken(self.id, dict(art="bestellung_material", datum=datetime.date.today().isoformat(),
                                                 lieferant=lief))
            automatik.merken(self.db, "materialbestellung", f"Angebot {self.kopf.get('nummer')}: Material bei {lief} "
                             f"bestellt (E-Mail-Entwurf)" + (f", {n} Abmessung(en) mit Wareneingang erwartet" if n
                                                            else ""), self.id)
        if self.kopf.get("naht_stangen") != vorher:     # Nahtlage geändert: Status der Positionen neu prüfen
            self.neu_laden()
        if d.meldung:
            self.f.meldung(d.meldung)
        return d
