"""
Service: Abläufe rund um Ausleihanfragen (lending)

Einziger Eingang des Controllers zu den Daten. Fragt zuerst die Domäne
(fachliche Regeln) und arbeitet danach mit den Models (Infrastruktur).
"""
from datetime import date

from lending.domaene import regeln
from lending.domaene.regeln import RegelVerstoss  # noqa: F401 – Controller importiert ihn von hier
from lending.infrastruktur.models import Anfragestatus, Ausleihanfrage


# ---------------------------------------------------------------- Lesen (#127)

def eigene_lesen(nutzer):
    """Alle Anfragen des angemeldeten Nutzers (nie die anderer)."""
    return (Ausleihanfrage.objects
            .select_related("nutzer", "gegenstand", "organisation")
            .filter(nutzer=nutzer))


def offene_lesen(nutzer):
    return eigene_lesen(nutzer).filter(anfragestatus__in=regeln.OFFENE_STATUS)


def genehmigte_lesen(nutzer):
    return eigene_lesen(nutzer).filter(anfragestatus=Anfragestatus.GENEHMIGT)


def abgelehnte_lesen(nutzer):
    return eigene_lesen(nutzer).filter(anfragestatus=Anfragestatus.ABGELEHNT)


def status_uebersicht():
    """Anzahl der Anfragen je Status (über alle Nutzer)."""
    return [
        {"status": wert, "label": bezeichnung,
         "count": Ausleihanfrage.objects.filter(anfragestatus=wert).count()}
        for wert, bezeichnung in Anfragestatus.choices
    ]


# ---------------------------------------------------------------- Anlegen (#136, #134)

def eingaben_pruefen(startdatum, enddatum, gegenstand_vorhanden, neu,
                     startdatum_geaendert, enddatum_geaendert):
    """Für den Serializer: fachliche Prüfung der Eingaben. → {feld: meldung}"""
    fehler = {}
    if neu:
        fehler.update(regeln.pruefe_pflichtfelder_neue_anfrage(
            startdatum, enddatum, gegenstand_vorhanden))
    fehler.update(regeln.pruefe_zeitraum(
        startdatum, enddatum, date.today(), startdatum_geaendert, enddatum_geaendert))
    return fehler


def anlegen(nutzer, daten):
    """Neue Anfrage: Nutzer und Organisation setzt das System, nie das Frontend."""
    return Ausleihanfrage.objects.create(
        **daten,
        nutzer=nutzer,
        organisation=nutzer.organisation,
    )


# ---------------------------------------------------------------- Status ändern

def status_aendern(anfrage, neuer_status, ablehnungsgrund=None):
    regeln.pruefe_statuswechsel(neuer_status, ablehnungsgrund, Anfragestatus.values)
    if neuer_status == Anfragestatus.ABGELEHNT:
        anfrage.ablehnungsgrund = ablehnungsgrund
    anfrage.anfragestatus = neuer_status
    anfrage.save()
    return anfrage


def genehmigen(anfrage):
    anfrage.anfragestatus = Anfragestatus.GENEHMIGT
    anfrage.save()
    return anfrage


def ablehnen(anfrage, ablehnungsgrund):
    regeln.pruefe_ablehnung(ablehnungsgrund)
    anfrage.anfragestatus = Anfragestatus.ABGELEHNT
    anfrage.ablehnungsgrund = ablehnungsgrund
    anfrage.save()
    return anfrage