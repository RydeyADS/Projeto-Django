from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

# Views e formulário prontos do Django; AdminAuthenticationForm só aceita contas da equipe
urlpatterns = [
    path(
        'login/',
        LoginView.as_view(template_name='account/login.html', authentication_form=AdminAuthenticationForm),
        name='acessar',
    ),
    path('sair/', LogoutView.as_view(), name='sair'),
]
