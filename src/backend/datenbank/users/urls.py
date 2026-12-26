"""
Adressen (Endpunkte) des Moduls users (#14)
"""
from django.urls import path

from users.controller.views import RegistrierungView

urlpatterns = [
    # POST /api/users/registrierung/
    path("registrierung/", RegistrierungView.as_view(), name="registrierung"),
]