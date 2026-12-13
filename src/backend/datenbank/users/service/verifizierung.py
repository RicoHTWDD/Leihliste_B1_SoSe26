
"""
Service: Anwendungsabläufe der E-Mail-Verifizierung (#15).

Koordiniert die fachlichen Regeln, Datenbankzugriffe
und den Versand der Verifizierungslinks.
"""

import secrets
from hashlib import sha256
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from users.domaene import regeln
from users.domaene.regeln import RegelVerstoss
from users.models import Nutzer, AuthToken, Kontostatus, Tokentyp
from users.infrastruktur.mail import bestaetigungs_email_senden


NEUTRALE_BESTAETIGUNG = (
    "Wenn eine Verifizierung aussteht, erhältst du eine E-Mail."
)


def _verifizierungslink_erstellen(nutzer, jetzt):
    """Erstellt einen Token, speichert dessen Hash und gibt den Link zurück."""

    klartext_token = secrets.token_urlsafe(32)
    token_hash = sha256(klartext_token.encode()).hexdigest()

    gueltig_bis = jetzt + settings.VERIFIZIERUNGS_TOKEN_LAUFZEIT

    parameter = urlencode({"token": klartext_token})
    link = f"{settings.VERIFIZIERUNGS_URL}?{parameter}"

    AuthToken.objects.create(
        nutzer=nutzer,
        token_typ=Tokentyp.EMAIL_VERIFIZIERUNG,
        token_hash=token_hash,
        gueltig_bis=gueltig_bis
    )

    return link


def verifizierungslink_senden(nutzer_id):
    """Erstellt einen Verifizierungstoken und versendet den Link."""

    nutzer = Nutzer.objects.get(pk=nutzer_id)

    regeln.pruefe_verifizierungsanfrage(nutzer.kontostatus)

    jetzt = timezone.now()
    link = _verifizierungslink_erstellen(nutzer, jetzt)

    bestaetigungs_email_senden(nutzer.email, link)


def verifizierung_bestaetigen(token):
    """Prüft einen Verifizierungstoken und aktiviert das Nutzerkonto."""

    token_hash = sha256(token.encode()).hexdigest()

    with transaction.atomic():
        auth_token = (
            AuthToken.objects.filter(token_hash=token_hash)
            .select_related("nutzer")
            .select_for_update()
            .first()
        )

        if auth_token is None:
            raise RegelVerstoss({
                "token": "Der Link ist ungültig oder abgelaufen."
            })

        nutzer = auth_token.nutzer
        jetzt = timezone.now()

        regeln.pruefe_token_einloesung(
            nutzer.kontostatus,
            auth_token.token_typ,
            auth_token.gueltig_bis,
            auth_token.verwendet_am,
            auth_token.invalidiert_am,
            jetzt
        )

        nutzer.kontostatus = Kontostatus.AKTIV
        nutzer.verifiziert_am = jetzt
        auth_token.verwendet_am = jetzt

        nutzer.save()
        auth_token.save()


def verifizierung_erneut_anfordern(email):
    """Invalidiert bisherige gültige Links und versendet einen neuen Link."""

    with transaction.atomic():
        nutzer = (
            Nutzer.objects.select_for_update()
            .filter(email__iexact=email.strip())
            .first()
        )

        # Keine Rückschlüsse auf vorhandene Konten ermöglichen.
        if (
            nutzer is None
            or nutzer.kontostatus != Kontostatus.VERIFIZIERUNG_AUSSTEHEND
        ):
            return NEUTRALE_BESTAETIGUNG

        regeln.pruefe_verifizierungsanfrage(nutzer.kontostatus)

        jetzt = timezone.now()

        # Nur bisherige gültige Verifizierungstokens dieses Nutzers invalidieren.
        AuthToken.objects.filter(
            nutzer=nutzer,
            token_typ=Tokentyp.EMAIL_VERIFIZIERUNG,
            gueltig_bis__gt=jetzt,
            verwendet_am__isnull=True,
            invalidiert_am__isnull=True
        ).update(invalidiert_am=jetzt)

        link = _verifizierungslink_erstellen(nutzer, jetzt)

    bestaetigungs_email_senden(nutzer.email, link)

    return NEUTRALE_BESTAETIGUNG


def verifizierungsdatum_lesen(nutzer_id):
    """Gibt das gespeicherte Verifizierungsdatum eines Nutzers zurück."""

    nutzer = Nutzer.objects.get(pk=nutzer_id)

    return nutzer.verifiziert_am
