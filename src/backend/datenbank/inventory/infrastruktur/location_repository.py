from inventory.infrastruktur.models import Standort


def alle_fuer_organisation(organisation_id, *, include_archivierte=True):
    """Liefert Standorte der angegebenen Organisation."""
    standorte = Standort.objects.filter(
        organisation_id=organisation_id,
    )

    if not include_archivierte:
        standorte = standorte.filter(is_archiviert=False)

    return standorte.order_by("name")


def organisation_id_fuer_standort(standort_id):
    return (
        Standort.objects.filter(pk=standort_id, is_archiviert=False)
        .values_list("organisation_id", flat=True)
        .first()
    )


def hole_fuer_organisation(
    standort_id,
    organisation_id,
    *,
    include_archivierte=True,
):
    standorte = Standort.objects.filter(
        pk=standort_id,
        organisation_id=organisation_id,
    )

    if not include_archivierte:
        standorte = standorte.filter(is_archiviert=False)

    return standorte.first()


def anlegen(*, organisation_id, name, beschreibung):
    """Legt einen Standort für eine Organisation an."""
    return Standort.objects.create(
        organisation_id=organisation_id,
        name=name,
        beschreibung=beschreibung,
    )


def aktualisieren(standort, aenderungen):
    """Aktualisiert erlaubte Felder, ohne Organisation oder Identität zu ändern."""
    geaenderte_felder = []

    for feld in ("name", "beschreibung"):
        if feld in aenderungen:
            setattr(standort, feld, aenderungen[feld])
            geaenderte_felder.append(feld)

    if geaenderte_felder:
        standort.save(update_fields=geaenderte_felder)

    return standort

def name_existiert_fuer_organisation(
    organisation_id,
    name,
    *,
    ausschliessen_id=None,
):
    standorte = Standort.objects.filter(
        organisation_id=organisation_id,
        name=name,
    )

    if ausschliessen_id is not None:
        standorte = standorte.exclude(pk=ausschliessen_id)

    return standorte.exists()

def ist_verwendet(standort_id):
    return Standort.objects.filter(
        pk=standort_id,
        exemplare__isnull=False,
    ).exists()


def archivieren(standort):
    standort.is_archiviert = True
    standort.save(update_fields=["is_archiviert"])


def loeschen(standort):
    standort.delete()