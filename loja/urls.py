from django.urls import path
from . import views

urlpatterns = [
    path('', views.listar_produtos, name='listar-produtos'),
    path('produtos/adicionar/', views.adicionar_produto, name='adicionar-produto'),
    path('produtos/<int:id>/detalhar/', views.detalhar_produto, name='detalhar-produto'),
    path('produtos/<int:id>/editar/', views.editar_produto, name='editar-produto'),
    path('produtos/<int:id>/excluir/', views.excluir_produto, name='excluir-produto'),

    path('categorias/', views.listar_categorias, name='listar-categorias'),
    path('categorias/adicionar/', views.adicionar_categoria, name='adicionar-categoria'),
    path('categorias/<int:id>/editar/', views.editar_categoria, name='editar-categoria'),
    path('categorias/<int:id>/excluir/', views.excluir_categoria, name='excluir-categoria'),

    path('carrinho/', views.ver_carrinho, name='carrinho'),
    path('carrinho/adicionar/<int:id>/', views.adicionar_ao_carrinho, name='adicionar-ao-carrinho'),
    path('carrinho/remover/<int:id>/', views.remover_do_carrinho, name='remover-do-carrinho'),
    path('carrinho/finalizar/', views.finalizar_compra, name='finalizar-compra'),

    path('painel/', views.painel, name='painel'),
]
