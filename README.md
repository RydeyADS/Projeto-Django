# Loja em Django

Aplicação acadêmica de loja: produtos com imagem e categoria, busca, carrinho, pedidos de demonstração e painel de vendas.

## Como rodar (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Acesse http://127.0.0.1:8000/.

## Dados de demonstração (opcional)

```powershell
.\.venv\Scripts\python.exe manage.py popular
```

Cria categorias, produtos com imagem, um pedido e o usuário `cliente` (senha `cliente123`). Funciona apenas com `DEBUG=True`.

## Quem pode fazer o quê

| Perfil | Acesso |
|---|---|
| Visitante | Ver, buscar e detalhar produtos |
| Cliente (usuário logado) | Carrinho e finalização de compra |
| Equipe (`is_staff`) | Produtos, categorias, painel de vendas e `/admin/` |

A compra é só uma demonstração: nenhum pagamento é processado.

## Testes

```powershell
.\.venv\Scripts\python.exe manage.py test
```
