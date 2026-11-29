from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Categoria(models.Model):
    nome = models.CharField(max_length=100, unique=True, verbose_name='Nome')

    class Meta:
        ordering = ['nome']

    def __str__(self):
        return self.nome


class Produto(models.Model):
    descricao = models.CharField(max_length=150, verbose_name='Descrição')
    detalhes = models.TextField(blank=True, verbose_name='Detalhes')
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='produtos',
        verbose_name='Categoria',
    )
    imagem = models.ImageField(upload_to='produtos/', blank=True, verbose_name='Imagem')
    quantidade = models.PositiveIntegerField(default=0, verbose_name='Quantidade')
    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name='Valor (R$)',
    )

    class Meta:
        ordering = ['descricao']

    def __str__(self):
        return self.descricao


class Caixa(models.Model):
    aberto = models.BooleanField(default=True)
    aberto_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    aberto_em = models.DateTimeField(auto_now_add=True)
    valor_inicial = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0)], verbose_name='Valor inicial (troco)'
    )
    fechado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+'
    )
    fechado_em = models.DateTimeField(null=True, blank=True)
    # Gravados no fechamento: o histórico não é recalculado depois
    valor_esperado = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    valor_contado = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    observacao = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['-aberto_em']
        constraints = [
            # Caixa único: o banco impede dois abertos ao mesmo tempo
            models.UniqueConstraint(fields=['aberto'], condition=models.Q(aberto=True), name='um_caixa_aberto'),
        ]

    def __str__(self):
        return f'Caixa #{self.pk}'

    def vendas(self):
        return self.compras.filter(cancelada_em__isnull=True)

    def totais_por_pagamento(self):
        linhas = (
            self.vendas()
            .values('pagamento')
            .annotate(quantidade=models.Count('id'), total=models.Sum('total'))
            .order_by('pagamento')
        )
        return [{**linha, 'nome': Pedido.PAGAMENTOS[linha['pagamento']]} for linha in linhas]

    def dinheiro_esperado(self):
        """Dinheiro que deveria estar na gaveta."""
        def soma(consulta, campo):
            return consulta.aggregate(total=models.Sum(campo, default=0))['total']

        vendas = soma(self.vendas().filter(pagamento='dinheiro'), 'total')
        suprimentos = soma(self.movimentos.filter(tipo='suprimento'), 'valor')
        sangrias = soma(self.movimentos.filter(tipo='sangria'), 'valor')
        return self.valor_inicial + vendas + suprimentos - sangrias

    @property
    def diferenca(self):
        if self.valor_contado is None:
            return None
        return self.valor_contado - self.valor_esperado


class Movimento(models.Model):
    TIPOS = {'suprimento': 'Suprimento (reforço)', 'sangria': 'Sangria (retirada)'}

    caixa = models.ForeignKey(Caixa, on_delete=models.PROTECT, related_name='movimentos')
    tipo = models.CharField(max_length=10, choices=TIPOS)
    valor = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))], verbose_name='Valor (R$)'
    )
    motivo = models.CharField(max_length=200, verbose_name='Motivo')
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['criado_em']


class Pedido(models.Model):
    PAGAMENTOS = {
        'dinheiro': 'Dinheiro',
        'pix': 'Pix',
        'debito': 'Cartão de débito',
        'cartao': 'Cartão de crédito',
        'boleto': 'Boleto',
    }

    nome = models.CharField(max_length=150, verbose_name='Nome do cliente')
    pagamento = models.CharField(max_length=10, choices=PAGAMENTOS, verbose_name='Forma de pagamento')
    total = models.DecimalField(max_digits=12, decimal_places=2)
    valor_recebido = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name='Valor recebido (R$)',
        help_text='Preencha só quando o pagamento for em dinheiro.',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    # Vazios nas compras anteriores à criação do caixa
    caixa = models.ForeignKey(Caixa, on_delete=models.PROTECT, null=True, blank=True, related_name='compras')
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+'
    )
    # Cancelar não apaga: a compra continua no histórico
    cancelada_em = models.DateTimeField(null=True, blank=True)
    cancelada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+'
    )
    motivo_cancelamento = models.CharField(max_length=200, blank=True)
    # Identifica o envio do formulário: o banco recusa a mesma compra duas vezes
    chave = models.UUIDField(unique=True, null=True, blank=True, editable=False)

    class Meta:
        ordering = ['-criado_em']
        verbose_name = 'Compra'

    def __str__(self):
        return f'Compra #{self.pk}'

    @property
    def troco(self):
        if self.valor_recebido is None:
            return None
        return self.valor_recebido - self.total

    @property
    def pode_cancelar(self):
        # Compra de caixa já fechado não muda
        return not self.cancelada_em and (self.caixa is None or self.caixa.aberto)


class ItemPedido(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name='itens')
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT, verbose_name='Produto')
    quantidade = models.PositiveIntegerField(validators=[MinValueValidator(1)], verbose_name='Quantidade')
    # Preço no momento da compra: mudar o produto depois não altera a compra
    valor = models.DecimalField(max_digits=10, decimal_places=2)

    @property
    def subtotal(self):
        return self.valor * self.quantidade
