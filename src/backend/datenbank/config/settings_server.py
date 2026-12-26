"""
Django-Konfiguration für den Serverbetrieb (#227).

Übernimmt die bestehenden Grundeinstellungen und überschreibt
die für den Serverbetrieb relevanten Konfigurationswerte.
"""

from .settings import *  # noqa: F403

import os

from django.core.exceptions import ImproperlyConfigured


# ---------------------------------------------------------
# Erforderliche Umgebungsvariablen
# ---------------------------------------------------------

def erforderliche_variable(name):
    """Liest eine erforderliche Umgebungsvariable aus."""
    wert = os.environ.get(name)

    if not wert or not wert.strip():
        raise ImproperlyConfigured(
            f"Die Umgebungsvariable {name} muss gesetzt sein."
        )

    return wert


# ---------------------------------------------------------
# Django-Sicherheitseinstellungen
# ---------------------------------------------------------

SECRET_KEY = erforderliche_variable("DJANGO_SECRET_KEY")

DEBUG = False

ALLOWED_HOSTS = [
    host.strip()
    for host in erforderliche_variable("DJANGO_ALLOWED_HOSTS").split(",")
    if host.strip()
]

if not ALLOWED_HOSTS:
    raise ImproperlyConfigured(
        "Mindestens ein erlaubter Host muss angegeben werden."
    )


# ---------------------------------------------------------
# Datenbankverbindung
# ---------------------------------------------------------

DATABASES["default"].update({
    "NAME": erforderliche_variable("DB_NAME"),
    "USER": erforderliche_variable("DB_USER"),
    "PASSWORD": erforderliche_variable("DB_PASSWORD"),
    "HOST": os.environ.get("DB_HOST", "datenbank"),
    "PORT": os.environ.get("DB_PORT", "3306"),
})


# ---------------------------------------------------------
# Statische Dateien und hochgeladene Medien
# ---------------------------------------------------------

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"