import logging

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.controller.serializers import (
    VerifizierungBestaetigenSerializer,
    VerifizierungErneutAnfordernSerializer,
)
from users.domaene.regeln import RegelVerstoss
from users.infrastruktur.mail import MailVersandFehler
from users.service import verifizierung


logger = logging.getLogger(__name__)


class VerifizierungBestaetigenView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifizierungBestaetigenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            verifizierung.verifizierung_bestaetigen(
                serializer.validated_data["token"]
            )
        except RegelVerstoss:
            return Response(
                {"detail": "Der Link ist ungültig oder abgelaufen."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"detail": "Deine E-Mail-Adresse wurde bestätigt."},
            status=status.HTTP_200_OK,
        )


class VerifizierungErneutAnfordernView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifizierungErneutAnfordernSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            meldung = verifizierung.verifizierung_erneut_anfordern(
                serializer.validated_data["email"]
            )
        except MailVersandFehler:
            # Antwort und Status bleiben neutral; der Fehler wird im Serverlog festgehalten.
            logger.exception("Versand der Verifizierungs-E-Mail fehlgeschlagen")
            meldung = verifizierung.NEUTRALE_BESTAETIGUNG

        return Response({"detail": meldung}, status=status.HTTP_200_OK)