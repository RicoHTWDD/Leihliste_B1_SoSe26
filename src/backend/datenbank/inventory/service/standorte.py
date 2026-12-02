"""
Service für Standorte.

Der Controller ruft diese Funktionen auf.
Datenbankzugriffe laufen über das Standort-Repository.
"""
from django.db import transaction

from inventory.domaene.regeln import RegelVerstoss
from inventory.infrastruktur import location_repository


FELDER_BEARBEITEN = {"name", "beschreibung"}


def alle_lesen(organisation_id):
    """Liefert Standorte der Organisation, einschließlich archivierter."""
    return location_repository.alle_fuer_organisation(
        organisation_id,
        include_archivierte=True,
    )


def einzel_lesen(standort_id, organisation_id):
    """Liefert einen Standort der Organisation oder None."""
    return location_repository.hole_fuer_organisation(
        standort_id,
        organisation_id,
    )


@transaction.atomic
def anlegen(daten, *, organisation_id):
    """Legt einen Standort für eine Organisation an."""
    return location_repository.anlegen(
        organisation_id=organisation_id,
        name=daten["name"],
        beschreibung=daten["beschreibung"],
    )


@transaction.atomic
def bearbeiten(standort_id, aenderungen, *, organisation_id):
    """Bearbeitet Name/Beschreibung, ohne ID oder Organisation zu ändern."""
    standort = einzel_lesen(standort_id, organisation_id)
    if standort is None:
        return None

    unbekannte_felder = set(aenderungen) - FELDER_BEARBEITEN
    if unbekannte_felder:
        raise RegelVerstoss(
            feldfehler={
                feld: ["Dieses Feld kann hier nicht geändert werden."]
                for feld in unbekannte_felder
            }
        )

    return location_repository.aktualisieren(standort, aenderungen)