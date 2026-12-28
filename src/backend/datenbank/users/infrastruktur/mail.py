import smtplib

from django.conf import settings
from django.core.mail import send_mail


class MailVersandFehler(Exception):
    """Der konfigurierte E-Mail-Dienst konnte die Nachricht nicht senden."""


def bestaetigungs_email_senden(email, link):
    try:
        versendete_nachrichten = send_mail(
            subject="E-Mail-Adresse bestätigen",
            message=(
                "Bitte bestätige deine E-Mail-Adresse über folgenden Link:\n\n"
                f"{link}"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
    except (OSError, smtplib.SMTPException) as fehler:
        raise MailVersandFehler(
            "Die Verifizierungs-E-Mail konnte nicht versendet werden."
        ) from fehler

    if versendete_nachrichten != 1:
        raise MailVersandFehler(
            "Der E-Mail-Dienst hat die Verifizierungs-E-Mail nicht angenommen."
        )