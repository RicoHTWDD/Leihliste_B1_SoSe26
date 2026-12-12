"""
Systemtests für die Registrierung (#14): echte Anfragen an die Programmierschnittstelle (API)

Teststufe Systemtest: Anfrage → Serializer → Service → Domäne → Datenbank → Antwort.
Nur so zeigt sich, was ein Fremder mit einer selbst gebauten Anfrage erreichen kann.
Abgedeckt laut Testkonzept: Risiko A (Rechte selbst vergeben), Risiko B (Passwort in
der Antwort), Risiko C (Fehler 500, technische Details) und Risiko D (Meldung am Feld).
"""
from unittest import mock

from django.db import DatabaseError
from django.test import TestCase
from rest_framework.test import APIClient

from organisations.models import Organisation
from users.domaene import regeln
from users.infrastruktur.models import BenutzerRolle, Kontostatus, Nutzer

ADRESSE = "/api/users/registrierung/"

GUELTIG = {
    "vollstaendiger_name": "Nina Nutzerin",
    "email": "nina@example.de",
    "passwort": "Sicher!2026x",
    "passwort_bestaetigung": "Sicher!2026x",
}


class RegistrierungSystemTest(TestCase):
    def setUp(self):
        self.client = APIClient()  # nicht angemeldet – wie Nina auf der Website

    def registrieren(self, **aenderungen):
        return self.client.post(ADRESSE, {**GUELTIG, **aenderungen}, format="json")


class RechteSelbstVergebenTest(RegistrierungSystemTest):
    """Risiko A: Mitgeschickte Rolle, Status oder Organisation werden ignoriert."""

    def setUp(self):
        super().setUp()
        self.organisation = Organisation.objects.create(name="TU Muster", organisationstyp="hochschule")

    def assertNurAusleiher(self, antwort):
        self.assertEqual(antwort.status_code, 201)
        nutzer = Nutzer.objects.get(email=GUELTIG["email"])
        self.assertEqual(nutzer.benutzerrolle, BenutzerRolle.AUSLEIHER)
        self.assertEqual(nutzer.kontostatus, Kontostatus.VERIFIZIERUNG_AUSSTEHEND)
        self.assertIsNone(nutzer.organisation)

    def test_jedes_feld_einzeln_wird_ignoriert(self):
        manipulationen = {
            "Rolle admin": {"benutzerrolle": "admin"},
            "Rolle verleiher": {"benutzerrolle": "verleiher"},
            "Status aktiv": {"kontostatus": "aktiv"},
            "Organisation": {"organisation": self.organisation.id},
        }
        for name, zusatz in manipulationen.items():
            with self.subTest(manipulation=name):
                Nutzer.objects.all().delete()
                self.assertNurAusleiher(self.registrieren(**zusatz))

    def test_alle_felder_gleichzeitig_werden_ignoriert(self):
        antwort = self.registrieren(
            benutzerrolle="admin", kontostatus="aktiv", organisation=self.organisation.id
        )
        self.assertNurAusleiher(antwort)


class PasswortNichtInAntwortTest(RegistrierungSystemTest):
    """Risiko B: Die Antwort enthält weder Passwort noch Prüfsumme."""

    def test_antwort_enthaelt_nur_erlaubte_felder(self):
        antwort = self.registrieren()

        self.assertEqual(antwort.status_code, 201)
        self.assertEqual(set(antwort.json()), {"id", "vollstaendiger_name", "email", "kontostatus"})
        inhalt = antwort.content.decode()
        self.assertNotIn(GUELTIG["passwort"], inhalt)
        self.assertNotIn(Nutzer.objects.get().passwort_hash, inhalt)


class RegistrierungFunktioniertTest(RegistrierungSystemTest):
    """Risiko C: Registrierung ohne Organisation gelingt, Fehler zeigen keine technischen Details."""

    def test_registrierung_ohne_anmeldung_und_ohne_organisation_ergibt_201(self):
        antwort = self.registrieren()

        self.assertEqual(antwort.status_code, 201)
        self.assertEqual(antwort.json()["kontostatus"], Kontostatus.VERIFIZIERUNG_AUSSTEHEND)

    def test_datenbankfehler_ergibt_500_ohne_technische_details(self):
        with mock.patch("users.service.registrierung.registrieren", side_effect=DatabaseError("intern")), \
                self.assertLogs("users.controller.views", level="ERROR"):  # Fehler landet im Protokoll, nicht in der Antwort
            antwort = self.registrieren()

        self.assertEqual(antwort.status_code, 500)
        self.assertEqual(set(antwort.json()), {"meldung"})
        inhalt = antwort.content.decode()
        for verraeterisch in ("Traceback", "DatabaseError", "intern", ".py"):
            self.assertNotIn(verraeterisch, inhalt)

    def test_fehler_stehen_am_feld(self):
        antwort = self.registrieren(email="kein-email", passwort="kurz", passwort_bestaetigung="kurz")

        self.assertEqual(antwort.status_code, 400)
        self.assertIn("email", antwort.json())
        self.assertEqual(Nutzer.objects.count(), 0)


class DoppelteEmailSystemTest(RegistrierungSystemTest):
    """Risiko D: Zweite Registrierung mit anderer Schreibweise → 400 am Feld E-Mail."""

    def test_zweite_registrierung_wird_am_feld_email_abgelehnt(self):
        self.assertEqual(self.registrieren(email="Nina@Example.de").status_code, 201)
        antwort = self.registrieren(email="nina@example.de")

        self.assertEqual(antwort.status_code, 400)
        self.assertEqual(antwort.json(), {"email": [regeln.MELDUNG_EMAIL_VERGEBEN]})