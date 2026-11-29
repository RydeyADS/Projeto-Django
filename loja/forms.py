from django.forms import CharField, DecimalField, Form, ModelForm, inlineformset_factory

from .models import Caixa, Categoria, ItemPedido, Movimento, Pedido, Produto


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
        fields = ['nome', 'pagamento', 'valor_recebido']


class AberturaForm(ModelForm):
    class Meta:
        model = Caixa
        fields = ['valor_inicial']


class FechamentoForm(Form):
    valor_contado = DecimalField(label='Dinheiro contado (R$)', min_value=0, max_digits=12, decimal_places=2)
    observacao = CharField(label='Observação', max_length=200, required=False)


class MovimentoForm(ModelForm):
    class Meta:
        model = Movimento
        fields = ['valor', 'motivo']


class CancelamentoForm(Form):
    motivo = CharField(label='Motivo do cancelamento', max_length=200)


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
