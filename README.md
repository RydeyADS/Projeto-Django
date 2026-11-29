# Gestão de Loja em Django

Aplicação acadêmica para a equipe de uma loja: produtos com imagem e categoria, busca, registro de compras com baixa de estoque e painel de vendas.

## Como rodar (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Acesse http://127.0.0.1:8000/ e entre com a conta criada.

## Dados de demonstração (opcional)

```powershell
.\.venv\Scripts\python.exe manage.py popular
```

Cria categorias, produtos com imagem e uma compra. Funciona apenas com `DEBUG=True`.

## Acesso

Todo o sistema é restrito a contas da equipe (`is_staff`). Não há cadastro público: novas contas são criadas com `createsuperuser` ou em `/admin/`, marcando **Membro da equipe**.

O registro de compra apenas anota a venda e baixa o estoque; nenhum pagamento é processado.

## Testes

```powershell
.\.venv\Scripts\python.exe manage.py test
```
