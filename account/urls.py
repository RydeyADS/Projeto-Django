from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from django.views.decorators.cache import never_cache

from .forms import LoginComLimite
from .views import TrocarSenha

# Views prontas do Django; o formulário só aceita a equipe e limita as tentativas
urlpatterns = [
    path(
        'login/',
        LoginView.as_view(template_name='account/login.html', authentication_form=LoginComLimite),
        name='acessar',
    ),
    path('sair/', LogoutView.as_view(), name='sair'),
    path('senha/', never_cache(TrocarSenha.as_view()), name='trocar-senha'),
]
