from django.contrib import admin

from users.models import Nutzer
from users.service import verifizierung


@admin.register(Nutzer)
class NutzerAdmin(admin.ModelAdmin):
    list_display = (
        "vollstaendiger_name",
        "email",
        "kontostatus",
    )
    fields = (
        "vollstaendiger_name",
        "email",
        "kontostatus",
        "verifizierungsdatum",
    )
    readonly_fields = fields

    @admin.display(description="Verifiziert am")
    def verifizierungsdatum(self, obj):
        if obj is None:
            return "Noch nicht verifiziert"

        zeitpunkt = verifizierung.verifizierungsdatum_lesen(obj.pk)
        return zeitpunkt if zeitpunkt is not None else "Noch nicht verifiziert"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False