from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from loja.models import Categoria, Pedido, Produto

# (descrição, categoria, quantidade, valor)
PRODUTOS = [
    ('Smartphone Aurora', 'Eletrônicos', 8, '2499.00'),
    ('Fone Pulse', 'Eletrônicos', 15, '399.00'),
    ('Mochila Horizonte', 'Acessórios', 10, '289.00'),
    ('Relógio Atlas', 'Eletrônicos', 6, '799.00'),
    ('Caixa de Som Brisa', 'Eletrônicos', 12, '249.00'),
    ('Caneca Térmica Nuvem', 'Casa', 20, '119.00'),
]


class Command(BaseCommand):
    help = 'Cria dados de demonstração: categorias, produtos, um cliente e um pedido.'

    def handle(self, *args, **options):
        # O cliente de demonstração tem senha fraca
        if not settings.DEBUG:
            raise CommandError('Use apenas em desenvolvimento (DEBUG=True).')

        for descricao, nome_categoria, quantidade, valor in PRODUTOS:
            categoria, _ = Categoria.objects.get_or_create(nome=nome_categoria)
            Produto.objects.get_or_create(
                descricao=descricao,
                defaults={'categoria': categoria, 'quantidade': quantidade, 'valor': Decimal(valor)},
            )

        cliente, criado = User.objects.get_or_create(username='cliente', defaults={'first_name': 'Cliente Demo'})
        if criado:
            cliente.set_password('cliente123')
            cliente.save()

        if not cliente.pedidos.exists():
            produto = Produto.objects.get(descricao=PRODUTOS[1][0])
            pedido = Pedido.objects.create(
                cliente=cliente, nome='Cliente Demo', endereco='Rua de Exemplo, 100',
                pagamento='pix', total=produto.valor * 2,
            )
            pedido.itens.create(produto=produto, quantidade=2, valor=produto.valor)

        self.stdout.write(self.style.SUCCESS('Dados de demonstração prontos. Cliente: cliente / cliente123'))
