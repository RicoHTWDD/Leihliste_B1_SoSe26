from django.db import models


class BenutzerRolle(models.TextChoices):
    ADMIN = 'admin', 'Admin'
    VERLEIHER = 'verleiher', 'Verleiher'
    AUSLEIHER = 'ausleiher', 'Ausleiher'


class Kontostatus(models.TextChoices):
    VERIFIZIERUNG_AUSSTEHEND = 'verifizierung_ausstehend', 'Verifizierung ausstehend'
    AKTIV = 'aktiv', 'Aktiv'
    GESPERRT = 'gesperrt', 'Gesperrt'
    GELOESCHT = 'geloescht', 'Gelöscht'


class Tokentyp(models.TextChoices):
    EMAIL_VERIFIZIERUNG = 'email_verifizierung', 'E-Mail-Verifizierung'
    PASSWORT_ZURUECKSETZEN = 'passwort_zuruecksetzen', 'Passwort zurücksetzen'


class Nutzer(models.Model):
    # Jeder Nutzer gehört zu einer Organisation
    organisation = models.ForeignKey(
        'organisations.Organisation',
        on_delete=models.CASCADE,
        related_name='nutzer'
    )
    vollstaendiger_name = models.CharField(max_length=255)
    # Eindeutige E-Mail — kein Nutzer darf dieselbe E-Mail haben
    email = models.EmailField(unique=True)
    # Passwort wird gehasht gespeichert — nie Klartext!
    passwort_hash = models.CharField(max_length=255)
    # Telefonnummer ist optional
    telefonnummer = models.CharField(max_length=50, null=True, blank=True)
    benutzerrolle = models.CharField(
        max_length=20,
        choices=BenutzerRolle.choices,
        default=BenutzerRolle.AUSLEIHER
    )
    kontostatus = models.CharField(
        max_length=30,
        choices=Kontostatus.choices,
        default=Kontostatus.VERIFIZIERUNG_AUSSTEHEND
    )
    verifiziert_am = models.DateTimeField(null=True, blank=True)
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
        db_table = 'nutzer'

    def __str__(self):
        return f"{self.vollstaendiger_name} ({self.email})"


class AuthToken(models.Model):
    nutzer = models.ForeignKey(
        Nutzer,
        on_delete=models.CASCADE,
        related_name='auth_tokens'
    )
    token_typ = models.CharField(
        max_length=30,
        choices=Tokentyp.choices
    )
    token_hash = models.CharField(max_length=64, unique=True)
    gueltig_bis = models.DateTimeField()
    verwendet_am = models.DateTimeField(null=True, blank=True)
    invalidiert_am = models.DateTimeField(null=True, blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'auth_token'
