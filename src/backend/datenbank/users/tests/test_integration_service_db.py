"""
Integrationstests (Komponentenintegration): Service mit echter Testdatenbank

Teststufe:  Integrationstest – Service, Domäne und Model laufen real zusammen,
            jede Testfunktion bekommt eine leere Testdatenbank (pytest-django, django_db).
Zweck:      prüft die Annahmen, die die Test-Doubles im Modultest treffen
            (z. B. „filter(email__iexact=…) findet jede Schreibweise“).
Risiken:    B (Passwort lesbar), C (ohne Organisation speicherbar), D (doppelte E-Mail).
Hinweis D:  aussagekräftig nur gegen MariaDB wie im Betrieb (GitHub Actions, Docker).
"""
from unittest import mock

import pytest
from django.contrib.auth.hashers import check_password

from users.infrastruktur.models import Nutzer
from users.service import registrierung

pytestmark = pytest.mark.django_db

EMAIL_VERGEBEN = {"email": "Diese E-Mail-Adresse ist bereits registriert."}


def test_passwort_steht_nur_als_pruefsumme_in_der_datenbank(eingabe):
    registrierung.registrieren(eingabe)                                  # Act

    gespeichert = Nutzer.objects.get(email="nina@example.de").passwort_hash
    assert gespeichert != "Sicher!2026x"                                 # Risiko B
    assert "Sicher!2026x" not in gespeichert
    assert check_password("Sicher!2026x", gespeichert)


def test_ausleiher_wird_ohne_organisation_gespeichert(eingabe):
    nutzer = registrierung.registrieren(eingabe)
    nutzer.refresh_from_db()

    assert nutzer.organisation is None                                   # Risiko C
    assert nutzer.benutzerrolle == "ausleiher"
    assert nutzer.kontostatus == "verifizierung_ausstehend"


def test_email_wird_kleingeschrieben_gespeichert(eingabe):
    eingabe["email"] = "Nina@Example.DE"
    registrierung.registrieren(eingabe)
    assert Nutzer.objects.filter(email="nina@example.de").exists()


@pytest.mark.parametrize("erste, zweite", [
    ("nina@example.de", "nina@example.de"),     # exakt gleich
    ("Nina@Example.de", "nina@example.de"),     # andere Schreibweise
    ("nina@example.de", "NINA@EXAMPLE.DE"),     # alles groß
])
def test_zweite_registrierung_mit_gleicher_email_wird_abgelehnt(eingabe, erste, zweite):
    registrierung.registrieren({**eingabe, "email": erste})              # Arrange

    with pytest.raises(registrierung.RegelVerstoss) as verstoss:         # Act
        registrierung.registrieren({**eingabe, "email": zweite})

    assert verstoss.value.feldfehler == EMAIL_VERGEBEN                   # Assert, Risiko D
    assert Nutzer.objects.count() == 1


def test_gleichzeitige_registrierung_lehnt_die_datenbank_ab(eingabe):
    # Zwei Anfragen gleichzeitig: Die Vorabprüfung (Stub) „verpasst“ die E-Mail,
    # die echte Datenbank lehnt den zweiten Eintrag über unique ab.
    registrierung.registrieren(eingabe)
    with mock.patch("users.service.registrierung.Nutzer.objects.filter") as filtern:
        filtern.return_value.exists.return_value = False
        with pytest.raises(registrierung.RegelVerstoss) as verstoss:
            registrierung.registrieren(eingabe)

    assert verstoss.value.feldfehler == EMAIL_VERGEBEN
    assert Nutzer.objects.count() == 1
