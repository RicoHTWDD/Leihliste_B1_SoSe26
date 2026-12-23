"""
Controller: REST-Endpunkte für Ausleihanfragen (lending)

Nimmt HTTP entgegen, ruft den Service auf und gibt JSON zurück.
Keine fachlichen Regeln hier – die stehen in lending/domaene/regeln.py.

API Endpoints:
- GET   /api/lending/anfragen/                      - eigene Anfragen (mit Filter/Suche/Sortierung)
- GET   /api/lending/anfragen/?anfragestatus=…      - filtern
- GET   /api/lending/anfragen/meine_anfragen/       - eigene Anfragen (#127)
- GET   /api/lending/anfragen/offen/                - nur offene
- GET   /api/lending/anfragen/genehmigt/            - nur genehmigte
- GET   /api/lending/anfragen/abgelehnt/            - nur abgelehnte
- GET   /api/lending/anfragen/status_overview/      - Anzahl je Status
- PATCH /api/lending/anfragen/{id}/update_status/   - Status ändern
- POST  /api/lending/anfragen/{id}/genehmigen/      - genehmigen
- POST  /api/lending/anfragen/{id}/ablehnen/        - ablehnen (mit Grund)
- GET   /api/lending/ausleihhistorie/               - eigene Ausleihhistorie (#41)
"""
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from lending.controller.serializers import AusleihanfrageSerializer, AusleihhistorieSerializer
from lending.service import ausleihanfragen, ausleihhistorie
from users.models import Nutzer
from lending.service.ausleihanfragen import RegelVerstoss


def _fehler(verstoss):
    return Response({'error': verstoss.meldung}, status=status.HTTP_400_BAD_REQUEST)


class AusleihanfrageViewSet(viewsets.ModelViewSet):
    serializer_class = AusleihanfrageSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['anfragestatus', 'organisation', 'nutzer', 'gegenstand']
    search_fields = ['nutzer__vollstaendiger_name', 'nutzer__email', 'gegenstand__name']
    ordering_fields = ['erstellt_am', 'startdatum', 'enddatum']

    def get_queryset(self):
        """Nur die Anfragen der eingeloggten Nutzerin, nie die anderer."""
        return ausleihanfragen.eigene_lesen(self.request.user)

    def perform_create(self, serializer):
        """Nutzer und Organisation setzt der Service, nicht das Frontend."""
        serializer.instance = ausleihanfragen.anlegen(self.request.user, serializer.validated_data)

    def _liste(self, anfragen):
        return Response(self.get_serializer(anfragen, many=True).data)

    # ---------------------------------------------------------------- Lesen

    @action(detail=False, methods=['get'])
    def meine_anfragen(self, request):
        return self._liste(ausleihanfragen.eigene_lesen(request.user))

    @action(detail=False, methods=['get'])
    def offen(self, request):
        return self._liste(ausleihanfragen.offene_lesen(request.user))

    @action(detail=False, methods=['get'])
    def genehmigt(self, request):
        return self._liste(ausleihanfragen.genehmigte_lesen(request.user))

    @action(detail=False, methods=['get'])
    def abgelehnt(self, request):
        return self._liste(ausleihanfragen.abgelehnte_lesen(request.user))

    @action(detail=False, methods=['get'])
    def status_overview(self, request):
        """Antwort: [{"status": "eingereicht", "label": "Eingereicht", "count": 5}, …]"""
        return Response(ausleihanfragen.status_uebersicht())

    # ---------------------------------------------------------------- Status ändern

    @action(detail=True, methods=['patch'])
    def update_status(self, request, pk=None):
        """Body: {"anfragestatus": "abgelehnt", "ablehnungsgrund": "…"} (Grund nur bei Ablehnung)"""
        anfrage = self.get_object()
        try:
            ausleihanfragen.status_aendern(
                anfrage, request.data.get('anfragestatus'), request.data.get('ablehnungsgrund'))
        except RegelVerstoss as verstoss:
            return _fehler(verstoss)
        return Response(self.get_serializer(anfrage).data)

    @action(detail=True, methods=['post'])
    def genehmigen(self, request, pk=None):
        anfrage = ausleihanfragen.genehmigen(self.get_object())
        return Response(self.get_serializer(anfrage).data)

    @action(detail=True, methods=['post'])
    def ablehnen(self, request, pk=None):
        anfrage = self.get_object()
        try:
            ausleihanfragen.ablehnen(anfrage, request.data.get('ablehnungsgrund', ''))
        except RegelVerstoss as verstoss:
            return _fehler(verstoss)
        return Response(self.get_serializer(anfrage).data)


# ---------------------------------------------------------------- Ausleihhistorie (#41)

class NurAngemeldeteNutzer(BasePermission):
    """Wie IsAuthenticated, aber für unser Model Nutzer.
    Ohne Anmeldung antwortet Django REST Framework mit 401.
    Die eigentliche Anmeldung kommt mit #16."""

    def has_permission(self, request, view):
        return isinstance(request.user, Nutzer)


class AusleihhistorieView(APIView):
    """GET /api/lending/ausleihhistorie/ – aktuelle und vergangene Ausleihen der angemeldeten Nutzerin.
    Der Nutzer kommt nur aus der Anmeldung (request.user), nie aus Adresse oder JSON."""
    permission_classes = [NurAngemeldeteNutzer]

    def get_authenticate_header(self, request):
        # Ohne Anmeldung 401 statt 403 (Sequenzdiagramm Schritt 3).
        # Wird überflüssig, sobald #16 eine eigene Anmeldung mitbringt.
        return 'Session'

    def get(self, request):
        daten = ausleihhistorie.historie_lesen(request.user)
        return Response(AusleihhistorieSerializer(daten).data)