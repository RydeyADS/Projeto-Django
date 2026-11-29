from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

SENHA = 'senha-forte-123'
BLOQUEADO = 'Muitas tentativas'


# Hash rápido só nos testes: cada tentativa de login confere a senha de verdade
@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ContaTestCase(TestCase):
    def setUp(self):
        cache.clear()  # a contagem de tentativas não pode passar de um teste para outro
        self.maria = User.objects.create_user('maria', password=SENHA, is_staff=True)

    def entrar(self, url=None, usuario='maria', senha=SENHA, **extra):
        return self.client.post(url or reverse('acessar'), {'username': usuario, 'password': senha}, **extra)

    def logado(self):
        return '_auth_user_id' in self.client.session


class ContaTests(ContaTestCase):
    def test_login_e_logout_da_equipe(self):
        self.assertContains(self.client.get(reverse('acessar')), 'Entrar')
        self.assertRedirects(self.entrar(), reverse('caixa'))
        self.assertTrue(self.logado())

        self.assertRedirects(self.client.post(reverse('sair')), reverse('acessar'))
        self.assertFalse(self.logado())

    def test_conta_fora_da_equipe_nao_entra(self):
        User.objects.create_user('joao', password=SENHA)
        resposta = self.entrar(usuario='joao')
        self.assertTrue(resposta.context['form'].non_field_errors())
        self.assertFalse(self.logado())

    def test_nao_existe_cadastro_publico(self):
        self.assertEqual(self.client.get('/account/registrar/').status_code, 404)

    def test_senha_errada_mostra_erro(self):
        resposta = self.entrar(senha='errada')
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.context['form'].non_field_errors())
        self.assertFalse(self.logado())

    def test_logout_exige_post(self):
        self.assertEqual(self.client.get(reverse('sair')).status_code, 405)

    def test_next_interno_e_seguido(self):
        resposta = self.entrar(reverse('acessar') + '?next=/produtos/adicionar/')
        self.assertEqual(resposta.url, '/produtos/adicionar/')

    def test_next_externo_e_ignorado(self):
        resposta = self.entrar(reverse('acessar') + '?next=https://exemplo.com/')
        self.assertEqual(resposta.url, reverse('caixa'))


class LimiteDeTentativasTests(ContaTestCase):
    def errar(self, vezes, **kwargs):
        for tentativa in range(vezes):
            resposta = self.entrar(senha=f'errada{tentativa}', **kwargs)
            self.assertNotContains(resposta, BLOQUEADO)

    def assert_bloqueado(self, **kwargs):
        self.assertContains(self.entrar(**kwargs), BLOQUEADO)
        self.assertFalse(self.logado())

    def test_bloqueia_apos_cinco_erros_mesmo_com_a_senha_certa(self):
        self.errar(5)
        self.assert_bloqueado()

    def test_admin_usa_o_mesmo_limite(self):
        url = reverse('admin:login')
        self.errar(5, url=url)
        self.assert_bloqueado(url=url)
        self.assert_bloqueado()  # a contagem é a mesma nas duas telas

    def test_maiusculas_no_usuario_nao_zeram_a_contagem(self):
        self.errar(5, usuario='MARIA')
        self.assert_bloqueado()

    def test_acerto_zera_a_contagem(self):
        self.errar(4)
        self.entrar()
        self.assertTrue(self.logado())
        self.client.post(reverse('sair'))
        self.errar(4)
        self.entrar()
        self.assertTrue(self.logado())

    def test_outro_usuario_e_outro_computador_nao_sao_afetados(self):
        User.objects.create_user('ana', password=SENHA, is_staff=True)
        self.errar(5)
        self.assertEqual(self.entrar(usuario='ana').status_code, 302)
        self.client.post(reverse('sair'))
        self.assertEqual(self.entrar(REMOTE_ADDR='10.0.0.2').status_code, 302)

    def test_libera_depois_de_quinze_minutos(self):
        self.errar(5)
        relogio = 'django.core.cache.backends.locmem.time.time'
        agora = timezone.now().timestamp()
        with mock.patch(relogio, return_value=agora + 14 * 60):
            self.assert_bloqueado()
        with mock.patch(relogio, return_value=agora + 16 * 60):
            self.assertEqual(self.entrar().status_code, 302)


class SessaoTests(ContaTestCase):
    def validade(self):
        return Session.objects.get(session_key=self.client.session.session_key).expire_date

    def assert_vence_em_30_minutos(self):
        restante = self.validade() - timezone.now()
        self.assertTrue(timedelta(minutes=29) < restante <= timedelta(minutes=30), restante)

    def test_cookie_termina_ao_fechar_o_navegador(self):
        self.entrar()
        self.assertEqual(self.client.cookies['sessionid']['max-age'], '')
        self.assert_vence_em_30_minutos()

    def test_uso_renova_o_prazo(self):
        self.entrar()
        Session.objects.update(expire_date=timezone.now() + timedelta(minutes=1))
        self.client.get(reverse('caixa'))
        self.assert_vence_em_30_minutos()

    def test_inatividade_encerra_a_sessao(self):
        self.entrar()
        depois = timezone.now() + timedelta(minutes=31)
        with mock.patch('django.utils.timezone.now', return_value=depois):
            resposta = self.client.get(reverse('caixa'))
        self.assertRedirects(resposta, f"{reverse('acessar')}?next={reverse('caixa')}", fetch_redirect_response=False)


class TrocaDeSenhaTests(ContaTestCase):
    nova = 'outra-senha-bem-forte-9'

    def trocar(self, atual=SENHA, nova=nova):
        return self.client.post(reverse('trocar-senha'), {
            'old_password': atual, 'new_password1': nova, 'new_password2': nova,
        })

    def test_exige_login(self):
        url = reverse('trocar-senha')
        self.assertRedirects(self.client.get(url), f"{reverse('acessar')}?next={url}")

    def test_link_no_menu_e_pagina_sem_cache(self):
        self.client.force_login(self.maria)
        self.assertContains(self.client.get(reverse('caixa')), reverse('trocar-senha'))
        self.assertIn('no-store', self.client.get(reverse('trocar-senha'))['Cache-Control'])
        self.assertIn('no-store', self.client.get(reverse('caixa'))['Cache-Control'])

    def test_recusa_senha_atual_errada_e_senha_fraca(self):
        self.client.force_login(self.maria)
        self.assertIn('old_password', self.trocar(atual='errada').context['form'].errors)
        self.assertIn('new_password2', self.trocar(nova='admin123').context['form'].errors)
        self.maria.refresh_from_db()
        self.assertTrue(self.maria.check_password(SENHA))

    def test_troca_mantem_esta_sessao_e_derruba_as_outras(self):
        outro = self.client_class()
        outro.force_login(self.maria)
        self.entrar()

        self.assertRedirects(self.trocar(), reverse('caixa'))
        self.maria.refresh_from_db()
        self.assertTrue(self.maria.check_password(self.nova))
        self.assertEqual(self.client.get(reverse('caixa')).status_code, 200)
        self.assertEqual(outro.get(reverse('caixa')).status_code, 302)
