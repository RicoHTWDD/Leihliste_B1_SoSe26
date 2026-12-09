"""
Controller: Serializer für die Registrierung (#14)

Prüfen nur das Format (JSON → Python und zurück), keine fachlichen Regeln.
Bewusst einfache Serializer statt ModelSerializer: Es werden NUR die hier
genannten Felder angenommen. Mitgeschickte Rolle, Kontostatus oder
Organisation werden ignoriert (Risiko A).
"""
from rest_framework import serializers

PFLICHT = "Dieses Feld ist ein Pflichtfeld."
ZU_LANG = "Dieser Eintrag ist zu lang."


class RegistrierungSerializer(serializers.Serializer):
    """Eingabe: POST /api/users/registrierung/"""

    # allow_blank=True: ob ein Feld leer ist, entscheidet die Domäne (einheitliche Meldung)
    vollstaendiger_name = serializers.CharField(
        max_length=255, allow_blank=True,
        error_messages={"required": PFLICHT, "max_length": ZU_LANG},
    )
    email = serializers.EmailField(
        max_length=254,
        error_messages={
            "required": PFLICHT,
            "blank": PFLICHT,
            "invalid": "Bitte eine gültige E-Mail-Adresse eingeben.",
            "max_length": ZU_LANG,
        },
    )
    # write_only: Passwörter werden nie zurückgegeben (Risiko B)
    # trim_whitespace=False: Leerzeichen gehören zum Passwort
    passwort = serializers.CharField(
        write_only=True, allow_blank=True, trim_whitespace=False,
        error_messages={"required": PFLICHT},
    )
    passwort_bestaetigung = serializers.CharField(
        write_only=True, allow_blank=True, trim_whitespace=False,
        error_messages={"required": PFLICHT},
    )
    telefonnummer = serializers.CharField(
        max_length=50, required=False, allow_blank=True, allow_null=True,
        error_messages={"max_length": ZU_LANG},
    )


class NutzerAntwortSerializer(serializers.Serializer):
    """Ausgabe nach erfolgreicher Registrierung – nie Passwort oder Prüfsumme (Risiko B)."""

    id = serializers.IntegerField()
    vollstaendiger_name = serializers.CharField()
    email = serializers.EmailField()
    kontostatus = serializers.CharField()