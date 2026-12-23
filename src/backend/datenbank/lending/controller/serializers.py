"""Controller: Ein- und Ausgabeformat der Ausleihanfragen (JSON ↔ Python)."""
from rest_framework import serializers

from lending.infrastruktur.models import Ausleihanfrage
from lending.service import ausleihanfragen


class AusleihanfrageSerializer(serializers.ModelSerializer):
    """Serializer für Ausleihanfragen mit Status"""

    anfragestatus_display = serializers.SerializerMethodField(read_only=True)
    nutzer_name = serializers.CharField(source='nutzer.vollstaendiger_name', read_only=True)
    nutzer_email = serializers.EmailField(source='nutzer.email', read_only=True)
    gegenstand_name = serializers.CharField(source='gegenstand.name', read_only=True)
    organisation_name = serializers.CharField(source='organisation.name', read_only=True)

    class Meta:
        model = Ausleihanfrage
        fields = [
                'id',
                'nutzer',
                'nutzer_name',
                'nutzer_email',
                'gegenstand',
                'gegenstand_name',
                'organisation',
                'organisation_name',
                'startdatum',
                'enddatum',
                'anfragestatus',
                'anfragestatus_display',
                'ablehnungsgrund',
                'bedingungen_akzeptiert',
                'erstellt_am',
                'aktualisiert_am',
            ]
        read_only_fields = [
                'id',
                'nutzer',
                'organisation',
                'anfragestatus',
                'erstellt_am',
                'aktualisiert_am',
            ]

    def validate(self, attrs):
        """Liest die Eingaben aus und lässt sie fachlich prüfen (Regeln: lending/domaene/regeln.py)."""
        alt = self.instance
        # Bei PATCH werden nicht mitgesendete Werte aus der bestehenden Anfrage übernommen.
        startdatum = attrs.get('startdatum', alt.startdatum if alt else None)
        enddatum = attrs.get('enddatum', alt.enddatum if alt else None)
        if 'gegenstand' in attrs:
            gegenstand_vorhanden = attrs['gegenstand'] is not None
        else:
            gegenstand_vorhanden = alt is not None and alt.gegenstand_id is not None

        fehler = ausleihanfragen.eingaben_pruefen(
            startdatum, enddatum, gegenstand_vorhanden,
            neu=alt is None,
            startdatum_geaendert=alt is None or ('startdatum' in attrs and startdatum != alt.startdatum),
            enddatum_geaendert=alt is None or ('enddatum' in attrs and enddatum != alt.enddatum),
        )
        if fehler:
            raise serializers.ValidationError(fehler)
        return attrs

    def get_anfragestatus_display(self, obj):
        """Gibt den lesbaren Status-Namen zurück"""
        return obj.get_anfragestatus_display()


class AnfrageStatusOverviewSerializer(serializers.Serializer):
    """Serializer für Status-Übersicht"""
    status = serializers.CharField()
    label = serializers.CharField()
    count = serializers.IntegerField()


# ---------------------------------------------------------------- Ausleihhistorie (#41)

class AusleiheHistorieSerializer(serializers.Serializer):
    """Eine Ausleihe in der Historie (Angaben aus domaene/historie.py → fuer_anzeige).
    Fehlt eine Angabe (z. B. Zustand nicht hinterlegt), steht null im JSON."""
    bezeichnung = serializers.CharField()
    ausleihdatum = serializers.DateField()
    enddatum = serializers.DateField()
    status = serializers.CharField()
    rueckgabedatum = serializers.DateField(required=False, allow_null=True, default=None)
    zustand_vorher = serializers.CharField(required=False, allow_null=True, default=None)
    zustand_nachher = serializers.CharField(required=False, allow_null=True, default=None)


class AusleihhistorieSerializer(serializers.Serializer):
    """Antwort von GET /api/lending/ausleihhistorie/"""
    aktuelle = AusleiheHistorieSerializer(many=True)
    vergangene = AusleiheHistorieSerializer(many=True)
    hinweis_aktuelle = serializers.CharField(allow_null=True)
    hinweis_vergangene = serializers.CharField(allow_null=True)