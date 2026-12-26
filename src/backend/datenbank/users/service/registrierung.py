"""
Service: Ablauf der Registrierung koordinieren (#14)

Einziger Eingang für das Anlegen eines Nutzers über die öffentliche Website.
Reihenfolge wie im Sequenzdiagramm:
1. Domäne prüft die fachlichen Regeln.
2. Infrastruktur: gibt es die E-Mail schon? → Domäne entscheidet.
3. Passwort zur Prüfsumme (Hash) machen, Rolle/Status/Organisation selbst setzen, speichern.
4. Neuen Nutzer an den Controller zurückgeben.
"""
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction

from users.domaene import regeln
from users.domaene.regeln import RegelVerstoss  # noqa: F401 – Controller importiert ihn von hier
from users.infrastruktur.models import BenutzerRolle, Kontostatus, Nutzer


def registrieren(daten):
    """
    daten: vom Serializer geprüfte Eingaben
           (vollstaendiger_name, email, passwort, passwort_bestaetigung, telefonnummer optional).
    Gibt den neuen Nutzer zurück oder wirft RegelVerstoss.
    """
    # 1. Fachliche Regeln: Pflichtfelder, Passwortregeln, Passwortbestätigung
    regeln.pruefe_registrierung(daten)

    # 2. E-Mail schon registriert? (ohne Groß-/Kleinschreibung, Risiko D)
    email = regeln.email_normalisieren(daten["email"])
    vergeben = Nutzer.objects.filter(email__iexact=email).exists()
    regeln.pruefe_email_frei(vergeben)

    # 3. Speichern – Rolle, Status und Organisation legt das System fest (Risiko A),
    #    gespeichert wird nur die Prüfsumme des Passworts (Risiko B).
    try:
        with transaction.atomic():
            return Nutzer.objects.create(
                vollstaendiger_name=daten["vollstaendiger_name"].strip(),
                email=email,
                passwort_hash=make_password(daten["passwort"]),
                telefonnummer=(daten.get("telefonnummer") or "").strip() or None,
                benutzerrolle=BenutzerRolle.AUSLEIHER,
                kontostatus=Kontostatus.VERIFIZIERUNG_AUSSTEHEND,
                organisation=None,  # Ausleiher gehören keiner Organisation an (PO)
            )
    except IntegrityError:
        # Zwei melden sich gleichzeitig mit derselben E-Mail an:
        # die Datenbank lehnt den zweiten ab (unique) → dieselbe Meldung am Feld E-Mail.
        regeln.pruefe_email_frei(True)