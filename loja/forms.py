from django.forms import ModelForm
from .models import Categoria, Pedido, Produto


class ProdutoForm(ModelForm):
    class Meta:
        model = Produto
        fields = ['descricao', 'categoria', 'detalhes', 'imagem', 'quantidade', 'valor']


class CategoriaForm(ModelForm):
    class Meta:
        model = Categoria
        fields = ['nome']


class PedidoForm(ModelForm):
    class Meta:
        model = Pedido
        fields = ['nome', 'endereco', 'pagamento']
