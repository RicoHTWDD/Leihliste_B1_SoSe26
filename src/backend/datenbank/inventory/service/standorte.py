"""
Service für Standorte.

Der Controller ruft diese Funktionen auf.
Datenbankzugriffe laufen über das Standort-Repository.
"""
from django.db import transaction

from inventory.domaene.regeln import RegelVerstoss
from inventory.domaene import regeln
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

def anlegen_pruefen(daten, *, organisation_id):
    """Prüft Referenzdaten, ohne sie zu speichern."""
    regeln.pruefe_referenzdaten_anlegen(daten)

    if location_repository.name_existiert_fuer_organisation(
        organisation_id,
        daten["name"],
    ):
        raise RegelVerstoss(
            feldfehler={
                "name": ["Dieser Name wird in der Organisation bereits verwendet."]
            }
        )


def _bearbeiten_pruefen(standort, aenderungen):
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
        and location_repository.name_existiert_fuer_organisation(
            standort.organisation_id,
            aenderungen["name"],
            ausschliessen_id=standort.id,
        )
    ):
        raise RegelVerstoss(
            feldfehler={
                "name": ["Dieser Name wird in der Organisation bereits verwendet."]
            }
        )


def bearbeiten_pruefen(standort_id, aenderungen, *, organisation_id):
    """Prüft eine Änderung, ohne sie zu speichern."""
    standort = einzel_lesen(standort_id, organisation_id)
    if standort is None:
        return None

    _bearbeiten_pruefen(standort, aenderungen)
    
@transaction.atomic
def anlegen(daten, *, organisation_id):
    """Legt einen Standort für eine Organisation an."""
    anlegen_pruefen(daten, organisation_id=organisation_id)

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

    _bearbeiten_pruefen(standort, aenderungen)
    return location_repository.aktualisieren(standort, aenderungen)

@transaction.atomic
def loeschen(standort_id, *, organisation_id, vorschau=False):
    standort = einzel_lesen(standort_id, organisation_id)
    if standort is None:
        return None

    if location_repository.ist_verwendet(standort.id):
        if not vorschau:
            location_repository.archivieren(standort)
        return "archiviert"

    if not vorschau:
        location_repository.loeschen(standort)
    return "geloescht"