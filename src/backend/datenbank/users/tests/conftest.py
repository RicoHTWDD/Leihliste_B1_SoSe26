"""
Gemeinsame Fixtures (Vorbedingungen) für die Tests der Registrierung (#14).

Testdaten sind erfunden – keine echten personenbezogenen Daten.
"""
import pytest
from rest_framework.test import APIClient

# Gültige Eingabe laut Akzeptanzkriterien #14 und PO-Antworten (Passwort: 10+ Zeichen,
# Groß-, Kleinbuchstabe, Ziffer, Sonderzeichen). Jeder Test ändert nur, was er prüft.
GUELTIG = {
    "vollstaendiger_name": "Nina Nutzerin",
    "email": "nina@example.de",
    "passwort": "Sicher!2026x",
    "passwort_bestaetigung": "Sicher!2026x",
}


@pytest.fixture
def eingabe():
    """Frische Kopie der gültigen Eingabe – Tests bleiben unabhängig voneinander."""
    return dict(GUELTIG)


@pytest.fixture
def client():
    """Nicht angemeldeter Client – wie Nina auf der Website."""
    return APIClient()
