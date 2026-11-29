from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Produto


class ProdutoTests(TestCase):
    def setUp(self):
        self.produto = Produto.objects.create(descricao='Mouse', quantidade=10, valor=Decimal('49.90'))
        self.dados = {'descricao': 'Teclado', 'quantidade': 5, 'valor': '120.00'}
        self.urls_restritas = [
            reverse('adicionar-produto'),
            reverse('editar-produto', args=[self.produto.pk]),
            reverse('excluir-produto', args=[self.produto.pk]),
        ]

    def entrar_como_equipe(self):
        self.client.force_login(User.objects.create_user('equipe', is_staff=True))

    def test_visitante_ve_lista_e_detalhes(self):
        self.assertContains(self.client.get(reverse('listar-produtos')), 'R$ 49,90')
        self.assertContains(self.client.get(reverse('detalhar-produto', args=[self.produto.pk])), 'Mouse')

    def test_produto_inexistente_da_404(self):
        self.assertEqual(self.client.get(reverse('detalhar-produto', args=[999])).status_code, 404)

    def assert_bloqueado(self):
        for url in self.urls_restritas:
            resposta = self.client.post(url, self.dados)
            self.assertRedirects(resposta, f"{reverse('acessar')}?next={url}")
        self.assertEqual(list(Produto.objects.values_list('descricao', flat=True)), ['Mouse'])

    def test_visitante_nao_altera(self):
        self.assert_bloqueado()

    def test_usuario_comum_nao_altera(self):
        self.client.force_login(User.objects.create_user('comum'))
        self.assert_bloqueado()

    def test_equipe_cadastra_edita_e_exclui(self):
        self.entrar_como_equipe()
        for url in self.urls_restritas:
            self.assertEqual(self.client.get(url).status_code, 200)
        # GET na exclusão só pede confirmação
        self.assertTrue(Produto.objects.filter(pk=self.produto.pk).exists())

        self.client.post(reverse('adicionar-produto'), self.dados)
        self.assertTrue(Produto.objects.filter(descricao='Teclado').exists())

        self.client.post(reverse('editar-produto', args=[self.produto.pk]), self.dados | {'descricao': 'Mouse sem fio'})
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.descricao, 'Mouse sem fio')

        self.client.post(reverse('excluir-produto', args=[self.produto.pk]))
        self.assertFalse(Produto.objects.filter(pk=self.produto.pk).exists())

    def test_rejeita_valores_negativos(self):
        self.entrar_como_equipe()
        resposta = self.client.post(reverse('adicionar-produto'), self.dados | {'quantidade': -1, 'valor': '-1'})
        self.assertEqual(set(resposta.context['form'].errors), {'quantidade', 'valor'})
        self.assertEqual(Produto.objects.count(), 1)
