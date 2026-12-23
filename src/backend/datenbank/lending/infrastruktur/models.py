from datetime import date

from django.core.exceptions import ValidationError
from django.db import models

from inventory.models import Zustand


class Anfragestatus(models.TextChoices):
    EINGEREICHT = 'eingereicht', 'Eingereicht'
    GENEHMIGT = 'genehmigt', 'Genehmigt'
    ABGELEHNT = 'abgelehnt', 'Abgelehnt'
    ZURUECKGEZOGEN = 'zurueckgezogen', 'Zurückgezogen'
    ABGELAUFEN = 'abgelaufen', 'Abgelaufen'


class Ausleihanfrage(models.Model):
    # Ausleiher der die Anfrage stellt
    nutzer = models.ForeignKey(
        'users.Nutzer',
        on_delete=models.CASCADE, 
        related_name='ausleihanfragen'
    )
    # Gegenstandstyp der angefragt wird
    gegenstand = models.ForeignKey(
        'inventory.Gegenstandstyp',
        on_delete=models.PROTECT, # Typ mit Ausleihanfragen darf nicht gelöscht werden (#33)
        related_name='ausleihanfragen'
    )
    # Organisation zu der die Anfrage gehört
    organisation = models.ForeignKey(
        'organisations.Organisation',
        on_delete=models.CASCADE,
        related_name='ausleihanfragen'
    )
    startdatum = models.DateField()
    enddatum = models.DateField()
    anfragestatus = models.CharField(
        max_length=30,
        choices=Anfragestatus.choices,
        default=Anfragestatus.EINGEREICHT
    )
    # Ablehnungsgrund ist optional — nur bei Ablehnung befüllt
    ablehnungsgrund = models.CharField(max_length=500, null=True, blank=True)
    # Nutzer muss Bedingungen akzeptieren bevor Anfrage gestellt wird
    bedingungen_akzeptiert = models.BooleanField(default=False)
    erstellt_am = models.DateTimeField(auto_now_add=True)
    aktualisiert_am = models.DateTimeField(auto_now=True)
    is_seed = models.BooleanField(default=False)
    seed_key = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        help_text="Eindeutiger Schlüssel für vom Projekt verwaltete Seed-Daten."
    )

    class Meta:
        db_table = 'ausleihanfrage'

    def clean(self):
        """Prüfung für Formulare (z. B. Django-Admin). Regeln: lending/domaene/regeln.py"""
        super().clean()
        from lending.domaene.regeln import pruefe_zeitraum

        # Ursprüngliche Werte einer bereits gespeicherten Anfrage laden.
        alt = None
        if self.pk is not None:
            alt = type(self).objects.filter(pk=self.pk).values('startdatum', 'enddatum').first()

        fehler = pruefe_zeitraum(
            self.startdatum, self.enddatum, date.today(),
            startdatum_geaendert=alt is None or self.startdatum != alt['startdatum'],
            enddatum_geaendert=alt is None or self.enddatum != alt['enddatum'],
        )
        # Wie bisher: nur der erste Fehler wird gemeldet.
        if fehler:
            feld = next(iter(fehler))
            raise ValidationError({feld: fehler[feld]})

    def __str__(self):
        return f"Anfrage {self.id} von {self.nutzer} ({self.anfragestatus})"


# ---------------------------------------------------------------- Ausleihe (#41)
# Felder wie AUSLEIHE in docs/technical/datenbankmodell.adoc,
# zustand_vorher / zustand_nachher wie LEIHHISTORIE.
# Namen passen zu lending/domaene/historie.py (#210).

class Ausleihstatus(models.TextChoices):
    AKTIV = 'aktiv', 'Aktiv'
    ZURUECKGEGEBEN = 'zurueckgegeben', 'Zurückgegeben'
    UEBERFAELLIG = 'ueberfaellig', 'Überfällig'
    STORNIERT = 'storniert', 'Storniert'


class Ausleihe(models.Model):
    """Ein Gegenstandsexemplar, das tatsächlich an einen Nutzer ausgegeben wurde.
    Befüllt durch Übergabe (#32, #27), Rückgabe (#59) und Zustand (#30 / #60)."""

    # Genehmigte Anfrage, aus der die Ausleihe entstanden ist (darf fehlen)
    ausleihanfrage = models.ForeignKey(
        Ausleihanfrage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ausleihen'
    )
    # Ausleiher – darüber werden „nur eigene Ausleihen“ gefiltert (AK 1)
    nutzer = models.ForeignKey(
        'users.Nutzer',
        on_delete=models.CASCADE,
        related_name='ausleihen'
    )
    # PROTECT: ein Exemplar mit Historie darf nicht gelöscht werden
    gegenstandsexemplar = models.ForeignKey(
        'inventory.Gegenstandsexemplar',
        on_delete=models.PROTECT,
        related_name='ausleihen'
    )
    ausleihdatum = models.DateField()
    # geplantes Enddatum
    faelligkeitsdatum = models.DateField()
    # leer = noch nicht zurückgegeben
    tatsaechliches_rueckgabedatum = models.DateField(null=True, blank=True)
    ausleihstatus = models.CharField(
        max_length=20,
        choices=Ausleihstatus.choices,
        default=Ausleihstatus.AKTIV
    )
    # Zustand vor der Ausleihe / nach der Rückgabe – nur „sofern hinterlegt“ (AK 6)
    zustand_vorher = models.CharField(
        max_length=20, choices=Zustand.choices, null=True, blank=True
    )
    zustand_nachher = models.CharField(
        max_length=20, choices=Zustand.choices, null=True, blank=True
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)
    aktualisiert_am = models.DateTimeField(auto_now=True)
    is_seed = models.BooleanField(default=False)
    seed_key = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        help_text="Eindeutiger Schlüssel für vom Projekt verwaltete Seed-Daten."
    )

    class Meta:
        db_table = 'ausleihe'

    def __str__(self):
        return f"Ausleihe {self.id} von {self.nutzer} ({self.ausleihstatus})"