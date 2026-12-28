from django.urls import path

from users.controller.views import (
    VerifizierungBestaetigenView,
    VerifizierungErneutAnfordernView,
)


urlpatterns = [
    path(
        "verifizierung/bestaetigen/",
        VerifizierungBestaetigenView.as_view(),
        name="verifizierung-bestaetigen",
    ),
    path(
        "verifizierung/erneut-anfordern/",
        VerifizierungErneutAnfordernView.as_view(),
        name="verifizierung-erneut-anfordern",
    ),
]