import io
import os
import shutil
import tempfile
import uuid
from datetime import datetime
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from . import caixa as caixa_ops
from . import views
from .models import Caixa, Categoria, Movimento, Pedido, Produto


class LojaTestCase(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(nome='Informática')
        self.produto = Produto.objects.create(
            descricao='Mouse', categoria=self.categoria, quantidade=10, valor=Decimal('49.90')
        )

    def entrar_como_equipe(self):
        self.equipe = User.objects.create_user('equipe', is_staff=True)
        self.client.force_login(self.equipe)

    def entrar_como_admin(self):
        self.admin = User.objects.create_superuser('admin')
        self.client.force_login(self.admin)

    def abrir_caixa(self, valor='100.00'):
        dono = User.objects.get_or_create(username='dono', defaults={'is_staff': True})[0]
        return Caixa.objects.create(aberto_por=dono, valor_inicial=Decimal(valor))

    def registrar(self, *itens, linhas=None, **campos):
        """Envia o formulário como o navegador. Um item None é uma linha removida na tela."""
        dados = {'nome': 'Maria', 'pagamento': 'pix', 'valor_recebido': '', 'chave': uuid.uuid4()} | campos
        linhas = linhas or max(len(itens), 1)
        dados |= {'itens-TOTAL_FORMS': linhas, 'itens-INITIAL_FORMS': 0, 'itens-MIN_NUM_FORMS': 0, 'itens-MAX_NUM_FORMS': 50}
        for indice in range(linhas):
            item = itens[indice] if indice < len(itens) else ('', '')
            if item is None:
                continue
            produto, quantidade = item
            dados[f'itens-{indice}-produto'] = getattr(produto, 'pk', produto)
            dados[f'itens-{indice}-quantidade'] = quantidade
        return self.client.post(reverse('registrar-compra'), dados)


class AcessoTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        produto, categoria = [self.produto.pk], [self.categoria.pk]
        caixa = self.abrir_caixa()
        compra = Pedido.objects.create(nome='Ana', pagamento='pix', total=1, caixa=caixa)
        # Com um caixa aberto, a tela de abertura redireciona; ela é testada à parte
        self.urls_operador = [reverse('caixa'), reverse('fechar-caixa')]
        self.urls_admin = [
            reverse('sangria'),
            reverse('cancelar-compra', args=[compra.pk]),
            reverse('detalhar-caixa', args=[caixa.pk]),
            reverse('suprimento'),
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
            reverse('comprovante', args=[compra.pk]),
            reverse('painel'),
        ]

    def assert_bloqueado(self):
        dados = {'descricao': 'Teclado', 'quantidade': 5, 'valor': '1', 'nome': 'Nova', 'motivo': 'x', 'valor_contado': 0}
        todas = self.urls_operador + self.urls_admin + [reverse('abrir-caixa'), reverse('listar-produtos')]
        for url in todas:
            for resposta in (self.client.get(url), self.client.post(url, dados)):
                self.assertRedirects(resposta, f"{reverse('acessar')}?next={url}", fetch_redirect_response=False)
        self.assertEqual(list(Produto.objects.values_list('descricao', flat=True)), ['Mouse'])
        self.assertEqual(list(Categoria.objects.values_list('nome', flat=True)), ['Informática'])
        self.assertTrue(Caixa.objects.get().aberto)
        self.assertFalse(Movimento.objects.exists())
        self.assertIsNone(Pedido.objects.get().cancelada_em)

    def test_visitante_nao_acessa(self):
        self.assert_bloqueado()

    def test_conta_fora_da_equipe_nao_acessa(self):
        self.client.force_login(User.objects.create_user('comum'))
        self.assert_bloqueado()

    def test_administrador_acessa_tudo(self):
        self.entrar_como_admin()
        for url in self.urls_operador + self.urls_admin + [reverse('listar-produtos')]:
            resposta = self.client.get(url)
            self.assertEqual(resposta.status_code, 200, url)
            # Nenhuma página protegida pode ficar guardada no navegador
            self.assertIn('no-store', resposta['Cache-Control'], url)
        # GET na exclusão só pede confirmação
        self.assertTrue(Produto.objects.filter(pk=self.produto.pk).exists())

    def test_operador_so_acessa_o_caixa(self):
        self.entrar_como_equipe()
        for url in self.urls_operador:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertRedirects(self.client.get(reverse('listar-produtos')), reverse('caixa'))

        dados = {'descricao': 'Teclado', 'quantidade': 5, 'valor': '1', 'nome': 'Nova', 'motivo': 'x'}
        for url in self.urls_admin:
            for resposta in (self.client.get(url), self.client.post(url, dados)):
                self.assertContains(resposta, 'Acesso negado', status_code=403, msg_prefix=url)
        self.assertEqual(list(Produto.objects.values_list('descricao', flat=True)), ['Mouse'])
        self.assertEqual(list(Categoria.objects.values_list('nome', flat=True)), ['Informática'])
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertIsNone(Pedido.objects.get().cancelada_em)
        self.assertFalse(Movimento.objects.exists())

    def test_tela_do_operador_nao_oferece_o_que_ele_nao_pode(self):
        self.entrar_como_equipe()
        resposta = self.client.get(reverse('caixa'))
        self.assertContains(resposta, reverse('fechar-caixa'))
        # O logotipo aponta para "/", que leva o operador de volta ao caixa
        for url in self.urls_admin:
            self.assertNotContains(resposta, f'href="{url}"')

    def test_operador_abre_e_fecha_o_caixa(self):
        Pedido.objects.all().delete()
        Caixa.objects.all().delete()
        self.entrar_como_equipe()
        self.assertEqual(self.client.get(reverse('abrir-caixa')).status_code, 200)
        self.client.post(reverse('abrir-caixa'), {'valor_inicial': '100'})
        resposta = self.client.post(reverse('fechar-caixa'), {'valor_contado': '99.50'}, follow=True)

        self.assertRedirects(resposta, reverse('caixa'))
        self.assertContains(resposta, 'Esperado: R$ 100,00. Contado: R$ 99,50. Diferença: R$ -0,50.')
        caixa = Caixa.objects.get()
        self.assertEqual((caixa.aberto, caixa.aberto_por, caixa.fechado_por), (False, self.equipe, self.equipe))
        self.assertNotContains(resposta, 'Caixas anteriores')

    def test_carrinho_nao_existe_mais(self):
        self.assertEqual(self.client.get('/carrinho/').status_code, 404)


class ProdutoTests(LojaTestCase):
    dados = {'descricao': 'Teclado', 'quantidade': 5, 'valor': '120.00'}

    def setUp(self):
        super().setUp()
        self.entrar_como_admin()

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
        self.caixa = self.abrir_caixa()
        self.entrar_como_admin()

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
        resposta = self.registrar((self.produto, 2), (self.outro, 3))

        compra = Pedido.objects.get()
        self.assertRedirects(resposta, reverse('comprovante', args=[compra.pk]))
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


class VendaTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.caixa = self.abrir_caixa()
        self.entrar_como_admin()

    def estoque(self):
        self.produto.refresh_from_db()
        return self.produto.quantidade

    def test_tela_envia_precos_para_a_previa(self):
        resposta = self.client.get(reverse('registrar-compra'))
        self.assertEqual(resposta.context['precos'], {str(self.produto.pk): {'valor': '49.90', 'estoque': 10}})
        self.assertContains(resposta, 'registrar-compra.js')
        self.assertContains(resposta, 'itens-__prefix__-produto')
        self.assertIn('no-store', resposta['Cache-Control'])

    def test_mais_de_cinco_itens(self):
        self.registrar(*[(self.produto, 1)] * 8)
        self.assertEqual(Pedido.objects.get().itens.count(), 8)
        self.assertEqual(self.estoque(), 2)

    def test_linhas_removidas_na_tela_sao_ignoradas(self):
        self.registrar(None, (self.produto, 1), None, (self.produto, 2))
        self.assertEqual(Pedido.objects.get().itens.count(), 2)

    def test_todas_as_linhas_removidas(self):
        self.assertContains(self.registrar(None, None), 'Informe pelo menos um produto.')
        self.assertFalse(Pedido.objects.exists())

    def test_limite_de_linhas(self):
        self.registrar((self.produto, 1), linhas=51)
        self.assertFalse(Pedido.objects.exists())

    def test_envio_duplo_registra_uma_vez(self):
        chave = uuid.uuid4()
        primeira = self.registrar((self.produto, 2), chave=chave)
        segunda = self.registrar((self.produto, 2), chave=chave)
        self.assertEqual(primeira.url, segunda.url)
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(self.estoque(), 8)
        self.assertContains(self.client.get(segunda.url), 'nada foi duplicado')

    def test_envios_simultaneos_sao_barrados_pelo_banco(self):
        chave = uuid.uuid4()
        self.registrar((self.produto, 2), chave=chave)
        compra = Pedido.objects.get()
        # Simula o segundo envio que consultou antes de o primeiro terminar
        with mock.patch.object(views, '_compra_com_chave', side_effect=[None, compra]):
            resposta = self.registrar((self.produto, 2), chave=chave)
        self.assertEqual(resposta.url, reverse('comprovante', args=[compra.pk]))
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(self.estoque(), 8)

    def test_formularios_diferentes_registram_duas_vendas(self):
        self.registrar((self.produto, 1))
        self.registrar((self.produto, 1))
        self.assertEqual(Pedido.objects.count(), 2)

    def test_comprovante(self):
        self.registrar((self.produto, 2), pagamento='dinheiro', valor_recebido='100')
        compra = Pedido.objects.get()
        url = reverse('comprovante', args=[compra.pk])
        resposta = self.client.get(url)
        for texto in ('Maria', 'Mouse', 'R$ 49,90', 'R$ 99,80', 'Troco: R$ 0,20', 'admin', 'sem valor fiscal'):
            self.assertContains(resposta, texto)
        self.assertNotContains(resposta, 'CANCELADA')

        Pedido.objects.update(cancelada_em=timezone.now())
        self.assertContains(self.client.get(url), 'COMPRA CANCELADA')
        self.assertEqual(self.client.get(reverse('comprovante', args=[999])).status_code, 404)


class ConsultaTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.entrar_como_admin()

    def compra(self, dia, pagamento='pix'):
        compra = Pedido.objects.create(nome=f'Cliente {dia}', pagamento=pagamento, total=1)
        momento = timezone.make_aware(datetime(2026, 3, dia, 23, 30))
        Pedido.objects.filter(pk=compra.pk).update(criado_em=momento)
        return compra

    def listar(self, **parametros):
        return self.client.get(reverse('listar-compras'), parametros)

    def nomes(self, resposta):
        return [compra.nome for compra in resposta.context['pagina']]

    def test_filtra_por_periodo_e_pagamento(self):
        self.compra(1)
        self.compra(2, 'dinheiro')
        self.compra(3)
        self.assertEqual(self.nomes(self.listar(de='2026-03-02')), ['Cliente 3', 'Cliente 2'])
        # As datas do filtro incluem o dia inteiro, no horário local
        self.assertEqual(self.nomes(self.listar(de='2026-03-02', ate='2026-03-02')), ['Cliente 2'])
        self.assertEqual(self.nomes(self.listar(ate='2026-03-02', pagamento='pix')), ['Cliente 1'])
        self.assertContains(self.listar(de='2026-04-01'), 'Nenhuma compra encontrada.')

    def test_filtro_invalido_mostra_erro(self):
        self.compra(1)
        for parametros in ({'de': 'ontem'}, {'pagamento': 'fiado'}):
            resposta = self.listar(**parametros)
            self.assertTrue(resposta.context['filtro'].errors)
            self.assertEqual(resposta.status_code, 200)

    def test_pagina_de_dez_mantendo_o_filtro(self):
        for dia in range(1, 13):
            self.compra(dia)
        self.compra(13, 'dinheiro')
        primeira = self.listar(pagamento='pix')
        self.assertEqual(len(primeira.context['pagina']), 10)
        self.assertContains(primeira, '?pagamento=pix&amp;pagina=2')
        self.assertEqual(self.nomes(self.listar(pagamento='pix', pagina=2)), ['Cliente 2', 'Cliente 1'])
        self.assertEqual(self.listar(pagina='abc').context['pagina'].number, 1)


class CaixaTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.entrar_como_admin()

    def abrir_pela_tela(self, valor='100.00'):
        return self.client.post(reverse('abrir-caixa'), {'valor_inicial': valor})

    def movimentar(self, tipo, valor):
        return self.client.post(reverse(tipo), {'valor': valor, 'motivo': 'troco'})

    def fechar(self, contado):
        return self.client.post(reverse('fechar-caixa'), {'valor_contado': contado})

    def cancelar(self, compra):
        return self.client.post(reverse('cancelar-compra', args=[compra.pk]), {'motivo': 'desistiu'})

    def estoque(self):
        self.produto.refresh_from_db()
        return self.produto.quantidade

    def test_sem_caixa_aberto_nao_vende(self):
        self.assertRedirects(self.registrar((self.produto, 1)), reverse('caixa'))
        self.assertFalse(Pedido.objects.exists())
        self.assertEqual(self.estoque(), 10)
        self.assertContains(self.client.get(reverse('caixa')), 'Abrir Caixa')

    def test_existe_um_unico_caixa_aberto(self):
        self.abrir_pela_tela()
        self.abrir_pela_tela('50')
        caixa = Caixa.objects.get()
        self.assertEqual((caixa.valor_inicial, caixa.aberto_por), (Decimal('100.00'), self.admin))
        # O próprio banco impede o segundo
        with self.assertRaises(IntegrityError), transaction.atomic():
            Caixa.objects.create(aberto_por=self.admin, valor_inicial=0)

    def test_valor_inicial_negativo(self):
        self.assertIn('valor_inicial', self.abrir_pela_tela('-1').context['form'].errors)
        self.assertFalse(Caixa.objects.exists())

    def test_venda_guarda_caixa_e_quem_registrou(self):
        self.abrir_pela_tela()
        self.registrar((self.produto, 1), valor_recebido='999')
        compra = Pedido.objects.get()
        self.assertEqual((compra.caixa, compra.registrado_por), (Caixa.objects.get(), self.admin))
        # Valor recebido só vale para dinheiro
        self.assertIsNone(compra.valor_recebido)

    def test_dinheiro_exige_valor_suficiente_e_calcula_troco(self):
        self.abrir_pela_tela()
        for recebido in ('', '49.89'):
            resposta = self.registrar((self.produto, 1), pagamento='dinheiro', valor_recebido=recebido)
            self.assertIn('valor_recebido', resposta.context['form'].errors)
        self.assertFalse(Pedido.objects.exists())
        self.assertEqual(self.estoque(), 10)

        resposta = self.registrar((self.produto, 1), pagamento='dinheiro', valor_recebido='50')
        self.assertEqual(Pedido.objects.get().troco, Decimal('0.10'))
        self.assertContains(self.client.get(resposta.url), 'Troco: R$ 0,10')

    def test_conferencia_no_fechamento(self):
        self.abrir_pela_tela()
        self.registrar((self.produto, 1), pagamento='dinheiro', valor_recebido='60')
        self.registrar((self.produto, 2))  # Pix não entra na gaveta
        self.movimentar('suprimento', '20')
        self.movimentar('sangria', '30')
        caixa = Caixa.objects.get()
        self.assertEqual(caixa.dinheiro_esperado(), Decimal('139.90'))
        self.assertEqual(
            [(t['nome'], t['quantidade'], t['total']) for t in caixa.totais_por_pagamento()],
            [('Dinheiro', 1, Decimal('49.90')), ('Pix', 1, Decimal('99.80'))],
        )

        self.assertRedirects(self.fechar('139.00'), reverse('detalhar-caixa', args=[caixa.pk]))
        caixa.refresh_from_db()
        self.assertFalse(caixa.aberto)
        self.assertEqual(caixa.fechado_por, self.admin)
        self.assertEqual((caixa.valor_esperado, caixa.diferenca), (Decimal('139.90'), Decimal('-0.90')))
        self.assertContains(self.client.get(reverse('detalhar-caixa', args=[caixa.pk])), '(falta)')
        self.assertContains(self.client.get(reverse('caixa')), reverse('detalhar-caixa', args=[caixa.pk]))

        # Fechado, não recebe mais nada
        self.registrar((self.produto, 1))
        self.movimentar('suprimento', '5')
        self.fechar('0')
        caixa.refresh_from_db()
        self.assertEqual((Pedido.objects.count(), Movimento.objects.count(), caixa.valor_contado), (2, 2, 139))

    def test_operacao_em_caixa_fechado_por_outra_pessoa_e_recusada(self):
        antigo = self.abrir_caixa()
        Caixa.objects.update(aberto=False)
        movimento = Movimento(caixa=antigo, tipo='suprimento', valor=1, motivo='x', registrado_por=self.admin)
        with self.assertRaises(caixa_ops.OperacaoRecusada):
            caixa_ops.gravar_movimento(movimento)
        self.assertFalse(Movimento.objects.exists())

    def test_sangria_limitada_ao_dinheiro_do_caixa(self):
        self.abrir_pela_tela('10')
        for valor in ('10.01', '0', '-5'):
            self.assertEqual(self.movimentar('sangria', valor).status_code, 200)
        self.assertFalse(Movimento.objects.exists())
        self.movimentar('sangria', '10')
        self.assertEqual(Caixa.objects.get().dinheiro_esperado(), 0)

    def test_cancelar_devolve_estoque_e_sai_dos_totais(self):
        self.abrir_pela_tela()
        self.registrar((self.produto, 2), pagamento='dinheiro', valor_recebido='100')
        compra = Pedido.objects.get()
        self.assertRedirects(self.cancelar(compra), reverse('listar-compras'))
        self.cancelar(compra)  # segundo clique não devolve de novo

        compra.refresh_from_db()
        self.assertEqual((compra.cancelada_por, compra.motivo_cancelamento), (self.admin, 'desistiu'))
        self.assertEqual(self.estoque(), 10)
        self.assertEqual(Caixa.objects.get().dinheiro_esperado(), 100)
        painel = self.client.get(reverse('painel')).context
        self.assertEqual(painel['dia'], {'quantidade': 0, 'total': 0})
        self.assertEqual(list(painel['mais_vendidos']), [])
        self.assertEqual(list(painel['ultimas']), [])
        self.assertContains(self.client.get(reverse('listar-compras')), 'Cancelada')

    def test_motivo_do_cancelamento_e_obrigatorio(self):
        self.abrir_pela_tela()
        self.registrar((self.produto, 1))
        compra = Pedido.objects.get()
        self.client.post(reverse('cancelar-compra', args=[compra.pk]), {'motivo': ''})
        compra.refresh_from_db()
        self.assertIsNone(compra.cancelada_em)

    def test_nao_devolve_dinheiro_que_nao_esta_no_caixa(self):
        self.abrir_pela_tela('0')
        self.registrar((self.produto, 1), pagamento='dinheiro', valor_recebido='50')
        self.movimentar('sangria', '49.90')
        resposta = self.cancelar(Pedido.objects.get())
        self.assertContains(resposta, 'Não há dinheiro no caixa')
        self.assertIsNone(Pedido.objects.get().cancelada_em)
        self.assertEqual(self.estoque(), 9)

    def test_compra_de_caixa_fechado_nao_cancela(self):
        self.abrir_pela_tela()
        self.registrar((self.produto, 1))
        self.fechar('100')
        self.cancelar(Pedido.objects.get())
        self.assertIsNone(Pedido.objects.get().cancelada_em)
        self.assertEqual(self.estoque(), 9)

    def test_compra_antiga_sem_caixa_pode_ser_cancelada(self):
        compra = Pedido.objects.create(nome='Ana', pagamento='pix', total=Decimal('49.90'))
        compra.itens.create(produto=self.produto, quantidade=1, valor=Decimal('49.90'))
        self.cancelar(compra)
        self.assertEqual(self.estoque(), 11)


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
