"""
Modultests für die fachlichen Regeln der Anmeldung (#16).

Prüft ohne Datenbank, HTTP und Sitzung, wer sich anmelden darf, wie lange
eine Sitzung gilt und dass jede Ablehnung gleich aussieht.
Grundlage: Soll-Modelle zu #16 (docs/design-analysis/16/) und
Testkonzept #205.

Ausführen:  python -m pytest users/tests/test_modul_anmeldung_regeln.py
"""

import pytest

from users.domaene import regeln
from users.domaene.regeln import RegelVerstoss
from users.models import Kontostatus


# Jeder Kontostatus außer "aktiv" (Werte wie Kontostatus in users/models.py)
NICHT_AKTIV = [
    "verifizierung_ausstehend",
    "gesperrt",
    "geloescht",
]

# Entscheidungstabelle der Anmeldung: (Kontostatus, Passwort stimmt).
# Erlaubt ist nur ("aktiv", True). Alle anderen Kombinationen stehen hier.
# Kontostatus None bedeutet: Zu der E-Mail-Adresse gibt es kein Konto.
ABGELEHNT = [
    ("aktiv", False),
    ("verifizierung_ausstehend", True),
    ("verifizierung_ausstehend", False),
    ("gesperrt", True),
    ("gesperrt", False),
    ("geloescht", True),
    ("geloescht", False),
    (None, True),
    (None, False),
]


# =============================================================================
# 1. Anmeldung (AK 4)
# =============================================================================

def test_aktives_konto_mit_richtigem_passwort_darf_sich_anmelden():
    regeln.pruefe_anmeldung("aktiv", True)


@pytest.mark.parametrize("kontostatus, passwort_stimmt", ABGELEHNT)
def test_anmeldung_wird_abgelehnt(kontostatus, passwort_stimmt):
    with pytest.raises(RegelVerstoss) as fall:
        regeln.pruefe_anmeldung(kontostatus, passwort_stimmt)

    assert fall.value.code == regeln.ANMELDUNG_FEHLGESCHLAGEN

    # Kein Fehler an einem Feld: Er würde verraten, ob die E-Mail-Adresse
    # oder das Passwort falsch war.
    assert fall.value.feldfehler == {}


@pytest.mark.parametrize("kontostatus", [
    pytest.param("", id="leer"),
    pytest.param("AKTIV", id="andere Schreibweise"),
    pytest.param("unbekannt", id="unbekannter Wert"),
])
def test_unbekannter_statuswert_wird_abgelehnt(kontostatus):
    # Im Zweifel keine Anmeldung: Erlaubt ist nur genau der Wert "aktiv".
    with pytest.raises(RegelVerstoss):
        regeln.pruefe_anmeldung(kontostatus, True)


# =============================================================================
# 2. Generische Fehlermeldung (AK 8, 9)
# =============================================================================

def test_jede_ablehnung_sieht_gleich_aus():
    # Unbekanntes Konto, falsches Passwort und nicht aktives Konto dürfen
    # sich weder im Code noch in der Meldung unterscheiden.
    ablehnungen = set()

    for kontostatus, passwort_stimmt in ABGELEHNT:
        with pytest.raises(RegelVerstoss) as fall:
            regeln.pruefe_anmeldung(kontostatus, passwort_stimmt)

        ablehnungen.add((fall.value.code, fall.value.meldung))

    assert ablehnungen == {
        (regeln.ANMELDUNG_FEHLGESCHLAGEN, regeln.MELDUNG_ANMELDUNG)
    }


# =============================================================================
# 3. Gültigkeit der Sitzung
# =============================================================================

def test_sitzung_gilt_fuer_aktives_konto():
    regeln.pruefe_sitzung("aktiv")


@pytest.mark.parametrize("kontostatus", NICHT_AKTIV + [None])
def test_sitzung_endet_fuer_nicht_aktives_konto(kontostatus):
    # None bedeutet: Das Konto zur Sitzung gibt es nicht mehr.
    with pytest.raises(RegelVerstoss) as fall:
        regeln.pruefe_sitzung(kontostatus)

    assert fall.value.code == regeln.NICHT_ANGEMELDET
    assert fall.value.meldung == regeln.MELDUNG_NICHT_ANGEMELDET


# =============================================================================
# 4. RegelVerstoss
# =============================================================================

def test_regelverstoss_mit_code_und_meldung():
    verstoss = RegelVerstoss(code="CODE", meldung="Meldung")

    assert verstoss.code == "CODE"
    assert verstoss.meldung == "Meldung"
    assert verstoss.feldfehler == {}
    assert str(verstoss) == "Meldung"


def test_regelverstoss_mit_feldfehlern():
    # Aufruf wie in inventory/ sowie in #14 und #15: RegelVerstoss(feldfehler)
    verstoss = RegelVerstoss({"email": "Meldung"})

    assert verstoss.feldfehler == {"email": "Meldung"}
    assert verstoss.code is None
    assert verstoss.meldung is None


# =============================================================================
# 5. Statuswerte der Domäne und des Models
# =============================================================================

def test_statuswerte_passen_zum_model():
    # Die Domäne kennt den Kontostatus nur als Text. Ändert sich ein Wert im
    # Model oder kommt ein neuer Status dazu, schlägt dieser Test fehl.
    assert regeln.AKTIV == Kontostatus.AKTIV
    assert sorted([regeln.AKTIV] + NICHT_AKTIV) == sorted(Kontostatus.values)
