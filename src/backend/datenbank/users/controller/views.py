"""
Controller: Registrierung (#14)

Nimmt die Anfrage an, lässt den Serializer das Format prüfen,
ruft den Service auf und gibt den passenden Statuscode zurück.
Greift nie direkt auf die Datenbank zu.
"""
import logging

from django.db import DatabaseError
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.controller.serializers import NutzerAntwortSerializer, RegistrierungSerializer
from users.service import registrierung

logger = logging.getLogger(__name__)


class RegistrierungView(APIView):
    """POST /api/users/registrierung/ – Konto für einen Ausleiher anlegen"""

    # Ohne Anmeldung erreichbar – man hat ja noch kein Konto
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        # 1. Format prüfen (Feld fehlt, E-Mail ungültig) → 400 mit Meldung am Feld
        eingabe = RegistrierungSerializer(data=request.data)
        if not eingabe.is_valid():
            return Response(eingabe.errors, status=status.HTTP_400_BAD_REQUEST)

        # 2. Service aufrufen; fachliche Fehler kommen als RegelVerstoss zurück → 400
        try:
            nutzer = registrierung.registrieren(eingabe.validated_data)
        except registrierung.RegelVerstoss as fehler:
            # gleiches Format wie die Serializer-Fehler: {"feld": ["Meldung"]}
            antwort = {feld: [meldung] for feld, meldung in fehler.feldfehler.items()}
            return Response(antwort, status=status.HTTP_400_BAD_REQUEST)
        except DatabaseError:
            # z. B. Datenbank nicht erreichbar – keine technischen Details nach außen (Risiko C)
            logger.exception("Registrierung fehlgeschlagen")
            return Response(
                {"meldung": "Registrierung zurzeit nicht möglich. Bitte später erneut versuchen."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # 3. Erfolg → 201 mit id, Name, E-Mail, Kontostatus
        return Response(NutzerAntwortSerializer(nutzer).data, status=status.HTTP_201_CREATED)