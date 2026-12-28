from datetime import timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from organisations.models import Organisation
from users.models import AuthToken, Kontostatus, Nutzer, Tokentyp


BESTAETIGEN_URL = "/api/users/verifizierung/bestaetigen/"
ERNEUT_ANFORDERN_URL = "/api/users/verifizierung/erneut-anfordern/"
INVENTAR_SCHREIB_URL = "/api/inventory/exemplare/"
INVENTAR_LESEN_URL = "/api/inventory/typen/"

TOKEN_KLARTEXT = "test-verifizierungstoken"
TOKEN_HASH = sha256(TOKEN_KLARTEXT.encode()).hexdigest()
NEUTRALE_MELDUNG = (
    "Wenn eine Verifizierung aussteht, erhältst du eine E-Mail."
)


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def mail_settings(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.DEFAULT_FROM_EMAIL = "noreply@example.test"
    settings.VERIFIZIERUNGS_URL = "http://localhost:5173/verifizierung"
    settings.VERIFIZIERUNGS_TOKEN_LAUFZEIT = timedelta(hours=24)
    mail.outbox.clear()
    return settings


@pytest.fixture
def nutzer(db):
    organisation = Organisation.objects.create(
        name="HTW Dresden",
        organisationstyp="hochschule",
    )
    return Nutzer.objects.create(
        organisation=organisation,
        vollstaendiger_name="Nina Nutzerin",
        email="nina@example.test",
        passwort_hash="test-hash",
        kontostatus=Kontostatus.VERIFIZIERUNG_AUSSTEHEND,
    )


def token_anlegen(nutzer, **abweichungen):
    daten = {
        "nutzer": nutzer,
        "token_typ": Tokentyp.EMAIL_VERIFIZIERUNG,
        "token_hash": TOKEN_HASH,
        "gueltig_bis": timezone.now() + timedelta(hours=1),
        "verwendet_am": None,
        "invalidiert_am": None,
    }
    daten.update(abweichungen)
    return AuthToken.objects.create(**daten)


# API: Token bestätigen


@pytest.mark.django_db
def test_unbekannter_token_wird_abgelehnt(api_client):
    response = api_client.post(
        BESTAETIGEN_URL,
        {"token": "nicht-vorhandener-token"},
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Der Link ist ungültig oder abgelaufen."


@pytest.mark.django_db
def test_abgelaufener_token_wird_abgelehnt(api_client, nutzer):
    token_anlegen(
        nutzer,
        gueltig_bis=timezone.now() - timedelta(seconds=1),
    )

    response = api_client.post(
        BESTAETIGEN_URL,
        {"token": TOKEN_KLARTEXT},
        format="json",
    )

    nutzer.refresh_from_db()
    assert response.status_code == 400
    assert response.json()["detail"] == "Der Link ist ungültig oder abgelaufen."
    assert nutzer.kontostatus == Kontostatus.VERIFIZIERUNG_AUSSTEHEND
    assert nutzer.verifiziert_am is None


@pytest.mark.django_db
def test_gueltiger_token_aktiviert_konto(api_client, nutzer):
    auth_token = token_anlegen(nutzer)

    response = api_client.post(
        BESTAETIGEN_URL,
        {"token": TOKEN_KLARTEXT},
        format="json",
    )

    nutzer.refresh_from_db()
    auth_token.refresh_from_db()

    assert response.status_code == 200
    assert nutzer.kontostatus == Kontostatus.AKTIV
    assert nutzer.verifiziert_am is not None
    assert auth_token.verwendet_am == nutzer.verifiziert_am


# API: Verifizierungslink erneut anfordern


@pytest.mark.django_db
def test_erneute_anfrage_fuer_unbekannte_email_bleibt_neutral(
    api_client, mail_settings
):
    response = api_client.post(
        ERNEUT_ANFORDERN_URL,
        {"email": "unbekannt@example.test"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json() == {"detail": NEUTRALE_MELDUNG}
    assert mail.outbox == []


@pytest.mark.django_db
def test_erneute_anfrage_fuer_bekannte_email_sendet_link_neutral(
    api_client, mail_settings, nutzer
):
    alter_token = token_anlegen(
        nutzer,
        token_hash=sha256(b"alter-token").hexdigest(),
    )

    response = api_client.post(
        ERNEUT_ANFORDERN_URL,
        {"email": nutzer.email},
        format="json",
    )

    alter_token.refresh_from_db()
    neue_tokens = AuthToken.objects.filter(
        nutzer=nutzer,
        token_typ=Tokentyp.EMAIL_VERIFIZIERUNG,
        verwendet_am__isnull=True,
        invalidiert_am__isnull=True,
    )

    assert response.status_code == 200
    assert response.json() == {"detail": NEUTRALE_MELDUNG}
    assert alter_token.invalidiert_am is not None
    assert neue_tokens.count() == 1
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [nutzer.email]


# API: Schreibzugriffe erfordern ein verifiziertes Konto


@pytest.mark.django_db
def test_nicht_verifiziertes_konto_darf_nicht_schreiben(api_client):
    api_client.force_authenticate(
        user=SimpleNamespace(
            is_authenticated=True,
            kontostatus=Kontostatus.VERIFIZIERUNG_AUSSTEHEND,
        )
    )

    response = api_client.post(
        INVENTAR_SCHREIB_URL,
        {},
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_anonymer_nutzer_darf_nicht_schreiben(api_client):
    response = api_client.post(
        INVENTAR_SCHREIB_URL,
        {},
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_aktives_konto_darf_schreib_endpoint_erreichen(api_client):
    api_client.force_authenticate(
        user=SimpleNamespace(
            is_authenticated=True,
            kontostatus=Kontostatus.AKTIV,
        )
    )

    # Leere Daten sollen erst an der Eingabevalidierung scheitern,
    # nicht an der Berechtigungsprüfung.
    response = api_client.post(
        INVENTAR_SCHREIB_URL,
        {},
        format="json",
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_katalog_lesen_bleibt_ohne_anmeldung_erlaubt(api_client):
    response = api_client.get(INVENTAR_LESEN_URL)

    assert response.status_code == 200