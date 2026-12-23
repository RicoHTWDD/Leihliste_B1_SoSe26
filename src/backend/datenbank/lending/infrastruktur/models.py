from datetime import date

from django.core.exceptions import ValidationError
from django.db import models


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