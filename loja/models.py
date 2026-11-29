from django.core.validators import MinValueValidator
from django.db import models


class Produto(models.Model):
    descricao = models.CharField(max_length=150, verbose_name='Descrição')
    quantidade = models.PositiveIntegerField(default=0, verbose_name='Quantidade')
    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name='Valor (R$)',
    )

    class Meta:
        ordering = ['descricao']

    def __str__(self):
        return self.descricao
