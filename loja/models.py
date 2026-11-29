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


class Pedido(models.Model):
    PAGAMENTOS = {'pix': 'Pix', 'cartao': 'Cartão de crédito', 'boleto': 'Boleto'}

    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='pedidos'
    )
    nome = models.CharField(max_length=150, verbose_name='Nome completo')
    endereco = models.CharField(max_length=200, verbose_name='Endereço de entrega')
    pagamento = models.CharField(max_length=10, choices=PAGAMENTOS, verbose_name='Forma de pagamento')
    total = models.DecimalField(max_digits=12, decimal_places=2)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return f'Pedido #{self.pk}'


class ItemPedido(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name='itens')
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT)
    quantidade = models.PositiveIntegerField()
    # Preço no momento da compra: mudar o produto depois não altera o pedido
    valor = models.DecimalField(max_digits=10, decimal_places=2)
