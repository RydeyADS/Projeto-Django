from django.contrib import admin

from .forms import LoginComLimite

# O /admin/ usa o mesmo limite de tentativas da loja
admin.site.login_form = LoginComLimite
