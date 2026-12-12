"""
Modultests für die Domäne der Registrierung (#14) – users/domaene/regeln.py

Teststufe Modultest: reine Regeln, ohne Datenbank und ohne Netzwerk
(SimpleTestCase legt keine Testdatenbank an und ist deshalb schnell).
Abgedeckt laut Testkonzept: Formularregeln (Pflichtfelder, Passwortregeln,
Passwortbestätigung) und der Domänenteil von Risiko D (doppelte E-Mail).

Ausführen:  docker compose exec backend python manage.py test users
"""
from django.test import SimpleTestCase

from users.domaene import regeln
from users.domaene.regeln import RegelVerstoss

# Gültige Eingabe, von der jeder Test nur das ändert, was er prüft
GUELTIG = {
    "vollstaendiger_name": "Nina Nutzerin",
    "email": "nina@example.de",
    "passwort": "Sicher!2026x",
    "passwort_bestaetigung": "Sicher!2026x",
}


def mit(**aenderungen):
    """Kopie von GUELTIG mit geänderten Feldern."""
    return {**GUELTIG, **aenderungen}


def mit_passwort(passwort):
    """Gültige Eingabe, Passwort und Bestätigung gleich gesetzt."""
    return mit(passwort=passwort, passwort_bestaetigung=passwort)


class RegelTestBasis(SimpleTestCase):
    def assertVerstoss(self, daten, *felder):
        """Erwartet einen RegelVerstoss genau für die genannten Felder; gibt die Fehler zurück."""
        with self.assertRaises(RegelVerstoss) as kontext:
            regeln.pruefe_registrierung(daten)
        self.assertEqual(set(kontext.exception.feldfehler), set(felder))
        return kontext.exception.feldfehler

    def assertKeinVerstoss(self, daten):
        try:
            regeln.pruefe_registrierung(daten)
        except RegelVerstoss as fehler:
            self.fail(f"Unerwarteter Regelverstoß: {fehler.feldfehler}")


class GueltigeEingabeTest(RegelTestBasis):
    def test_gueltige_eingabe_wird_angenommen(self):
        self.assertKeinVerstoss(GUELTIG)

    def test_telefonnummer_ist_optional(self):
        self.assertKeinVerstoss(mit(telefonnummer=""))
        self.assertKeinVerstoss(mit(telefonnummer="0351 123456"))


class PflichtfelderTest(RegelTestBasis):
    def test_alle_felder_leer_meldet_jedes_pflichtfeld(self):
        fehler = self.assertVerstoss({}, *regeln.PFLICHTFELDER)
        for feld in regeln.PFLICHTFELDER:
            self.assertEqual(fehler[feld], regeln.MELDUNG_PFLICHTFELD)

    def test_nur_leerzeichen_zaehlt_als_leer(self):
        self.assertVerstoss(mit(vollstaendiger_name="   "), "vollstaendiger_name")

    def test_jedes_pflichtfeld_einzeln(self):
        for feld in regeln.PFLICHTFELDER:
            with self.subTest(feld=feld):
                daten = dict(GUELTIG)
                del daten[feld]
                self.assertVerstoss(daten, feld)


class PasswortRegelnTest(RegelTestBasis):
    def test_grenzwert_9_zeichen_wird_abgelehnt(self):
        fehler = self.assertVerstoss(mit_passwort("Abcdefg1!"), "passwort")  # 9 Zeichen
        self.assertIn("mindestens 10 Zeichen", fehler["passwort"])

    def test_grenzwert_10_zeichen_wird_angenommen(self):
        self.assertKeinVerstoss(mit_passwort("Abcdefgh1!"))  # 10 Zeichen

    def test_je_eine_fehlende_zeichenart(self):
        faelle = {
            "einen Großbuchstaben": "abcdefgh1!",
            "einen Kleinbuchstaben": "ABCDEFGH1!",
            "eine Ziffer": "Abcdefghi!",
            "ein Sonderzeichen": "Abcdefghi1",
        }
        for mangel, passwort in faelle.items():
            with self.subTest(mangel=mangel):
                fehler = self.assertVerstoss(mit_passwort(passwort), "passwort")
                self.assertIn(mangel, fehler["passwort"])

    def test_sonderzeichen_ausserhalb_der_liste_zaehlt_nicht(self):
        for zeichen in ("~", "€", " ", "ä"):
            with self.subTest(zeichen=repr(zeichen)):
                self.assertVerstoss(mit_passwort(f"Abcdefghi1{zeichen}"), "passwort")

    def test_jedes_sonderzeichen_der_liste_zaehlt(self):
        for zeichen in regeln.SONDERZEICHEN:
            with self.subTest(zeichen=zeichen):
                self.assertKeinVerstoss(mit_passwort(f"Abcdefghi1{zeichen}"))


class PasswortBestaetigungTest(RegelTestBasis):
    def test_verschiedene_passwoerter_werden_abgelehnt(self):
        fehler = self.assertVerstoss(mit(passwort_bestaetigung="Anders!2026x"), "passwort_bestaetigung")
        self.assertEqual(fehler["passwort_bestaetigung"], regeln.MELDUNG_PASSWOERTER_VERSCHIEDEN)

    def test_bestaetigung_wird_nicht_geprueft_wenn_passwort_ungueltig(self):
        # Nur eine Meldung am Passwort, keine zusätzliche an der Bestätigung
        self.assertVerstoss(mit(passwort="kurz", passwort_bestaetigung="anders"), "passwort")


class EmailRegelnTest(SimpleTestCase):
    """Domänenteil von Risiko D: gleiche E-Mail in anderer Schreibweise."""

    def test_email_wird_klein_und_ohne_rand_leerzeichen_normalisiert(self):
        self.assertEqual(regeln.email_normalisieren("  Nina@Example.DE "), "nina@example.de")

    def test_unterschiedliche_schreibweisen_ergeben_dieselbe_email(self):
        self.assertEqual(
            regeln.email_normalisieren("Nina@Example.de"),
            regeln.email_normalisieren("nina@example.de"),
        )

    def test_vergebene_email_wird_abgelehnt(self):
        with self.assertRaises(RegelVerstoss) as kontext:
            regeln.pruefe_email_frei(True)
        self.assertEqual(kontext.exception.feldfehler, {"email": regeln.MELDUNG_EMAIL_VERGEBEN})

    def test_freie_email_wird_angenommen(self):
        regeln.pruefe_email_frei(False)  # darf keinen Fehler werfen