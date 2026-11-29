from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from .views import registrar

urlpatterns = [
    path('registrar/', registrar, name='registrar'),
    path('login/', LoginView.as_view(template_name='account/login.html'), name='acessar'),
    path('sair/', LogoutView.as_view(), name='sair'),
]
