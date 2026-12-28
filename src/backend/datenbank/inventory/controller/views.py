"""
Controller: nimmt HTTP-Anfragen an und gibt die Antwort zurück.

Kennt keine Models. Daten kommen ausschließlich über den Service.
Standort und Kategorie werden im Serializer über den Gegenstandstyp aufgelöst.
"""
from django.conf import settings
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import NotAuthenticated
from rest_framework.response import Response

from inventory.controller.serializers import (
    GegenstandsexemplarAnlegenSerializer,
    GegenstandsexemplarBearbeitenSerializer,
    GegenstandsexemplarDetailSerializer,
    GegenstandsexemplarUebersichtSerializer,
    GegenstandstypAnlegenSerializer,
    GegenstandstypBearbeitenSerializer,
    GegenstandstypDetailSerializer,
    GegenstandstypSerializer,
    VerfügbareGegenstandsexemplarSerializer,
    KategorieAusgabeSerializer,
    KategorieSchreibSerializer,
    StandortAusgabeSerializer,
    StandortSchreibSerializer,
    StandortSerializer,
)
from inventory.service import exemplare, typen, kategorien, standorte, organisationskontext


def _organisation_id_ermitteln(*, ohne_demo_erlaubt=False):
    if ohne_demo_erlaubt and not settings.INVENTAR_DEMO_ORGANISATION_SEED_KEY:
        return None

    organisation_id = organisationskontext.demo_organisation_id_lesen()

    if organisation_id is None:
        raise NotAuthenticated(
            "Für die Inventarverwaltung muss eine Anmeldung eingerichtet sein."
        )

    return organisation_id


class VerfügbareGegenstandsexemplarViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/inventory/verfuegbare-exemplare/ – nur verfügbare Exemplare"""

    serializer_class = VerfügbareGegenstandsexemplarSerializer

    def get_queryset(self):
        return exemplare.verfuegbare_lesen()


class GegenstandsexemplarViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /api/inventory/alle-exemplare/                 – alle Exemplare (Übersicht)
    GET /api/inventory/alle-exemplare/?verfuegbar=true  – nur verfügbare
    GET /api/inventory/alle-exemplare/?verfuegbar=false – nur nicht verfügbare
    """

    serializer_class = GegenstandsexemplarUebersichtSerializer

    def get_queryset(self):
        return exemplare.alle_lesen(self.request.query_params.get("verfuegbar"))


class GegenstandsexemplarDetailViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET    /api/inventory/exemplare/{id}/ – Detail eines Exemplars
    POST   /api/inventory/exemplare/      – Exemplar anlegen
    PATCH  /api/inventory/exemplare/{id}/ – Exemplar bearbeiten
    DELETE /api/inventory/exemplare/{id}/ – Exemplar löschen
    """

    serializer_class = GegenstandsexemplarDetailSerializer

    def get_queryset(self):
        return exemplare.alle_lesen()

    def create(self, request):
        # 1. Format prüfen (Serializer) – Fehler → 400
        eingabe = GegenstandsexemplarAnlegenSerializer(data=request.data)
        eingabe.is_valid(raise_exception=True)

        # 2. Service aufrufen – fachliche Ablehnung → 400 mit Feldname
        try:
            exemplar = exemplare.anlegen(eingabe.validated_data)
        except exemplare.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)

        # 3. Erfolg → 201 mit dem neuen Exemplar
        return Response(GegenstandsexemplarDetailSerializer(exemplar).data,
                        status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        # 1. Format prüfen (nur die geschickten Felder) – Fehler → 400
        eingabe = GegenstandsexemplarBearbeitenSerializer(data=request.data, partial=True)
        eingabe.is_valid(raise_exception=True)

        # 2. Service aufrufen – fachliche Ablehnung → 400 mit Feldname
        try:
            exemplar = exemplare.bearbeiten(pk, eingabe.validated_data)
        except exemplare.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)

        # 3. Nicht gefunden → 404, sonst 200 mit dem geänderten Exemplar
        if exemplar is None:
            return Response({"detail": "Dieses Exemplar gibt es nicht."},
                            status=status.HTTP_404_NOT_FOUND)
        return Response(GegenstandsexemplarDetailSerializer(exemplar).data)

    def destroy(self, request, pk=None):
        # 1. Service aufrufen – fachlich verboten → 409 mit Code und Meldung
        try:
            geloescht = exemplare.loeschen(pk)
        except exemplare.RegelVerstoss as verstoss:
            return Response({"code": verstoss.code, "meldung": verstoss.meldung},
                            status=status.HTTP_409_CONFLICT)

        # 2. Nicht gefunden → 404, sonst 204 (gelöscht, keine Daten zurück)
        if not geloescht:
            return Response({"detail": "Dieses Exemplar gibt es nicht."},
                            status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class GegenstandstypViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET    /api/inventory/typen/       – alle Typen
    GET    /api/inventory/typen/{id}/  – Detail eines Typs
    POST   /api/inventory/typen/       – Typ mit mindestens einem Exemplar anlegen
    PATCH  /api/inventory/typen/{id}/  – Typ bearbeiten (ohne Exemplare)
    DELETE /api/inventory/typen/{id}/  – Typ mit allen Exemplaren löschen
    """

    serializer_class = GegenstandstypSerializer

    def get_serializer_class(self):
        if self.action == "retrieve":
            return GegenstandstypDetailSerializer
        return GegenstandstypSerializer

    def get_queryset(self):
        return typen.alle_lesen()

    def get_organisation_id(self):
        return _organisation_id_ermitteln(ohne_demo_erlaubt=True)

    def create(self, request):
        # 1. Format prüfen – Fehler → 400
        eingabe = GegenstandstypAnlegenSerializer(data=request.data)
        eingabe.is_valid(raise_exception=True)

        # 2. Service aufrufen – fachliche Ablehnung → 400 mit Feldname
        try:
            typ = typen.anlegen(
                eingabe.validated_data,
                organisation_id=self.get_organisation_id(),
            )
        except typen.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)

        # 3. Erfolg → 201 mit dem neuen Typ
        return Response(GegenstandstypSerializer(typ).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        # 1. Format prüfen (nur die geschickten Felder) – Fehler → 400
        eingabe = GegenstandstypBearbeitenSerializer(data=request.data, partial=True)
        eingabe.is_valid(raise_exception=True)

        # 2. Service aufrufen – fachliche Ablehnung → 400 mit Feldname
        try:
            typ = typen.bearbeiten(pk, eingabe.validated_data)
        except typen.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)

        # 3. Nicht gefunden → 404, sonst 200
        if typ is None:
            return Response({"detail": "Diesen Gegenstandstyp gibt es nicht."},
                            status=status.HTTP_404_NOT_FOUND)
        return Response(GegenstandstypSerializer(typ).data)

    def destroy(self, request, pk=None):
        # 1. Service aufrufen – fachlich verboten → 409 mit Code und Meldung
        try:
            geloescht = typen.loeschen(pk)
        except typen.RegelVerstoss as verstoss:
            return Response({"code": verstoss.code, "meldung": verstoss.meldung},
                            status=status.HTTP_409_CONFLICT)

        # 2. Nicht gefunden → 404, sonst 204
        if not geloescht:
            return Response({"detail": "Diesen Gegenstandstyp gibt es nicht."},
                            status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)
    
class KategorieViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    def get_queryset(self):
        organisation_id = self.get_organisation_id()
        return kategorien.alle_lesen(organisation_id)

    def get_organisation_id(self):
        return _organisation_id_ermitteln()

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return KategorieSchreibSerializer
        return KategorieAusgabeSerializer

    def create(self, request, *args, **kwargs):
        eingabe = self.get_serializer(data=request.data)
        eingabe.is_valid(raise_exception=True)

        try:
            objekt = kategorien.anlegen(
                eingabe.validated_data,
                organisation_id=self.get_organisation_id(),
            )
        except kategorien.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            KategorieAusgabeSerializer(objekt).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        objekt = self.get_object()
        eingabe = self.get_serializer(
            data=request.data,
            partial=True,
        )
        eingabe.is_valid(raise_exception=True)

        try:
            aktualisiert = kategorien.bearbeiten(
                objekt.pk,
                eingabe.validated_data,
                organisation_id=self.get_organisation_id(),
            )
        except kategorien.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)
        if aktualisiert is None:
            return Response(
                {"detail": "Kategorie nicht gefunden."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(KategorieAusgabeSerializer(aktualisiert).data)


class StandortViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    def get_queryset(self):
        if self.action == "list" and not settings.INVENTAR_DEMO_ORGANISATION_SEED_KEY:
            return exemplare.standorte_lesen().filter(is_archiviert=False)
        organisation_id = self.get_organisation_id()
        return standorte.alle_lesen(organisation_id)

    def get_organisation_id(self):
        return _organisation_id_ermitteln()

    def get_serializer_class(self):
        if self.action == "list" and not settings.INVENTAR_DEMO_ORGANISATION_SEED_KEY:
            return StandortSerializer
        if self.action in ("create", "partial_update"):
            return StandortSchreibSerializer
        return StandortAusgabeSerializer

    def create(self, request, *args, **kwargs):
        eingabe = self.get_serializer(data=request.data)
        eingabe.is_valid(raise_exception=True)

        try:
            objekt = standorte.anlegen(
                eingabe.validated_data,
                organisation_id=self.get_organisation_id(),
            )
        except standorte.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            StandortAusgabeSerializer(objekt).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        objekt = self.get_object()
        eingabe = self.get_serializer(
            data=request.data,
            partial=True,
        )
        eingabe.is_valid(raise_exception=True)

        try:
            aktualisiert = standorte.bearbeiten(
                objekt.pk,
                eingabe.validated_data,
                organisation_id=self.get_organisation_id(),
            )
        except standorte.RegelVerstoss as verstoss:
            return Response(verstoss.feldfehler, status=status.HTTP_400_BAD_REQUEST)
        if aktualisiert is None:
            return Response(
                {"detail": "Standort nicht gefunden."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(StandortAusgabeSerializer(aktualisiert).data)