def carrinho(request):
    return {'itens_no_carrinho': sum(request.session.get('carrinho', {}).values())}
