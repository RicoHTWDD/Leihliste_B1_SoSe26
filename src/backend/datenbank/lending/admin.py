"""
Weiterleitung – bitte hier KEINE Admin-Klassen schreiben.

Django lädt die Admin-Registrierung immer aus `lending/admin.py`.
Die echten Admin-Klassen liegen in der Schicht Controller: `controller/admin.py`.
"""
from .controller import admin  # noqa: F401