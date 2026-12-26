"""
Domäne: fachliche Regeln der Registrierung (Inhalt folgt, #14)
Kennt weder Datenbank noch HTTP: bekommt Werte und entscheidet,
ob sie fachlich zulässig sind. Bei einem Verstoß wird RegelVerstoss
geworfen; der Service reicht ihn an den Controller weiter (→ 400).

Regeln (Akzeptanzkriterien #14):
- Name, E-Mail, Passwort und Passwortbestätigung sind Pflichtfelder.
- Passwort und Passwortbestätigung müssen übereinstimmen.
- Passwort: mindestens 10 Zeichen, mindestens ein Großbuchstabe,
  ein Kleinbuchstabe, eine Ziffer und ein Sonderzeichen aus SONDERZEICHEN.
- Eine E-Mail darf nur einmal registriert sein, ohne Unterschied
  zwischen Groß- und Kleinschreibung.
- Die Telefonnummer ist optional (keine Regel).
"""

import string

PFLICHTFELDER = ("vollstaendiger_name", "email", "passwort", "passwort_bestaetigung")

PASSWORT_MIN_LAENGE = 10
# Feste Liste, auf die sich das Team geeinigt hat – das Frontend nutzt dieselbe.
SONDERZEICHEN = "!@#$%^&*()-_=+?.,;:"

MELDUNG_PFLICHTFELD = "Dieses Feld ist ein Pflichtfeld."
MELDUNG_PASSWOERTER_VERSCHIEDEN = "Die Passwörter stimmen nicht überein."
MELDUNG_EMAIL_VERGEBEN = "Diese E-Mail-Adresse ist bereits registriert."


class RegelVerstoss(Exception):
    """Fachlicher Fehler mit Feldfehlern oder einem Fehlercode."""

    def __init__(self, feldfehler=None, code=None, meldung=None):
        self.feldfehler = feldfehler or {}
        self.code = code
        self.meldung = meldung
        super().__init__(meldung or feldfehler)


def email_normalisieren(email):
    """Leerzeichen am Rand entfernen, alles klein: Nina@x.de und nina@x.de sind dieselbe E-Mail."""
    return (email or "").strip().lower()


def passwort_maengel(passwort):
    """Gibt zurück, was dem Passwort fehlt (leere Liste = Passwort erfüllt alle Regeln)."""
    maengel = []
    if len(passwort) < PASSWORT_MIN_LAENGE:
        maengel.append(f"mindestens {PASSWORT_MIN_LAENGE} Zeichen")
    if not any(zeichen.isupper() for zeichen in passwort):
        maengel.append("einen Großbuchstaben")
    if not any(zeichen.islower() for zeichen in passwort):
        maengel.append("einen Kleinbuchstaben")
    if not any(zeichen in string.digits for zeichen in passwort):
        maengel.append("eine Ziffer")
    if not any(zeichen in SONDERZEICHEN for zeichen in passwort):
        maengel.append(f"ein Sonderzeichen ({SONDERZEICHEN})")
    return maengel


def pruefe_registrierung(daten):
    """
    Prüft alle fachlichen Regeln der Registrierung auf einmal,
    damit Nina alle Fehler gleichzeitig direkt am jeweiligen Feld sieht.
    """
    feldfehler = {}

    # 1. Pflichtfelder: fehlt oder besteht nur aus Leerzeichen
    for feld in PFLICHTFELDER:
        if not str(daten.get(feld) or "").strip():
            feldfehler[feld] = MELDUNG_PFLICHTFELD

    passwort = daten.get("passwort") or ""
    bestaetigung = daten.get("passwort_bestaetigung") or ""

    # 2. Passwortregeln (nur wenn ein Passwort eingegeben wurde)
    if "passwort" not in feldfehler:
        maengel = passwort_maengel(passwort)
        if maengel:
            feldfehler["passwort"] = "Das Passwort braucht " + ", ".join(maengel) + "."

    # 3. Passwort und Bestätigung gleich (nur wenn beide eingegeben wurden)
    if "passwort" not in feldfehler and "passwort_bestaetigung" not in feldfehler:
        if passwort != bestaetigung:
            feldfehler["passwort_bestaetigung"] = MELDUNG_PASSWOERTER_VERSCHIEDEN

    if feldfehler:
        raise RegelVerstoss(feldfehler)


def pruefe_email_frei(vergeben):
    """vergeben: Antwort des Service, ob es die E-Mail schon gibt (True/False)."""
    if vergeben:
        raise RegelVerstoss({"email": MELDUNG_EMAIL_VERGEBEN})


# Regeln der Anmeldung (#16)
AKTIV = "aktiv"

ANMELDUNG_FEHLGESCHLAGEN = "ANMELDUNG_FEHLGESCHLAGEN"
NICHT_ANGEMELDET = "NICHT_ANGEMELDET"

MELDUNG_ANMELDUNG = (
    "Anmeldung fehlgeschlagen. Bitte E-Mail-Adresse und Passwort prüfen."
)
MELDUNG_NICHT_ANGEMELDET = "Bitte melde dich an."


def pruefe_anmeldung(kontostatus, passwort_stimmt):
    """Nur aktive Konten mit korrektem Passwort dürfen sich anmelden."""
    if kontostatus != AKTIV or not passwort_stimmt:
        raise RegelVerstoss(
            code=ANMELDUNG_FEHLGESCHLAGEN,
            meldung=MELDUNG_ANMELDUNG
        )


def pruefe_sitzung(kontostatus):
    """Eine Sitzung gilt nur, solange das Konto aktiv ist."""
    if kontostatus != AKTIV:
        raise RegelVerstoss(
            code=NICHT_ANGEMELDET,
            meldung=MELDUNG_NICHT_ANGEMELDET
        )