"""
Controller: Django-Admin (Verwaltungsoberfläche unter /admin/)
"""
from django.contrib import admin

from users.infrastruktur.models import Nutzer

admin.site.register(Nutzer)