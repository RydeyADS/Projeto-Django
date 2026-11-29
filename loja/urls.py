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

    path('compras/', views.listar_compras, name='listar-compras'),
    path('compras/registrar/', views.registrar_compra, name='registrar-compra'),
    path('compras/<int:id>/cancelar/', views.cancelar_compra, name='cancelar-compra'),
    path('compras/<int:id>/comprovante/', views.comprovante, name='comprovante'),

    path('caixa/', views.ver_caixa, name='caixa'),
    path('caixa/<int:id>/', views.ver_caixa, name='detalhar-caixa'),
    path('caixa/abrir/', views.abrir_caixa, name='abrir-caixa'),
    path('caixa/fechar/', views.fechar_caixa, name='fechar-caixa'),
    path('caixa/suprimento/', views.suprimento, name='suprimento'),
    path('caixa/sangria/', views.sangria, name='sangria'),

    path('painel/', views.painel, name='painel'),
]
