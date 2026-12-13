
"""
Modultests für die fachlichen Regeln der E-Mail-Verifizierung (#15).

Prüft die Zulässigkeit einer Verifizierungsanfrage und die
Gültigkeitsbedingungen eines Tokens ohne Datenbank und E-Mail-Versand.
Grundlage: Testkonzept #206 und Soll-Modelle zu #15.
"""

from datetime import datetime, timedelta, timezone

import pytest

from users.domaene import regeln
from users.domaene.regeln import RegelVerstoss


JETZT = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

GUELTIG = {
    "kontostatus": "verifizierung_ausstehend",
    "token_typ": "email_verifizierung",
    "gueltig_bis": JETZT + timedelta(hours=1),
    "verwendet_am": None,
    "invalidiert_am": None,
    "jetzt": JETZT,
}


def mit(**aenderungen):
    """Gültige Tokendaten mit einzelnen geänderten Werten."""
    return {**GUELTIG, **aenderungen}


# =============================================================================
# 1. Verifizierungsanfrage
# =============================================================================

def test_verifizierungsanfrage_erlaubt():
    regeln.pruefe_verifizierungsanfrage("verifizierung_ausstehend")


@pytest.mark.parametrize("kontostatus", [
    "aktiv",
    "gesperrt",
    "geloescht",
])
def test_verifizierungsanfrage_abgelehnt(kontostatus):
    with pytest.raises(RegelVerstoss):
        regeln.pruefe_verifizierungsanfrage(kontostatus)


# =============================================================================
# 2. Tokenvalidierung (Risiko R1)
# =============================================================================

def test_gueltiger_token_wird_akzeptiert():
    regeln.pruefe_token_einloesung(**GUELTIG)


@pytest.mark.parametrize("kontostatus", [
    "aktiv",
    "gesperrt",
    "geloescht",
])
def test_token_bei_unzulaessigem_kontostatus(kontostatus):
    with pytest.raises(RegelVerstoss):
        regeln.pruefe_token_einloesung(
            **mit(kontostatus=kontostatus)
        )


@pytest.mark.parametrize("gueltig_bis", [
    JETZT - timedelta(seconds=1),
    JETZT,
])
def test_abgelaufener_token_wird_abgelehnt(gueltig_bis):
    with pytest.raises(RegelVerstoss):
        regeln.pruefe_token_einloesung(
            **mit(gueltig_bis=gueltig_bis)
        )


def test_token_kurz_vor_ablauf_wird_akzeptiert():
    regeln.pruefe_token_einloesung(
        **mit(gueltig_bis=JETZT + timedelta(seconds=1))
    )


def test_verwendeter_token_wird_abgelehnt():
    with pytest.raises(RegelVerstoss):
        regeln.pruefe_token_einloesung(
            **mit(verwendet_am=JETZT - timedelta(minutes=5))
        )


def test_invalidierter_token_wird_abgelehnt():
    with pytest.raises(RegelVerstoss):
        regeln.pruefe_token_einloesung(
            **mit(invalidiert_am=JETZT - timedelta(minutes=5))
        )


def test_falscher_tokentyp_wird_abgelehnt():
    with pytest.raises(RegelVerstoss):
        regeln.pruefe_token_einloesung(
            **mit(token_typ="passwort_zuruecksetzen")
        )
