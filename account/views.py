from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.http import HttpResponseRedirect
from django.shortcuts import render, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


def registrar(request):
    form = UserCreationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Usuário cadastrado com sucesso.')
        return redirect('acessar')
    return render(request, 'account/register.html', {'form': form})


def acessar(request):
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        # Só segue o ?next= se apontar para este site (evita redirecionamento aberto)
        destino = request.GET.get('next', '')
        if url_has_allowed_host_and_scheme(destino, {request.get_host()}, request.is_secure()):
            return HttpResponseRedirect(destino)
        return redirect('listar-produtos')
    return render(request, 'account/login.html', {'form': form})


@require_POST
def sair(request):
    logout(request)
    messages.success(request, 'Você saiu do sistema.')
    return redirect('acessar')
