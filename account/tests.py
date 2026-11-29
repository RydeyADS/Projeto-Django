from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

SENHA = 'senha-forte-123'


class ContaTests(TestCase):
    def entrar(self, url=None, senha=SENHA):
        return self.client.post(url or reverse('acessar'), {'username': 'maria', 'password': senha})

    def test_cadastro_login_e_logout(self):
        resposta = self.client.post(reverse('registrar'), {
            'username': 'maria', 'first_name': 'Maria Silva', 'email': 'maria@exemplo.com',
            'password1': SENHA, 'password2': SENHA,
        })
        self.assertRedirects(resposta, reverse('listar-produtos'))
        usuario = User.objects.get(username='maria')
        self.assertEqual((usuario.first_name, usuario.email), ('Maria Silva', 'maria@exemplo.com'))
        self.assertFalse(usuario.is_staff)
        # O cadastro já deixa o usuário logado
        self.assertIn('_auth_user_id', self.client.session)
        self.client.post(reverse('sair'))

        self.assertRedirects(self.entrar(), reverse('listar-produtos'))
        self.assertIn('_auth_user_id', self.client.session)

        self.assertRedirects(self.client.post(reverse('sair')), reverse('acessar'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_paginas_abrem(self):
        self.assertContains(self.client.get(reverse('registrar')), 'Criar conta')
        self.assertContains(self.client.get(reverse('acessar')), 'Entrar')

    def test_senha_errada_mostra_erro(self):
        User.objects.create_user('maria', password=SENHA)
        resposta = self.entrar(senha='errada')
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.context['form'].non_field_errors())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_exige_post(self):
        self.assertEqual(self.client.get(reverse('sair')).status_code, 405)

    def test_next_interno_e_seguido(self):
        User.objects.create_user('maria', password=SENHA)
        resposta = self.entrar(reverse('acessar') + '?next=/produtos/adicionar/')
        self.assertEqual(resposta.url, '/produtos/adicionar/')

    def test_next_externo_e_ignorado(self):
        User.objects.create_user('maria', password=SENHA)
        resposta = self.entrar(reverse('acessar') + '?next=https://exemplo.com/')
        self.assertEqual(resposta.url, reverse('listar-produtos'))
