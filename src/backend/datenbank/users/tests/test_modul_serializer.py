"""
Modultests: Format-Prüfung der Registrierung – users/controller/serializers.py

Teststufe:  Modultest – nur der Serializer, ohne Service und Datenbank.
Testbasis:  Akzeptanzkriterien #14 (E-Mail-Format, Pflichtfelder, Telefonnummer optional),
            Testkonzept Risiko A (nur erlaubte Felder) und B (kein Passwort in der Antwort).
"""
import pytest

from users.controller.serializers import NutzerAntwortSerializer, RegistrierungSerializer

PFLICHTFELD = "Dieses Feld ist ein Pflichtfeld."


def pruefen(daten):
    """Act: Format prüfen; gibt (gültig, Fehler, geprüfte Daten) zurück."""
    serializer = RegistrierungSerializer(data=daten)
    gueltig = serializer.is_valid()
    return gueltig, serializer.errors, serializer.validated_data if gueltig else None


def test_gueltige_eingabe(eingabe):
    gueltig, fehler, _ = pruefen(eingabe)
    assert gueltig and fehler == {}


# E-Mail: Klassen gültiges Format | ungültiges Format | leer
@pytest.mark.parametrize("email, gueltig", [
    ("nina@example.de", True),
    ("kein-email", False),
    ("nina@", False),
    ("@example.de", False),
    ("", False),
])
def test_email_format(eingabe, email, gueltig):
    eingabe["email"] = email
    ok, fehler, _ = pruefen(eingabe)
    assert ok is gueltig
    if not gueltig:
        assert "email" in fehler


def test_ungueltige_email_hat_deutsche_meldung(eingabe):
    eingabe["email"] = "kein-email"
    _, fehler, _ = pruefen(eingabe)
    assert fehler["email"] == ["Bitte eine gültige E-Mail-Adresse eingeben."]


@pytest.mark.parametrize("feld", ["vollstaendiger_name", "email", "passwort", "passwort_bestaetigung"])
def test_fehlendes_pflichtfeld_hat_deutsche_meldung(eingabe, feld):
    del eingabe[feld]
    _, fehler, _ = pruefen(eingabe)
    assert fehler[feld] == [PFLICHTFELD]


@pytest.mark.parametrize("telefonnummer", [None, "", "0351 123456"])
def test_telefonnummer_ist_optional(eingabe, telefonnummer):
    eingabe["telefonnummer"] = telefonnummer
    assert pruefen(eingabe)[0]


# Grenzwerte Länge Name: 255 gültig | 256 ungültig
@pytest.mark.parametrize("laenge, gueltig", [(255, True), (256, False)])
def test_namenslaenge(eingabe, laenge, gueltig):
    eingabe["vollstaendiger_name"] = "N" * laenge
    assert pruefen(eingabe)[0] is gueltig


def test_leerzeichen_im_passwort_bleiben_erhalten(eingabe):
    eingabe["passwort"] = " Sicher!2026x "
    _, _, daten = pruefen(eingabe)
    assert daten["passwort"] == " Sicher!2026x "


def test_rolle_status_organisation_werden_nicht_angenommen(eingabe):
    # Risiko A: zusätzliche Felder tauchen in den geprüften Daten gar nicht auf
    eingabe.update(benutzerrolle="admin", kontostatus="aktiv", organisation=1)
    _, _, daten = pruefen(eingabe)
    assert {"benutzerrolle", "kontostatus", "organisation"}.isdisjoint(daten)


def test_antwort_enthaelt_kein_passwort():
    # Risiko B: Antwort nur mit id, Name, E-Mail, Kontostatus
    class NutzerAttrappe:  # einfache Attrappe statt Datenbankobjekt
        id = 7
        vollstaendiger_name = "Nina Nutzerin"
        email = "nina@example.de"
        kontostatus = "verifizierung_ausstehend"
        passwort_hash = "pbkdf2_sha256$geheim"

    antwort = NutzerAntwortSerializer(NutzerAttrappe()).data
    assert antwort == {
        "id": 7,
        "vollstaendiger_name": "Nina Nutzerin",
        "email": "nina@example.de",
        "kontostatus": "verifizierung_ausstehend",
    }
