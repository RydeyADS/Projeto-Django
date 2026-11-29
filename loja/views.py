from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, DecimalField, F, ProtectedError, Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .forms import CategoriaForm, PedidoForm, ProdutoForm
from .models import Categoria, ItemPedido, Pedido, Produto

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

def listar_produtos(request):
    busca = request.GET.get('q', '').strip()
    produtos = Produto.objects.select_related('categoria')
    if busca:
        produtos = produtos.filter(descricao__icontains=busca)
    return render(request, 'loja/produtos.html', {'produtos': produtos, 'busca': busca})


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


# Carrinho (guardado na sessão como {id do produto: quantidade})

def _itens_do_carrinho(request):
    carrinho = request.session.get('carrinho', {})
    itens = [
        {'produto': p, 'quantidade': carrinho[str(p.pk)], 'subtotal': p.valor * carrinho[str(p.pk)]}
        for p in Produto.objects.filter(pk__in=carrinho)
    ]
    # Descarta do carrinho produtos que foram excluídos
    if len(itens) != len(carrinho):
        request.session['carrinho'] = {str(i['produto'].pk): i['quantidade'] for i in itens}
    return itens, sum(i['subtotal'] for i in itens)


@login_required
def ver_carrinho(request):
    itens, total = _itens_do_carrinho(request)
    return render(request, 'loja/carrinho.html', {'itens': itens, 'total': total})


@login_required
def adicionar_ao_carrinho(request, id):
    produto = get_object_or_404(Produto, pk=id)
    if request.method == 'POST':
        carrinho = request.session.get('carrinho', {})
        quantidade = carrinho.get(str(id), 0) + 1
        if quantidade > produto.quantidade:
            messages.error(request, f'Não há mais unidades de "{produto}" em estoque.')
        else:
            carrinho[str(id)] = quantidade
            request.session['carrinho'] = carrinho
            messages.success(request, f'"{produto}" adicionado ao carrinho.')
    return redirect('carrinho')


@login_required
def remover_do_carrinho(request, id):
    if request.method == 'POST':
        carrinho = request.session.get('carrinho', {})
        carrinho.pop(str(id), None)
        request.session['carrinho'] = carrinho
        messages.success(request, 'Produto removido do carrinho.')
    return redirect('carrinho')


@login_required
def finalizar_compra(request):
    itens, total = _itens_do_carrinho(request)
    if not itens:
        messages.error(request, 'Seu carrinho está vazio.')
        return redirect('carrinho')

    form = PedidoForm(request.POST or None, initial={'nome': request.user.first_name})
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            pedido = form.save(commit=False)
            pedido.cliente = request.user
            pedido.total = total
            pedido.save()
            for item in itens:
                produto, quantidade = item['produto'], item['quantidade']
                # Só baixa o estoque se ainda houver unidades suficientes
                baixou = Produto.objects.filter(pk=produto.pk, quantidade__gte=quantidade).update(
                    quantidade=F('quantidade') - quantidade
                )
                if not baixou:
                    transaction.set_rollback(True)
                    messages.error(request, f'Estoque insuficiente de "{produto}".')
                    return redirect('carrinho')
                pedido.itens.create(produto=produto, quantidade=quantidade, valor=produto.valor)
        request.session['carrinho'] = {}
        messages.success(
            request,
            f'Pedido #{pedido.pk} registrado. Compra de demonstração: nenhum pagamento foi processado.',
        )
        return redirect('listar-produtos')

    contexto = {'form': form, 'itens': itens, 'total': total}
    return render(request, 'loja/finalizar-compra.html', contexto)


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
        'clientes': User.objects.filter(is_staff=False).count(),
        'produtos': Produto.objects.count(),
        'mais_vendidos': mais_vendidos,
        'semana': [{'data': data, **_vendas(criado_em__date=data)} for data in semana],
        'ultimos': Pedido.objects.select_related('cliente')[:5],
    }
    return render(request, 'loja/painel.html', contexto)
