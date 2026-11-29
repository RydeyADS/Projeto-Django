from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from loja.models import Categoria, Pedido, Produto

# Imagens vindas do repositório crud-django (licença na própria pasta)
IMAGENS = Path(__file__).resolve().parents[2] / 'seed_assets'

# (descrição, categoria, quantidade, valor, imagem)
PRODUTOS = [
    ('Smartphone Aurora', 'Eletrônicos', 8, '2499.00', 'smartphone-azul.jpg'),
    ('Fone Pulse', 'Eletrônicos', 15, '399.00', 'fone-sem-fio.jpg'),
    ('Mochila Horizonte', 'Acessórios', 10, '289.00', 'mochila-urbana.jpg'),
    ('Relógio Atlas', 'Eletrônicos', 6, '799.00', 'relogio-inteligente.jpg'),
    ('Caixa de Som Brisa', 'Eletrônicos', 12, '249.00', 'caixa-de-som.jpg'),
    ('Caneca Térmica Nuvem', 'Casa', 20, '119.00', 'caneca-termica.jpg'),
]


class Command(BaseCommand):
    help = 'Cria dados de demonstração: categorias, produtos com imagem, um cliente e um pedido.'

    def handle(self, *args, **options):
        # O cliente de demonstração tem senha fraca
        if not settings.DEBUG:
            raise CommandError('Use apenas em desenvolvimento (DEBUG=True).')

        for descricao, nome_categoria, quantidade, valor, imagem in PRODUTOS:
            categoria, _ = Categoria.objects.get_or_create(nome=nome_categoria)
            produto, _ = Produto.objects.get_or_create(
                descricao=descricao,
                defaults={'categoria': categoria, 'quantidade': quantidade, 'valor': Decimal(valor)},
            )
            # Não substitui uma imagem que já tenha sido enviada
            if not produto.imagem:
                with (IMAGENS / imagem).open('rb') as arquivo:
                    produto.imagem.save(imagem, File(arquivo))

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
