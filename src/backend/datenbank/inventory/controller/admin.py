"""
Controller: Django-Admin (Verwaltungsoberfläche unter /admin/)

Der Admin ist neben der REST-Schnittstelle ein zweiter Weg, Daten zu ändern.
Damit die fachlichen Regeln auch hier gelten, darf der Admin nicht selbst
speichern oder löschen, sondern muss – genau wie views.py – den Service aufrufen.
"""
from django import forms                             # Formulare (hier: das Eingabeformular im Admin)
from django.contrib import admin, messages          # admin: Grundklassen; messages: farbige Hinweise oben auf der Seite
from django.core import signing
from django.db import transaction
from django.template.response import TemplateResponse
from django.http import HttpResponseRedirect        # Antwort "geh zu einer anderen Seite"
from django.urls import reverse                     # baut aus einem Seitennamen die passende URL

from inventory.infrastruktur.models import Kategorie, Standort, Gegenstandstyp, Gegenstandsexemplar
from inventory.domaene.regeln import RegelVerstoss
from inventory.service import exemplare, typen, kategorien, standorte      # Service: einziger Weg zum Speichern/Löschen


class GegenstandsexemplarAdminForm(forms.ModelForm):
    """Eingabeformular für Exemplare im Admin.

    Django prüft hier schon das Format (Pflichtfeld, Auswahl aus Liste,
    eindeutige Inventarnummer). clean() fragt zusätzlich den Service,
    ob die Eingabe fachlich erlaubt ist. So steht ein Fehler rot direkt
    am Feld – genau wie bei der REST-Schnittstelle der Feldname im 400.
    """

    class Meta:
        model = Gegenstandsexemplar
        fields = ["gegenstand", "standort", "inventarnummer", "zustand", "verfuegbarkeitsstatus", "bild"]

    def clean(self):
        daten = super().clean()                     # Djangos Formatprüfung zuerst
        if self.errors:                             # Formatfehler? Dann nicht weiter prüfen
            return daten

        try:
            if self.instance.pk is None:            # pk leer → neues Exemplar wird angelegt
                exemplare.anlegen_pruefen({
                    "gegenstand": daten["gegenstand"].pk,   # Formular liefert das Typ-Objekt, Service braucht die ID
                    "inventarnummer": daten["inventarnummer"],
                    "zustand": daten["zustand"],
                    "verfuegbarkeitsstatus": daten["verfuegbarkeitsstatus"],
                    "standort": daten["standort"].pk if daten.get("standort") else None,
                    "bild": daten.get("bild") or None,      # hochgeladene Datei oder kein Bild
                })
            else:                                   # pk vorhanden → bestehendes Exemplar wird bearbeitet
                exemplare.bearbeiten_pruefen(self.instance.pk, _geaenderte_felder(self))
        except exemplare.RegelVerstoss as verstoss:
            # Jede Meldung der Domäne an das passende Feld hängen
            for feld, meldungen in verstoss.feldfehler.items():
                for meldung in meldungen:
                    self.add_error(feld, meldung)
        return daten


def _geaenderte_felder(formular):
    """Nur die Felder, die im Formular wirklich geändert wurden, mit neuem Wert.

    changed_data ist eine Liste der Feldnamen, die sich gegenüber dem
    gespeicherten Stand geändert haben.
    """
    aenderungen = {}
    for feld in formular.changed_data:
        if feld not in exemplare.FELDER_BEARBEITEN:
            continue
        wert = formular.cleaned_data[feld]
        if feld == "standort":
            wert = wert.pk if wert is not None else None   # Formular liefert Objekt, Service braucht die ID
        if feld == "bild" and not wert:
            wert = None                                    # Haken "Löschen" im Admin liefert False → kein Bild
        aenderungen[feld] = wert
    return aenderungen

class KategorieAdminForm(forms.ModelForm):
    class Meta:
        model = Kategorie
        fields = ["organisation", "name", "beschreibung"]

    def clean(self):
        daten = super().clean()
        if self.errors:
            return daten

        werte = {
            "name": daten["name"],
            "beschreibung": daten["beschreibung"],
        }

        try:
            if self.instance.pk is None:
                kategorien.anlegen_pruefen(
                    werte,
                    organisation_id=daten["organisation"].pk,
                )
            else:
                kategorien.bearbeiten_pruefen(
                    self.instance.pk,
                    werte,
                    organisation_id=self.instance.organisation_id,
                )
        except RegelVerstoss as verstoss:
            for feld, meldungen in verstoss.feldfehler.items():
                for meldung in meldungen:
                    self.add_error(feld, meldung)

        return daten


class StandortAdminForm(forms.ModelForm):
    class Meta:
        model = Standort
        fields = ["organisation", "name", "beschreibung"]

    def clean(self):
        daten = super().clean()
        if self.errors:
            return daten

        werte = {
            "name": daten["name"],
            "beschreibung": daten["beschreibung"],
        }

        try:
            if self.instance.pk is None:
                standorte.anlegen_pruefen(
                    werte,
                    organisation_id=daten["organisation"].pk,
                )
            else:
                standorte.bearbeiten_pruefen(
                    self.instance.pk,
                    werte,
                    organisation_id=self.instance.organisation_id,
                )
        except RegelVerstoss as verstoss:
            for feld, meldungen in verstoss.feldfehler.items():
                for meldung in meldungen:
                    self.add_error(feld, meldung)

        return daten

@admin.display(description="Status")
def archivierungsstatus(objekt):
    return "Archiviert" if objekt.is_archiviert else "Aktiv"


@transaction.atomic
def _entfernung_bestaetigen(model_admin, request, queryset, service, bezeichnung):
    bestaetigt = request.POST.get("bestaetigen") == "1"
    if bestaetigt:
        queryset = queryset.select_for_update()

    eintraege = list(queryset)
    plan = [
        [objekt.pk, objekt.name, service.loeschen(
            objekt.pk, organisation_id=objekt.organisation_id, vorschau=True,
        )]
        for objekt in eintraege
    ]
    vorschau = signing.Signer(salt=model_admin.model._meta.label).sign_object(plan)
    if not bestaetigt or request.POST.get("vorschau") != vorschau:
        return TemplateResponse(request, "admin/inventory/entfernung_bestaetigen.html", {
            **model_admin.admin_site.each_context(request),
            "title": "Löschen oder Archivieren bestätigen",
            "opts": model_admin.model._meta,
            "eintraege": eintraege,
            "archivieren": [name for _, name, aktion in plan if aktion == "archiviert"],
            "loeschen": [name for _, name, aktion in plan if aktion == "geloescht"],
            "vorschau": vorschau,
            "geaendert": bestaetigt,
        })

    archiviert = 0
    geloescht = 0
    for objekt in eintraege:
        ergebnis = service.loeschen(objekt.pk, organisation_id=objekt.organisation_id)
        if ergebnis == "archiviert":
            archiviert += 1
        elif ergebnis == "geloescht":
            geloescht += 1

    model_admin.message_user(
        request,
        f"{archiviert} {bezeichnung} archiviert, "
        f"{geloescht} endgültig gelöscht.",
        level=messages.SUCCESS,
    )


# @admin.register(Model) meldet eine Admin-Klasse für dieses Model an.
# Dadurch erscheint es im Admin mit Liste, Detailseite, Anlegen und Löschen.

@admin.register(Kategorie)
class KategorieAdmin(admin.ModelAdmin):
    form = KategorieAdminForm
    list_display = ["name", "organisation", archivierungsstatus]
    actions = ["loeschen_oder_archivieren"]

    def has_delete_permission(self, request, obj=None):
        return False

    def has_entfernen_permission(self, request):
        return self.has_change_permission(request) and super().has_delete_permission(request)

    @admin.action(permissions=["entfernen"], description="Löschen oder archivieren (bei Verwendung)")
    def loeschen_oder_archivieren(self, request, queryset):
        return _entfernung_bestaetigen(self, request, queryset, kategorien, "Kategorie(n)")

    def get_readonly_fields(self, request, obj=None):
        return ["organisation"] if obj is not None else []

    def save_model(self, request, obj, form, change):
        werte = {
            "name": form.cleaned_data["name"],
            "beschreibung": form.cleaned_data["beschreibung"],
        }

        if change:
            gespeichert = kategorien.bearbeiten(
                obj.pk,
                werte,
                organisation_id=obj.organisation_id,
            )
        else:
            gespeichert = kategorien.anlegen(
                werte,
                organisation_id=form.cleaned_data["organisation"].pk,
            )

        if gespeichert is None:
            raise RuntimeError("Die Kategorie konnte nicht gespeichert werden.")

        obj.pk = gespeichert.pk
        obj.organisation_id = gespeichert.organisation_id
        obj.name = gespeichert.name
        obj.beschreibung = gespeichert.beschreibung


@admin.register(Standort)
class StandortAdmin(admin.ModelAdmin):
    form = StandortAdminForm
    list_display = ["name", "organisation", archivierungsstatus]
    actions = ["loeschen_oder_archivieren"]

    def has_delete_permission(self, request, obj=None):
        return False

    def has_entfernen_permission(self, request):
        return self.has_change_permission(request) and super().has_delete_permission(request)

    @admin.action(permissions=["entfernen"], description="Löschen oder archivieren (bei Verwendung)")
    def loeschen_oder_archivieren(self, request, queryset):
        return _entfernung_bestaetigen(self, request, queryset, standorte, "Standort(e)")

    def get_readonly_fields(self, request, obj=None):
        return ["organisation"] if obj is not None else []

    def save_model(self, request, obj, form, change):
        werte = {
            "name": form.cleaned_data["name"],
            "beschreibung": form.cleaned_data["beschreibung"],
        }

        if change:
            gespeichert = standorte.bearbeiten(
                obj.pk,
                werte,
                organisation_id=obj.organisation_id,
            )
        else:
            gespeichert = standorte.anlegen(
                werte,
                organisation_id=form.cleaned_data["organisation"].pk,
            )

        if gespeichert is None:
            raise RuntimeError("Der Standort konnte nicht gespeichert werden.")

        obj.pk = gespeichert.pk
        obj.organisation_id = gespeichert.organisation_id
        obj.name = gespeichert.name
        obj.beschreibung = gespeichert.beschreibung


@admin.register(Gegenstandsexemplar)
class GegenstandsexemplarAdmin(admin.ModelAdmin):
    form = GegenstandsexemplarAdminForm             # unser Formular mit der fachlichen Prüfung
    list_display = ['inventarnummer', 'gegenstand', 'standort', 'verfuegbarkeitsstatus', 'zustand']
    list_filter = ['verfuegbarkeitsstatus', 'zustand', 'standort']   # Filter rechts neben der Liste
    search_fields = ['inventarnummer']                   # Suchfeld über der Liste

    # ------------------------------------------------------------------------
    # Anlegen und Bearbeiten laufen über den Service.
    #
    # Ablauf beim Klick auf "Sichern":
    #   1. Formular.clean()  → Service prüft → Domäne entscheidet
    #      verboten: Formular erscheint wieder, Fehler rot am Feld, nichts gespeichert
    #   2. save_model()      → Service anlegen() bzw. bearbeiten() speichert
    # ------------------------------------------------------------------------

    def get_readonly_fields(self, request, obj=None):
        """Beim Bearbeiten (obj vorhanden) ist der Gegenstandstyp nur lesbar.

        Ein Exemplar wird nicht zu einem anderen Typ verschoben –
        genauso wie bei PATCH über die REST-Schnittstelle.
        """
        if obj is not None:
            return ["gegenstand"]
        return []

    def save_model(self, request, obj, form, change):
        """Wird von Django zum Speichern aufgerufen. Standard wäre obj.save().

        change = False → neues Exemplar, change = True → bestehendes bearbeiten.
        """
        if not change:
            neu = exemplare.anlegen({
                "gegenstand": obj.gegenstand_id,
                "inventarnummer": obj.inventarnummer,
                "zustand": obj.zustand,
                "verfuegbarkeitsstatus": obj.verfuegbarkeitsstatus,
                "standort": obj.standort_id,
                "bild": form.cleaned_data.get("bild") or None,
            })
            # Django braucht danach die ID, um "erfolgreich hinzugefügt"
            # anzuzeigen und zur richtigen Seite zu springen.
            obj.pk = neu.pk
        else:
            exemplare.bearbeiten(obj.pk, _geaenderte_felder(form))

    # ------------------------------------------------------------------------
    # Löschen läuft über den Service, damit die Regeln auch hier gelten.
    #
    # Ablauf beim Klick auf "Löschen" → "Ja, ich bin sicher":
    #   delete_view()  →  delete_model()  →  Service exemplare.loeschen()
    #                                            → Domäne prüft "letztes Exemplar?"
    #   erlaubt:   Exemplar weg, Django zeigt "erfolgreich gelöscht"
    #   verboten:  RegelVerstoss fliegt zurück bis delete_view(),
    #              dort wird er abgefangen und als rote Meldung angezeigt
    # ------------------------------------------------------------------------

    def delete_model(self, request, obj):
        """Wird von Django aufgerufen, um ein einzelnes Objekt zu löschen.

        Standard wäre obj.delete() – also direkt löschen ohne Prüfung.
        Wir überschreiben die Methode und rufen stattdessen den Service auf.
        obj.pk ist die ID des Exemplars.
        """
        exemplare.loeschen(obj.pk)

    def delete_view(self, request, object_id, extra_context=None):
        """Die ganze Löschseite (Rückfrage anzeigen + nach "Ja" löschen).

        super().delete_view(...) führt den normalen Ablauf von Django aus
        und ruft dabei unser delete_model() auf.
        Lehnt die Domäne ab, kommt ein RegelVerstoss hier an:
          1. Meldung der Domäne rot oben auf der Seite anzeigen
          2. zurück zur Detailseite des Exemplars springen
        Weil Django das Löschen in einer Transaktion ausführt,
        wird dabei nichts gelöscht.
        """
        try:
            return super().delete_view(request, object_id, extra_context)
        except exemplare.RegelVerstoss as verstoss:
            # 1. rote Fehlermeldung mit dem Text aus der Domäne
            self.message_user(request, verstoss.meldung, level=messages.ERROR)
            # 2. "admin:<app>_<model>_change" ist der Name der Detailseite im Admin
            return HttpResponseRedirect(reverse(
                "admin:inventory_gegenstandsexemplar_change", args=[object_id]))

    def get_actions(self, request):
        """Liefert die Aktionen über der Liste (Auswahlfeld "Aktion: …").

        Django bietet dort "Ausgewählte löschen" an. Das löscht mehrere
        Exemplare auf einmal und meldet am Ende immer "erfolgreich gelöscht",
        auch wenn die Domäne einzelne abgelehnt hätte. Deshalb entfernen
        wir diese Aktion. Gelöscht wird nur einzeln über die Detailseite.
        """
        aktionen = super().get_actions(request)     # alle Standard-Aktionen holen
        aktionen.pop("delete_selected", None)       # "Ausgewählte löschen" entfernen (None: kein Fehler, falls nicht da)
        return aktionen


class GegenstandstypAdminForm(forms.ModelForm):
    """Eingabeformular für Gegenstandstypen im Admin (nur Bearbeiten).

    Wie beim Exemplar: Django prüft das Format, clean() fragt zusätzlich
    den Service, ob die Änderung fachlich erlaubt ist (z. B. Name ≤ 100 Zeichen).
    Die Organisation ist nicht im Formular – sie kommt vom Standort.
    """

    class Meta:
        model = Gegenstandstyp
        fields = list(typen.FELDER_BEARBEITEN)

    def clean(self):
        daten = super().clean()
        if self.errors:
            return daten
        try:
            typen.bearbeiten_pruefen(
                _geaenderte_typfelder(self),
                organisation_id=self.instance.organisation_id,
                aktuelle_kategorie_id=self.instance.kategorie_id,
            )
        except typen.RegelVerstoss as verstoss:
            for feld, meldungen in verstoss.feldfehler.items():
                for meldung in meldungen:
                    self.add_error(feld, meldung)
        return daten


def _geaenderte_typfelder(formular):
    """Geänderte Felder mit neuem Wert. Kategorie als ID, so wie der Service sie erwartet."""
    aenderungen = {}
    for feld in formular.changed_data:
        wert = formular.cleaned_data[feld]
        if feld == "kategorie":
            wert = wert.pk if wert is not None else None   # Formular liefert Objekt, Service braucht die ID
        aenderungen[feld] = wert
    return aenderungen


@admin.register(Gegenstandstyp)
class GegenstandstypAdmin(admin.ModelAdmin):
    form = GegenstandstypAdminForm
    list_display = ['name', 'kategorie']

    # ------------------------------------------------------------------------
    # Anlegen im Admin ist abgeschaltet: Ein Typ braucht mindestens ein Exemplar,
    # und das einfache Admin-Formular kann Typ + Exemplare nicht zusammen anlegen.
    # Angelegt wird über POST /api/inventory/typen/ (später das Frontend-Formular).
    # ------------------------------------------------------------------------

    def has_add_permission(self, request):
        """False → der Button "Gegenstandstyp hinzufügen" verschwindet."""
        return False

    def save_model(self, request, obj, form, change):
        """Speichern beim Bearbeiten läuft über den Service."""
        typen.bearbeiten(obj.pk, _geaenderte_typfelder(form))

    # --- Löschen über den Service (gleiches Muster wie beim Exemplar) ---------

    def delete_model(self, request, obj):
        """Löscht über den Service – der prüft, ob es Ausleihanfragen gibt."""
        typen.loeschen(obj.pk)

    def delete_view(self, request, object_id, extra_context=None):
        """Fängt eine fachliche Ablehnung ab und zeigt sie als rote Meldung an."""
        try:
            return super().delete_view(request, object_id, extra_context)
        except typen.RegelVerstoss as verstoss:
            self.message_user(request, verstoss.meldung, level=messages.ERROR)
            return HttpResponseRedirect(reverse(
                "admin:inventory_gegenstandstyp_change", args=[object_id]))

    def get_actions(self, request):
        """Mehrfach-Löschen abschalten: Jede Löschung soll einzeln geprüft werden."""
        aktionen = super().get_actions(request)
        aktionen.pop("delete_selected", None)
        return aktionen