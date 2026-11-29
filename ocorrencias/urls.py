from django.urls import path

from . import views

urlpatterns = [
    path("", views.pagina),
    path("api/ocorrencias/", views.ocorrencias),
    path("api/ocorrencias/<int:id>/", views.ocorrencia_detalhe),
]
