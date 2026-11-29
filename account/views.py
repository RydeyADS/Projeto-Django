from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import render, redirect

from .forms import CadastroForm


# Login e logout usam as views prontas do Django (ver urls.py)
def registrar(request):
    form = CadastroForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.save())
        messages.success(request, 'Conta criada com sucesso.')
        return redirect('listar-produtos')
    return render(request, 'account/register.html', {'form': form})
