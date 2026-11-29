from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Count, DecimalField, F, ProtectedError, Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .forms import CategoriaForm, ItensFormSet, PedidoForm, ProdutoForm
from .models import Categoria, ItemPedido, Pedido, Produto

# Sistema de gestão: todas as páginas da loja são só para a equipe
somente_equipe = staff_member_required(login_url='acessar')


def _salvar(request, form, titulo, mensagem, destino):
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, mensagem)
        return redirect(destino)
    contexto = {'form': form, 'titulo': titulo, 'voltar': destino}
    return render(request, 'loja/formulario.html', contexto)


def _excluir(request, objeto, destino):
    # GET só pede confirmação; apagar exige POST
    if request.method == 'POST':
        try:
            objeto.delete()
            messages.success(request, f'"{objeto}" excluído com sucesso.')
        except ProtectedError:
            messages.error(request, f'"{objeto}" está em uso e não pode ser excluído.')
        return redirect(destino)
    return render(request, 'loja/confirmar-exclusao.html', {'objeto': objeto, 'voltar': destino})


# Produtos

@somente_equipe
def listar_produtos(request):
    busca = request.GET.get('q', '').strip()
    produtos = Produto.objects.select_related('categoria')
    if busca:
        produtos = produtos.filter(descricao__icontains=busca)
    return render(request, 'loja/produtos.html', {'produtos': produtos, 'busca': busca})


@somente_equipe
def detalhar_produto(request, id):
    produto = get_object_or_404(Produto, pk=id)
    relacionados = []
    if produto.categoria:
        relacionados = produto.categoria.produtos.exclude(pk=produto.pk)[:3]
    contexto = {'produto': produto, 'relacionados': relacionados}
    return render(request, 'loja/detalhes-produto.html', contexto)


@somente_equipe
def adicionar_produto(request):
    form = ProdutoForm(request.POST or None, request.FILES or None)
    return _salvar(request, form, 'Cadastrar Novo Produto', 'Produto cadastrado com sucesso.', 'listar-produtos')


@somente_equipe
def editar_produto(request, id):
    produto = get_object_or_404(Produto, pk=id)
    form = ProdutoForm(request.POST or None, request.FILES or None, instance=produto)
    return _salvar(request, form, 'Editar Produto', 'Produto atualizado com sucesso.', 'listar-produtos')


@somente_equipe
def excluir_produto(request, id):
    return _excluir(request, get_object_or_404(Produto, pk=id), 'listar-produtos')


# Categorias

@somente_equipe
def listar_categorias(request):
    return render(request, 'loja/categorias.html', {'categorias': Categoria.objects.all()})


@somente_equipe
def adicionar_categoria(request):
    form = CategoriaForm(request.POST or None)
    return _salvar(request, form, 'Cadastrar Nova Categoria', 'Categoria cadastrada com sucesso.', 'listar-categorias')


@somente_equipe
def editar_categoria(request, id):
    categoria = get_object_or_404(Categoria, pk=id)
    form = CategoriaForm(request.POST or None, instance=categoria)
    return _salvar(request, form, 'Editar Categoria', 'Categoria atualizada com sucesso.', 'listar-categorias')


@somente_equipe
def excluir_categoria(request, id):
    return _excluir(request, get_object_or_404(Categoria, pk=id), 'listar-categorias')


# Compras

@somente_equipe
def listar_compras(request):
    compras = Pedido.objects.prefetch_related('itens__produto')
    return render(request, 'loja/compras.html', {'compras': compras})


@somente_equipe
def registrar_compra(request):
    form = PedidoForm(request.POST or None)
    itens = ItensFormSet(request.POST or None)
    if request.method == 'POST' and all([form.is_valid(), itens.is_valid()]):
        # Linhas deixadas em branco chegam como dicionários vazios
        escolhidos = [item for item in itens.cleaned_data if item]
        with transaction.atomic():
            compra = form.save(commit=False)
            compra.total = sum(item['produto'].valor * item['quantidade'] for item in escolhidos)
            compra.save()
            for item in escolhidos:
                produto, quantidade = item['produto'], item['quantidade']
                # Só baixa o estoque se ainda houver unidades suficientes
                baixou = Produto.objects.filter(pk=produto.pk, quantidade__gte=quantidade).update(
                    quantidade=F('quantidade') - quantidade
                )
                if not baixou:
                    transaction.set_rollback(True)
                    form.add_error(None, f'Estoque insuficiente de "{produto}".')
                    break
                compra.itens.create(produto=produto, quantidade=quantidade, valor=produto.valor)
            else:
                messages.success(request, f'Compra #{compra.pk} registrada com sucesso.')
                return redirect('listar-compras')

    return render(request, 'loja/registrar-compra.html', {'form': form, 'itens': itens})


# Painel de vendas

def _vendas(**filtro):
    return Pedido.objects.filter(**filtro).aggregate(quantidade=Count('id'), total=Sum('total', default=0))


@somente_equipe
def painel(request):
    hoje = timezone.localdate()
    mes = _vendas(criado_em__date__gte=hoje.replace(day=1))
    mais_vendidos = (
        ItemPedido.objects.values('produto', 'produto__descricao')
        .annotate(
            vendidos=Sum('quantidade'),
            receita=Sum(F('quantidade') * F('valor'), output_field=DecimalField()),
        )
        .order_by('-vendidos')[:5]
    )
    semana = [hoje - timedelta(days=dias) for dias in range(6, -1, -1)]
    contexto = {
        'dia': _vendas(criado_em__date=hoje),
        'mes': mes,
        'ticket_medio': mes['total'] / mes['quantidade'] if mes['quantidade'] else 0,
        'produtos': Produto.objects.count(),
        'mais_vendidos': mais_vendidos,
        'semana': [{'data': data, **_vendas(criado_em__date=data)} for data in semana],
        'ultimas': Pedido.objects.all()[:5],
    }
    return render(request, 'loja/painel.html', contexto)
