from django.urls import path
from .views import (
    listar_produtos,
    detalhar_produto,
    adicionar_produto,
    editar_produto,
    excluir_produto,
)

urlpatterns = [
    path('', listar_produtos, name='listar-produtos'),
    path('produtos/adicionar/', adicionar_produto, name='adicionar-produto'),
    path('produtos/<int:id>/detalhar/', detalhar_produto, name='detalhar-produto'),
    path('produtos/<int:id>/editar/', editar_produto, name='editar-produto'),
    path('produtos/<int:id>/excluir/', excluir_produto, name='excluir-produto'),
]
