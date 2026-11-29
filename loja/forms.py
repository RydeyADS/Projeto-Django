from django.forms import ModelForm, inlineformset_factory
from .models import Categoria, ItemPedido, Pedido, Produto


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
        fields = ['nome', 'pagamento']


# shortcut: até 5 itens por compra, sem JavaScript; aumentar "extra" ou criar linhas dinâmicas se faltar
ItensFormSet = inlineformset_factory(
    Pedido,
    ItemPedido,
    fields=['produto', 'quantidade'],
    min_num=1,
    validate_min=True,
    extra=4,
    max_num=5,
    validate_max=True,
    can_delete=False,
)
