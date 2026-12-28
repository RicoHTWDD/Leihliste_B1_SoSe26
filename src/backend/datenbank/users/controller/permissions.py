from rest_framework.permissions import SAFE_METHODS, BasePermission

from users.models import Kontostatus


class IsAktiverNutzer(BasePermission):
    message = "Für diese Funktion ist ein verifiziertes Konto erforderlich."

    def has_permission(self, request, view):
        nutzer = request.user
        return (
            bool(getattr(nutzer, "is_authenticated", False))
            and getattr(nutzer, "kontostatus", None) == Kontostatus.AKTIV
        )


class IsAktivFuerSchreibzugriffe(BasePermission):
    """Lässt öffentliche Lesezugriffe zu, aber nur aktive Konten schreiben."""

    message = "Für Änderungen ist ein verifiziertes Konto erforderlich."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True

        return IsAktiverNutzer().has_permission(request, view)