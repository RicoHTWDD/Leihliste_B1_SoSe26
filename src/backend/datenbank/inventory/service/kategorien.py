"""
Service für Kategorien.

Der Controller ruft diese Funktionen auf.
Datenbankzugriffe laufen über das Kategorie-Repository.
"""
from django.db import transaction

from inventory.domaene.regeln import RegelVerstoss
from inventory.infrastruktur import category_repository


FELDER_BEARBEITEN = {"name", "beschreibung"}


def alle_lesen(organisation_id):
    """Liefert Kategorien der Organisation, einschließlich archivierter."""
    return category_repository.alle_fuer_organisation(
        organisation_id,
        include_archivierte=True,
    )


def einzel_lesen(kategorie_id, organisation_id):
    """Liefert eine Kategorie der Organisation oder None."""
    return category_repository.hole_fuer_organisation(
        kategorie_id,
        organisation_id,
    )


@transaction.atomic
def anlegen(daten, *, organisation_id):
    """Legt eine Kategorie für eine Organisation an."""
    return category_repository.anlegen(
        organisation_id=organisation_id,
        name=daten["name"],
        beschreibung=daten["beschreibung"],
    )


@transaction.atomic
def bearbeiten(kategorie_id, aenderungen, *, organisation_id):
    """Bearbeitet Name/Beschreibung, ohne ID oder Organisation zu ändern."""
    kategorie = einzel_lesen(kategorie_id, organisation_id)
    if kategorie is None:
        return None

    unbekannte_felder = set(aenderungen) - FELDER_BEARBEITEN
    if unbekannte_felder:
        raise RegelVerstoss(
            feldfehler={
                feld: ["Dieses Feld kann hier nicht geändert werden."]
                for feld in unbekannte_felder
            }
        )

    return category_repository.aktualisieren(kategorie, aenderungen)