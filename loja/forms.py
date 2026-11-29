import uuid

from django.core.exceptions import ValidationError
from django.forms import (
    BaseInlineFormSet,
    CharField,
    ChoiceField,
    DateField,
    DateInput,
    DecimalField,
    Form,
    HiddenInput,
    ModelForm,
    UUIDField,
    inlineformset_factory,
)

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
    # Gerada ao abrir a tela; reenviar o mesmo formulário repete a chave
    chave = UUIDField(widget=HiddenInput, initial=uuid.uuid4)

    class Meta:
        model = Pedido
        fields = ['nome', 'pagamento', 'valor_recebido']


class FiltroComprasForm(Form):
    de = DateField(required=False, label='De', widget=DateInput(attrs={'type': 'date'}))
    ate = DateField(required=False, label='Até', widget=DateInput(attrs={'type': 'date'}))
    pagamento = ChoiceField(
        required=False, label='Pagamento', choices=[('', 'Todos'), *Pedido.PAGAMENTOS.items()]
    )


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


class BaseItensFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        # Linhas removidas ou em branco são ignoradas, mas ao menos uma precisa ter produto
        if not any(form.cleaned_data for form in self.forms):
            raise ValidationError('Informe pelo menos um produto.')


ItensFormSet = inlineformset_factory(
    Pedido,
    ItemPedido,
    formset=BaseItensFormSet,
    fields=['produto', 'quantidade'],
    extra=1,
    max_num=50,
    validate_max=True,
    can_delete=False,
)
