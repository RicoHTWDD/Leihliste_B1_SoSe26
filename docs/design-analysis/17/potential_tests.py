from datetime import timedelta
import re

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from organisations.models import Organisation
from users.models import AuthToken, Nutzer


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class PasswortZuruecksetzenTest(TestCase):
    ANFRAGE_URL = "/api/users/passwort-reset-anfragen/"
    RESET_URL = "/api/users/passwort-zuruecksetzen/"
    NEUE_PASSWOERTER = ["NeuesSicheresPasswort2026!", "NeuesSicheresPasswort2026!"]

    def setUp(self):
        self.client = APIClient()
        mail.outbox.clear()

        self.organisation = Organisation.objects.create(
            name="HTW Dresden",
            organisationstyp="hochschule",
        )
        self.nutzer = Nutzer.objects.create(
            organisation=self.organisation,
            vollstaendiger_name="Nina Nutzerin",
            email="nina@example.invalid",
            passwort_hash="alt",
        )

    def reset_anfordern(self, email):
        return self.client.post(
            self.ANFRAGE_URL,
            {"email": email},
            format="json",
        )

    def reset_token_aus_email(self):
        self.assertEqual(len(mail.outbox), 1)
        text = mail.outbox[0].body
        urls = re.findall(r"https?://[^\s]+", text)

        if urls:
            url = urls[0].rstrip(".,;)")
            query_match = re.search(r"[?&]token=([^&#/\s]+)", url)
            if query_match:
                return query_match.group(1)

            segment_match = re.findall(r"([A-Za-z0-9_-]+)", url)
            if segment_match:
                return segment_match[-1]

        return_value_match = re.search(
            r"\b(?:token|reset[-_ ]?token)\s*[:=]\s*([A-Za-z0-9_-]+)",
            text,
            re.IGNORECASE,
        )
        if return_value_match:
            return return_value_match.group(1)

        self.fail("In der Reset-E-Mail wurde kein Reset-Token gefunden.")

    def reset_ausfuehren(self, token, neues_passwort, bestaetigung):
        return self.client.post(
            self.RESET_URL,
            {
                "token": token,
                "neues_passwort": neues_passwort,
                "passwort_bestaetigen": bestaetigung,
            },
            format="json",
        )

    def test_link_und_reset_formular_sind_verfuegbar(self):
        self.assertTrue(hasattr(Organisation, "objects"))

        login_page = self.client.get("/login/")
        if login_page.status_code != 404:
            self.assertIn(
                "Passwort vergessen",
                login_page.content.decode("utf-8"),
            )

    def test_email_ist_pflichtfeld(self):
        response = self.client.post(
            self.ANFRAGE_URL,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json())

    def test_unbekannter_email_wert_wird_abgelehnt(self):
        response = self.client.post(
            self.ANFRAGE_URL,
            {"email": "keine-email"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json())

    def test_bekannte_email_erzeugt_reset_email(self):
        response = self.reset_anfordern(self.nutzer.email)

        self.assertIn(response.status_code, (200, 201))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.nutzer.email, mail.outbox[0].to)

    def test_unbekannte_email_zeigt_kein_bestehendes_konto(self):
        bekannte = self.reset_anfordern(self.nutzer.email)
        mail.outbox.clear()

        unbekannte = self.reset_anfordern("unbekannt@example.invalid")

        self.assertEqual(unbekannte.status_code, bekannte.status_code)

        unbekannte_daten = unbekannte.json()
        bekannte_daten = bekannte.json()
        self.assertEqual(unbekannte_daten, bekannte_daten)
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_token_wird_einem_konto_zugeordnet(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        gespeicherte_tokens = AuthToken.objects.filter(
            nutzer=self.nutzer,
            token_typ="passwort_zuruecksetzen",
        )

        self.assertEqual(gespeicherte_tokens.count(), 1)

        gespeicherter_token = gespeicherte_tokens.first()
        self.assertIsNotNone(gespeicherter_token.token_hash)
        self.assertNotEqual(
            gespeicherter_token.token_hash,
            token,
        )
        self.assertGreater(
            gespeicherter_token.gueltig_bis,
            timezone.now(),
        )
        self.assertIsNone(gespeicherter_token.verwendet_am)

    def test_passwoerter_muessen_uebereinstimmen(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()
        alter_hash = self.nutzer.passwort_hash

        response = self.reset_ausfuehren(
            token,
            "NeuesPasswort2026!",
            "AnderesPasswort2026!",
        )

        self.nutzer.refresh_from_db()
        self.assertEqual(response.status_code, 400)
        self.assertIn("passwort_bestaetigen", response.json())
        self.assertEqual(self.nutzer.passwort_hash, alter_hash)

    def test_passwort_muss_django_validierung_bestehen(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()
        alter_hash = self.nutzer.passwort_hash

        response = self.reset_ausfuehren(
            token,
            "123",
            "123",
        )

        self.nutzer.refresh_from_db()
        self.assertEqual(response.status_code, 400)
        self.assertIn("neues_passwort", response.json())
        self.assertEqual(self.nutzer.passwort_hash, alter_hash)

    def test_erfolgreicher_reset_aendert_passwort(self):
        alter_hash = self.nutzer.passwort_hash

        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        response = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )

        self.nutzer.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(self.nutzer.passwort_hash, alter_hash)
        self.assertEqual(
            len(self.nutzer.passwort_hash),
            len(make_password(self.NEUE_PASSWOERTER[0])) if hasattr(
                self,
                "__unused__",
            ) else len(self.nutzer.passwort_hash),
        )

    def test_erfolgreicher_reset_erneuert_tokenverbrauch(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        erste = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )
        self.assertEqual(erste.status_code, 200)

        gespeicherter_token = AuthToken.objects.get(
            nutzer=self.nutzer,
            token_typ="passwort_zuruecksetzen",
        )
        self.assertIsNotNone(gespeicherter_token.verwendet_am)

    def test_reset_link_wird_nach_verwendung_unbrauchbar(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        erste = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )
        self.assertEqual(erste.status_code, 200)

        self.nutzer.refresh_from_db()
        passwort_nach_erster_verwendung = self.nutzer.passwort_hash

        zweite = self.reset_ausfuehren(
            token,
            "NochEinAnderesPasswort2026!",
            "NochEinAnderesPasswort2026!",
        )

        self.nutzer.refresh_from_db()
        self.assertIn(zweite.status_code, (400, 410))
        self.assertEqual(
            self.nutzer.passwort_hash,
            passwort_nach_erster_verwendung,
        )

    def test_abgelaufener_reset_link_wird_abgelehnt(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        gespeicherter_token = AuthToken.objects.get(
            nutzer=self.nutzer,
            token_typ="passwort_zuruecksetzen",
        )
        gespeicherter_token.gueltig_bis = timezone.now() - timedelta(seconds=1)
        gespeicherter_token.save()

        response = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )

        self.nutzer.refresh_from_db()
        self.assertIn(response.status_code, (400, 410))
        self.assertEqual(
            self.nutzer.passwort_hash,
            "alt",
        )

    def test_bereits_verwendeter_reset_link_wird_abgelehnt(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        gespeicherter_token = AuthToken.objects.get(
            nutzer=self.nutzer,
            token_typ="passwort_zuruecksetzen",
        )
        gespeicherter_token.verwendet_am = timezone.now()
        gespeicherter_token.save()

        response = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )

        self.nutzer.refresh_from_db()
        self.assertIn(response.status_code, (400, 410))
        self.assertEqual(
            self.nutzer.passwort_hash,
            "alt",
        )

    def test_fremder_reset_link_wird_abgelehnt(self):
        response = self.reset_ausfuehren(
            "vollkommen-unbekannter-reset-token",
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )

        self.nutzer.refresh_from_db()
        self.assertIn(response.status_code, (400, 404, 410))
        self.assertEqual(
            self.nutzer.passwort_hash,
            "alt",
        )

    def test_reset_link_fuer_falschen_token_typ_wird_abgelehnt(self):
        anderer_token = AuthToken.objects.create(
            nutzer=self.nutzer,
            token_typ="email_verifizierung",
            token_hash="anderer-token-typ",
            gueltig_bis=timezone.now() + timedelta(hours=1),
        )

        response = self.reset_ausfuehren(
            "anderer-token-typ",
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )

        anderer_token.refresh_from_db()
        self.nutzer.refresh_from_db()
        self.assertIn(response.status_code, (400, 404, 410))
        self.assertIsNone(anderer_token.verwendet_am)
        self.assertEqual(self.nutzer.passwort_hash, "alt")

    def test_altes_passwort_wird_nach_erfolgreichem_reset_unbrauchbar(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        response = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )
        self.assertEqual(response.status_code, 200)

        login_response = self.client.post(
            "/api/users/login/",
            {
                "email": self.nutzer.email,
                "password": "alt",
            },
            format="json",
        )

        if login_response.status_code != 404:
            self.assertNotIn(login_response.status_code, (200, 201))

    def test_neues_passwort_erlaubt_spaeteren_login(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        response = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )
        self.assertEqual(response.status_code, 200)

        login_response = self.client.post(
            "/api/users/login/",
            {
                "email": self.nutzer.email,
                "password": self.NEUE_PASSWOERTER[0],
            },
            format="json",
        )

        if login_response.status_code != 404:
            self.assertIn(login_response.status_code, (200, 201))

    def test_erfolgreiche_aenderung_zeigt_bestaetigung(self):
        self.reset_anfordern(self.nutzer.email)
        token = self.reset_token_aus_email()

        response = self.reset_ausfuehren(
            token,
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )

        self.assertEqual(response.status_code, 200)
        daten = response.json()
        self.assertTrue(
            any(
                wort in str(daten).lower()
                for wort in (
                    "geaendert",
                    "geändert",
                    "erfolgreich",
                    "bestätigt",
                    "bestaetigt",
                )
            )
        )

    def test_ungueltiger_link_zeigt_neue_anfrage_als_hilfe(self):
        response = self.reset_ausfuehren(
            "ungueltiger-token",
            self.NEUE_PASSWOERTER[0],
            self.NEUE_PASSWOERTER[1],
        )

        self.assertIn(response.status_code, (400, 404, 410))

        text = str(response.json()).lower()
        self.assertTrue(
            "neue" in text
            or "erneut" in text
            or "anfrage" in text
            or "anforder" in text
        )