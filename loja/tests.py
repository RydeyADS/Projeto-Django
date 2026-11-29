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

    def entrar_como_cliente(self):
        cliente = User.objects.create_user('comum')
        self.client.force_login(cliente)
        return cliente


class ProdutoTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.dados = {'descricao': 'Teclado', 'quantidade': 5, 'valor': '120.00'}
        self.urls_restritas = [
            reverse('adicionar-produto'),
            reverse('editar-produto', args=[self.produto.pk]),
            reverse('excluir-produto', args=[self.produto.pk]),
            reverse('adicionar-categoria'),
            reverse('editar-categoria', args=[self.categoria.pk]),
            reverse('excluir-categoria', args=[self.categoria.pk]),
            reverse('listar-categorias'),
            reverse('painel'),
        ]

    def test_visitante_ve_lista_e_detalhes(self):
        self.assertContains(self.client.get(reverse('listar-produtos')), 'R$ 49,90')
        detalhes = self.client.get(reverse('detalhar-produto', args=[self.produto.pk]))
        self.assertContains(detalhes, 'Entre para comprar')

    def test_cartao_compra_conforme_usuario_e_estoque(self):
        lista = reverse('listar-produtos')
        adicionar = reverse('adicionar-ao-carrinho', args=[self.produto.pk])
        detalhes = reverse('detalhar-produto', args=[self.produto.pk])

        visitante = self.client.get(lista)
        self.assertContains(visitante, f"{reverse('acessar')}?next={detalhes}")
        self.assertNotContains(visitante, adicionar)

        self.entrar_como_cliente()
        self.assertContains(self.client.get(lista), adicionar)

        Produto.objects.update(quantidade=0)
        esgotado = self.client.get(lista)
        self.assertContains(esgotado, 'Produto sem estoque')
        self.assertNotContains(esgotado, adicionar)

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

    def assert_bloqueado(self):
        for url in self.urls_restritas:
            resposta = self.client.post(url, self.dados | {'nome': 'Nova'})
            self.assertRedirects(resposta, f"{reverse('acessar')}?next={url}")
        self.assertEqual(list(Produto.objects.values_list('descricao', flat=True)), ['Mouse'])
        self.assertEqual(list(Categoria.objects.values_list('nome', flat=True)), ['Informática'])

    def test_visitante_nao_altera(self):
        self.assert_bloqueado()

    def test_usuario_comum_nao_altera(self):
        self.entrar_como_cliente()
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

    def test_categoria_cadastra_edita_e_protege(self):
        self.entrar_como_equipe()
        self.client.post(reverse('adicionar-categoria'), {'nome': 'Casa'})
        nova = Categoria.objects.get(nome='Casa')
        self.client.post(reverse('editar-categoria', args=[nova.pk]), {'nome': 'Cozinha'})
        self.client.post(reverse('excluir-categoria', args=[nova.pk]))
        self.assertFalse(Categoria.objects.filter(pk=nova.pk).exists())

        # Categoria com produto não pode ser excluída
        self.client.post(reverse('excluir-categoria', args=[self.categoria.pk]))
        self.assertTrue(Categoria.objects.filter(pk=self.categoria.pk).exists())

    def test_rejeita_valores_negativos(self):
        self.entrar_como_equipe()
        resposta = self.client.post(reverse('adicionar-produto'), self.dados | {'quantidade': -1, 'valor': '-1'})
        self.assertEqual(set(resposta.context['form'].errors), {'quantidade', 'valor'})
        self.assertEqual(Produto.objects.count(), 1)

    def test_envio_de_imagem(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta)
        self.entrar_como_equipe()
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


class CarrinhoTests(LojaTestCase):
    dados = {'nome': 'Maria', 'endereco': 'Rua A, 1', 'pagamento': 'pix'}

    def adicionar(self):
        return self.client.post(reverse('adicionar-ao-carrinho', args=[self.produto.pk]))

    def carrinho(self):
        return self.client.session.get('carrinho', {})

    def test_visitante_precisa_entrar(self):
        url = reverse('carrinho')
        self.assertRedirects(self.client.get(url), f"{reverse('acessar')}?next={url}")

    def test_adiciona_mostra_total_e_remove(self):
        self.entrar_como_cliente()
        self.adicionar()
        self.adicionar()
        resposta = self.client.get(reverse('carrinho'))
        self.assertContains(resposta, 'Carrinho (2)')
        self.assertEqual(resposta.context['total'], Decimal('99.80'))
        self.client.post(reverse('remover-do-carrinho', args=[self.produto.pk]))
        self.assertEqual(self.carrinho(), {})

    def test_nao_passa_do_estoque(self):
        Produto.objects.update(quantidade=1)
        self.entrar_como_cliente()
        self.adicionar()
        self.adicionar()
        self.assertEqual(self.carrinho(), {str(self.produto.pk): 1})

    def test_compra_cria_pedido_e_baixa_estoque(self):
        cliente = self.entrar_como_cliente()
        self.adicionar()
        self.adicionar()
        self.assertEqual(self.client.get(reverse('finalizar-compra')).status_code, 200)
        self.client.post(reverse('finalizar-compra'), self.dados)

        pedido = Pedido.objects.get()
        self.assertEqual((pedido.cliente, pedido.total), (cliente, Decimal('99.80')))
        self.assertEqual(pedido.itens.get().quantidade, 2)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.quantidade, 8)
        self.assertEqual(self.carrinho(), {})

    def test_estoque_insuficiente_nao_grava_nada(self):
        outro = Produto.objects.create(descricao='Zip', quantidade=5, valor=1)
        self.entrar_como_cliente()
        self.client.post(reverse('adicionar-ao-carrinho', args=[outro.pk]))
        self.adicionar()
        Produto.objects.filter(pk=outro.pk).update(quantidade=0)  # vendido por outra pessoa
        self.client.post(reverse('finalizar-compra'), self.dados)

        self.assertFalse(Pedido.objects.exists())
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.quantidade, 10)

    def test_dados_invalidos_ou_carrinho_vazio(self):
        self.entrar_como_cliente()
        self.assertRedirects(self.client.post(reverse('finalizar-compra'), self.dados), reverse('carrinho'))
        self.adicionar()
        resposta = self.client.post(reverse('finalizar-compra'), self.dados | {'pagamento': 'fiado'})
        self.assertIn('pagamento', resposta.context['form'].errors)
        self.assertFalse(Pedido.objects.exists())

    def test_produto_vendido_nao_pode_ser_excluido(self):
        self.entrar_como_cliente()
        self.adicionar()
        self.client.post(reverse('finalizar-compra'), self.dados)
        self.entrar_como_equipe()
        self.client.post(reverse('excluir-produto', args=[self.produto.pk]))
        self.assertTrue(Produto.objects.filter(pk=self.produto.pk).exists())

    def test_painel_soma_vendas(self):
        self.entrar_como_cliente()
        self.adicionar()
        self.adicionar()
        self.client.post(reverse('finalizar-compra'), self.dados)
        self.entrar_como_equipe()
        contexto = self.client.get(reverse('painel')).context
        self.assertEqual(contexto['dia'], {'quantidade': 1, 'total': Decimal('99.80')})
        self.assertEqual(contexto['ticket_medio'], Decimal('99.80'))
        self.assertEqual(contexto['clientes'], 1)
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
        self.assertTrue(self.client.login(username='cliente', password='cliente123'))
