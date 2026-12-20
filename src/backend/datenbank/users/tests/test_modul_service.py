"""
Modultests: Ablauf der Registrierung – users/service/registrierung.py

Teststufe:     Modultest – der Service läuft mit seinem echten Code, die Datenbank
               (Model Nutzer) wird durch Test-Doubles ersetzt (Isolation).
Test-Doubles:  Stub  – Nutzer.objects.filter(...).exists() liefert vorbereitete Antwort
                       („E-Mail vergeben?“) → steuert indirekte Eingaben.
               Mock  – Nutzer.objects.create prüft, ob und wie gespeichert wird
                       → prüft indirekte Ausgaben.
               Auch die Transaktion wird ersetzt: Der Test berührt die Datenbank nie.
Annahme des Stubs („filter(email__iexact=…) findet jede Schreibweise“) prüft der
Integrationstest test_integration_service_db.py mit echter Datenbank.
"""
from unittest import mock

import pytest
from django.contrib.auth.hashers import check_password
from django.db import IntegrityError

from users.service import registrierung

EMAIL_VERGEBEN = {"email": "Diese E-Mail-Adresse ist bereits registriert."}


@pytest.fixture
def nutzer_db():
    """Test-Double für das Model Nutzer im Service; standardmäßig: E-Mail frei."""
    with mock.patch("users.service.registrierung.Nutzer") as nutzer, \
            mock.patch("users.service.registrierung.transaction"):    # keine echte Transaktion
        nutzer.objects.filter.return_value.exists.return_value = False  # Stub
        yield nutzer


def test_freie_email_wird_als_ausleiher_ohne_organisation_gespeichert(nutzer_db, eingabe):
    eingabe["email"] = "Nina@Example.DE"                       # Arrange

    registrierung.registrieren(eingabe)                         # Act

    nutzer_db.objects.create.assert_called_once()               # Assert (Mock)
    gespeichert = nutzer_db.objects.create.call_args.kwargs
    assert gespeichert["email"] == "nina@example.de"
    assert gespeichert["benutzerrolle"] == "ausleiher"
    assert gespeichert["kontostatus"] == "verifizierung_ausstehend"
    assert gespeichert["organisation"] is None


def test_passwort_wird_als_pruefsumme_uebergeben(nutzer_db, eingabe):
    registrierung.registrieren(eingabe)

    pruefsumme = nutzer_db.objects.create.call_args.kwargs["passwort_hash"]
    assert pruefsumme != "Sicher!2026x"
    assert check_password("Sicher!2026x", pruefsumme)


def test_email_wird_ohne_gross_kleinschreibung_gesucht(nutzer_db, eingabe):
    eingabe["email"] = "Nina@Example.DE"
    registrierung.registrieren(eingabe)
    nutzer_db.objects.filter.assert_called_once_with(email__iexact="nina@example.de")


def test_vergebene_email_ergibt_meldung_und_nichts_wird_gespeichert(nutzer_db, eingabe):
    nutzer_db.objects.filter.return_value.exists.return_value = True   # Stub: vergeben

    with pytest.raises(registrierung.RegelVerstoss) as verstoss:
        registrierung.registrieren(eingabe)

    assert verstoss.value.feldfehler == EMAIL_VERGEBEN
    nutzer_db.objects.create.assert_not_called()                        # Mock


def test_regelverstoss_fragt_die_datenbank_gar_nicht(nutzer_db, eingabe):
    eingabe["passwort_bestaetigung"] = "Anders!2026x"

    with pytest.raises(registrierung.RegelVerstoss):
        registrierung.registrieren(eingabe)

    nutzer_db.objects.filter.assert_not_called()
    nutzer_db.objects.create.assert_not_called()


def test_gleichzeitige_registrierung_ergibt_meldung_statt_absturz(nutzer_db, eingabe):
    # Stub: Vorabprüfung findet nichts, aber die Datenbank lehnt den Eintrag ab (unique)
    nutzer_db.objects.create.side_effect = IntegrityError("doppelt")

    with pytest.raises(registrierung.RegelVerstoss) as verstoss:
        registrierung.registrieren(eingabe)

    assert verstoss.value.feldfehler == EMAIL_VERGEBEN


@pytest.mark.parametrize("telefonnummer, gespeichert", [
    (None, None), ("", None), ("  ", None), (" 0351 123456 ", "0351 123456"),
])
def test_telefonnummer_wird_bereinigt(nutzer_db, eingabe, telefonnummer, gespeichert):
    eingabe["telefonnummer"] = telefonnummer
    registrierung.registrieren(eingabe)
    assert nutzer_db.objects.create.call_args.kwargs["telefonnummer"] == gespeichert
