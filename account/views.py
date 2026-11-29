from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy


# Login e logout usam as views prontas do Django (ver urls.py).
# Contas da equipe são criadas com createsuperuser ou pelo /admin/.
class TrocarSenha(SuccessMessageMixin, PasswordChangeView):
    template_name = 'account/trocar-senha.html'
    success_url = reverse_lazy('caixa')
    success_message = 'Senha alterada. Outras sessões desta conta foram encerradas.'
