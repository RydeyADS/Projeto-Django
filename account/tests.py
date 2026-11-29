from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

SENHA = 'senha-forte-123'


class ContaTests(TestCase):
    def setUp(self):
        User.objects.create_user('maria', password=SENHA, is_staff=True)

    def entrar(self, url=None, usuario='maria', senha=SENHA):
        return self.client.post(url or reverse('acessar'), {'username': usuario, 'password': senha})

    def test_login_e_logout_da_equipe(self):
        self.assertContains(self.client.get(reverse('acessar')), 'Entrar')
        self.assertRedirects(self.entrar(), reverse('listar-produtos'))
        self.assertIn('_auth_user_id', self.client.session)

        self.assertRedirects(self.client.post(reverse('sair')), reverse('acessar'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_conta_fora_da_equipe_nao_entra(self):
        User.objects.create_user('joao', password=SENHA)
        resposta = self.entrar(usuario='joao')
        self.assertTrue(resposta.context['form'].non_field_errors())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_nao_existe_cadastro_publico(self):
        self.assertEqual(self.client.get('/account/registrar/').status_code, 404)

    def test_senha_errada_mostra_erro(self):
        resposta = self.entrar(senha='errada')
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.context['form'].non_field_errors())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_exige_post(self):
        self.assertEqual(self.client.get(reverse('sair')).status_code, 405)

    def test_next_interno_e_seguido(self):
        resposta = self.entrar(reverse('acessar') + '?next=/produtos/adicionar/')
        self.assertEqual(resposta.url, '/produtos/adicionar/')

    def test_next_externo_e_ignorado(self):
        resposta = self.entrar(reverse('acessar') + '?next=https://exemplo.com/')
        self.assertEqual(resposta.url, reverse('listar-produtos'))
