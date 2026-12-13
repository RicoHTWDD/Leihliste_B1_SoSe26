
"""
Modultests für die Service-Logik der E-Mail-Verifizierung (#15).

Datenbankzugriffe und E-Mail-Versand werden simuliert.
Die fachlichen Regeln der Domäne werden tatsächlich ausgeführt.
"""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from users.domaene.regeln import RegelVerstoss
from users.models import Nutzer
from users.service import verifizierung


JETZT = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

KLARTEXT_TOKEN = "test-verifizierungstoken"
TOKEN_HASH = sha256(KLARTEXT_TOKEN.encode()).hexdigest()

NEUTRALE_MELDUNG = (
    "Wenn eine Verifizierung aussteht, erhältst du eine E-Mail."
)


@pytest.fixture
def umgebung(monkeypatch, settings):
    """Simuliert ein Nutzerkonto, einen Token und externe Abhängigkeiten."""

    settings.VERIFIZIERUNGS_TOKEN_LAUFZEIT = timedelta(hours=24)
    settings.VERIFIZIERUNGS_URL = "https://example.test/verifizierung"

    nutzer = Mock(
        id=1,
        email="nina@example.de",
        kontostatus="verifizierung_ausstehend",
        verifiziert_am=None
    )

    token = Mock(
        nutzer=nutzer,
        token_typ="email_verifizierung",
        gueltig_bis=JETZT + timedelta(hours=1),
        verwendet_am=None,
        invalidiert_am=None
    )

    nutzer_modell = Mock()
    nutzer_modell.objects.get.return_value = nutzer

    nutzer_abfrage = (
        nutzer_modell.objects.select_for_update.return_value
        .filter.return_value
    )

    nutzer_abfrage.first.return_value = nutzer

    token_modell = Mock()

    token_abfrage = (
        token_modell.objects.filter.return_value
        .select_related.return_value
        .select_for_update.return_value
    )

    token_abfrage.first.return_value = token

    alte_tokens = token_modell.objects.filter.return_value
    alte_tokens.update.return_value = 1

    mailversand = Mock()
    token_generator = Mock(return_value=KLARTEXT_TOKEN)

    monkeypatch.setattr(verifizierung, "Nutzer", nutzer_modell)
    monkeypatch.setattr(verifizierung, "AuthToken", token_modell)
    monkeypatch.setattr(
        verifizierung, "bestaetigungs_email_senden", mailversand
    )

    monkeypatch.setattr(verifizierung.timezone, "now", lambda: JETZT)

    monkeypatch.setattr(
        verifizierung.secrets,
        "token_urlsafe",
        token_generator
    )

    monkeypatch.setattr(
        verifizierung.transaction,
        "atomic",
        lambda *args, **kwargs: nullcontext()
    )

    return SimpleNamespace(
        nutzer=nutzer,
        token=token,
        nutzer_modell=nutzer_modell,
        nutzer_abfrage=nutzer_abfrage,
        token_modell=token_modell,
        token_abfrage=token_abfrage,
        alte_tokens=alte_tokens,
        mailversand=mailversand,
        token_generator=token_generator
    )


# =============================================================================
# 1. Erstversand eines Verifizierungslinks
# =============================================================================

def test_verifizierungslink_wird_erstellt(umgebung):
    verifizierung.verifizierungslink_senden(1)

    umgebung.nutzer_modell.objects.get.assert_called_once_with(pk=1)

    umgebung.token_generator.assert_called_once_with(32)

    umgebung.token_modell.objects.create.assert_called_once()

    daten = umgebung.token_modell.objects.create.call_args.kwargs

    assert daten["nutzer"] == umgebung.nutzer
    assert daten["token_typ"] == "email_verifizierung"
    assert daten["token_hash"] == TOKEN_HASH
    assert daten["gueltig_bis"] == JETZT + timedelta(hours=24)

    umgebung.mailversand.assert_called_once_with(
        umgebung.nutzer.email,
        f"https://example.test/verifizierung?token={KLARTEXT_TOKEN}"
    )


@pytest.mark.parametrize("kontostatus", [
    "aktiv",
    "gesperrt",
    "geloescht",
])
def test_unzulaessiges_konto_erhaelt_keinen_verifizierungslink(
    umgebung, kontostatus
):
    umgebung.nutzer.kontostatus = kontostatus

    with pytest.raises(RegelVerstoss):
        verifizierung.verifizierungslink_senden(1)

    umgebung.token_modell.objects.create.assert_not_called()
    umgebung.mailversand.assert_not_called()


def test_erstversand_fuer_unbekannten_nutzer(umgebung):
    umgebung.nutzer_modell.objects.get.side_effect = Nutzer.DoesNotExist

    with pytest.raises(Nutzer.DoesNotExist):
        verifizierung.verifizierungslink_senden(999)

    umgebung.token_modell.objects.create.assert_not_called()
    umgebung.mailversand.assert_not_called()


# =============================================================================
# 2. Kontoaktivierung (Risiko R1)
# =============================================================================

def test_gueltiger_token_aktiviert_konto(umgebung):
    verifizierung.verifizierung_bestaetigen(KLARTEXT_TOKEN)

    umgebung.token_modell.objects.filter.assert_called_once_with(
        token_hash=TOKEN_HASH
    )

    assert umgebung.nutzer.kontostatus == "aktiv"
    assert umgebung.nutzer.verifiziert_am == JETZT
    assert umgebung.token.verwendet_am == JETZT

    umgebung.nutzer.save.assert_called_once()
    umgebung.token.save.assert_called_once()


def test_unbekannter_token_wird_abgelehnt(umgebung):
    umgebung.token_abfrage.first.return_value = None

    with pytest.raises(RegelVerstoss):
        verifizierung.verifizierung_bestaetigen("unbekannter-token")

    assert umgebung.nutzer.kontostatus == "verifizierung_ausstehend"
    assert umgebung.nutzer.verifiziert_am is None

    umgebung.nutzer.save.assert_not_called()
    umgebung.token.save.assert_not_called()


@pytest.mark.parametrize("feld, wert", [
    ("gueltig_bis", JETZT - timedelta(seconds=1)),
    ("gueltig_bis", JETZT),
    ("verwendet_am", JETZT),
    ("invalidiert_am", JETZT),
    ("token_typ", "passwort_zuruecksetzen"),
])
def test_ungueltiger_token_aktiviert_konto_nicht(umgebung, feld, wert):
    setattr(umgebung.token, feld, wert)

    verwendet_am_vorher = umgebung.token.verwendet_am

    with pytest.raises(RegelVerstoss):
        verifizierung.verifizierung_bestaetigen(KLARTEXT_TOKEN)

    assert umgebung.nutzer.kontostatus == "verifizierung_ausstehend"
    assert umgebung.nutzer.verifiziert_am is None
    assert umgebung.token.verwendet_am == verwendet_am_vorher

    umgebung.nutzer.save.assert_not_called()
    umgebung.token.save.assert_not_called()


@pytest.mark.parametrize("kontostatus", [
    "aktiv",
    "gesperrt",
    "geloescht",
])
def test_unzulaessiges_konto_wird_nicht_aktiviert(umgebung, kontostatus):
    umgebung.nutzer.kontostatus = kontostatus

    with pytest.raises(RegelVerstoss):
        verifizierung.verifizierung_bestaetigen(KLARTEXT_TOKEN)

    assert umgebung.nutzer.kontostatus == kontostatus
    assert umgebung.nutzer.verifiziert_am is None
    assert umgebung.token.verwendet_am is None

    umgebung.nutzer.save.assert_not_called()
    umgebung.token.save.assert_not_called()


def test_token_kann_nicht_zweimal_verwendet_werden(umgebung):
    verifizierung.verifizierung_bestaetigen(KLARTEXT_TOKEN)

    with pytest.raises(RegelVerstoss):
        verifizierung.verifizierung_bestaetigen(KLARTEXT_TOKEN)

    assert umgebung.nutzer.kontostatus == "aktiv"
    assert umgebung.nutzer.verifiziert_am == JETZT
    assert umgebung.token.verwendet_am == JETZT

    umgebung.nutzer.save.assert_called_once()
    umgebung.token.save.assert_called_once()


# =============================================================================
# 3. Erneute Verifizierungsanfrage (Risiko R2)
# =============================================================================

def test_erneute_anfrage_invalidiert_alte_tokens(umgebung):
    antwort = verifizierung.verifizierung_erneut_anfordern(
        "nina@example.de"
    )

    umgebung.nutzer_modell.objects.select_for_update.assert_called_once()

    umgebung.nutzer_modell.objects.select_for_update.return_value \
        .filter.assert_called_once_with(email__iexact="nina@example.de")

    # Nur gültige Verifizierungstokens desselben Nutzers invalidieren.
    # Die Invalidierung muss vor der Erstellung des neuen Tokens erfolgen.
    assert umgebung.token_modell.objects.mock_calls == [
        call.filter(
            nutzer=umgebung.nutzer,
            token_typ="email_verifizierung",
            gueltig_bis__gt=JETZT,
            verwendet_am__isnull=True,
            invalidiert_am__isnull=True
        ),
        call.filter().update(invalidiert_am=JETZT),
        call.create(
            nutzer=umgebung.nutzer,
            token_typ="email_verifizierung",
            token_hash=TOKEN_HASH,
            gueltig_bis=JETZT + timedelta(hours=24)
        )
    ]

    umgebung.token_generator.assert_called_once_with(32)

    umgebung.mailversand.assert_called_once_with(
        umgebung.nutzer.email,
        f"https://example.test/verifizierung?token={KLARTEXT_TOKEN}"
    )

    assert antwort == NEUTRALE_MELDUNG


def test_erneute_anfrage_ohne_gueltige_alte_tokens(umgebung):
    umgebung.alte_tokens.update.return_value = 0

    antwort = verifizierung.verifizierung_erneut_anfordern(
        "nina@example.de"
    )

    umgebung.token_modell.objects.create.assert_called_once()
    umgebung.mailversand.assert_called_once()

    assert antwort == NEUTRALE_MELDUNG


def test_erneute_anfrage_fuer_unbekannte_email(umgebung):
    umgebung.nutzer_abfrage.first.return_value = None

    antwort = verifizierung.verifizierung_erneut_anfordern(
        "unbekannt@example.de"
    )

    umgebung.token_modell.objects.filter.assert_not_called()
    umgebung.token_modell.objects.create.assert_not_called()
    umgebung.mailversand.assert_not_called()

    assert antwort == NEUTRALE_MELDUNG


@pytest.mark.parametrize("kontostatus", [
    "aktiv",
    "gesperrt",
    "geloescht",
])
def test_erneute_anfrage_fuer_unzulaessiges_konto(
    umgebung, kontostatus
):
    umgebung.nutzer.kontostatus = kontostatus

    antwort = verifizierung.verifizierung_erneut_anfordern(
        "nina@example.de"
    )

    umgebung.token_modell.objects.filter.assert_not_called()
    umgebung.token_modell.objects.create.assert_not_called()
    umgebung.mailversand.assert_not_called()

    assert antwort == NEUTRALE_MELDUNG


# =============================================================================
# 4. Verifizierungsdatum lesen
# =============================================================================

@pytest.mark.parametrize("verifiziert_am", [
    JETZT,
    None,
])
def test_verifizierungsdatum_lesen(umgebung, verifiziert_am):
    umgebung.nutzer.verifiziert_am = verifiziert_am

    ergebnis = verifizierung.verifizierungsdatum_lesen(1)

    umgebung.nutzer_modell.objects.get.assert_called_once_with(pk=1)

    assert ergebnis == verifiziert_am

    umgebung.nutzer.save.assert_not_called()


def test_verifizierungsdatum_unbekannter_nutzer(umgebung):
    umgebung.nutzer_modell.objects.get.side_effect = Nutzer.DoesNotExist

    with pytest.raises(Nutzer.DoesNotExist):
        verifizierung.verifizierungsdatum_lesen(999)

    umgebung.nutzer.save.assert_not_called()
