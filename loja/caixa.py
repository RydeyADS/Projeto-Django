"""Operações que mexem no caixa. Cada uma grava tudo ou nada."""
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Caixa, Pedido, Produto


class OperacaoRecusada(Exception):
    """Interrompe a operação e desfaz o que já tinha sido gravado."""


def _travar(caixa):
    # O UPDATE segura o caixa até o fim da transação: ninguém o fecha ou retira dinheiro no meio
    if not Caixa.objects.filter(pk=caixa.pk, aberto=True).update(aberto=True):
        raise OperacaoRecusada('Este caixa já foi fechado.')


@transaction.atomic
def gravar_compra(compra, itens):
    _travar(compra.caixa)
    compra.save()
    for item in itens:
        produto, quantidade = item['produto'], item['quantidade']
        # Só baixa o estoque se ainda houver unidades suficientes
        baixou = Produto.objects.filter(pk=produto.pk, quantidade__gte=quantidade).update(
            quantidade=F('quantidade') - quantidade
        )
        if not baixou:
            raise OperacaoRecusada(f'Estoque insuficiente de "{produto}".')
        compra.itens.create(produto=produto, quantidade=quantidade, valor=produto.valor)


@transaction.atomic
def cancelar_compra(compra, usuario, motivo):
    if compra.caixa:
        _travar(compra.caixa)
        if compra.pagamento == 'dinheiro' and compra.total > compra.caixa.dinheiro_esperado():
            raise OperacaoRecusada('Não há dinheiro no caixa para devolver. Registre um suprimento antes.')
    # Só cancela uma vez, mesmo com dois cliques
    cancelou = Pedido.objects.filter(pk=compra.pk, cancelada_em__isnull=True).update(
        cancelada_em=timezone.now(), cancelada_por=usuario, motivo_cancelamento=motivo
    )
    if not cancelou:
        raise OperacaoRecusada('Esta compra já foi cancelada.')
    for item in compra.itens.all():
        Produto.objects.filter(pk=item.produto_id).update(quantidade=F('quantidade') + item.quantidade)


@transaction.atomic
def gravar_movimento(movimento):
    _travar(movimento.caixa)
    if movimento.tipo == 'sangria' and movimento.valor > movimento.caixa.dinheiro_esperado():
        raise OperacaoRecusada('A sangria é maior que o dinheiro disponível no caixa.')
    movimento.save()


@transaction.atomic
def fechar(caixa, usuario, valor_contado, observacao):
    _travar(caixa)
    Caixa.objects.filter(pk=caixa.pk).update(
        aberto=False,
        fechado_por=usuario,
        fechado_em=timezone.now(),
        valor_esperado=caixa.dinheiro_esperado(),
        valor_contado=valor_contado,
        observacao=observacao,
    )
