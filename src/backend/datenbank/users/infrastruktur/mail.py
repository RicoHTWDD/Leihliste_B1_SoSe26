"""
Infrastruktur: E-Mail-Versand für die Verifizierung (#15).
"""

from django.conf import settings
from django.core.mail import send_mail


def bestaetigungs_email_senden(email, link):
    send_mail(
        subject="E-Mail-Adresse bestätigen",
        message=f"Bitte bestätige deine E-Mail-Adresse über folgenden Link:\n\n{link}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False
    )
