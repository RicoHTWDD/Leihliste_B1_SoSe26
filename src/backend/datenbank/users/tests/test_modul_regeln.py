"""
Modultests: Domäne der Registrierung – users/domaene/regeln.py

Teststufe:   Modultest – reine Regeln, ohne Datenbank, ohne Netzwerk (schnell, isoliert).
Testbasis:   Akzeptanzkriterien #14, Antworten des PO, Teamentscheidung Sonderzeichenliste.
Verfahren:   Äquivalenzklassen (je Regel gültig / ungültig, ungültige einzeln)
             und Grenzwertanalyse (2-Wert-Variante an der Passwortlänge 9 | 10).
Erwartungen: stehen als feste Werte aus der Testbasis im Test, nicht aus dem Code übernommen.
"""
import pytest

from users.domaene.regeln import (
    RegelVerstoss,
    email_normalisieren,
    passwort_maengel,
    pruefe_email_frei,
    pruefe_registrierung,
)

PFLICHTFELD = "Dieses Feld ist ein Pflichtfeld."
PASSWOERTER_VERSCHIEDEN = "Die Passwörter stimmen nicht überein."
EMAIL_VERGEBEN = "Diese E-Mail-Adresse ist bereits registriert."
SONDERZEICHEN = "!@#$%^&*()-_=+?.,;:"  # Teamentscheidung, gleich im Frontend


def fehler_von(daten):
    """Act: Regel aufrufen und die Feldfehler zurückgeben ({} = keine Fehler)."""
    try:
        pruefe_registrierung(daten)
    except RegelVerstoss as verstoss:
        return verstoss.feldfehler
    return {}


# ---------------------------------------------------------------- gültige Klasse

def test_gueltige_eingabe_wird_angenommen(eingabe):
    assert fehler_von(eingabe) == {}


@pytest.mark.parametrize("telefonnummer", [None, "", "0351 123456"])
def test_telefonnummer_ist_optional(eingabe, telefonnummer):
    eingabe["telefonnummer"] = telefonnummer
    assert fehler_von(eingabe) == {}


# ---------------------------------------------------------------- Pflichtfelder
# Äquivalenzklassen je Pflichtfeld: vorhanden (gültig) | fehlt | leer | nur Leerzeichen (ungültig)

PFLICHTFELDER = ["vollstaendiger_name", "email", "passwort", "passwort_bestaetigung"]


@pytest.mark.parametrize("feld", PFLICHTFELDER)
@pytest.mark.parametrize("wert", ["FEHLT", "", "   "], ids=["fehlt", "leer", "nur_leerzeichen"])
def test_jedes_pflichtfeld_einzeln(eingabe, feld, wert):
    if wert == "FEHLT":
        del eingabe[feld]
    else:
        eingabe[feld] = wert

    fehler = fehler_von(eingabe)

    assert fehler[feld] == PFLICHTFELD
    # ungültige Klasse einzeln: kein Folgefehler an einem anderen Feld
    assert set(fehler) == {feld}


def test_alle_pflichtfelder_leer_melden_jedes_feld():
    assert fehler_von({}) == {feld: PFLICHTFELD for feld in PFLICHTFELDER}


# ---------------------------------------------------------------- Passwortregeln (PO)
# Länge: Klassen < 10 (ungültig) | >= 10 (gültig); Grenzwerte 9 und 10

@pytest.mark.parametrize("passwort, gueltig", [
    ("Ab1!", False),            # Vertreter: deutlich zu kurz
    ("Abcdefg1!", False),       # Grenzwert: 9 Zeichen
    ("Abcdefgh1!", True),       # Grenzwert: 10 Zeichen
    ("Abcdefghijklmn1!", True), # Vertreter: lang genug
])
def test_passwortlaenge(eingabe, passwort, gueltig):
    eingabe["passwort"] = eingabe["passwort_bestaetigung"] = passwort
    assert ("passwort" not in fehler_von(eingabe)) is gueltig


# Zeichenarten: je eine ungültige Klasse einzeln (genau eine Zeichenart fehlt)
@pytest.mark.parametrize("passwort, fehlend", [
    ("abcdefgh1!", "einen Großbuchstaben"),
    ("ABCDEFGH1!", "einen Kleinbuchstaben"),
    ("Abcdefghi!", "eine Ziffer"),
    ("Abcdefghi1", "ein Sonderzeichen"),
])
def test_je_eine_fehlende_zeichenart(eingabe, passwort, fehlend):
    eingabe["passwort"] = eingabe["passwort_bestaetigung"] = passwort
    meldung = fehler_von(eingabe)["passwort"]
    assert fehlend in meldung


def test_mehrere_maengel_werden_gemeinsam_gemeldet():
    assert passwort_maengel("abc") == [
        "mindestens 10 Zeichen",
        "einen Großbuchstaben",
        "eine Ziffer",
        f"ein Sonderzeichen ({SONDERZEICHEN})",
    ]


def test_passwort_ohne_maengel():
    assert passwort_maengel("Sicher!2026x") == []


@pytest.mark.parametrize("zeichen", list(SONDERZEICHEN))
def test_jedes_sonderzeichen_der_liste_zaehlt(eingabe, zeichen):
    eingabe["passwort"] = eingabe["passwort_bestaetigung"] = f"Abcdefghi1{zeichen}"
    assert fehler_von(eingabe) == {}


@pytest.mark.parametrize("zeichen", ["~", "€", " ", "ä", "§"])
def test_zeichen_ausserhalb_der_liste_zaehlt_nicht(eingabe, zeichen):
    eingabe["passwort"] = eingabe["passwort_bestaetigung"] = f"Abcdefghi1{zeichen}"
    assert "ein Sonderzeichen" in fehler_von(eingabe)["passwort"]


# ---------------------------------------------------------------- Passwortbestätigung

def test_verschiedene_passwoerter_werden_abgelehnt(eingabe):
    eingabe["passwort_bestaetigung"] = "Anders!2026x"
    assert fehler_von(eingabe) == {"passwort_bestaetigung": PASSWOERTER_VERSCHIEDEN}


def test_bestaetigung_nicht_geprueft_wenn_passwort_ungueltig(eingabe):
    eingabe["passwort"], eingabe["passwort_bestaetigung"] = "kurz", "anders"
    assert set(fehler_von(eingabe)) == {"passwort"}


# ---------------------------------------------------------------- E-Mail (Risiko D, Domänenteil)

@pytest.mark.parametrize("eingegeben, erwartet", [
    ("nina@example.de", "nina@example.de"),     # schon normalisiert
    ("Nina@Example.DE", "nina@example.de"),     # Großbuchstaben
    ("  nina@example.de ", "nina@example.de"),  # Leerzeichen am Rand
    (None, ""),                                  # kein Wert
])
def test_email_normalisieren(eingegeben, erwartet):
    assert email_normalisieren(eingegeben) == erwartet


def test_vergebene_email_wird_abgelehnt():
    with pytest.raises(RegelVerstoss) as verstoss:
        pruefe_email_frei(True)
    assert verstoss.value.feldfehler == {"email": EMAIL_VERGEBEN}


def test_freie_email_wird_angenommen():
    pruefe_email_frei(False)  # darf keinen Fehler werfen
