"""
Weiterleitung – bitte hier KEINE Models schreiben.

Django sucht die Models einer App immer in `users/models.py`.
Die echten Models liegen in der Schicht Infrastruktur: `infrastruktur/models.py`.
Ohne diese Weiterleitung fände Django die Tabelle nicht
(makemigrations würde sie löschen wollen, `lending` fände `users.Nutzer` nicht).
"""
from .infrastruktur.models import (  # noqa: F401
    BenutzerRolle,
    Kontostatus,
    Nutzer,
)