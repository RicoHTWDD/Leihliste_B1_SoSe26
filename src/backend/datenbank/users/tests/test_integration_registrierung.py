"""
Integrationstests für die Registrierung (#14): Service + echte Testdatenbank

Teststufe Integrationstest: prüft das Zusammenspiel von Service, Domäne und
Datenbank – also, was nach registrieren() wirklich gespeichert ist.
Abgedeckt laut Testkonzept: Risiko B (Passwort lesbar), Risiko C (ohne
Organisation speicherbar) und Risiko D (doppelte E-Mail).

Hinweis Risiko D: Aussagekräftig nur gegen MariaDB (wie im Betrieb),
nicht gegen SQLite. Die Testdatenbank braucht das GRANT für test_leihliste.
"""
from unittest import mock

from django.contrib.auth.hashers import check_password
from django.test import TestCase

from users.domaene import regeln
from users.infrastruktur.models import BenutzerRolle, Kontostatus, Nutzer
from users.service import registrierung

GUELTIG = {
    "vollstaendiger_name": "Nina Nutzerin",
    "email": "nina@example.de",
    "passwort": "Sicher!2026x",
    "passwort_bestaetigung": "Sicher!2026x",
}


class PasswortGespeichertTest(TestCase):
    """Risiko B: In der Datenbank steht nur eine Prüfsumme (Hash), nie das Passwort."""

    def test_passwort_wird_als_pruefsumme_gespeichert(self):
        registrierung.registrieren(dict(GUELTIG))
        gespeichert = Nutzer.objects.get(email="nina@example.de").passwort_hash

        self.assertNotEqual(gespeichert, GUELTIG["passwort"])
        self.assertNotIn(GUELTIG["passwort"], gespeichert)
        self.assertTrue(check_password(GUELTIG["passwort"], gespeichert))


class OhneOrganisationTest(TestCase):
    """Risiko C (Teil Datenbank): Ein Ausleiher wird ohne Organisation gespeichert."""

    def test_nutzer_wird_als_ausleiher_ohne_organisation_gespeichert(self):
        nutzer = registrierung.registrieren(dict(GUELTIG))
        nutzer.refresh_from_db()

        self.assertIsNone(nutzer.organisation)
        self.assertEqual(nutzer.benutzerrolle, BenutzerRolle.AUSLEIHER)
        self.assertEqual(nutzer.kontostatus, Kontostatus.VERIFIZIERUNG_AUSSTEHEND)


class DoppelteEmailTest(TestCase):
    """Risiko D: Dieselbe E-Mail in anderer Schreibweise ergibt kein zweites Konto."""

    def test_email_wird_kleingeschrieben_gespeichert(self):
        registrierung.registrieren(dict(GUELTIG, email="Nina@Example.DE"))
        self.assertTrue(Nutzer.objects.filter(email="nina@example.de").exists())

    def test_gleiche_email_andere_schreibweise_wird_abgelehnt(self):
        registrierung.registrieren(dict(GUELTIG, email="Nina@Example.de"))

        with self.assertRaises(registrierung.RegelVerstoss) as kontext:
            registrierung.registrieren(dict(GUELTIG, email="nina@example.de"))

        self.assertEqual(kontext.exception.feldfehler, {"email": regeln.MELDUNG_EMAIL_VERGEBEN})
        self.assertEqual(Nutzer.objects.count(), 1)

    def test_gleichzeitige_registrierung_ergibt_meldung_statt_absturz(self):
        # Zwei Anfragen gleichzeitig: Die Vorabprüfung findet die E-Mail noch nicht,
        # erst die Datenbank lehnt den zweiten Eintrag ab (unique).
        registrierung.registrieren(dict(GUELTIG))
        with mock.patch.object(regeln, "pruefe_email_frei", wraps=regeln.pruefe_email_frei) as pruefung, \
                mock.patch("users.service.registrierung.Nutzer.objects.filter") as filtern:
            filtern.return_value.exists.return_value = False  # Vorabprüfung „verpasst“ die E-Mail
            with self.assertRaises(registrierung.RegelVerstoss) as kontext:
                registrierung.registrieren(dict(GUELTIG))

        self.assertEqual(kontext.exception.feldfehler, {"email": regeln.MELDUNG_EMAIL_VERGEBEN})
        pruefung.assert_called_with(True)
        self.assertEqual(Nutzer.objects.count(), 1)