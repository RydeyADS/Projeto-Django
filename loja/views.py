from datetime import timedelta

from functools import wraps

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Count, DecimalField, F, ProtectedError, Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import formats, timezone
from django.views.decorators.cache import never_cache

from . import caixa
from .forms import (
    AberturaForm,
    CancelamentoForm,
    CategoriaForm,
    FechamentoForm,
    FiltroComprasForm,
    ItensFormSet,
    MovimentoForm,
    PedidoForm,
    ProdutoForm,
)
from .models import Caixa, Categoria, ItemPedido, Movimento, Pedido, Produto

def somente_equipe(view):
    """Operador ou administrador: ver, abrir e fechar o caixa."""
    # never_cache: o navegador não guarda cópia das páginas, e voltar à venda gera uma chave nova
    return staff_member_required(never_cache(view), login_url='acessar')


def somente_admin(view):
    """Todo o resto: só o administrador (superusuário)."""
    @wraps(view)
    def verificar(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return somente_equipe(verificar)


def _formulario(request, form, titulo, aviso, botao, voltar):
    contexto = {'form': form, 'titulo': titulo, 'aviso': aviso, 'botao': botao, 'voltar': voltar}
    return render(request, 'loja/formulario.html', contexto)


def _salvar(request, form, titulo, mensagem, destino):
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, mensagem)
        return redirect(destino)
    return _formulario(request, form, titulo, 'Preencha os campos abaixo.', 'Salvar', destino)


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
    # É a página inicial: o operador segue para o caixa em vez de ver "acesso negado"
    if not request.user.is_superuser:
        return redirect('caixa')
    busca = request.GET.get('q', '').strip()
    produtos = Produto.objects.select_related('categoria')
    if busca:
        produtos = produtos.filter(descricao__icontains=busca)
    return render(request, 'loja/produtos.html', {'produtos': produtos, 'busca': busca})


@somente_admin
def detalhar_produto(request, id):
    produto = get_object_or_404(Produto, pk=id)
    relacionados = []
    if produto.categoria:
        relacionados = produto.categoria.produtos.exclude(pk=produto.pk)[:3]
    contexto = {'produto': produto, 'relacionados': relacionados}
    return render(request, 'loja/detalhes-produto.html', contexto)


@somente_admin
def adicionar_produto(request):
    form = ProdutoForm(request.POST or None, request.FILES or None)
    return _salvar(request, form, 'Cadastrar Novo Produto', 'Produto cadastrado com sucesso.', 'listar-produtos')


@somente_admin
def editar_produto(request, id):
    produto = get_object_or_404(Produto, pk=id)
    form = ProdutoForm(request.POST or None, request.FILES or None, instance=produto)
    return _salvar(request, form, 'Editar Produto', 'Produto atualizado com sucesso.', 'listar-produtos')


@somente_admin
def excluir_produto(request, id):
    return _excluir(request, get_object_or_404(Produto, pk=id), 'listar-produtos')


# Categorias

@somente_admin
def listar_categorias(request):
    return render(request, 'loja/categorias.html', {'categorias': Categoria.objects.all()})


@somente_admin
def adicionar_categoria(request):
    form = CategoriaForm(request.POST or None)
    return _salvar(request, form, 'Cadastrar Nova Categoria', 'Categoria cadastrada com sucesso.', 'listar-categorias')


@somente_admin
def editar_categoria(request, id):
    categoria = get_object_or_404(Categoria, pk=id)
    form = CategoriaForm(request.POST or None, instance=categoria)
    return _salvar(request, form, 'Editar Categoria', 'Categoria atualizada com sucesso.', 'listar-categorias')


@somente_admin
def excluir_categoria(request, id):
    return _excluir(request, get_object_or_404(Categoria, pk=id), 'listar-categorias')


# Compras

COMPRAS_POR_PAGINA = 10


@somente_admin
def listar_compras(request):
    compras = (
        Pedido.objects.select_related('caixa', 'registrado_por')
        .prefetch_related('itens__produto')
        .order_by('-criado_em', '-pk')
    )
    filtro = FiltroComprasForm(request.GET or None)
    filtrado = False
    if filtro.is_valid():
        campos = {'de': 'criado_em__date__gte', 'ate': 'criado_em__date__lte', 'pagamento': 'pagamento'}
        condicoes = {campo: filtro.cleaned_data[nome] for nome, campo in campos.items() if filtro.cleaned_data[nome]}
        compras = compras.filter(**condicoes)
        filtrado = bool(condicoes)

    pagina = Paginator(compras, COMPRAS_POR_PAGINA).get_page(request.GET.get('pagina'))
    contexto = {'pagina': pagina, 'filtro': filtro, 'filtrado': filtrado}
    return render(request, 'loja/compras.html', contexto)


@somente_admin
def comprovante(request, id):
    compra = get_object_or_404(Pedido.objects.select_related('registrado_por'), pk=id)
    contexto = {'compra': compra, 'itens': compra.itens.select_related('produto')}
    return render(request, 'loja/comprovante.html', contexto)


def _compra_com_chave(chave):
    return Pedido.objects.filter(chave=chave).first()


def _ja_registrada(request, compra):
    messages.info(request, f'{compra} já tinha sido registrada: nada foi duplicado.')
    return redirect('comprovante', compra.pk)


@somente_admin
def registrar_compra(request):
    atual = _caixa_aberto()
    if not atual:
        messages.error(request, 'Abra o caixa antes de registrar uma compra.')
        return redirect('caixa')

    form = PedidoForm(request.POST or None)
    itens = ItensFormSet(request.POST or None)
    if request.method == 'POST' and all([form.is_valid(), itens.is_valid()]):
        chave = form.cleaned_data['chave']
        repetida = _compra_com_chave(chave)
        if repetida:
            return _ja_registrada(request, repetida)

        # Linhas deixadas em branco chegam como dicionários vazios
        escolhidos = [item for item in itens.cleaned_data if item]
        compra = form.save(commit=False)
        compra.chave = chave
        compra.caixa = atual
        compra.registrado_por = request.user
        compra.total = sum(item['produto'].valor * item['quantidade'] for item in escolhidos)
        if compra.pagamento != 'dinheiro':
            compra.valor_recebido = None

        if compra.pagamento == 'dinheiro' and (compra.valor_recebido is None or compra.valor_recebido < compra.total):
            total = formats.localize(compra.total)
            form.add_error('valor_recebido', f'Informe o dinheiro recebido: pelo menos R$ {total}.')
        else:
            try:
                caixa.gravar_compra(compra, escolhidos)
            except caixa.OperacaoRecusada as recusa:
                form.add_error(None, str(recusa))
            except IntegrityError:
                # Dois envios ao mesmo tempo: o outro gravou primeiro
                repetida = _compra_com_chave(chave)
                if not repetida:
                    raise
                return _ja_registrada(request, repetida)
            else:
                mensagem = f'Compra #{compra.pk} registrada. Total: R$ {formats.localize(compra.total)}.'
                if compra.troco is not None:
                    mensagem += f' Troco: R$ {formats.localize(compra.troco)}.'
                messages.success(request, mensagem)
                return redirect('comprovante', compra.pk)

    # Usados pelo JavaScript para mostrar a prévia; o total que vale é o calculado acima
    precos = {str(p.pk): {'valor': str(p.valor), 'estoque': p.quantidade} for p in Produto.objects.all()}
    contexto = {'form': form, 'itens': itens, 'precos': precos}
    return render(request, 'loja/registrar-compra.html', contexto)


@somente_admin
def cancelar_compra(request, id):
    compra = get_object_or_404(Pedido, pk=id)
    if not compra.pode_cancelar:
        messages.error(request, 'Esta compra não pode mais ser cancelada.')
        return redirect('listar-compras')

    form = CancelamentoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            caixa.cancelar_compra(compra, request.user, form.cleaned_data['motivo'])
        except caixa.OperacaoRecusada as recusa:
            form.add_error(None, str(recusa))
        else:
            messages.success(request, f'{compra} cancelada. O estoque foi devolvido.')
            return redirect('listar-compras')

    aviso = f'Cliente {compra.nome}, total R$ {formats.localize(compra.total)}. O estoque será devolvido.'
    return _formulario(request, form, f'Cancelar {compra}', aviso, 'Confirmar cancelamento', 'listar-compras')


# Caixa

def _caixa_aberto():
    return Caixa.objects.filter(aberto=True).first()


@somente_equipe
def ver_caixa(request, id=None):
    """Sem id: o caixa aberto e o histórico. Com id: os detalhes daquele caixa."""
    if id and not request.user.is_superuser:
        raise PermissionDenied
    selecionado = get_object_or_404(Caixa, pk=id) if id else _caixa_aberto()
    contexto = {
        'caixa': selecionado,
        'historico': None if id else Caixa.objects.filter(aberto=False).select_related('fechado_por'),
    }
    if selecionado:
        contexto |= {
            'esperado': selecionado.dinheiro_esperado() if selecionado.aberto else selecionado.valor_esperado,
            'totais': selecionado.totais_por_pagamento(),
            'movimentos': selecionado.movimentos.select_related('registrado_por'),
            'compras': selecionado.compras.select_related('registrado_por'),
        }
    return render(request, 'loja/caixa.html', contexto)


@somente_equipe
def abrir_caixa(request):
    if _caixa_aberto():
        messages.error(request, 'Já existe um caixa aberto.')
        return redirect('caixa')

    form = AberturaForm(request.POST or None, instance=Caixa(aberto_por=request.user))
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
        except IntegrityError:
            messages.error(request, 'Já existe um caixa aberto.')
        else:
            messages.success(request, 'Caixa aberto.')
        return redirect('caixa')

    aviso = 'Informe o dinheiro que está na gaveta para o troco.'
    return _formulario(request, form, 'Abrir Caixa', aviso, 'Abrir caixa', 'caixa')


@somente_equipe
def fechar_caixa(request):
    atual = _caixa_aberto()
    if not atual:
        messages.error(request, 'Não há caixa aberto.')
        return redirect('caixa')

    form = FechamentoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            caixa.fechar(atual, request.user, **form.cleaned_data)
        except caixa.OperacaoRecusada as recusa:
            messages.error(request, str(recusa))
        else:
            atual.refresh_from_db()
            # O operador não abre os detalhes, então a conferência vai na mensagem
            messages.success(
                request,
                f'{atual} fechado. Esperado: R$ {formats.localize(atual.valor_esperado)}. '
                f'Contado: R$ {formats.localize(atual.valor_contado)}. '
                f'Diferença: R$ {formats.localize(atual.diferenca)}.',
            )
        if request.user.is_superuser:
            return redirect('detalhar-caixa', atual.pk)
        return redirect('caixa')

    aviso = 'Conte o dinheiro da gaveta. Depois de fechado, o caixa não pode ser alterado.'
    return _formulario(request, form, 'Fechar Caixa', aviso, 'Fechar caixa', 'caixa')


def _registrar_movimento(request, tipo):
    atual = _caixa_aberto()
    if not atual:
        messages.error(request, 'Não há caixa aberto.')
        return redirect('caixa')

    movimento = Movimento(caixa=atual, tipo=tipo, registrado_por=request.user)
    form = MovimentoForm(request.POST or None, instance=movimento)
    if request.method == 'POST' and form.is_valid():
        try:
            caixa.gravar_movimento(movimento)
        except caixa.OperacaoRecusada as recusa:
            form.add_error(None, str(recusa))
        else:
            messages.success(request, 'Movimento registrado no caixa.')
            return redirect('caixa')

    aviso = f'Dinheiro esperado no caixa: R$ {formats.localize(atual.dinheiro_esperado())}.'
    return _formulario(request, form, Movimento.TIPOS[tipo], aviso, 'Registrar', 'caixa')


@somente_admin
def suprimento(request):
    return _registrar_movimento(request, 'suprimento')


@somente_admin
def sangria(request):
    return _registrar_movimento(request, 'sangria')


# Painel de vendas

def _vendas(**filtro):
    compras = Pedido.objects.filter(cancelada_em__isnull=True, **filtro)
    return compras.aggregate(quantidade=Count('id'), total=Sum('total', default=0))


@somente_admin
def painel(request):
    hoje = timezone.localdate()
    mes = _vendas(criado_em__date__gte=hoje.replace(day=1))
    mais_vendidos = (
        ItemPedido.objects.filter(pedido__cancelada_em__isnull=True)
        .values('produto', 'produto__descricao')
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
        'ultimas': Pedido.objects.filter(cancelada_em__isnull=True)[:5],
    }
    return render(request, 'loja/painel.html', contexto)
