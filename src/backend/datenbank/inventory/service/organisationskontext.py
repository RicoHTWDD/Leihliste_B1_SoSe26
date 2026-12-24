"""
Vorläufige Organisationsauflösung für den lokalen Inventar-Demomodus.

Wird nach Integration der Nutzerverwaltung durch die Auflösung
über den authentifizierten Nutzer ersetzt.
"""
from django.conf import settings

from organisations.models import Organisation


def demo_organisation_id_lesen():
    seed_key = settings.INVENTAR_DEMO_ORGANISATION_SEED_KEY

    if not settings.DEBUG or not seed_key:
        return None

    return (
        Organisation.objects
        .filter(seed_key=seed_key, is_seed=True)
        .values_list("id", flat=True)
        .first()
    )