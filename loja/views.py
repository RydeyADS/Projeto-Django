from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render, redirect, get_object_or_404

from .forms import ProdutoForm
from .models import Produto

somente_equipe = staff_member_required(login_url='acessar')


def listar_produtos(request):
    produtos = Produto.objects.all()
    return render(request, 'loja/produtos.html', {'produtos': produtos})


def detalhar_produto(request, id):
    produto = get_object_or_404(Produto, pk=id)
    return render(request, 'loja/detalhes-produto.html', {'produto': produto})


@somente_equipe
def adicionar_produto(request):
    return _salvar_produto(request, Produto(), 'Produto cadastrado com sucesso.')


@somente_equipe
def editar_produto(request, id):
    produto = get_object_or_404(Produto, pk=id)
    return _salvar_produto(request, produto, 'Produto atualizado com sucesso.')


def _salvar_produto(request, produto, mensagem):
    form = ProdutoForm(request.POST or None, instance=produto)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, mensagem)
        return redirect('listar-produtos')
    return render(request, 'loja/form-produto.html', {'form': form})


@somente_equipe
def excluir_produto(request, id):
    produto = get_object_or_404(Produto, pk=id)
    # GET só pede confirmação; apagar exige POST
    if request.method == 'POST':
        produto.delete()
        messages.success(request, 'Produto excluído com sucesso.')
        return redirect('listar-produtos')
    return render(request, 'loja/excluir-produto.html', {'produto': produto})
