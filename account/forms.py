import hashlib

from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError

LIMITE_DE_TENTATIVAS = 5
BLOQUEIO_EM_SEGUNDOS = 15 * 60


class LoginComLimite(AdminAuthenticationForm):
    """Só aceita a equipe e bloqueia por um tempo quem erra a senha várias vezes.

    Usado no login da loja e no /admin/. A contagem é por usuário e endereço de origem,
    para que alguém de outro computador não consiga bloquear o administrador.
    """

    def clean(self):
        usuario = self.cleaned_data.get('username')
        if not usuario or not self.cleaned_data.get('password'):
            return super().clean()

        # shortcut: contagem na memória do processo (zera ao reiniciar e usa o IP direto);
        # com vários processos ou proxy, configurar um cache compartilhado e o IP real
        origem = self.request.META.get('REMOTE_ADDR', '')
        chave = 'login:' + hashlib.sha256(f'{origem}|{usuario.lower()}'.encode()).hexdigest()
        cache.add(chave, 0, BLOQUEIO_EM_SEGUNDOS)
        # Conta antes de conferir a senha: envios simultâneos não furam o limite
        tentativa = cache.incr(chave)
        if tentativa > LIMITE_DE_TENTATIVAS:
            raise ValidationError(
                f'Muitas tentativas. Aguarde {BLOQUEIO_EM_SEGUNDOS // 60} minutos e tente novamente.'
            )
        if tentativa == LIMITE_DE_TENTATIVAS:
            cache.touch(chave, BLOQUEIO_EM_SEGUNDOS)

        dados = super().clean()  # levanta erro se a senha não conferir
        cache.delete(chave)
        return dados
