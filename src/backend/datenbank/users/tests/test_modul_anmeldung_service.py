"""
Modultests für die Service-Logik der Anmeldung (#16).

Datenbankzugriffe und die Sitzung werden simuliert.
Die fachlichen Regeln der Domäne und der Passwortvergleich von Django
werden tatsächlich ausgeführt.
Grundlage: Soll-Modelle zu #16 (docs/design-analysis/16/) und
Testkonzept #205.

Ausführen:  python -m pytest users/tests/test_modul_anmeldung_service.py
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from django.contrib.auth.hashers import make_password

from users.domaene import regeln
from users.domaene.regeln import RegelVerstoss
from users.models import Nutzer
from users.service import anmeldung


# Bewusst nicht 1, damit eine fest eingebaute 1 im Service auffällt.
NUTZER_ID = 7
EMAIL = "nina@example.de"
PASSWORT = "Test123!"

# Jeder Kontostatus außer "aktiv" (Werte wie Kontostatus in users/models.py)
NICHT_AKTIV = [
    "verifizierung_ausstehend",
    "gesperrt",
    "geloescht",
]


class Sitzung(dict):
    """Ersatz für die Django-Sitzung (request.session).

    Speichert Schlüssel und Werte wie ein dict. cycle_key() und flush()
    sind Mocks, damit die Tests prüfen können, ob der Service sie aufruft.
    flush() leert die Sitzung wie das Original.
    """

    def __init__(self, **daten):
        super().__init__(**daten)
        self.cycle_key = Mock()
        self.flush = Mock(side_effect=self.clear)


@pytest.fixture
def umgebung(monkeypatch, settings):
    """Simuliert ein aktives Nutzerkonto, die Datenbank und die Sitzung."""

    # Schneller Hasher nur für die Tests (Empfehlung der Django-Dokumentation).
    # Der Standard-Hasher ist absichtlich langsam; jeder Passwortvergleich
    # würde sonst mehrere Zehntelsekunden dauern.
    settings.PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.MD5PasswordHasher"
    ]

    # Echtes Nutzer-Objekt, das nie gespeichert wird: keine Datenbank nötig.
    nutzer = Nutzer(
        id=NUTZER_ID,
        vollstaendiger_name="Nina Nutzerin",
        email=EMAIL,
        passwort_hash=make_password(PASSWORT),
        kontostatus="aktiv"
    )

    # Nutzer.objects.filter(...).first() liefert im Test dieses Konto.
    nutzer_modell = Mock()

    nutzer_abfrage = nutzer_modell.objects.filter.return_value
    nutzer_abfrage.first.return_value = nutzer

    monkeypatch.setattr(anmeldung, "Nutzer", nutzer_modell)

    return SimpleNamespace(
        nutzer=nutzer,
        nutzer_modell=nutzer_modell,
        nutzer_abfrage=nutzer_abfrage,
        sitzung=Sitzung()
    )


def erwarte_ablehnung(umgebung, email=EMAIL, passwort=PASSWORT):
    """Versucht die Anmeldung und prüft, was für jede Ablehnung gilt."""

    sitzung_vorher = dict(umgebung.sitzung)

    with pytest.raises(RegelVerstoss) as fall:
        anmeldung.anmelden(email, passwort, umgebung.sitzung)

    # Für jeden Grund derselbe Code und dieselbe Meldung (AK 8, 9)
    assert fall.value.code == regeln.ANMELDUNG_FEHLGESCHLAGEN
    assert fall.value.meldung == regeln.MELDUNG_ANMELDUNG

    # Die Sitzung bleibt, wie sie war.
    umgebung.sitzung.cycle_key.assert_not_called()
    umgebung.sitzung.flush.assert_not_called()
    assert umgebung.sitzung == sitzung_vorher


# =============================================================================
# 1. Erfolgreiche Anmeldung (AK 4, 6, 7)
# =============================================================================

def test_anmeldung_mit_gueltigen_zugangsdaten(umgebung):
    nutzer = anmeldung.anmelden(EMAIL, PASSWORT, umgebung.sitzung)

    assert nutzer is umgebung.nutzer

    umgebung.nutzer_modell.objects.filter.assert_called_once_with(
        email__iexact=EMAIL
    )

    # Sitzung gestartet: neuer Sitzungsschlüssel, Nutzer gemerkt
    umgebung.sitzung.cycle_key.assert_called_once()
    assert umgebung.sitzung == {"nutzer_id": NUTZER_ID}


def test_email_wird_ohne_gross_und_kleinschreibung_gesucht(umgebung):
    anmeldung.anmelden("Nina@Example.DE", PASSWORT, umgebung.sitzung)

    # email__iexact vergleicht ohne Groß-/Kleinschreibung (wie in #14).
    umgebung.nutzer_modell.objects.filter.assert_called_once_with(
        email__iexact="Nina@Example.DE"
    )

    assert umgebung.sitzung == {"nutzer_id": NUTZER_ID}


def test_anmeldung_ersetzt_einen_bereits_angemeldeten_nutzer(umgebung):
    # In dieser Sitzung ist schon ein anderes Konto angemeldet.
    umgebung.sitzung["nutzer_id"] = 99

    anmeldung.anmelden(EMAIL, PASSWORT, umgebung.sitzung)

    umgebung.sitzung.cycle_key.assert_called_once()
    assert umgebung.sitzung == {"nutzer_id": NUTZER_ID}


# =============================================================================
# 2. Abgelehnte Anmeldung (AK 4, 8, 9)
# =============================================================================

def test_unbekannte_email_wird_abgelehnt(umgebung):
    umgebung.nutzer_abfrage.first.return_value = None

    erwarte_ablehnung(umgebung, email="niemand@example.de")

    umgebung.nutzer_modell.objects.filter.assert_called_once_with(
        email__iexact="niemand@example.de"
    )


@pytest.mark.parametrize("passwort", [
    pytest.param("falsch", id="anderes Passwort"),
    pytest.param("", id="leer"),
    pytest.param("test123!", id="andere Schreibweise"),
    pytest.param("Test123! ", id="Leerzeichen am Ende"),
    pytest.param(" Test123!", id="Leerzeichen am Anfang"),
])
def test_falsches_passwort_wird_abgelehnt(umgebung, passwort):
    # Auch Groß-/Kleinschreibung und Leerzeichen gehören zum Passwort.
    erwarte_ablehnung(umgebung, passwort=passwort)


@pytest.mark.parametrize("kontostatus", NICHT_AKTIV)
def test_nicht_aktives_konto_wird_abgelehnt(umgebung, kontostatus):
    umgebung.nutzer.kontostatus = kontostatus

    # Das Passwort stimmt, trotzdem keine Anmeldung.
    erwarte_ablehnung(umgebung)


def test_passwort_wird_nur_mit_einem_hash_verglichen(umgebung):
    # Steht im Feld passwort_hash das Passwort im Klartext,
    # gilt die Eingabe desselben Textes nicht als richtiges Passwort.
    umgebung.nutzer.passwort_hash = PASSWORT

    erwarte_ablehnung(umgebung)


def test_abgelehnte_anmeldung_meldet_niemanden_ab(umgebung):
    # In dieser Sitzung ist schon ein anderes Konto angemeldet.
    umgebung.sitzung["nutzer_id"] = 99

    erwarte_ablehnung(umgebung, passwort="falsch")

    assert umgebung.sitzung == {"nutzer_id": 99}


# =============================================================================
# 3. Abmelden (AK 10, 12)
# =============================================================================

def test_abmelden_beendet_die_sitzung(umgebung):
    umgebung.sitzung["nutzer_id"] = NUTZER_ID

    anmeldung.abmelden(umgebung.sitzung)

    umgebung.sitzung.flush.assert_called_once()
    umgebung.nutzer_modell.objects.filter.assert_not_called()


def test_abmelden_ohne_anmeldung(umgebung):
    # Gelingt auch, wenn niemand angemeldet oder die Sitzung abgelaufen ist.
    anmeldung.abmelden(umgebung.sitzung)

    umgebung.sitzung.flush.assert_called_once()


def test_nach_dem_abmelden_ist_niemand_angemeldet(umgebung):
    anmeldung.anmelden(EMAIL, PASSWORT, umgebung.sitzung)

    assert anmeldung.aktueller_nutzer(umgebung.sitzung) is umgebung.nutzer

    anmeldung.abmelden(umgebung.sitzung)

    assert anmeldung.aktueller_nutzer(umgebung.sitzung) is None


# =============================================================================
# 4. Angemeldeter Nutzer (AK 6, 7, 12, 13, 14)
# =============================================================================

def test_angemeldeter_nutzer_wird_geliefert(umgebung):
    umgebung.sitzung["nutzer_id"] = NUTZER_ID

    nutzer = anmeldung.aktueller_nutzer(umgebung.sitzung)

    assert nutzer is umgebung.nutzer

    umgebung.nutzer_modell.objects.filter.assert_called_once_with(
        pk=NUTZER_ID
    )

    # Die Anmeldung bleibt erhalten (AK 6).
    umgebung.sitzung.flush.assert_not_called()
    assert umgebung.sitzung == {"nutzer_id": NUTZER_ID}


def test_ohne_anmeldung_gibt_es_keinen_nutzer(umgebung):
    # Eine leere Sitzung steht für drei Fälle: nie angemeldet (AK 14),
    # abgemeldet (AK 12) und Sitzung abgelaufen (AK 13). Eine abgelaufene
    # Sitzung lädt Django nicht mehr, der Service bekommt sie leer.
    assert anmeldung.aktueller_nutzer(umgebung.sitzung) is None

    umgebung.nutzer_modell.objects.filter.assert_not_called()
    umgebung.sitzung.flush.assert_not_called()


def test_sitzung_endet_wenn_es_das_konto_nicht_mehr_gibt(umgebung):
    umgebung.sitzung["nutzer_id"] = NUTZER_ID
    umgebung.nutzer_abfrage.first.return_value = None

    assert anmeldung.aktueller_nutzer(umgebung.sitzung) is None

    umgebung.sitzung.flush.assert_called_once()
    assert umgebung.sitzung == {}


@pytest.mark.parametrize("kontostatus", NICHT_AKTIV)
def test_sitzung_endet_wenn_das_konto_nicht_mehr_aktiv_ist(
    umgebung, kontostatus
):
    # Zum Beispiel: Das Konto wird während der Sitzung gesperrt.
    umgebung.sitzung["nutzer_id"] = NUTZER_ID
    umgebung.nutzer.kontostatus = kontostatus

    assert anmeldung.aktueller_nutzer(umgebung.sitzung) is None

    umgebung.sitzung.flush.assert_called_once()
    assert umgebung.sitzung == {}
