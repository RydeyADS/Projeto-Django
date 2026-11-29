from django.apps import AppConfig


class LojaConfig(AppConfig):
    name = 'loja'

    def ready(self):
        # O Django 6.1 não traduz o rótulo da opção vazia das listas; este é o ponto previsto para trocá-lo
        from django.db.models import fields
        fields.BLANK_CHOICE_LABEL = 'Selecione uma opção'
