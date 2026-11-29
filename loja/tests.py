import io
import os
import shutil
import tempfile
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Categoria, Pedido, Produto


class LojaTestCase(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(nome='Informática')
        self.produto = Produto.objects.create(
            descricao='Mouse', categoria=self.categoria, quantidade=10, valor=Decimal('49.90')
        )

    def entrar_como_equipe(self):
        self.client.force_login(User.objects.create_user('equipe', is_staff=True))


class AcessoTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        produto, categoria = [self.produto.pk], [self.categoria.pk]
        self.urls = [
            reverse('listar-produtos'),
            reverse('detalhar-produto', args=produto),
            reverse('adicionar-produto'),
            reverse('editar-produto', args=produto),
            reverse('excluir-produto', args=produto),
            reverse('listar-categorias'),
            reverse('adicionar-categoria'),
            reverse('editar-categoria', args=categoria),
            reverse('excluir-categoria', args=categoria),
            reverse('listar-compras'),
            reverse('registrar-compra'),
            reverse('painel'),
        ]

    def assert_bloqueado(self):
        dados = {'descricao': 'Teclado', 'quantidade': 5, 'valor': '1', 'nome': 'Nova'}
        for url in self.urls:
            for resposta in (self.client.get(url), self.client.post(url, dados)):
                self.assertRedirects(resposta, f"{reverse('acessar')}?next={url}")
        self.assertEqual(list(Produto.objects.values_list('descricao', flat=True)), ['Mouse'])
        self.assertEqual(list(Categoria.objects.values_list('nome', flat=True)), ['Informática'])

    def test_visitante_nao_acessa(self):
        self.assert_bloqueado()

    def test_conta_fora_da_equipe_nao_acessa(self):
        self.client.force_login(User.objects.create_user('comum'))
        self.assert_bloqueado()

    def test_equipe_acessa_tudo(self):
        self.entrar_como_equipe()
        for url in self.urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        # GET na exclusão só pede confirmação
        self.assertTrue(Produto.objects.filter(pk=self.produto.pk).exists())

    def test_carrinho_nao_existe_mais(self):
        self.assertEqual(self.client.get('/carrinho/').status_code, 404)


class ProdutoTests(LojaTestCase):
    dados = {'descricao': 'Teclado', 'quantidade': 5, 'valor': '120.00'}

    def setUp(self):
        super().setUp()
        self.entrar_como_equipe()

    def test_lista_em_cartoes(self):
        resposta = self.client.get(reverse('listar-produtos'))
        self.assertContains(resposta, 'R$ 49,90')
        self.assertContains(resposta, reverse('editar-produto', args=[self.produto.pk]))

    def test_produto_inexistente_da_404(self):
        self.assertEqual(self.client.get(reverse('detalhar-produto', args=[999])).status_code, 404)

    def test_busca(self):
        Produto.objects.create(descricao='Teclado', valor=1)
        resposta = self.client.get(reverse('listar-produtos'), {'q': 'mou'})
        self.assertEqual(list(resposta.context['produtos']), [self.produto])

    def test_relacionados_sao_da_mesma_categoria(self):
        irmao = Produto.objects.create(descricao='Teclado', categoria=self.categoria, valor=1)
        Produto.objects.create(descricao='Caneca', valor=1)
        resposta = self.client.get(reverse('detalhar-produto', args=[self.produto.pk]))
        self.assertEqual(list(resposta.context['relacionados']), [irmao])

    def test_cadastra_edita_e_exclui(self):
        self.client.post(reverse('adicionar-produto'), self.dados)
        self.assertTrue(Produto.objects.filter(descricao='Teclado').exists())

        self.client.post(reverse('editar-produto', args=[self.produto.pk]), self.dados | {'descricao': 'Mouse sem fio'})
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.descricao, 'Mouse sem fio')

        self.client.post(reverse('excluir-produto', args=[self.produto.pk]))
        self.assertFalse(Produto.objects.filter(pk=self.produto.pk).exists())

    def test_categoria_cadastra_edita_e_protege(self):
        self.client.post(reverse('adicionar-categoria'), {'nome': 'Casa'})
        nova = Categoria.objects.get(nome='Casa')
        self.client.post(reverse('editar-categoria', args=[nova.pk]), {'nome': 'Cozinha'})
        self.client.post(reverse('excluir-categoria', args=[nova.pk]))
        self.assertFalse(Categoria.objects.filter(pk=nova.pk).exists())

        # Categoria com produto não pode ser excluída
        self.client.post(reverse('excluir-categoria', args=[self.categoria.pk]))
        self.assertTrue(Categoria.objects.filter(pk=self.categoria.pk).exists())

    def test_rejeita_valores_negativos(self):
        resposta = self.client.post(reverse('adicionar-produto'), self.dados | {'quantidade': -1, 'valor': '-1'})
        self.assertEqual(set(resposta.context['form'].errors), {'quantidade', 'valor'})
        self.assertEqual(Produto.objects.count(), 1)

    def test_envio_de_imagem(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta)
        arquivo = io.BytesIO()
        Image.new('RGB', (2, 2)).save(arquivo, 'PNG')
        with override_settings(MEDIA_ROOT=pasta):
            falsa = SimpleUploadedFile('falsa.png', b'isto nao e imagem', 'image/png')
            resposta = self.client.post(reverse('adicionar-produto'), self.dados | {'imagem': falsa})
            self.assertIn('imagem', resposta.context['form'].errors)

            foto = SimpleUploadedFile('foto.png', arquivo.getvalue(), 'image/png')
            self.client.post(reverse('adicionar-produto'), self.dados | {'imagem': foto})
            produto = Produto.objects.get(descricao='Teclado')
            self.assertContains(self.client.get(reverse('listar-produtos')), produto.imagem.url)


class CompraTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.outro = Produto.objects.create(descricao='Zip', quantidade=5, valor=Decimal('1.00'))
        self.entrar_como_equipe()

    def registrar(self, *itens, **campos):
        """Envia o formulário como o navegador: 5 linhas, as não usadas em branco."""
        dados = {'nome': 'Maria', 'pagamento': 'pix'} | campos
        dados |= {'itens-TOTAL_FORMS': 5, 'itens-INITIAL_FORMS': 0, 'itens-MIN_NUM_FORMS': 1, 'itens-MAX_NUM_FORMS': 5}
        for indice in range(5):
            produto, quantidade = itens[indice] if indice < len(itens) else ('', '')
            dados[f'itens-{indice}-produto'] = getattr(produto, 'pk', produto)
            dados[f'itens-{indice}-quantidade'] = quantidade
        return self.client.post(reverse('registrar-compra'), dados)

    def assert_nada_gravado(self):
        self.assertFalse(Pedido.objects.exists())
        self.assertEqual(
            list(Produto.objects.values_list('descricao', 'quantidade')), [('Mouse', 10), ('Zip', 5)]
        )

    def test_listas_em_portugues(self):
        resposta = self.client.get(reverse('registrar-compra'))
        self.assertContains(resposta, 'Selecione uma opção')
        self.assertNotContains(resposta, 'Select an option')

    def test_registra_baixa_estoque_e_lista(self):
        self.assertRedirects(self.registrar((self.produto, 2), (self.outro, 3)), reverse('listar-compras'))

        compra = Pedido.objects.get()
        self.assertEqual((compra.nome, compra.total), ('Maria', Decimal('102.80')))
        self.assertEqual(compra.itens.count(), 2)
        self.produto.refresh_from_db()
        self.outro.refresh_from_db()
        self.assertEqual((self.produto.quantidade, self.outro.quantidade), (8, 2))
        self.assertContains(self.client.get(reverse('listar-compras')), '2x Mouse')

    def test_preco_novo_nao_muda_compra_antiga(self):
        self.registrar((self.produto, 1))
        Produto.objects.update(valor=Decimal('99.00'))
        self.assertEqual(Pedido.objects.get().itens.get().valor, Decimal('49.90'))

    def test_estoque_insuficiente_nao_grava_nada(self):
        resposta = self.registrar((self.produto, 2), (self.outro, 6))
        self.assertContains(resposta, 'Estoque insuficiente')
        self.assert_nada_gravado()

    def test_mesmo_produto_em_duas_linhas_soma_no_estoque(self):
        resposta = self.registrar((self.outro, 3), (self.outro, 3))
        self.assertContains(resposta, 'Estoque insuficiente')
        self.assert_nada_gravado()

    def test_dados_invalidos_nao_gravam(self):
        envios = [
            self.registrar(),  # sem itens
            self.registrar((self.produto, 0)),
            self.registrar((self.produto, '')),
            self.registrar((self.produto, 1), nome=''),
            self.registrar((self.produto, 1), pagamento='fiado'),
        ]
        for resposta in envios:
            self.assertEqual(resposta.status_code, 200)
        self.assert_nada_gravado()

    def test_produto_vendido_nao_pode_ser_excluido(self):
        self.registrar((self.produto, 1))
        self.client.post(reverse('excluir-produto', args=[self.produto.pk]))
        self.assertTrue(Produto.objects.filter(pk=self.produto.pk).exists())

    def test_painel_soma_vendas(self):
        self.registrar((self.produto, 2))
        contexto = self.client.get(reverse('painel')).context
        self.assertEqual(contexto['dia'], {'quantidade': 1, 'total': Decimal('99.80')})
        self.assertEqual(contexto['ticket_medio'], Decimal('99.80'))
        self.assertEqual(contexto['mais_vendidos'][0]['vendidos'], 2)
        self.assertEqual(contexto['mais_vendidos'][0]['receita'], Decimal('99.80'))
        self.assertEqual(contexto['semana'][-1]['quantidade'], 1)


class PopularTests(TestCase):
    def test_popular_pode_rodar_duas_vezes(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta)
        with override_settings(DEBUG=True, MEDIA_ROOT=pasta):
            call_command('popular', stdout=io.StringIO())
            imagens = sorted(p.imagem.name for p in Produto.objects.all())
            self.assertFalse(Produto.objects.filter(detalhes='').exists())
            Produto.objects.filter(descricao='Fone Pulse').update(detalhes='Texto meu')
            call_command('popular', stdout=io.StringIO())
            self.assertEqual(Produto.objects.get(descricao='Fone Pulse').detalhes, 'Texto meu')
            # Todos com imagem, e a segunda execução não troca nem duplica arquivos
            self.assertTrue(all(imagens))
            self.assertEqual(sorted(p.imagem.name for p in Produto.objects.all()), imagens)
            self.assertEqual(len(os.listdir(os.path.join(pasta, 'produtos'))), 6)
        self.assertEqual((Produto.objects.count(), Categoria.objects.count(), Pedido.objects.count()), (6, 3, 1))
        self.assertFalse(User.objects.exists())
