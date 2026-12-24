"""
Service für Kategorien.

Der Controller ruft diese Funktionen auf.
Datenbankzugriffe laufen über das Kategorie-Repository.
"""
from django.db import transaction

from inventory.domaene.regeln import RegelVerstoss
from inventory.domaene import regeln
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

def anlegen_pruefen(daten, *, organisation_id):
    """Prüft Referenzdaten, ohne sie zu speichern."""
    regeln.pruefe_referenzdaten_anlegen(daten)

    if category_repository.name_existiert_fuer_organisation(
        organisation_id,
        daten["name"],
    ):
        raise RegelVerstoss(
            feldfehler={
                "name": [
                    "Dieser Name wird in der Organisation bereits verwendet."
                ]
            }
        )


def _bearbeiten_pruefen(kategorie, aenderungen):
    unbekannte_felder = set(aenderungen) - FELDER_BEARBEITEN
    if unbekannte_felder:
        raise RegelVerstoss(
            feldfehler={
                feld: ["Dieses Feld kann hier nicht geändert werden."]
                for feld in unbekannte_felder
            }
        )

    regeln.pruefe_referenzdaten_bearbeiten(aenderungen)

    if (
        "name" in aenderungen
        and category_repository.name_existiert_fuer_organisation(
            kategorie.organisation_id,
            aenderungen["name"],
            ausschliessen_id=kategorie.id,
        )
    ):
        raise RegelVerstoss(
            feldfehler={
                "name": [
                    "Dieser Name wird in der Organisation bereits verwendet."
                ]
            }
        )


def bearbeiten_pruefen(kategorie_id, aenderungen, *, organisation_id):
    """Prüft eine Änderung, ohne sie zu speichern."""
    kategorie = einzel_lesen(kategorie_id, organisation_id)
    if kategorie is None:
        return None

    _bearbeiten_pruefen(kategorie, aenderungen)


@transaction.atomic
def anlegen(daten, *, organisation_id):
    """Legt eine Kategorie für eine Organisation an."""
    anlegen_pruefen(daten, organisation_id=organisation_id)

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

    _bearbeiten_pruefen(kategorie, aenderungen)
    return category_repository.aktualisieren(kategorie, aenderungen)

@transaction.atomic
def loeschen(kategorie_id, *, organisation_id, vorschau=False):
    kategorie = einzel_lesen(kategorie_id, organisation_id)
    if kategorie is None:
        return None

    if category_repository.ist_verwendet(kategorie.id):
        if not vorschau:
            category_repository.archivieren(kategorie)
        return "archiviert"

    if not vorschau:
        category_repository.loeschen(kategorie)
    return "geloescht"