from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .controller.views import AusleihanfrageViewSet, AusleihhistorieView

router = DefaultRouter()
router.register(r'anfragen', AusleihanfrageViewSet, basename='anfrage')

urlpatterns = [
    path('ausleihhistorie/', AusleihhistorieView.as_view(), name='ausleihhistorie'),  # #41
    path('', include(router.urls)),
]