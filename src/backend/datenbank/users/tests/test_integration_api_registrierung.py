"""
Integrationstests (Komponentenintegration): Backend über die REST-Schnittstelle

Teststufe:  Integrationstest – Controller → Serializer → Service → Domäne → Datenbank,
            ohne Web App. Der Testclient (APIClient) ruft die Anwendung im Testprozess auf,
            ohne laufenden Server; jede Testfunktion bekommt eine leere Testdatenbank.
            (Kein Systemtest: dafür fehlt die Web App – siehe Testkonzept.)
Testbasis:  Akzeptanzkriterien #14, Sequenzdiagramm #14, Testkonzept.
Risiken:    A (Rechte selbst vergeben), B (Passwort in der Antwort),
            C (Fehler 500 / technische Details), D (Meldung am Feld E-Mail).
"""
from unittest import mock

import pytest
from django.db import DatabaseError

from organisations.models import Organisation
from users.infrastruktur.models import Nutzer

pytestmark = pytest.mark.django_db

ADRESSE = "/api/users/registrierung/"


def registrieren(client, daten):
    return client.post(ADRESSE, daten, format="json")


# ---------------------------------------------------------------- Risiko A

@pytest.fixture
def organisation():
    return Organisation.objects.create(name="TU Muster", organisationstyp="hochschule")


@pytest.mark.parametrize("zusatz", [
    {"benutzerrolle": "admin"},
    {"benutzerrolle": "verleiher"},
    {"kontostatus": "aktiv"},
    {"organisation": "ORGANISATION"},
    {"benutzerrolle": "admin", "kontostatus": "aktiv", "organisation": "ORGANISATION"},
], ids=["rolle_admin", "rolle_verleiher", "status_aktiv", "organisation", "alles_zusammen"])
def test_mitgeschickte_rechte_werden_ignoriert(client, eingabe, organisation, zusatz):
    zusatz = {k: (organisation.id if v == "ORGANISATION" else v) for k, v in zusatz.items()}

    antwort = registrieren(client, {**eingabe, **zusatz})              # Act

    assert antwort.status_code == 201                                  # Assert
    nutzer = Nutzer.objects.get(email="nina@example.de")
    assert nutzer.benutzerrolle == "ausleiher"
    assert nutzer.kontostatus == "verifizierung_ausstehend"
    assert nutzer.organisation is None


# ---------------------------------------------------------------- Risiko B

def test_antwort_enthaelt_kein_passwort_und_keine_pruefsumme(client, eingabe):
    antwort = registrieren(client, eingabe)

    assert antwort.status_code == 201
    assert set(antwort.json()) == {"id", "vollstaendiger_name", "email", "kontostatus"}
    inhalt = antwort.content.decode()
    assert "Sicher!2026x" not in inhalt
    assert Nutzer.objects.get().passwort_hash not in inhalt


# ---------------------------------------------------------------- Risiko C

def test_registrierung_ohne_anmeldung_ergibt_201(client, eingabe):
    antwort = registrieren(client, eingabe)

    assert antwort.status_code == 201
    assert antwort.json()["kontostatus"] == "verifizierung_ausstehend"


def test_datenbankfehler_ergibt_500_ohne_technische_details(client, eingabe, caplog):
    with mock.patch("users.service.registrierung.registrieren",
                    side_effect=DatabaseError("intern")):
        antwort = registrieren(client, eingabe)

    assert antwort.status_code == 500
    assert antwort.json() == {
        "meldung": "Registrierung zurzeit nicht möglich. Bitte später erneut versuchen."
    }
    for verraeterisch in ("Traceback", "DatabaseError", "intern", ".py"):
        assert verraeterisch not in antwort.content.decode()
    assert "Registrierung fehlgeschlagen" in caplog.text   # Fehler steht im Protokoll


@pytest.mark.parametrize("aenderung, feld", [
    ({"email": "kein-email"}, "email"),
    ({"passwort": "kurz", "passwort_bestaetigung": "kurz"}, "passwort"),
    ({"passwort_bestaetigung": "Anders!2026x"}, "passwort_bestaetigung"),
    ({"vollstaendiger_name": ""}, "vollstaendiger_name"),
])
def test_fehler_stehen_am_feld_und_kein_konto_entsteht(client, eingabe, aenderung, feld):
    antwort = registrieren(client, {**eingabe, **aenderung})

    assert antwort.status_code == 400
    assert feld in antwort.json()
    assert Nutzer.objects.count() == 0


# ---------------------------------------------------------------- Risiko D

def test_zweite_registrierung_wird_am_feld_email_abgelehnt(client, eingabe):
    assert registrieren(client, {**eingabe, "email": "Nina@Example.de"}).status_code == 201

    antwort = registrieren(client, {**eingabe, "email": "nina@example.de"})

    assert antwort.status_code == 400
    assert antwort.json() == {"email": ["Diese E-Mail-Adresse ist bereits registriert."]}
