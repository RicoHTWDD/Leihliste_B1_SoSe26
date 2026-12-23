"""
Weiterleitung – bitte hier KEINE Models schreiben.

Django sucht die Models einer App immer in `lending/models.py`.
Die echten Models liegen in der Schicht Infrastruktur: `infrastruktur/models.py`.
Andere Module (z. B. seed_data, inventory/tests.py) importieren weiter `from lending.models import …`.
"""
from .infrastruktur.models import (  # noqa: F401
    Anfragestatus,
    Ausleihanfrage,
    Ausleihe,
    Ausleihstatus,
)