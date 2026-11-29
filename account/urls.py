from django.urls import path
from .views import registrar, acessar, sair

urlpatterns = [
    path('registrar/', registrar, name='registrar'),
    path('login/', acessar, name='acessar'),
    path('sair/', sair, name='sair'),
]
