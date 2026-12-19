"""
Domäne: fachliche Regeln der Anmeldung (#16)

Kennt weder Datenbank noch HTTP noch Sitzung: bekommt Werte und entscheidet,
ob sie fachlich zulässig sind. Bei einem Verstoß wird RegelVerstoss geworfen;
der Service reicht ihn an den Controller weiter (→ 401).

Regeln (Akzeptanzkriterien #16, Soll-Modelle in docs/design-analysis/16/):
- Anmelden darf sich nur ein aktives (verifiziertes) Konto mit dem
  richtigen Passwort (AK 4).
- Unbekanntes Konto, falsches Passwort und nicht aktives Konto führen zu
  derselben Meldung, ohne Angabe des Grundes (AK 8, 9).
- Eine Sitzung gilt nur, solange das Konto aktiv ist.
"""

# Wert wie Kontostatus.AKTIV in users/models.py.
# Bewusst als einfacher Text, damit die Domäne nichts aus der Infrastruktur
# importiert.
AKTIV = "aktiv"

# Codes für abgelehnte Aufrufe (der Controller antwortet dann mit 401)
ANMELDUNG_FEHLGESCHLAGEN = "ANMELDUNG_FEHLGESCHLAGEN"
NICHT_ANGEMELDET = "NICHT_ANGEMELDET"

# Eine Meldung für alle Gründe (AK 8, 9)
MELDUNG_ANMELDUNG = (
    "Anmeldung fehlgeschlagen. Bitte E-Mail-Adresse und Passwort prüfen."
)
MELDUNG_NICHT_ANGEMELDET = "Bitte melde dich an."


class RegelVerstoss(Exception):
    """Eine fachliche Regel ist nicht erfüllt.

    Aufbau wie in inventory/domaene/regeln.py. Zwei Arten:
    - feldfehler: {"feldname": "Meldung"}  → Eingabe falsch
    - code + meldung                       → Aktion nicht erlaubt
      (Anmeldung: der Controller antwortet mit 401)
    """

    def __init__(self, feldfehler=None, code=None, meldung=None):
        self.feldfehler = feldfehler or {}
        self.code = code
        self.meldung = meldung
        super().__init__(meldung or feldfehler)


def pruefe_anmeldung(kontostatus, passwort_stimmt):
    """Anmelden darf sich nur ein aktives Konto mit dem richtigen Passwort.

    Ein unbekanntes Konto kommt hier als kontostatus=None und
    passwort_stimmt=False an. Für jeden Grund dieselbe Meldung.
    """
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
