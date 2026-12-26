"""
Service: Anwendungsabläufe der Anmeldung (#16)

Einziger Eingang für Anmelden, Abmelden und die Frage „wer ist angemeldet?“.
Reihenfolge wie im Sequenzdiagramm
(docs/design-analysis/16/proposed-flow.puml).

`sitzung` ist die Django-Sitzung (request.session): ein Speicher für
Schlüssel und Werte. Der Service kennt damit kein HTTP – Cookie und Antwort
bleiben Sache des Controllers.

Funktionen:
- anmelden(email, passwort, sitzung)  – prüft und startet die Sitzung
- abmelden(sitzung)                   – beendet die Sitzung
- aktueller_nutzer(sitzung)           – angemeldeter Nutzer oder None
"""
from django.contrib.auth.hashers import check_password

from users.domaene import regeln
from users.domaene.regeln import RegelVerstoss
from users.models import Nutzer

# Unter diesem Schlüssel merkt sich die Sitzung, wer angemeldet ist.
SITZUNG_NUTZER_ID = "nutzer_id"


def anmelden(email, passwort, sitzung):
    """Meldet einen Nutzer an und gibt ihn zurück.

    Ablauf: Nutzer laden → Passwort vergleichen → Domäne fragen →
    Sitzung starten. Wirft RegelVerstoss, wenn die Anmeldung nicht erlaubt
    ist; die Sitzung bleibt dann unverändert.
    """
    # 1. Nutzer laden, ohne Groß-/Kleinschreibung wie in #14 (unbekannt → None)
    nutzer = Nutzer.objects.filter(email__iexact=email).first()

    # 2. Passwort mit dem gespeicherten Hash vergleichen
    #    (Gegenstück zu make_password() in seed_data und Registrierung, #14)
    passwort_stimmt = (
        nutzer is not None
        and check_password(passwort, nutzer.passwort_hash)
    )

    # 3. Die Domäne entscheidet
    regeln.pruefe_anmeldung(
        nutzer.kontostatus if nutzer else None,
        passwort_stimmt
    )

    # 4. Sitzung starten: neuer Sitzungsschlüssel, Nutzer merken
    sitzung.cycle_key()
    sitzung[SITZUNG_NUTZER_ID] = nutzer.pk

    return nutzer


def abmelden(sitzung):
    """Beendet die Sitzung: Daten und Sitzungsschlüssel werden gelöscht."""
    sitzung.flush()


def aktueller_nutzer(sitzung):
    """Gibt den angemeldeten Nutzer zu dieser Sitzung zurück – oder None.

    Ablauf: Nutzer-ID aus der Sitzung lesen → Nutzer laden → Domäne fragen.
    Gibt es das Konto nicht mehr oder ist es nicht mehr aktiv, endet die
    Sitzung.
    """
    nutzer_id = sitzung.get(SITZUNG_NUTZER_ID)

    if nutzer_id is None:
        return None

    nutzer = Nutzer.objects.filter(pk=nutzer_id).first()

    try:
        regeln.pruefe_sitzung(nutzer.kontostatus if nutzer else None)
    except RegelVerstoss:
        sitzung.flush()
        return None

    return nutzer
